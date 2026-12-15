"""Tests for the multimodal indexing CLI."""

"""Tests for the multimodal indexing and retrieval CLI."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from src.cli import (
    main,
    parse_args,
    parse_metadata_filter,
    run_index,
    run_retrieve,
    run_retrieve_multimodal,
)
# ============================================================
# Argument parsing
# ============================================================


def test_parse_default_index_command():
    with patch("sys.argv", ["cli", "index"]):
        args = parse_args()

    assert args.command == "index"
    assert args.restaurants is False
    assert args.food_images is False
    assert args.batch_size == 32


def test_parse_restaurant_index_command():
    with patch("sys.argv", ["cli", "index", "--restaurants"]):
        args = parse_args()

    assert args.restaurants is True
    assert args.food_images is False


def test_parse_food_image_index_command():
    with patch("sys.argv", ["cli", "index", "--food-images"]):
        args = parse_args()

    assert args.restaurants is False
    assert args.food_images is True


@pytest.mark.parametrize("batch_size", [1, 16, 32, 64])
def test_parse_custom_batch_size(batch_size):
    with patch(
        "sys.argv",
        ["cli", "index", "--batch-size", str(batch_size)],
    ):
        args = parse_args()

    assert args.batch_size == batch_size


def test_parse_rejects_conflicting_flags():
    with patch(
        "sys.argv",
        ["cli", "index", "--restaurants", "--food-images"],
    ), pytest.raises(SystemExit) as exc:
        parse_args()

    assert exc.value.code == 2


@pytest.mark.parametrize("invalid_value", ["abc", "1.5", "None"])
def test_parse_rejects_non_integer_batch_size(invalid_value):
    with patch(
        "sys.argv",
        ["cli", "index", "--batch-size", invalid_value],
    ), pytest.raises(SystemExit) as exc:
        parse_args()

    assert exc.value.code == 2


def test_index_help(capsys):
    with (
        patch("sys.argv", ["cli", "index", "--help"]),
        pytest.raises(SystemExit) as exc,
    ):
        parse_args()

    assert exc.value.code == 0

    output = capsys.readouterr().out

    assert "--restaurants" in output
    assert "--food-images" in output
    assert "--batch-size" in output


# ============================================================
# Fixtures
# ============================================================


@pytest.fixture
def indexing_dependencies():
    with (
        patch("src.cli.get_vector_store_client") as client,
        patch("src.cli.build_restaurant_index") as restaurants,
        patch("src.cli.build_food_image_index") as food_images,
        patch("src.cli.build_multimodal_index") as multimodal,
        patch("src.cli.LLMClient") as llm,
    ):
        restaurants.return_value = 5
        food_images.return_value = 3

        multimodal.return_value = {
            "restaurant_documents": 5,
            "food_image_documents": 3,
        }

        yield {
            "client": client,
            "restaurants": restaurants,
            "food_images": food_images,
            "multimodal": multimodal,
            "llm": llm,
        }


# ============================================================
# Index command handler
# ============================================================


def test_run_restaurant_index(indexing_dependencies):
    deps = indexing_dependencies

    run_index(
        restaurants=True,
        food_images=False,
        batch_size=16,
    )

    deps["client"].assert_called_once_with()

    deps["restaurants"].assert_called_once_with(
        deps["client"].return_value,
        batch_size=16,
    )

    deps["food_images"].assert_not_called()
    deps["multimodal"].assert_not_called()
    deps["llm"].assert_not_called()


def test_run_food_image_index(indexing_dependencies):
    deps = indexing_dependencies

    run_index(
        restaurants=False,
        food_images=True,
        batch_size=16,
    )

    deps["client"].assert_called_once_with()

    deps["food_images"].assert_called_once_with(
        deps["client"].return_value,
        batch_size=16,
    )

    deps["restaurants"].assert_not_called()
    deps["multimodal"].assert_not_called()
    deps["llm"].assert_not_called()


def test_run_multimodal_index(indexing_dependencies):
    deps = indexing_dependencies

    run_index(
        restaurants=False,
        food_images=False,
        batch_size=32,
    )

    deps["multimodal"].assert_called_once_with(
        batch_size=32,
    )

    deps["client"].assert_not_called()
    deps["restaurants"].assert_not_called()
    deps["food_images"].assert_not_called()
    deps["llm"].assert_not_called()


@pytest.mark.parametrize("batch_size", [0, -1, -32])
def test_run_index_rejects_invalid_batch_size(
    indexing_dependencies,
    batch_size,
):
    with pytest.raises(ValueError):
        run_index(
            restaurants=False,
            food_images=False,
            batch_size=batch_size,
        )

    for dependency in indexing_dependencies.values():
        dependency.assert_not_called()


def test_run_index_rejects_conflicting_flags(
    indexing_dependencies,
):
    with pytest.raises(ValueError):
        run_index(
            restaurants=True,
            food_images=True,
            batch_size=32,
        )

    for dependency in indexing_dependencies.values():
        dependency.assert_not_called()


# ============================================================
# Failure handling
# ============================================================


@pytest.mark.parametrize(
    "restaurants, food_images, dependency",
    [
        (True, False, "restaurants"),
        (False, True, "food_images"),
        (False, False, "multimodal"),
    ],
)
def test_indexing_failure_propagates(
    indexing_dependencies,
    restaurants,
    food_images,
    dependency,
    caplog,
):
    indexing_dependencies[dependency].side_effect = RuntimeError("Indexing failed")

    with pytest.raises(RuntimeError, match="Indexing failed"):
        run_index(
            restaurants=restaurants,
            food_images=food_images,
            batch_size=32,
        )

    assert "Done. Indexed" not in caplog.text


# ============================================================
# Logging
# ============================================================


@pytest.mark.parametrize(
    "restaurants, food_images, expected_message",
    [
        (
            True,
            False,
            "Indexed 5 restaurant documents",
        ),
        (
            False,
            True,
            "Indexed 3 food image documents",
        ),
        (
            False,
            False,
            "Indexed 5 restaurant documents and 3 food image documents",
        ),
    ],
)
def test_run_index_reports_results(
    indexing_dependencies,
    restaurants,
    food_images,
    expected_message,
    caplog,
):
    with caplog.at_level("INFO"):
        run_index(
            restaurants=restaurants,
            food_images=food_images,
            batch_size=32,
        )

    assert expected_message in caplog.text


# ============================================================
# Main command routing
# ============================================================


@pytest.mark.parametrize(
    "arguments, restaurants, food_images, batch_size",
    [
        ([], False, False, 32),
        (["--restaurants"], True, False, 32),
        (["--food-images"], False, True, 32),
        (["--batch-size", "16"], False, False, 16),
        (
            ["--restaurants", "--batch-size", "8"],
            True,
            False,
            8,
        ),
        (
            ["--food-images", "--batch-size", "4"],
            False,
            True,
            4,
        ),
    ],
)
def test_main_routes_index_command(
    arguments,
    restaurants,
    food_images,
    batch_size,
):
    with (
        patch("sys.argv", ["cli", "index", *arguments]),
        patch("src.cli.run_index") as mock_run,
    ):
        main()

    mock_run.assert_called_once_with(
        restaurants=restaurants,
        food_images=food_images,
        batch_size=batch_size,
    )


# ============================================================
# Backward compatibility
# ============================================================


def test_default_command_remains_restaurants():
    with patch("sys.argv", ["cli"]):
        args = parse_args()

    assert args.command == "restaurants"
    assert args.limit is None


@pytest.mark.parametrize(
    "command, handler",
    [
        ("restaurants", "run_restaurants"),
        ("recipes", "run_recipes"),
        ("reviews", "run_reviews"),
    ],
)
def test_existing_commands_remain_functional(command, handler):
    with (
        patch("sys.argv", ["cli", command, "--limit", "5"]),
        patch(f"src.cli.{handler}") as mock_handler,
    ):
        main()

    mock_handler.assert_called_once()

    assert mock_handler.call_args.args[0] == 5


def test_manage_restaurants_command_remains_functional():
    with (
        patch("sys.argv", ["cli", "manage-restaurants"]),
        patch("src.cli.manage_restaurants") as mock_manage,
    ):
        main()

    mock_manage.assert_called_once_with()


# ============================================================
# Retrieval argument parsing
# ============================================================


def test_parse_text_retrieval():
    with patch(
        "sys.argv",
        ["cli", "retrieve", "--text", "Italian restaurants"],
    ):
        args = parse_args()

    assert args.command == "retrieve"
    assert args.text == "Italian restaurants"
    assert args.image is None
    assert args.top_k == 5
    assert args.where is None


def test_parse_image_retrieval():
    with patch(
        "sys.argv",
        ["cli", "retrieve", "--image", "recipe1.png"],
    ):
        args = parse_args()

    assert args.command == "retrieve"
    assert args.text is None
    assert args.image == Path("recipe1.png")
    assert args.top_k == 5
    assert args.where is None


@pytest.mark.parametrize("top_k", [1, 5, 10, 20])
def test_parse_custom_top_k(top_k):
    with patch(
        "sys.argv",
        [
            "cli",
            "retrieve",
            "--text",
            "Pizza",
            "--top-k",
            str(top_k),
        ],
    ):
        args = parse_args()

    assert args.top_k == top_k


def test_parse_metadata_filter():
    where = '{"location": "Pasadena"}'

    with patch(
        "sys.argv",
        [
            "cli",
            "retrieve",
            "--text",
            "Pizza",
            "--where",
            where,
        ],
    ):
        args = parse_args()

    assert args.where == where


def test_parse_retrieval_rejects_conflicting_modalities():
    with (
        patch(
            "sys.argv",
            [
                "cli",
                "retrieve",
                "--text",
                "Pizza",
                "--image",
                "recipe1.png",
            ],
        ),
        pytest.raises(SystemExit) as exc,
    ):
        parse_args()

    assert exc.value.code == 2


def test_parse_retrieval_requires_modality():
    with (
        patch("sys.argv", ["cli", "retrieve"]),
        pytest.raises(SystemExit) as exc,
    ):
        parse_args()

    assert exc.value.code == 2


@pytest.mark.parametrize("invalid_value", ["abc", "1.5", "None"])
def test_parse_rejects_non_integer_top_k(invalid_value):
    with (
        patch(
            "sys.argv",
            [
                "cli",
                "retrieve",
                "--text",
                "Pizza",
                "--top-k",
                invalid_value,
            ],
        ),
        pytest.raises(SystemExit) as exc,
    ):
        parse_args()

    assert exc.value.code == 2


def test_retrieval_help(capsys):
    with (
        patch("sys.argv", ["cli", "retrieve", "--help"]),
        pytest.raises(SystemExit) as exc,
    ):
        parse_args()

    assert exc.value.code == 0

    output = capsys.readouterr().out

    assert "--text" in output
    assert "--image" in output
    assert "--top-k" in output
    assert "--where" in output


# ============================================================
# Retrieval fixtures
# ============================================================


@pytest.fixture
def retrieval_dependencies():
    with (
        patch("src.cli.retrieve_articles") as articles,
        patch("src.cli.retrieve_images_by_image") as images,
        patch("src.cli.LLMClient") as llm,
    ):
        articles.return_value = [
            {
                "id": "1000001",
                "document": "Italian restaurant serving pizza.",
                "metadata": {
                    "location": "Pasadena",
                    "food_style": "Italian",
                },
                "distance": 0.15,
            }
        ]

        images.return_value = [
            {
                "id": "1",
                "document": "Classic Margherita Pizza",
                "metadata": {
                    "cuisine": "Italian",
                    "image_path": "recipe1.png",
                },
                "distance": 0.0,
            }
        ]

        yield {
            "articles": articles,
            "images": images,
            "llm": llm,
        }


# ============================================================
# Retrieval command handler
# ============================================================


def test_run_text_retrieval(retrieval_dependencies):
    deps = retrieval_dependencies

    run_retrieve(
        text="Italian restaurants",
        image=None,
        top_k=5,
        where=None,
    )

    deps["articles"].assert_called_once_with(
        query="Italian restaurants",
        top_k=5,
        where_filter=None,
    )

    deps["images"].assert_not_called()
    deps["llm"].assert_not_called()


def test_run_image_retrieval(retrieval_dependencies):
    deps = retrieval_dependencies

    run_retrieve(
        text=None,
        image=Path("recipe1.png"),
        top_k=5,
        where=None,
    )

    deps["images"].assert_called_once_with(
        image_path=Path("recipe1.png"),
        top_k=5,
        where_filter=None,
    )

    deps["articles"].assert_not_called()
    deps["llm"].assert_not_called()


def test_run_text_retrieval_with_metadata_filter(
    retrieval_dependencies,
):
    deps = retrieval_dependencies

    run_retrieve(
        text="Italian restaurants",
        image=None,
        top_k=3,
        where='{"location": "Pasadena"}',
    )

    deps["articles"].assert_called_once_with(
        query="Italian restaurants",
        top_k=3,
        where_filter={"location": "Pasadena"},
    )

    deps["images"].assert_not_called()
    deps["llm"].assert_not_called()


def test_run_image_retrieval_with_metadata_filter(
    retrieval_dependencies,
):
    deps = retrieval_dependencies

    run_retrieve(
        text=None,
        image=Path("recipe1.png"),
        top_k=3,
        where='{"cuisine": "Italian"}',
    )

    deps["images"].assert_called_once_with(
        image_path=Path("recipe1.png"),
        top_k=3,
        where_filter={"cuisine": "Italian"},
    )

    deps["articles"].assert_not_called()
    deps["llm"].assert_not_called()


# ============================================================
# Retrieval input validation
# ============================================================


@pytest.mark.parametrize(
    "text, image",
    [
        (None, None),
        ("Pizza", Path("recipe1.png")),
    ],
)
def test_run_retrieve_rejects_invalid_modalities(
    retrieval_dependencies,
    text,
    image,
):
    with pytest.raises(ValueError, match="exactly one"):
        run_retrieve(
            text=text,
            image=image,
            top_k=5,
            where=None,
        )

    for dependency in retrieval_dependencies.values():
        dependency.assert_not_called()


@pytest.mark.parametrize(
    "top_k",
    [0, -1, -5, 1.5, "5", True, None],
)
def test_run_retrieve_rejects_invalid_top_k(
    retrieval_dependencies,
    top_k,
):
    with pytest.raises(ValueError, match="top_k"):
        run_retrieve(
            text="Pizza",
            image=None,
            top_k=top_k,
            where=None,
        )

    for dependency in retrieval_dependencies.values():
        dependency.assert_not_called()


@pytest.mark.parametrize(
    "where",
    [
        "",
        "invalid JSON",
        "{",
        '{"location": }',
        "{'location': 'Pasadena'}",
    ],
)
def test_run_retrieve_rejects_invalid_json(
    retrieval_dependencies,
    where,
):
    with pytest.raises(ValueError, match="valid JSON"):
        run_retrieve(
            text="Pizza",
            image=None,
            top_k=5,
            where=where,
        )

    for dependency in retrieval_dependencies.values():
        dependency.assert_not_called()


@pytest.mark.parametrize(
    "where",
    [
        "[]",
        '["Pasadena"]',
        '"Pasadena"',
        "123",
        "true",
        "null",
    ],
)
def test_run_retrieve_rejects_non_dictionary_json(
    retrieval_dependencies,
    where,
):
    with pytest.raises(ValueError, match="JSON object"):
        run_retrieve(
            text="Pizza",
            image=None,
            top_k=5,
            where=where,
        )

    for dependency in retrieval_dependencies.values():
        dependency.assert_not_called()


# ============================================================
# Retrieval output
# ============================================================


@pytest.mark.parametrize(
    "text, image, dependency",
    [
        ("Pizza", None, "articles"),
        (None, Path("recipe1.png"), "images"),
    ],
)
def test_run_retrieve_outputs_formatted_json(
    retrieval_dependencies,
    text,
    image,
    dependency,
    capsys,
):
    run_retrieve(
        text=text,
        image=image,
        top_k=5,
        where=None,
    )

    output = capsys.readouterr().out

    expected = retrieval_dependencies[dependency].return_value

    assert json.loads(output) == expected
    assert output == (json.dumps(expected, indent=4, ensure_ascii=False) + "\n")


@pytest.mark.parametrize(
    "text, image, dependency",
    [
        ("Pizza", None, "articles"),
        (None, Path("recipe1.png"), "images"),
    ],
)
def test_run_retrieve_outputs_empty_results(
    retrieval_dependencies,
    text,
    image,
    dependency,
    capsys,
):
    retrieval_dependencies[dependency].return_value = []

    run_retrieve(
        text=text,
        image=image,
        top_k=5,
        where=None,
    )

    output = capsys.readouterr().out

    assert json.loads(output) == []


# ============================================================
# Retrieval failure handling
# ============================================================


@pytest.mark.parametrize(
    "text, image, dependency",
    [
        ("Pizza", None, "articles"),
        (None, Path("recipe1.png"), "images"),
    ],
)
def test_retrieval_failure_propagates(
    retrieval_dependencies,
    text,
    image,
    dependency,
    capsys,
):
    retrieval_dependencies[dependency].side_effect = RuntimeError("Retrieval failed")

    with pytest.raises(RuntimeError, match="Retrieval failed"):
        run_retrieve(
            text=text,
            image=image,
            top_k=5,
            where=None,
        )

    assert capsys.readouterr().out == ""
    retrieval_dependencies["llm"].assert_not_called()


# ============================================================
# Retrieval command routing
# ============================================================


@pytest.mark.parametrize(
    "arguments, text, image, top_k, where",
    [
        (
            ["--text", "Pizza"],
            "Pizza",
            None,
            5,
            None,
        ),
        (
            ["--image", "recipe1.png"],
            None,
            Path("recipe1.png"),
            5,
            None,
        ),
        (
            ["--text", "Pizza", "--top-k", "10"],
            "Pizza",
            None,
            10,
            None,
        ),
        (
            [
                "--text",
                "Pizza",
                "--top-k",
                "3",
                "--where",
                '{"location": "Pasadena"}',
            ],
            "Pizza",
            None,
            3,
            '{"location": "Pasadena"}',
        ),
        (
            [
                "--image",
                "recipe1.png",
                "--top-k",
                "3",
                "--where",
                '{"cuisine": "Italian"}',
            ],
            None,
            Path("recipe1.png"),
            3,
            '{"cuisine": "Italian"}',
        ),
    ],
)
def test_main_routes_retrieve_command(
    arguments,
    text,
    image,
    top_k,
    where,
):
    with (
        patch("sys.argv", ["cli", "retrieve", *arguments]),
        patch("src.cli.run_retrieve") as mock_run,
    ):
        main()

    mock_run.assert_called_once_with(
        text=text,
        image=image,
        top_k=top_k,
        where=where,
    )


# ============================================================
# Multimodal Retrieval Argument Parsing
# ============================================================


def test_parse_multimodal_default_arguments():
    with patch(
        "sys.argv",
        ["cli", "retrieve-multimodal", "--text", "Pizza"],
    ):
        args = parse_args()

    assert args.command == "retrieve-multimodal"
    assert args.text == "Pizza"
    assert args.image is None
    assert args.k_text == 5
    assert args.k_img == 5
    assert args.w_text == pytest.approx(0.6)
    assert args.w_img == pytest.approx(0.4)
    assert args.w_text_image == pytest.approx(0.5)
    assert args.w_visual_image == pytest.approx(0.5)
    assert args.where_text is None
    assert args.where_img is None
    assert args.top_n == 5


def test_parse_multimodal_image_only():
    with patch(
        "sys.argv",
        [
            "cli",
            "retrieve-multimodal",
            "--image",
            "recipe1.png",
        ],
    ):
        args = parse_args()

    assert args.text is None
    assert args.image == Path("recipe1.png")


def test_parse_multimodal_combined_input():
    with patch(
        "sys.argv",
        [
            "cli",
            "retrieve-multimodal",
            "--text",
            "Pizza",
            "--image",
            "recipe1.png",
        ],
    ):
        args = parse_args()

    assert args.text == "Pizza"
    assert args.image == Path("recipe1.png")


def test_parse_multimodal_custom_arguments():
    with patch(
        "sys.argv",
        [
            "cli",
            "retrieve-multimodal",
            "--text",
            "Pizza",
            "--image",
            "recipe1.png",
            "--k-text",
            "10",
            "--k-img",
            "8",
            "--w-text",
            "0.3",
            "--w-img",
            "0.7",
            "--w-text-image",
            "0.2",
            "--w-visual-image",
            "0.8",
            "--where-text",
            '{"location": "Pasadena"}',
            "--where-img",
            '{"cuisine": "Italian"}',
            "--top-n",
            "7",
        ],
    ):
        args = parse_args()

    assert args.text == "Pizza"
    assert args.image == Path("recipe1.png")
    assert args.k_text == 10
    assert args.k_img == 8
    assert args.w_text == pytest.approx(0.3)
    assert args.w_img == pytest.approx(0.7)
    assert args.w_text_image == pytest.approx(0.2)
    assert args.w_visual_image == pytest.approx(0.8)
    assert args.where_text == '{"location": "Pasadena"}'
    assert args.where_img == '{"cuisine": "Italian"}'
    assert args.top_n == 7


@pytest.mark.parametrize(
    "argument",
    ["--k-text", "--k-img", "--top-n"],
)
@pytest.mark.parametrize(
    "invalid_value",
    ["abc", "1.5", "None"],
)
def test_parse_multimodal_rejects_non_integer_arguments(
    argument,
    invalid_value,
):
    with (
        patch(
            "sys.argv",
            [
                "cli",
                "retrieve-multimodal",
                "--text",
                "Pizza",
                argument,
                invalid_value,
            ],
        ),
        pytest.raises(SystemExit) as exc,
    ):
        parse_args()

    assert exc.value.code == 2


@pytest.mark.parametrize(
    "argument",
    [
        "--w-text",
        "--w-img",
        "--w-text-image",
        "--w-visual-image",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    ["abc", "None"],
)
def test_parse_multimodal_rejects_non_numeric_weights(
    argument,
    invalid_value,
):
    with (
        patch(
            "sys.argv",
            [
                "cli",
                "retrieve-multimodal",
                "--text",
                "Pizza",
                argument,
                invalid_value,
            ],
        ),
        pytest.raises(SystemExit) as exc,
    ):
        parse_args()

    assert exc.value.code == 2


def test_multimodal_retrieval_help(capsys):
    with (
        patch(
            "sys.argv",
            ["cli", "retrieve-multimodal", "--help"],
        ),
        pytest.raises(SystemExit) as exc,
    ):
        parse_args()

    assert exc.value.code == 0

    output = capsys.readouterr().out

    expected_arguments = [
        "--text",
        "--image",
        "--k-text",
        "--k-img",
        "--w-text",
        "--w-img",
        "--w-text-image",
        "--w-visual-image",
        "--where-text",
        "--where-img",
        "--top-n",
    ]

    for argument in expected_arguments:
        assert argument in output


# ============================================================
# Metadata Filter Parsing
# ============================================================


@pytest.mark.parametrize(
    "where, expected",
    [
        (None, None),
        ("{}", {}),
        (
            '{"location": "Pasadena"}',
            {"location": "Pasadena"},
        ),
        (
            '{"cuisine": "Italian"}',
            {"cuisine": "Italian"},
        ),
        (
            '{"rating": {"$gte": 4.0}}',
            {"rating": {"$gte": 4.0}},
        ),
    ],
)
def test_parse_metadata_filter_valid_input(where, expected):
    assert parse_metadata_filter(where) == expected


@pytest.mark.parametrize(
    "where",
    [
        "",
        "invalid JSON",
        "{",
        '{"location": }',
        "{'location': 'Pasadena'}",
    ],
)
def test_parse_metadata_filter_rejects_invalid_json(where):
    with pytest.raises(ValueError, match="valid JSON"):
        parse_metadata_filter(where)


@pytest.mark.parametrize(
    "where",
    [
        "[]",
        '["Pasadena"]',
        '"Pasadena"',
        "123",
        "true",
        "false",
        "null",
    ],
)
def test_parse_metadata_filter_rejects_non_dictionary(where):
    with pytest.raises(ValueError, match="JSON object"):
        parse_metadata_filter(where)


# ============================================================
# Multimodal Retrieval Fixtures
# ============================================================


@pytest.fixture
def multimodal_cli_args():
    """Default arguments for the multimodal command handler."""
    return {
        "text": "Pizza",
        "image": None,
        "k_text": 5,
        "k_img": 5,
        "w_text": 0.6,
        "w_img": 0.4,
        "w_text_image": 0.5,
        "w_visual_image": 0.5,
        "where_text": None,
        "where_img": None,
        "top_n": 5,
    }


@pytest.fixture
def multimodal_retrieval_dependencies():
    with (
        patch("src.cli.retrieve_multimodal") as retrieval,
        patch("src.cli.LLMClient") as llm,
        patch("src.cli.retrieve_articles") as articles,
        patch("src.cli.retrieve_images_by_image") as images,
    ):
        retrieval.return_value = [
            {
                "id": "1000001",
                "document": "Italian restaurant serving pizza.",
                "metadata": {
                    "location": "Pasadena",
                    "food_style": "Italian",
                },
                "distance": 0.2,
                "modality": "article",
                "normalized_score": 1.0,
                "fused_score": 0.6,
            },
            {
                "id": "1",
                "document": "Classic Margherita Pizza",
                "metadata": {
                    "cuisine": "Italian",
                    "image_path": "recipe1.png",
                },
                "distance": 0.3,
                "modality": "image",
                "normalized_score": 1.0,
                "fused_score": 0.4,
            },
        ]

        yield {
            "retrieval": retrieval,
            "llm": llm,
            "articles": articles,
            "images": images,
        }


# ============================================================
# Multimodal Retrieval Command Handler
# ============================================================


@pytest.mark.parametrize(
    "text, image",
    [
        ("Pizza", None),
        (None, Path("recipe1.png")),
        ("Pizza", Path("recipe1.png")),
    ],
)
def test_run_retrieve_multimodal_input_scenarios(
    multimodal_cli_args,
    multimodal_retrieval_dependencies,
    text,
    image,
):
    deps = multimodal_retrieval_dependencies

    multimodal_cli_args.update(
        text=text,
        image=image,
    )

    run_retrieve_multimodal(**multimodal_cli_args)

    deps["retrieval"].assert_called_once_with(
        query=text,
        image_path=image,
        k_text=5,
        k_img=5,
        w_text=0.6,
        w_img=0.4,
        w_text_image=0.5,
        w_visual_image=0.5,
        where_text=None,
        where_img=None,
        top_n=5,
    )

    deps["llm"].assert_not_called()
    deps["articles"].assert_not_called()
    deps["images"].assert_not_called()


def test_run_retrieve_multimodal_propagates_custom_arguments(
    multimodal_cli_args,
    multimodal_retrieval_dependencies,
):
    multimodal_cli_args.update(
        text="Pizza",
        image=Path("recipe1.png"),
        k_text=10,
        k_img=8,
        w_text=0.3,
        w_img=0.7,
        w_text_image=0.2,
        w_visual_image=0.8,
        where_text='{"location": "Pasadena"}',
        where_img='{"cuisine": "Italian"}',
        top_n=7,
    )

    run_retrieve_multimodal(**multimodal_cli_args)

    multimodal_retrieval_dependencies["retrieval"].assert_called_once_with(
        query="Pizza",
        image_path=Path("recipe1.png"),
        k_text=10,
        k_img=8,
        w_text=0.3,
        w_img=0.7,
        w_text_image=0.2,
        w_visual_image=0.8,
        where_text={"location": "Pasadena"},
        where_img={"cuisine": "Italian"},
        top_n=7,
    )


@pytest.mark.parametrize(
    "where_text, where_img, expected_text, expected_img",
    [
        (
            '{"location": "Pasadena"}',
            None,
            {"location": "Pasadena"},
            None,
        ),
        (
            None,
            '{"cuisine": "Italian"}',
            None,
            {"cuisine": "Italian"},
        ),
        (
            '{"location": "Pasadena"}',
            '{"cuisine": "Italian"}',
            {"location": "Pasadena"},
            {"cuisine": "Italian"},
        ),
    ],
)
def test_run_retrieve_multimodal_parses_filters(
    multimodal_cli_args,
    multimodal_retrieval_dependencies,
    where_text,
    where_img,
    expected_text,
    expected_img,
):
    multimodal_cli_args.update(
        where_text=where_text,
        where_img=where_img,
    )

    run_retrieve_multimodal(**multimodal_cli_args)

    kwargs = multimodal_retrieval_dependencies["retrieval"].call_args.kwargs

    assert kwargs["where_text"] == expected_text
    assert kwargs["where_img"] == expected_img


# ============================================================
# Multimodal CLI Input Validation
# ============================================================


def test_run_retrieve_multimodal_rejects_missing_inputs(
    multimodal_cli_args,
    multimodal_retrieval_dependencies,
):
    multimodal_cli_args.update(
        text=None,
        image=None,
    )

    with pytest.raises(ValueError, match="at least one"):
        run_retrieve_multimodal(**multimodal_cli_args)

    for dependency in multimodal_retrieval_dependencies.values():
        dependency.assert_not_called()


@pytest.mark.parametrize(
    "argument",
    ["k_text", "k_img"],
)
@pytest.mark.parametrize(
    "invalid_value",
    [0, -1, -5, 1.5, "5", True, None],
)
def test_run_retrieve_multimodal_rejects_invalid_candidate_limits(
    multimodal_cli_args,
    multimodal_retrieval_dependencies,
    argument,
    invalid_value,
):
    multimodal_cli_args[argument] = invalid_value

    with pytest.raises(ValueError, match=argument):
        run_retrieve_multimodal(**multimodal_cli_args)

    for dependency in multimodal_retrieval_dependencies.values():
        dependency.assert_not_called()


@pytest.mark.parametrize(
    "argument",
    ["where_text", "where_img"],
)
@pytest.mark.parametrize(
    "invalid_value",
    ["", "{", "invalid JSON", '{"location": }'],
)
def test_run_retrieve_multimodal_rejects_invalid_json(
    multimodal_cli_args,
    multimodal_retrieval_dependencies,
    argument,
    invalid_value,
):
    multimodal_cli_args[argument] = invalid_value

    with pytest.raises(ValueError, match="valid JSON"):
        run_retrieve_multimodal(**multimodal_cli_args)

    for dependency in multimodal_retrieval_dependencies.values():
        dependency.assert_not_called()


@pytest.mark.parametrize(
    "argument",
    ["where_text", "where_img"],
)
@pytest.mark.parametrize(
    "invalid_value",
    ["[]", '"Italian"', "123", "true", "null"],
)
def test_run_retrieve_multimodal_rejects_non_dictionary_filters(
    multimodal_cli_args,
    multimodal_retrieval_dependencies,
    argument,
    invalid_value,
):
    multimodal_cli_args[argument] = invalid_value

    with pytest.raises(ValueError, match="JSON object"):
        run_retrieve_multimodal(**multimodal_cli_args)

    for dependency in multimodal_retrieval_dependencies.values():
        dependency.assert_not_called()


# ============================================================
# Multimodal Retrieval Output
# ============================================================


def test_run_retrieve_multimodal_outputs_json(
    multimodal_cli_args,
    multimodal_retrieval_dependencies,
    capsys,
):
    run_retrieve_multimodal(**multimodal_cli_args)

    output = capsys.readouterr().out

    expected = multimodal_retrieval_dependencies["retrieval"].return_value

    assert json.loads(output) == expected

    assert output == (json.dumps(expected, indent=4, ensure_ascii=False) + "\n")


def test_run_retrieve_multimodal_outputs_empty_results(
    multimodal_cli_args,
    multimodal_retrieval_dependencies,
    capsys,
):
    multimodal_retrieval_dependencies["retrieval"].return_value = []

    run_retrieve_multimodal(**multimodal_cli_args)

    assert json.loads(capsys.readouterr().out) == []


def test_run_retrieve_multimodal_preserves_unicode(
    multimodal_cli_args,
    multimodal_retrieval_dependencies,
    capsys,
):
    expected = [
        {
            "id": "1",
            "document": "寿司 — سوشي",
            "modality": "image",
            "fused_score": 0.4,
        }
    ]

    multimodal_retrieval_dependencies["retrieval"].return_value = expected

    run_retrieve_multimodal(**multimodal_cli_args)

    output = capsys.readouterr().out

    assert "寿司" in output
    assert "سوشي" in output
    assert json.loads(output) == expected


# ============================================================
# Multimodal Retrieval Failure Handling
# ============================================================


def test_run_retrieve_multimodal_propagates_retrieval_error(
    multimodal_cli_args,
    multimodal_retrieval_dependencies,
    capsys,
):
    multimodal_retrieval_dependencies["retrieval"].side_effect = RuntimeError(
        "Multimodal retrieval failed."
    )

    with pytest.raises(
        RuntimeError,
        match="Multimodal retrieval failed",
    ):
        run_retrieve_multimodal(**multimodal_cli_args)

    assert capsys.readouterr().out == ""

    multimodal_retrieval_dependencies["llm"].assert_not_called()


@pytest.mark.parametrize(
    "message",
    [
        "Weights must sum to 1.",
        "Weights must be finite.",
        "top_n must be a non-negative integer or None.",
        "Query must be a non-empty string.",
    ],
)
def test_run_retrieve_multimodal_propagates_validation_errors(
    multimodal_cli_args,
    multimodal_retrieval_dependencies,
    message,
    capsys,
):
    multimodal_retrieval_dependencies["retrieval"].side_effect = ValueError(message)

    with pytest.raises(ValueError) as exc:
        run_retrieve_multimodal(**multimodal_cli_args)

    assert str(exc.value) == message
    assert capsys.readouterr().out == ""


# ============================================================
# Multimodal Main Command Routing
# ============================================================


@pytest.mark.parametrize(
    "arguments, text, image",
    [
        (
            ["--text", "Pizza"],
            "Pizza",
            None,
        ),
        (
            ["--image", "recipe1.png"],
            None,
            Path("recipe1.png"),
        ),
        (
            [
                "--text",
                "Pizza",
                "--image",
                "recipe1.png",
            ],
            "Pizza",
            Path("recipe1.png"),
        ),
    ],
)
def test_main_routes_multimodal_command(
    arguments,
    text,
    image,
):
    with (
        patch(
            "sys.argv",
            [
                "cli",
                "retrieve-multimodal",
                *arguments,
            ],
        ),
        patch("src.cli.run_retrieve_multimodal") as mock_run,
        patch("src.cli.run_retrieve") as legacy_run,
    ):
        main()

    mock_run.assert_called_once_with(
        text=text,
        image=image,
        k_text=5,
        k_img=5,
        w_text=0.6,
        w_img=0.4,
        w_text_image=0.5,
        w_visual_image=0.5,
        where_text=None,
        where_img=None,
        top_n=5,
    )

    legacy_run.assert_not_called()


def test_main_routes_multimodal_custom_arguments():
    with (
        patch(
            "sys.argv",
            [
                "cli",
                "retrieve-multimodal",
                "--text",
                "Pizza",
                "--image",
                "recipe1.png",
                "--k-text",
                "10",
                "--k-img",
                "8",
                "--w-text",
                "0.3",
                "--w-img",
                "0.7",
                "--w-text-image",
                "0.2",
                "--w-visual-image",
                "0.8",
                "--where-text",
                '{"location": "Pasadena"}',
                "--where-img",
                '{"cuisine": "Italian"}',
                "--top-n",
                "7",
            ],
        ),
        patch("src.cli.run_retrieve_multimodal") as mock_run,
    ):
        main()

    mock_run.assert_called_once_with(
        text="Pizza",
        image=Path("recipe1.png"),
        k_text=10,
        k_img=8,
        w_text=0.3,
        w_img=0.7,
        w_text_image=0.2,
        w_visual_image=0.8,
        where_text='{"location": "Pasadena"}',
        where_img='{"cuisine": "Italian"}',
        top_n=7,
    )


def test_main_multimodal_rejects_missing_inputs(
    multimodal_retrieval_dependencies,
):
    with (
        patch(
            "sys.argv",
            ["cli", "retrieve-multimodal"],
        ),
        pytest.raises(ValueError, match="at least one"),
    ):
        main()

    multimodal_retrieval_dependencies["retrieval"].assert_not_called()


# ============================================================
# Multimodal CLI End-to-End Wiring
# ============================================================


def test_main_multimodal_end_to_end_wiring(
    multimodal_retrieval_dependencies,
    capsys,
):
    with patch(
        "sys.argv",
        [
            "cli",
            "retrieve-multimodal",
            "--text",
            "Pizza",
            "--image",
            "recipe1.png",
            "--k-text",
            "3",
            "--k-img",
            "4",
            "--w-text",
            "0.3",
            "--w-img",
            "0.7",
            "--where-text",
            '{"location": "Pasadena"}',
            "--where-img",
            '{"cuisine": "Italian"}',
            "--top-n",
            "2",
        ],
    ):
        main()

    retrieval = multimodal_retrieval_dependencies["retrieval"]

    retrieval.assert_called_once_with(
        query="Pizza",
        image_path=Path("recipe1.png"),
        k_text=3,
        k_img=4,
        w_text=0.3,
        w_img=0.7,
        w_text_image=0.5,
        w_visual_image=0.5,
        where_text={"location": "Pasadena"},
        where_img={"cuisine": "Italian"},
        top_n=2,
    )

    assert json.loads(capsys.readouterr().out) == retrieval.return_value

    multimodal_retrieval_dependencies["llm"].assert_not_called()