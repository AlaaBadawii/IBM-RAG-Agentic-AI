from pathlib import Path
from typing import cast

from src.config import VECTOR_STORE_DIR
from src.retrieval.fusion import fuse_rank, merge_image_results
from src.retrieval.image_embeddings import embed_clip_text, embed_image
from src.retrieval.text_embeddings import embed_text
from src.retrieval.vector_store import (
    format_query_results,
    get_food_image_collection,
    get_restaurant_collection,
    get_vector_store_client,
    query_collection,
)


def retrieve_articles(
    query: str,
    top_k: int = 5,
    where_filter: dict | None = None,
    *,
    persist_directory: Path = VECTOR_STORE_DIR,
) -> list[dict]:
    """Retrieve restaurant articles using semantic similarity."""
    client = get_vector_store_client(
        persist_directory=persist_directory, create_if_missing=False
    )
    collection = get_restaurant_collection(client, create_if_missing=False)
    query_embedding = embed_text(query)
    results = query_collection(
        collection,
        query_embedding=query_embedding,
        top_k=top_k,
        where_filter=where_filter,
    )

    return format_query_results(cast(dict, results))


def retrieve_images_by_image(
    image_path: Path,
    top_k: int = 5,
    where_filter: dict | None = None,
    *,
    persist_directory: Path = VECTOR_STORE_DIR,
) -> list[dict]:
    """Retrieve visually similar food images using image embeddings."""
    client = get_vector_store_client(
        persist_directory=persist_directory, create_if_missing=False
    )
    collection = get_food_image_collection(client, create_if_missing=False)
    query_embedding = embed_image(image_path)
    results = query_collection(
        collection,
        query_embedding=query_embedding,
        top_k=top_k,
        where_filter=where_filter,
    )

    return format_query_results(cast(dict, results))


def retrieve_images_by_text(
    query: str,
    top_k: int = 5,
    where_filter: dict | None = None,
    *,
    persist_directory: Path = VECTOR_STORE_DIR,
) -> list[dict]:
    """Retrieve food images using CLIP text embeddings."""
    client = get_vector_store_client(
        persist_directory=persist_directory, create_if_missing=False
    )
    collection = get_food_image_collection(client, create_if_missing=False)
    query_embedding = embed_clip_text(query)
    results = query_collection(
        collection,
        query_embedding=query_embedding,
        top_k=top_k,
        where_filter=where_filter,
    )

    return format_query_results(cast(dict, results))

def retrieve_multimodal(
    query: str | None = None,
    k_text: int = 5,
    k_img: int = 5,
    w_text: float = 0.6,
    w_img: float = 0.4,
    where_text: dict | None = None,
    where_img: dict | None = None,
    top_n: int | None = 5,
    *,
    image_path: Path | None = None,
    w_text_image: float = 0.5,
    w_visual_image: float = 0.5,
    persist_directory: Path = VECTOR_STORE_DIR,
) -> list[dict]:
    """Retrieve and rank evidence using text, an image, or both."""

    # Validate inputs
    if query is None and image_path is None:
        raise ValueError("At least one of query or image_path must be provided.")

    if query is not None and (not isinstance(query, str) or not query.strip()):
        raise ValueError("Query must be a non-empty string.")

    # Initialize candidate pools
    article_results: list[dict] = []
    image_results: list[dict] = []
    images_pre_scored = False

    # Text-based retrieval
    if query is not None:
        article_results = retrieve_articles(
            query=query,
            top_k=k_text,
            where_filter=where_text,
            persist_directory=persist_directory,
        )

        image_results = retrieve_images_by_text(
            query=query,
            top_k=k_img,
            where_filter=where_img,
            persist_directory=persist_directory,
        )

    # Image-based retrieval
    if image_path is not None:
        image_results_from_image = retrieve_images_by_image(
            image_path=image_path,
            top_k=k_img,
            where_filter=where_img,
            persist_directory=persist_directory,
        )

        # Combined text and image input
        if query is not None:
            image_results = merge_image_results(
                text_image_results=image_results,
                visual_image_results=image_results_from_image,
                w_text=w_text_image,
                w_visual=w_visual_image,
            )

            images_pre_scored = True

        # Image-only input
        else:
            image_results = image_results_from_image
            w_text = 0.0
            w_img = 1.0

    # Final multimodal fusion and ranking
    return fuse_rank(
        article_results=article_results,
        image_results=image_results,
        w_text=w_text,
        w_img=w_img,
        top_n=top_n,
        images_pre_scored=images_pre_scored,
    )