from pathlib import Path
from typing import cast

from src.config import VECTOR_STORE_DIR
from src.retrieval.image_embeddings import embed_image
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
        persist_directory=persist_directory,
        create_if_missing=False
    )
    collection = get_restaurant_collection(
        client,
        create_if_missing=False
    )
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
        persist_directory=persist_directory,
        create_if_missing=False
    )
    collection = get_food_image_collection(
        client,
        create_if_missing=False
    )
    query_embedding = embed_image(image_path)
    results = query_collection(
        collection,
        query_embedding=query_embedding,
        top_k=top_k,
        where_filter=where_filter,
    )

    return format_query_results(cast(dict, results))