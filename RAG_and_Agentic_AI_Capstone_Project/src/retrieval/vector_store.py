from pathlib import Path
from typing import Any, cast

import chromadb
from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection
from langchain_core.documents import Document

from src.config import (
    FOOD_IMAGE_COLLECTION_NAME,
    RESTAURANT_COLLECTION_NAME,
    VECTOR_STORE_DIR,
)


def get_vector_store_client(
    persist_directory: Path = VECTOR_STORE_DIR,
) -> ClientAPI:
    """Initialize a persistent ChromaDB client."""
    return chromadb.PersistentClient(path=str(persist_directory))


def get_or_create_collection(
    client: ClientAPI,
    collection_name: str,
) -> Collection:
    """Get or create a collection using cosine distance."""
    return client.get_or_create_collection(
        name=collection_name,
        embedding_function=None,
        configuration={"hnsw": {"space": "cosine"}},
    )


def get_restaurant_collection(
    client: ClientAPI,
) -> Collection:
    """Return the restaurant text embedding collection."""
    return get_or_create_collection(client, RESTAURANT_COLLECTION_NAME)


def get_food_image_collection(
    client: ClientAPI,
) -> Collection:
    """Return the food image embedding collection."""
    return get_or_create_collection(client, FOOD_IMAGE_COLLECTION_NAME)


def upsert_documents(
    collection: Collection,
    documents: list[Document],
    embeddings: list[list[float]],
) -> None:
    """Store documents and their precomputed embeddings."""
    if len(documents) != len(embeddings):
        raise ValueError("Document and embedding counts must match.")

    if not documents:
        return

    ids = []
    page_contents = []
    metadatas = []
    seen_ids: set[str] = set()

    for document in documents:
        if not document.id or not document.id.strip():
            raise ValueError("Document ID must be a non-empty string.")

        if document.id in seen_ids:
            raise ValueError(f"Duplicate document ID: {document.id}")

        seen_ids.add(document.id)

        ids.append(document.id)
        page_contents.append(document.page_content)
        metadatas.append(document.metadata)

    collection.upsert(
        ids=ids,
        documents=page_contents,
        metadatas=metadatas,
        embeddings=cast(Any, embeddings),
    )

def remove_stale_documents(
    collection: Collection,
    current_ids: set[str],
) -> int:
    """Remove records that no longer exist in the source dataset."""
    if any(not isinstance(doc_id, str) or not doc_id.strip() for doc_id in current_ids):
        raise ValueError("All document IDs must be non-empty strings.")

    existing_docs = collection.get(include=[])
    existing_ids = set(existing_docs["ids"])

    stale_ids = existing_ids - current_ids

    if stale_ids:
        collection.delete(ids=list(stale_ids))

    return len(stale_ids)