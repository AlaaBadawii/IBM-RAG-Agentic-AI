import json
from pathlib import Path

from chromadb.api import ClientAPI

from src.config import (
    PROCESSED_DATA_FILE,
    PROCESSED_RECIPES_PATH,
    RECIPE_IMAGES_DIR,
    VECTOR_STORE_DIR,
)
from src.management.restaurant_manager import load_data
from src.retrieval.documents import (
    build_food_image_documents,
    build_restaurant_documents,
)
from src.retrieval.image_embeddings import embed_images
from src.retrieval.text_embeddings import embed_texts
from src.retrieval.vector_store import (
    get_food_image_collection,
    get_restaurant_collection,
    get_vector_store_client,
    remove_stale_documents,
    upsert_documents,
)


def load_recipes(
    file_path: Path = PROCESSED_RECIPES_PATH,
) -> list[dict]:
    """Load and validate processed recipe records."""
    if not file_path.is_file():
        raise FileNotFoundError(f"Recipe file not found: {file_path}")

    with open(file_path, "r", encoding="utf-8") as f:
        recipes = json.load(f)

    if not isinstance(recipes, list):
        raise TypeError("Recipe data must be a list.")

    required_fields = {"id", "name", "cuisine", "image_description"}
    seen_ids: set[int] = set()

    for index, recipe in enumerate(recipes):
        if not isinstance(recipe, dict):
            raise TypeError(f"Recipe at index {index} must be a dictionary.")

        missing_fields = required_fields - recipe.keys()

        if missing_fields:
            raise ValueError(f"Recipe at index {index} is missing: {missing_fields}")

        recipe_id = recipe["id"]

        if type(recipe_id) is not int or recipe_id <= 0:
            raise ValueError(f"Invalid recipe ID at index {index}.")

        for field in ("name", "cuisine", "image_description"):
            value = recipe[field]

            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Invalid {field} for recipe {recipe_id}.")

        if recipe_id in seen_ids:
            raise ValueError(f"Duplicate recipe ID: {recipe_id}")

        seen_ids.add(recipe_id)

    return recipes


def build_restaurant_index(
    client: ClientAPI,
    file_path: Path = PROCESSED_DATA_FILE,
    batch_size: int = 32,
) -> int:
    """Construct the restaurant text embedding index."""
    if batch_size <= 0:
        raise ValueError("Batch size must be a positive integer.")

    if not file_path.is_file():
        raise FileNotFoundError(f"Restaurant file not found: {file_path}")

    restaurants = load_data(file_path)
    documents = build_restaurant_documents(restaurants)
    current_ids: set[str] = set()
    for document in documents:
        if not document.id or not document.id.strip():
            raise ValueError("Document ID must be a non-empty string.")

        current_ids.add(document.id)

    collection = get_restaurant_collection(client)

    total_docs = len(documents)


    for i in range(0, total_docs, batch_size):
        batch_docs = documents[i : i + batch_size]
        texts = [doc.page_content for doc in batch_docs]
        embeddings = embed_texts(texts, batch_size=batch_size)

        upsert_documents(collection, batch_docs, embeddings)
    
    remove_stale_documents(collection, current_ids)

    return total_docs


def build_food_image_index(
    client: ClientAPI,
    file_path: Path = PROCESSED_RECIPES_PATH,
    images_dir: Path = RECIPE_IMAGES_DIR,
    batch_size: int = 32,
) -> int:
    """Construct the food image embedding index."""
    if batch_size <= 0:
        raise ValueError("Batch size must be a positive integer.")

    if not images_dir.is_dir():
        raise FileNotFoundError(f"Recipe images directory not found: {images_dir}")

    recipes = load_recipes(file_path)
    documents = build_food_image_documents(recipes, images_dir)
    current_ids: set[str] = set()
    for document in documents:
        if not document.id or not document.id.strip():
            raise ValueError("Document ID must be a non-empty string.")

        current_ids.add(document.id)
    collection = get_food_image_collection(client)

    total_docs = len(documents)

    for i in range(0, total_docs, batch_size):
        batch_docs = documents[i : i + batch_size]
        image_paths = [Path(doc.metadata["image_path"]) for doc in batch_docs]
        embeddings = embed_images(image_paths, batch_size=batch_size)

        upsert_documents(collection, batch_docs, embeddings)

    remove_stale_documents(collection, current_ids)

    return total_docs


def build_multimodal_index(
    restaurant_file: Path = PROCESSED_DATA_FILE,
    recipe_file: Path = PROCESSED_RECIPES_PATH,
    images_dir: Path = RECIPE_IMAGES_DIR,
    persist_directory: Path = VECTOR_STORE_DIR,
    batch_size: int = 32,
) -> dict[str, int]:
    """Construct both restaurant and food image indexes."""
    if batch_size <= 0:
        raise ValueError("Batch size must be a positive integer.")

    client = get_vector_store_client(persist_directory)

    restaurant_count = build_restaurant_index(
        client, file_path=restaurant_file, batch_size=batch_size
    )
    food_image_count = build_food_image_index(
        client, file_path=recipe_file, images_dir=images_dir, batch_size=batch_size
    )

    return {
        "restaurant_documents": restaurant_count,
        "food_image_documents": food_image_count,
    }
