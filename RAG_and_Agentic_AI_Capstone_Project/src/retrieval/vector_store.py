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
    persist_directory: Path = VECTOR_STORE_DIR, *, create_if_missing: bool = True
) -> ClientAPI:
    """Initialize a persistent ChromaDB client."""
    if not create_if_missing and not persist_directory.is_dir():
        raise FileNotFoundError(
            f"Vector store directory '{persist_directory}' does not exist."
        )
    
    return chromadb.PersistentClient(path=str(persist_directory))


def get_or_create_collection(
    client: ClientAPI,
    collection_name: str,
    *,
    create_if_missing: bool = True
) -> Collection:
    """Get or create a collection using cosine distance."""
    if create_if_missing:
        return client.get_or_create_collection(
            name=collection_name,
            embedding_function=None,
            configuration={"hnsw": {"space": "cosine"}},
        )
    else:
        return client.get_collection(
            name=collection_name,
            embedding_function=None,
        )

def get_restaurant_collection(
    client: ClientAPI,
    *, create_if_missing: bool = True
) -> Collection:
    """Return the restaurant text embedding collection."""
    return get_or_create_collection(
        client, RESTAURANT_COLLECTION_NAME,
        create_if_missing=create_if_missing
    )


def get_food_image_collection(
    client: ClientAPI,
    *, create_if_missing: bool = True
) -> Collection:
    """Return the food image embedding collection."""
    return get_or_create_collection(
        client, FOOD_IMAGE_COLLECTION_NAME,
        create_if_missing=create_if_missing
    )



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

def query_collection(
    collection: Collection,
    query_embedding: list[float],
    top_k: int = 5,
    where_filter: dict | None = None,
):
    """Retrieve the most similar documents from a collection."""
    if (
        not isinstance(query_embedding, list)
        or not query_embedding
        or not all(type(x) in (float, int) for x in query_embedding)
    ):
        raise ValueError("Query embedding must be a non-empty list of numbers.")

    if type(top_k) is not int or top_k <= 0:
        raise ValueError("top_k must be a positive integer.")

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k,
        where=where_filter,
        include=["documents", "metadatas", "distances"],
    )

    return results

def format_query_results(results: dict) -> list[dict]:
    """Convert single-query ChromaDB results into structured records."""
    if not isinstance(results, dict):
        raise TypeError("Results must be a dictionary.")

    required_keys = {"ids", "documents", "metadatas", "distances"}

    if not required_keys.issubset(results):
        raise ValueError("Results dictionary is missing required keys.")

    for key in required_keys:
        if not isinstance(results[key], list) or len(results[key]) != 1:
            raise ValueError(f"Invalid single-query result for '{key}'.")

        if not isinstance(results[key][0], list):
            raise ValueError(f"Invalid result group for '{key}'.")

    ids = results["ids"][0]
    documents = results["documents"][0]
    metadatas = results["metadatas"][0]
    distances = results["distances"][0]

    if not (len(ids) == len(documents) == len(metadatas) == len(distances)):
        raise ValueError("Mismatch in result lengths.")

    formatted_results = []

    for doc_id, doc, meta, dist in zip(ids, documents, metadatas, distances):
        formatted_results.append(
            {
                "id": doc_id,
                "document": doc,
                "metadata": meta,
                "distance": dist,
            }
        )

    return formatted_results

