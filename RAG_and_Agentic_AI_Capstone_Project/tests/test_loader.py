"""Unit tests for raw data loading and paragraph splitting."""

from pathlib import Path

import pytest

from src.pipelines.loader import load_and_split_raw_data


def test_load_and_split_normal_file(tmp_path: Path) -> None:
    """Splits paragraphs on blank lines and drops the dataset title header."""
    sample_file = tmp_path / "restaurants.txt"

    sample_file.write_text(
        "California Culinary Map\n\n"
        "Restaurant A is a cozy Italian spot.\n\n"
        "Restaurant B Serves Baja-style seafood.\n\n",
        encoding="utf-8",
    )

    result = load_and_split_raw_data(sample_file)

    assert result == [
        "Restaurant A is a cozy Italian spot.",
        "Restaurant B Serves Baja-style seafood.",
    ]


def test_load_and_split_handles_extra_whitespace(tmp_path: Path) -> None:
    """Splits paragraphs on blank lines, drops the dataset title header,
    and remove extra white spaces."""
    sample_file = tmp_path / "restraunts.txt"
    sample_file.write_text(
        "California Culinary Map   \n\n"
        "Restaurant A is a cozy Italian spot.\n   \n  "
        "  Restaurant B Serves Baja-style seafood.\n\n",
        encoding="utf-8",
    )

    result = load_and_split_raw_data(sample_file)

    assert result == [
        "Restaurant A is a cozy Italian spot.",
        "Restaurant B Serves Baja-style seafood.",
    ]


def test_load_and_split_missing_file_raises(tmp_path: Path) -> None:
    """Raises FileNotFoundError when the target file does not exist."""
    missing_file = tmp_path / "non_existent_file.txt"
    with pytest.raises(FileNotFoundError):
        load_and_split_raw_data(missing_file)


def test_load_and_split_not_a_file(tmp_path: Path) -> None:
    not_a_file = tmp_path / "directory"
    not_a_file.mkdir()

    with pytest.raises(IsADirectoryError):
        load_and_split_raw_data(not_a_file)
