"""Command-line entry point for extraction, captioning, and restaurant management."""

import argparse
import json
import logging
from pathlib import Path

from src.config import (
    GEMINI_MULTIMODAL_MODEL,
    GEMINI_MULTIMODAL_THINKING_LEVEL,
    GEMINI_TEXT_MODEL,
    GEMINI_TEXT_THINKING_LEVEL,
    PROCESSED_DATA_FILE,
    PROCESSED_RECIPES_PATH,
    PROCESSED_REVIEWS_PATH,
    RAW_RECIPES_PATH,
    RAW_REVIEWS_PATH,
    RECIPE_IMAGES_DIR,
)
from src.llm.client import LLMClient
from src.pipelines.loader import load_and_split_raw_data
from src.pipelines.multimodal import process_recipes_batch, process_reviews_batch
from src.pipelines.structurer import structure_restaurant
from src.retrieval.index_builder import (
    build_food_image_index,
    build_multimodal_index,
    build_restaurant_index,
)
from src.retrieval.retriever import (
    retrieve_articles,
    retrieve_images_by_image,
    retrieve_multimodal,
)
from src.retrieval.vector_store import get_vector_store_client
from src.ui.restaurant_ui import manage_restaurants

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract, caption, or manage capstone data."
    )
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("manage-restaurants", help="Manage local restaurant records.")

    # Lab 1: Restaurants
    rest_parser = subparsers.add_parser(
        "restaurants", help="Extract structured restaurant JSON from raw text."
    )
    rest_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process only the first N restaurants.",
    )
    rest_parser.add_argument(
        "--output",
        type=Path,
        default=PROCESSED_DATA_FILE,
        help=f"Output JSON file path (default: {PROCESSED_DATA_FILE}).",
    )

    # Lab 2a: Recipes
    recipes_parser = subparsers.add_parser(
        "recipes", help="Generate visual captions for food recipe images."
    )
    recipes_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process only the first N recipes.",
    )
    recipes_parser.add_argument(
        "--output",
        type=Path,
        default=PROCESSED_RECIPES_PATH,
        help=f"Output JSON file path (default: {PROCESSED_RECIPES_PATH}).",
    )

    # Lab 2b: User Reviews
    reviews_parser = subparsers.add_parser(
        "reviews", help="Generate review-aware captions for user visit images."
    )
    reviews_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process only the first N user reviews.",
    )
    reviews_parser.add_argument(
        "--output",
        type=Path,
        default=PROCESSED_REVIEWS_PATH,
        help=f"Output JSON file path (default: {PROCESSED_REVIEWS_PATH}).",
    )

    # Lab 4: Multimodal vector index
    index_parser = subparsers.add_parser(
        "index",
        help="Construct the multimodal vector index.",
    )

    index_group = index_parser.add_mutually_exclusive_group()

    index_group.add_argument(
        "--restaurants",
        action="store_true",
        help="Build only the restaurant index.",
    )

    index_group.add_argument(
        "--food-images",
        action="store_true",
        help="Build only the food image index.",
    )

    index_parser.add_argument(
        "--batch-size",
        type=int,
        default=32,
        help="Number of documents processed per batch.",
    )

    # Lab 5: Similarity retrieval
    retrieve_parser = subparsers.add_parser(
        "retrieve",
        help="Retrieve similar restaurant articles or food images.",
    )

    retrieve_group = retrieve_parser.add_mutually_exclusive_group(required=True)

    retrieve_group.add_argument(
        "--text",
        type=str,
        help="Text query for restaurant article retrieval.",
    )

    retrieve_group.add_argument(
        "--image",
        type=Path,
        help="Query image path for visual similarity retrieval.",
    )

    retrieve_parser.add_argument(
        "--top-k",
        type=int,
        default=5,
        help="Maximum number of results to retrieve.",
    )

    retrieve_parser.add_argument(
        "--where",
        type=str,
        default=None,
        help="Optional metadata filter as a JSON object.",
    )

    # Lab 6: Multimodal retrieval and fusion
    multimodal_parser = subparsers.add_parser(
        "retrieve-multimodal",
        help="Retrieve and rank multimodal evidence.",
    )

    multimodal_parser.add_argument(
        "--text",
        type=str,
        default=None,
        help="Text query for multimodal retrieval.",
    )

    multimodal_parser.add_argument(
        "--image",
        type=Path,
        default=None,
        help="Query image path for visual retrieval.",
    )

    multimodal_parser.add_argument(
        "--k-text",
        type=int,
        default=5,
        help="Number of article candidates.",
    )

    multimodal_parser.add_argument(
        "--k-img",
        type=int,
        default=5,
        help="Number of candidates per image search.",
    )

    multimodal_parser.add_argument(
        "--w-text",
        type=float,
        default=0.6,
        help="Article ranking weight.",
    )

    multimodal_parser.add_argument(
        "--w-img",
        type=float,
        default=0.4,
        help="Image ranking weight.",
    )

    multimodal_parser.add_argument(
        "--w-text-image",
        type=float,
        default=0.5,
        help="Text-to-image retrieval weight.",
    )

    multimodal_parser.add_argument(
        "--w-visual-image",
        type=float,
        default=0.5,
        help="Image-to-image retrieval weight.",
    )

    multimodal_parser.add_argument(
        "--where-text",
        type=str,
        default=None,
        help="Article metadata filter as a JSON object.",
    )

    multimodal_parser.add_argument(
        "--where-img",
        type=str,
        default=None,
        help="Image metadata filter as a JSON object.",
    )

    multimodal_parser.add_argument(
        "--top-n",
        type=int,
        default=5,
        help="Maximum number of final ranked results.",
    )

    args = parser.parse_args()
    if args.command is None:
        args.command = "restaurants"
        args.limit = None
        args.output = PROCESSED_DATA_FILE
    return args


