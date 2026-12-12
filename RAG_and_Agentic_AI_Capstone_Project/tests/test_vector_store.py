"""Tests for the persistent ChromaDB vector store."""

import numpy as np
import pytest
from langchain_core.documents import Document

from src.config import (
    FOOD_IMAGE_COLLECTION_NAME,
    RESTAURANT_COLLECTION_NAME,
)
from src.retrieval.vector_store import (
    get_food_image_collection,
    get_or_create_collection,
    get_restaurant_collection,
    get_vector_store_client,
    remove_stale_documents,
    upsert_documents,
)

# ============================================================
# Fixtures
# ============================================================


@pytest.fixture
def client(tmp_path):
    return get_vector_store_client(tmp_path / "vector_store")


@pytest.fixture
def collection(client):
    return get_or_create_collection(client, "test_collection")


@pytest.fixture
def sample_documents():
    return [
        Document(
            id="1",
            page_content="Italian restaurant",
            metadata={"cuisine": "Italian"},
        ),
        Document(
            id="2",
            page_content="Japanese restaurant",
            metadata={"cuisine": "Japanese"},
        ),
        Document(
            id="3",
            page_content="French restaurant",
            metadata={"cuisine": "French"},
        ),
    ]


@pytest.fixture
def sample_embeddings():
    return [
        [0.6, 0.8],
        [0.8, 0.6],
        [1.0, 0.0],
    ]


# ============================================================
# Client initialization
# ============================================================


def test_client_initialization(tmp_path):
    client = get_vector_store_client(tmp_path / "database")

    assert client is not None


def test_persistent_directory_created(tmp_path):
    database_path = tmp_path / "database"

    get_vector_store_client(database_path)

    assert database_path.is_dir()


def test_clients_use_independent_directories(tmp_path):
    client_a = get_vector_store_client(tmp_path / "database_a")
    client_b = get_vector_store_client(tmp_path / "database_b")

    get_or_create_collection(client_a, "test_collection")

    assert len(client_a.list_collections()) == 1
    assert len(client_b.list_collections()) == 0


# ============================================================
# Collection management
# ============================================================


def test_create_collection(client):
    collection = get_or_create_collection(client, "my_collection")

    assert collection.name == "my_collection"
    assert collection.count() == 0


def test_get_existing_collection(client):
    first = get_or_create_collection(client, "my_collection")
    second = get_or_create_collection(client, "my_collection")

    assert first.id == second.id


def test_collection_uses_cosine_distance(collection):
    assert collection.configuration["hnsw"]["space"] == "cosine"


def test_restaurant_collection_name(client):
    collection = get_restaurant_collection(client)

    assert collection.name == RESTAURANT_COLLECTION_NAME


def test_food_image_collection_name(client):
    collection = get_food_image_collection(client)

    assert collection.name == FOOD_IMAGE_COLLECTION_NAME


def test_collections_are_independent(client):
    restaurants = get_restaurant_collection(client)
    food_images = get_food_image_collection(client)

    assert restaurants.id != food_images.id
    assert restaurants.name != food_images.name


def test_collections_support_different_dimensions(client):
    restaurants = get_restaurant_collection(client)
    food_images = get_food_image_collection(client)

    document = Document(
        id="1",
        page_content="Sample",
        metadata={"source": "test"},
    )

    upsert_documents(restaurants, [document], [[1.0, 0.0]])
    upsert_documents(food_images, [document], [[1.0, 0.0, 0.0]])

    restaurant_embeddings = np.asarray(
        restaurants.get(include=["embeddings"])["embeddings"]
    )
    food_image_embeddings = np.asarray(
        food_images.get(include=["embeddings"])["embeddings"]
    )

    assert restaurant_embeddings.shape == (1, 2)
    assert food_image_embeddings.shape == (1, 3)


# ============================================================
# Document upsert
# ============================================================


def test_upsert_documents(collection, sample_documents, sample_embeddings):
    upsert_documents(collection, sample_documents, sample_embeddings)

    assert collection.count() == 3


