"""Multimodal image captioning pipelines for recipes and user reviews."""

import ast
import json
import logging
import mimetypes
from pathlib import Path
from typing import Any

import requests
from tenacity import RetryError, retry, stop_after_attempt, wait_exponential

from src.llm.client import LLMClient
from src.llm.prompts import (
    build_recipe_caption_prompts,
    build_review_caption_prompts,
)

logger = logging.getLogger(__name__)


def parse_image_urls(raw_images: str | list[str] | None) -> list[str]:
    """Safely parse a stringified Python list of image URLs into a list of strings."""
    if not raw_images:
        return []
    if isinstance(raw_images, list):
        return [str(u) for u in raw_images if u]
    parsed = ast.literal_eval(raw_images)
    if not isinstance(parsed, list):
        raise TypeError(f"Expected list of image URLs, got {type(parsed).__name__}")
    return [str(u) for u in parsed if u]


def _guess_mime_type(url_or_path: str, content_type_header: str | None = None) -> str:
    if content_type_header and content_type_header.startswith("image/"):
        return content_type_header.split(";")[0].strip()
    guessed, _ = mimetypes.guess_type(url_or_path)
    return guessed if guessed and guessed.startswith("image/") else "image/jpeg"


@retry(stop=stop_after_attempt(5), wait=wait_exponential(multiplier=1, min=1, max=10))
def fetch_image_bytes(url: str, timeout: float = 10.0) -> tuple[bytes, str]:
    """Download an image from a URL with exponential backoff retries."""
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    mime_type = _guess_mime_type(url, response.headers.get("Content-Type"))
    return response.content, mime_type


def caption_recipe_record(
    recipe: dict[str, Any],
    images_dir: Path,
    client: LLMClient,
) -> dict[str, Any]:
    """Return a copy of the recipe dict enriched with `image_description`."""
    recipe_id = recipe["id"]
    food_name = recipe["name"]
    image_path = images_dir / f"recipe{recipe_id}.png"

    if not image_path.exists():
        raise FileNotFoundError(f"Missing recipe image: {image_path}")

    system_msg, user_prompt = build_recipe_caption_prompts(food_name)
    caption = client.chat_with_image(
        system_msg=system_msg,
        user_prompt=user_prompt,
        image_bytes=image_path.read_bytes(),
        mime_type="image/png",
    )
    enriched = dict(recipe)
    enriched["image_description"] = caption
    return enriched


def caption_review_record(
    review: dict[str, Any],
    client: LLMClient,
    image_fetcher=fetch_image_bytes,
) -> dict[str, Any]:
    """Return a copy of the user review dict enriched with `image_captions`."""
    urls = parse_image_urls(review.get("images"))
    review_text = f"{review.get('title', '')}: {review.get('text', '')}".strip(": ")
    system_msg, user_prompt = build_review_caption_prompts(review_text)

    captions: list[str] = []
    for url in urls:
        try:
            image_bytes, mime_type = image_fetcher(url)
            caption = client.chat_with_image(
                system_msg=system_msg,
                user_prompt=user_prompt,
                image_bytes=image_bytes,
                mime_type=mime_type,
            )
            captions.append(caption)
        except (requests.RequestException, OSError, RetryError) as e:
            logger.warning("Failed to caption review image %s: %s", url, e)

    enriched = dict(review)
    enriched["image_captions"] = captions
    return enriched


def process_recipes_batch(
    recipes: list[dict[str, Any]],
    images_dir: Path,
    output_path: Path,
    client: LLMClient,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Caption recipes with checkpointing so interrupted runs resume cleanly."""
    target = recipes[:limit] if limit is not None else recipes
    existing_by_id: dict[int, dict[str, Any]] = {}
    if output_path.exists():
        for item in json.loads(output_path.read_text(encoding="utf-8")):
            if "id" in item and item.get("image_description"):
                existing_by_id[item["id"]] = item

    results: list[dict[str, Any]] = []
    output_path.parent.mkdir(parents=True, exist_ok=True)

    for idx, recipe in enumerate(target, start=1):
        rid = recipe["id"]
        if rid in existing_by_id:
            results.append(existing_by_id[rid])
            continue

        enriched = caption_recipe_record(recipe, images_dir, client)
        results.append(enriched)
        output_path.write_text(json.dumps(results, indent=4), encoding="utf-8")

        if idx % 20 == 0 or idx == len(target):
            logger.info("Captioned %d / %d recipes", idx, len(target))

    return results


def process_reviews_batch(
    reviews: list[dict[str, Any]],
    output_path: Path,
    client: LLMClient,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Caption user review images with checkpointing."""
    target = reviews[:limit] if limit is not None else reviews
    existing_by_id: dict[int, dict[str, Any]] = {}
    if output_path.exists():
        for item in json.loads(output_path.read_text(encoding="utf-8")):
            if "reviewId" in item and "image_captions" in item:
                existing_by_id[item["reviewId"]] = item

    results: list[dict[str, Any]] = []
    output_path.parent.mkdir(parents=True, exist_ok=True)

    for idx, review in enumerate(target, start=1):
        rev_id = review["reviewId"]
        if rev_id in existing_by_id:
            results.append(existing_by_id[rev_id])
            continue

        enriched = caption_review_record(review, client)
        results.append(enriched)
        output_path.write_text(json.dumps(results, indent=4), encoding="utf-8")
        logger.info("Captioned %d / %d reviews", idx, len(target))

    return results
