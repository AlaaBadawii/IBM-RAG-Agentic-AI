"""Tests for the multimodal indexing CLI."""

from unittest.mock import patch

import pytest

from src.cli import main, parse_args, run_index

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