def test_upsert_preserves_document_ids(collection, sample_documents, sample_embeddings):
    upsert_documents(collection, sample_documents, sample_embeddings)

    result = collection.get(include=[])

    assert set(result["ids"]) == {"1", "2", "3"}


def test_upsert_preserves_document_contents(
    collection, sample_documents, sample_embeddings
):
    upsert_documents(collection, sample_documents, sample_embeddings)

    result = collection.get(include=["documents"])

    contents_by_id = dict(zip(result["ids"], result["documents"]))

    for document in sample_documents:
        assert contents_by_id[document.id] == document.page_content


def test_upsert_preserves_metadata(collection, sample_documents, sample_embeddings):
    upsert_documents(collection, sample_documents, sample_embeddings)

    result = collection.get(include=["metadatas"])

    metadata_by_id = dict(zip(result["ids"], result["metadatas"]))

    for document in sample_documents:
        assert metadata_by_id[document.id] == document.metadata


def test_upsert_preserves_embeddings(collection, sample_documents, sample_embeddings):
    upsert_documents(collection, sample_documents, sample_embeddings)

    result = collection.get(include=["embeddings"])

    embeddings_by_id = dict(zip(result["ids"], result["embeddings"]))

    for document, embedding in zip(sample_documents, sample_embeddings):
        np.testing.assert_allclose(
            embeddings_by_id[document.id],
            embedding,
            atol=1e-6,
        )


def test_upsert_updates_existing_document(
    collection, sample_documents, sample_embeddings
):
    upsert_documents(collection, sample_documents, sample_embeddings)

    updated_document = Document(
        id="1",
        page_content="Updated Italian restaurant",
        metadata={"cuisine": "Italian", "rating": 4.8},
    )

    upsert_documents(
        collection,
        [updated_document],
        [[0.0, 1.0]],
    )

    result = collection.get(
        ids=["1"],
        include=["documents", "metadatas", "embeddings"],
    )

    assert collection.count() == 3
    assert result["documents"][0] == updated_document.page_content
    assert result["metadatas"][0]["rating"] == 4.8

    np.testing.assert_allclose(
        result["embeddings"][0],
        [0.0, 1.0],
        atol=1e-6,
    )


def test_repeated_upsert_does_not_create_duplicates(
    collection, sample_documents, sample_embeddings
):
    for _ in range(3):
        upsert_documents(collection, sample_documents, sample_embeddings)

    assert collection.count() == 3


def test_upsert_empty_inputs(collection):
    upsert_documents(collection, [], [])

    assert collection.count() == 0


# ============================================================
# Upsert validation
# ============================================================


@pytest.mark.parametrize(
    "document_count, embedding_count",
    [
        (1, 0),
        (0, 1),
        (2, 1),
        (1, 2),
    ],
)
def test_upsert_rejects_mismatched_counts(collection, document_count, embedding_count):
    documents = [
        Document(
            id=str(i),
            page_content="Sample",
            metadata={"source": "test"},
        )
        for i in range(document_count)
    ]

    embeddings = [[1.0, 0.0]] * embedding_count

    with pytest.raises(ValueError):
        upsert_documents(collection, documents, embeddings)

    assert collection.count() == 0


@pytest.mark.parametrize(
    "invalid_id",
    [
        None,
        "",
        " ",
        "   ",
        "\t\n",
    ],
)
def test_upsert_rejects_invalid_document_ids(collection, invalid_id):
    document = Document(
        id=invalid_id,
        page_content="Sample",
        metadata={"source": "test"},
    )

    with pytest.raises(ValueError):
        upsert_documents(collection, [document], [[1.0, 0.0]])

    assert collection.count() == 0


def test_upsert_rejects_duplicate_ids(collection):
    documents = [
        Document(
            id="1",
            page_content="First document",
            metadata={"source": "test"},
        ),
        Document(
            id="1",
            page_content="Second document",
            metadata={"source": "test"},
        ),
    ]

    with pytest.raises(ValueError, match="Duplicate"):
        upsert_documents(
            collection,
            documents,
            [[1.0, 0.0], [0.0, 1.0]],
        )

    assert collection.count() == 0


