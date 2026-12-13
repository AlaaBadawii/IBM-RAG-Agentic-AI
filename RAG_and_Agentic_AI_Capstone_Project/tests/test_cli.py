"""Tests for the multimodal indexing CLI."""

"""Tests for the multimodal indexing and retrieval CLI."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from src.cli import main, parse_args, run_index, run_retrieve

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
