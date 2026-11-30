"""Command-line entry point for batch structuring."""

import argparse
import json
import logging
from pathlib import Path

from src.config import PROCESSED_DATA_FILE
from src.llm.client import LLMClient
from src.pipelines.loader import load_and_split_raw_data
from src.pipelines.structurer import structure_restaurant

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract structured restaurant JSON records from raw text."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process only the first N restaurants (useful for smoke testing).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROCESSED_DATA_FILE,
        help=f"Output JSON file path (default: {PROCESSED_DATA_FILE}).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    paragraphs = load_and_split_raw_data()
    example_paragraph = paragraphs[1]  # Mar de Cortez one-shot example

    target_paragraphs = (
        paragraphs[: args.limit] if args.limit is not None else paragraphs
    )
    total = len(target_paragraphs)
    logger.info("Starting batch extraction for %d restaurant(s)...", total)

    client = LLMClient()
    results: list[dict] = []
    failed_indices: list[int] = []

    for idx, paragraph in enumerate(target_paragraphs, start=1):
        try:
            restaurant = structure_restaurant(
                restaurant_paragraph=paragraph,
                example_paragraph=example_paragraph,
                client=client,
            )
            record = {"itemId": idx, **restaurant.model_dump()}
            results.append(record)
            logger.info("[%d/%d] Extracted: %s", idx, total, restaurant.name)
        except (ValueError, RuntimeError) as exc:
            failed_indices.append(idx)
            logger.error("[%d/%d] Failed to extract record: %s", idx, total, exc)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(results, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    logger.info(
        "Done. Saved %d/%d records to %s (failed: %d).",
        len(results),
        total,
        args.output,
        len(failed_indices),
    )


if __name__ == "__main__":
    main()