def test_invalid_document_prevents_entire_batch_insertion(
    collection, sample_documents, sample_embeddings
):
    sample_documents.append(Document(page_content="Missing ID"))
    sample_embeddings.append([1.0, 0.0])

    with pytest.raises(ValueError):
        upsert_documents(collection, sample_documents, sample_embeddings)

    assert collection.count() == 0


# ============================================================
# Stale document synchronization
# ============================================================


def test_remove_stale_documents(collection, sample_documents, sample_embeddings):
    upsert_documents(collection, sample_documents, sample_embeddings)

    deleted_count = remove_stale_documents(collection, {"1", "3"})

    assert deleted_count == 1
    assert collection.count() == 2
    assert set(collection.get(include=[])["ids"]) == {"1", "3"}


def test_remove_multiple_stale_documents(
    collection, sample_documents, sample_embeddings
):
    upsert_documents(collection, sample_documents, sample_embeddings)

    deleted_count = remove_stale_documents(collection, {"1"})

    assert deleted_count == 2
    assert collection.count() == 1


def test_no_stale_documents(collection, sample_documents, sample_embeddings):
    upsert_documents(collection, sample_documents, sample_embeddings)

    deleted_count = remove_stale_documents(collection, {"1", "2", "3"})

    assert deleted_count == 0
    assert collection.count() == 3


def test_remove_stale_documents_from_empty_collection(collection):
    deleted_count = remove_stale_documents(collection, {"1"})

    assert deleted_count == 0
    assert collection.count() == 0


def test_empty_source_removes_all_documents(
    collection, sample_documents, sample_embeddings
):
    upsert_documents(collection, sample_documents, sample_embeddings)

    deleted_count = remove_stale_documents(collection, set())

    assert deleted_count == 3
    assert collection.count() == 0


def test_unknown_current_ids_are_not_inserted(
    collection, sample_documents, sample_embeddings
):
    upsert_documents(collection, sample_documents, sample_embeddings)

    deleted_count = remove_stale_documents(collection, {"1", "999"})

    assert deleted_count == 2
    assert collection.get(include=[])["ids"] == ["1"]


@pytest.mark.parametrize(
    "invalid_ids",
    [
        {1},
        {None},
        {""},
        {"   "},
        {"1", 2},
    ],
)
def test_remove_stale_rejects_invalid_ids(
    collection,
    sample_documents,
    sample_embeddings,
    invalid_ids,
):
    upsert_documents(collection, sample_documents, sample_embeddings)

    with pytest.raises(ValueError):
        remove_stale_documents(collection, invalid_ids)

    assert collection.count() == 3


def test_synchronization_preserves_current_records(
    collection, sample_documents, sample_embeddings
):
    upsert_documents(collection, sample_documents, sample_embeddings)

    remove_stale_documents(collection, {"2"})

    result = collection.get(include=["documents", "metadatas", "embeddings"])

    assert result["ids"] == ["2"]
    assert result["documents"][0] == "Japanese restaurant"
    assert result["metadatas"][0] == {"cuisine": "Japanese"}

    np.testing.assert_allclose(
        result["embeddings"][0],
        [0.8, 0.6],
        atol=1e-6,
    )


# ============================================================
# Database persistence
# ============================================================


def test_records_accessible_from_second_client(
    tmp_path, sample_documents, sample_embeddings
):
    database_path = tmp_path / "persistent_database"

    first_client = get_vector_store_client(database_path)

    first_collection = get_or_create_collection(first_client, "persistent_collection")

    upsert_documents(
        first_collection,
        sample_documents,
        sample_embeddings,
    )

    second_client = get_vector_store_client(database_path)

    second_collection = get_or_create_collection(second_client, "persistent_collection")

    assert second_collection.count() == 3

    result = second_collection.get(include=[])

    assert set(result["ids"]) == {"1", "2", "3"}
