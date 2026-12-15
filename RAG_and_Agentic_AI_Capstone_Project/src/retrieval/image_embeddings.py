from functools import lru_cache
from pathlib import Path

import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

from src.config import IMAGE_EMBEDDING_MODEL


@lru_cache(maxsize=1)
def get_image_embedding_model() -> CLIPModel:
    """Return a cached CLIP model in evaluation mode."""
    return CLIPModel.from_pretrained(IMAGE_EMBEDDING_MODEL).eval()


@lru_cache(maxsize=1)
def get_image_processor() -> CLIPProcessor:
    """Return a cached CLIP processor."""
    return CLIPProcessor.from_pretrained(
        IMAGE_EMBEDDING_MODEL,
        use_fast=False,
    )


def load_image(image_path: Path) -> Image.Image:
    """Load an image from disk and convert it to RGB."""
    if not image_path.is_file():
        raise FileNotFoundError(f"Image file not found: {image_path}")

    with Image.open(image_path) as image:
        return image.convert("RGB")


def preprocess_images(
    images: list[Image.Image],
) -> torch.Tensor:
    """Preprocess images into a batched PyTorch tensor."""
    if not images:
        raise ValueError("Image list must not be empty.")

    processor = get_image_processor()

    inputs = processor(
        images=images,
        return_tensors="pt",  # type: ignore[reportCallIssue]
    )
    return inputs["pixel_values"]


def extract_image_features(
    pixel_values: torch.Tensor,
) -> torch.Tensor:
    """Extract CLIP image features without gradient tracking."""
    model = get_image_embedding_model()

    with torch.no_grad():
        return model.get_image_features(pixel_values=pixel_values)  # type: ignore[reportArgumentType]


def normalize_features(
    features: torch.Tensor,
) -> torch.Tensor:
    """Apply L2 normalization to each feature vector."""
    norms = features.norm(p=2, dim=1, keepdim=True)

    if torch.any(norms == 0):
        raise ValueError("Feature magnitudes must not be zero.")

    normalized_features = features / norms

    return normalized_features


def embed_image(image_path: Path) -> list[float]:
    """Generate a normalized embedding for a single image."""
    image = load_image(image_path)
    pixel_values = preprocess_images([image])

    features = extract_image_features(pixel_values)

    normalized_features = normalize_features(features)

    return normalized_features[0].tolist()


def embed_images(
    image_paths: list[Path],
    batch_size: int = 32,
) -> list[list[float]]:
    """Generate normalized embeddings for multiple images."""
    if batch_size <= 0:
        raise ValueError("Batch size must be a positive integer.")

    if not image_paths:
        return []

    embeddings: list[list[float]] = []

    for i in range(0, len(image_paths), batch_size):
        batch_paths = image_paths[i : i + batch_size]

        images = [load_image(image_path) for image_path in batch_paths]

        pixel_values = preprocess_images(images)

        features = extract_image_features(pixel_values)

        normalized_features = normalize_features(features)

        embeddings.extend(normalized_features.tolist())

    return embeddings


def embed_clip_text(query: str) -> list[float]:
    """Generate a normalized embedding for a text query using CLIP."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Query string must not be empty.")

    processor = get_image_processor()
    model = get_image_embedding_model()

    inputs = processor(
        text=query,
        return_tensors="pt",  # type: ignore[reportCallIssue]
        padding=True, # type: ignore[reportCallIssue]
        truncation=True, # type: ignore[reportCallIssue]
    )

    with torch.no_grad():
        features = model.get_text_features(**inputs)  # type: ignore[reportArgumentType]

    normalized_features = normalize_features(features)

    return normalized_features[0].tolist()
