"""Raw data loading and paragraph splitting utilities."""
import re
from pathlib import Path

from src.config import RAW_DATA_FILE


def load_and_split_raw_data(filepath: Path = RAW_DATA_FILE) -> list[str]:
    """Load the raw data file and split it into paragraphs."""
    if not filepath.exists():
        raise FileNotFoundError(f"Error: File not found: {filepath}")
    if not filepath.is_file():
        raise IsADirectoryError(f"Error: not a file: {filepath}")

    restaurants_data = filepath.read_text(encoding="utf-8")

    restaurants_description_list = [
        paragraph.strip()
        for paragraph in re.split(r"\n\s*\n", restaurants_data)
        if paragraph.strip()
    ]

    return restaurants_description_list[1:]