def run_restaurants(limit: int | None, output: Path) -> None:
    paragraphs = load_and_split_raw_data()
    example_paragraph = paragraphs[1]

    target_paragraphs = paragraphs[:limit] if limit is not None else paragraphs
    total = len(target_paragraphs)
    logger.info("Starting batch extraction for %d restaurant(s)...", total)

    client = LLMClient(
        model=GEMINI_TEXT_MODEL, thinking_level=GEMINI_TEXT_THINKING_LEVEL
    )
    results: list[dict] = []
    failed_indices: list[int] = []

    for idx, paragraph in enumerate(target_paragraphs, start=1):
        try:
            restaurant = structure_restaurant(
                restaurant_paragraph=paragraph,
                example_paragraph=example_paragraph,
                client=client,
            )
            record = {"itemId": 1_000_000 + idx, **restaurant.model_dump()}
            results.append(record)
            logger.info("[%d/%d] Extracted: %s", idx, total, restaurant.name)
        except (ValueError, RuntimeError) as exc:
            failed_indices.append(idx)
            logger.error("[%d/%d] Failed to extract record: %s", idx, total, exc)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(results, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    logger.info(
        "Done. Saved %d/%d records to %s (failed: %d).",
        len(results),
        total,
        output,
        len(failed_indices),
    )


def run_recipes(limit: int | None, output: Path) -> None:
    recipes = json.loads(RAW_RECIPES_PATH.read_text(encoding="utf-8"))
    client = LLMClient(
        model=GEMINI_MULTIMODAL_MODEL,
        thinking_level=GEMINI_MULTIMODAL_THINKING_LEVEL,
    )
    logger.info("Captioning recipes (limit=%s) -> %s", limit, output)
    results = process_recipes_batch(
        recipes=recipes,
        images_dir=RECIPE_IMAGES_DIR,
        output_path=output,
        client=client,
        limit=limit,
    )
    logger.info("Done. Saved %d recipe record(s) to %s.", len(results), output)


def run_reviews(limit: int | None, output: Path) -> None:
    reviews = json.loads(RAW_REVIEWS_PATH.read_text(encoding="utf-8"))
    client = LLMClient(
        model=GEMINI_MULTIMODAL_MODEL,
        thinking_level=GEMINI_MULTIMODAL_THINKING_LEVEL,
    )
    logger.info("Captioning user reviews (limit=%s) -> %s", limit, output)
    results = process_reviews_batch(
        reviews=reviews,
        output_path=output,
        client=client,
        limit=limit,
    )
    logger.info("Done. Saved %d review record(s) to %s.", len(results), output)


def run_index(
    restaurants: bool,
    food_images: bool,
    batch_size: int,
) -> None:
    """Construct the selected multimodal vector indexes."""
    if batch_size <= 0:
        raise ValueError("Batch size must be a positive integer.")

    if restaurants and food_images:
        raise ValueError("Select only one modality or neither to build both.")

    if restaurants:
        logger.info("Building restaurant index...")

        client = get_vector_store_client()
        count = build_restaurant_index(
            client,
            batch_size=batch_size,
        )

        logger.info("Done. Indexed %d restaurant documents.", count)

    elif food_images:
        logger.info("Building food image index...")

        client = get_vector_store_client()
        count = build_food_image_index(
            client,
            batch_size=batch_size,
        )

        logger.info("Done. Indexed %d food image documents.", count)

    else:
        logger.info("Building multimodal vector index...")

        results = build_multimodal_index(
            batch_size=batch_size,
        )

        logger.info(
            "Done. Indexed %d restaurant documents and %d food image documents.",
            results["restaurant_documents"],
            results["food_image_documents"],
        )

def run_retrieve(
    text: str | None,
    image: Path | None,
    top_k: int,
    where: str | None,
) -> None:
    """Execute similarity retrieval and display results."""

    # Validate retrieval modality
    if (text is None) == (image is None):
        raise ValueError("Provide exactly one of text or image.")

    # Validate top_k
    if type(top_k) is not int or top_k <= 0:
        raise ValueError("top_k must be a positive integer.")

    # Parse metadata filter
    where_filter = None

    if where is not None:
        try:
            where_filter = json.loads(where)
        except json.JSONDecodeError as exc:
            raise ValueError("Metadata filter must be valid JSON.") from exc

        if not isinstance(where_filter, dict):
            raise ValueError("Metadata filter must be a JSON object.")

    # Execute retrieval
    if text is not None:
        results = retrieve_articles(
            query=text,
            top_k=top_k,
            where_filter=where_filter,
        )
    elif image is not None:
        results = retrieve_images_by_image(
            image_path=image,
            top_k=top_k,
            where_filter=where_filter,
        )

    # Display results
    print(json.dumps(results, indent=4, ensure_ascii=False))

def parse_metadata_filter(
    where: str | None,
) -> dict | None:
    """Parse and validate a JSON metadata filter."""
    if where is None:
        return None

    try:
        where_filter = json.loads(where)
    except json.JSONDecodeError as exc:
        raise ValueError("Metadata filter must be valid JSON.") from exc

    if not isinstance(where_filter, dict):
        raise ValueError("Metadata filter must be a JSON object.")

    return where_filter

def run_retrieve_multimodal(
    text: str | None,
    image: Path | None,
    k_text: int,
    k_img: int,
    w_text: float,
    w_img: float,
    w_text_image: float,
    w_visual_image: float,
    where_text: str | None,
    where_img: str | None,
    top_n: int,
) -> None:
    """Execute multimodal retrieval and display ranked results."""

    # Validate inputs
    if text is None and image is None:
        raise ValueError("Provide at least one of text or image.")

    # Validate candidate limits
    if type(k_text) is not int or k_text <= 0:
        raise ValueError("k_text must be a positive integer.")

    if type(k_img) is not int or k_img <= 0:
        raise ValueError("k_img must be a positive integer.")

    # Parse metadata filters
    text_filter = parse_metadata_filter(where_text)
    image_filter = parse_metadata_filter(where_img)

    # Execute multimodal retrieval
    results = retrieve_multimodal(
        query=text,
        image_path=image,
        k_text=k_text,
        k_img=k_img,
        w_text=w_text,
        w_img=w_img,
        w_text_image=w_text_image,
        w_visual_image=w_visual_image,
        where_text=text_filter,
        where_img=image_filter,
        top_n=top_n,
    )

    # Display results
    print(json.dumps(results, indent=4, ensure_ascii=False))


def main() -> None:
    args = parse_args()
    if args.command == "manage-restaurants":
        manage_restaurants()
    elif args.command == "recipes":
        run_recipes(args.limit, args.output)
    elif args.command == "reviews":
        run_reviews(args.limit, args.output)
    elif args.command == "index":
        run_index(
            restaurants=args.restaurants,
            food_images=args.food_images,
            batch_size=args.batch_size,
        )
    elif args.command == "retrieve":
        run_retrieve(
            text=args.text,
            image=args.image,
            top_k=args.top_k,
            where=args.where,
        )
    elif args.command == "retrieve-multimodal":
        run_retrieve_multimodal(
            text=args.text,
            image=args.image,
            k_text=args.k_text,
            k_img=args.k_img,
            w_text=args.w_text,
            w_img=args.w_img,
            w_text_image=args.w_text_image,
            w_visual_image=args.w_visual_image,
            where_text=args.where_text,
            where_img=args.where_img,
            top_n=args.top_n,
        )
    else:
        run_restaurants(args.limit, args.output)


if __name__ == "__main__":
    main()
