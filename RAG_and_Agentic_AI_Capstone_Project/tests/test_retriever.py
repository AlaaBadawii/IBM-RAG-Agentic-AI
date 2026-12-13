
"""Integration tests for restaurant and food image retrieval."""

from pathlib import Path

import pytest
from chromadb.errors import NotFoundError
from langchain_core.documents import Document

from src.retrieval import retriever
from src.retrieval.retriever import (
    retrieve_articles,
    retrieve_images_by_image,
)
from src.retrieval.vector_store import (
    get_food_image_collection,
    get_restaurant_collection,
    get_vector_store_client,
    upsert_documents,
)


# ============================================================
# Fixtures
# ============================================================


@pytest.fixture
def database_path(tmp_path):
    return tmp_path / "vector_store"


@pytest.fixture
def client(database_path):
    return get_vector_store_client(database_path)


@pytest.fixture
def restaurant_collection(client):
    collection = get_restaurant_collection(client)

    documents = [
        Document(
            id="1000001",
            page_content="Italian restaurant serving pizza.",
            metadata={
                "name": "Italian Restaurant",
                "location": "Pasadena",
                "food_style": "Italian",
            },
        ),
        Document(
            id="1000002",
            page_content="Japanese restaurant serving sushi.",
            metadata={
                "name": "Japanese Restaurant",
                "location": "Los Angeles",
                "food_style": "Japanese",
            },
        ),
        Document(
            id="1000003",
            page_content="French restaurant serving pastries.",
            metadata={
                "name": "French Restaurant",
                "location": "Pasadena",
                "food_style": "French",
            },
        ),
    ]

    embeddings = [
        [1.0, 0.0],
        [0.8, 0.6],
        [0.0, 1.0],
    ]

    upsert_documents(collection, documents, embeddings)

    return collection


@pytest.fixture
def food_image_collection(client):
    collection = get_food_image_collection(client)

    documents = [
        Document(
            id="1",
            page_content="Image of an Italian pizza.",
            metadata={
                "name": "Pizza",
                "cuisine": "Italian",
                "image_path": "recipe1.png",
            },
        ),
        Document(
            id="2",
            page_content="Image of Japanese sushi.",
            metadata={
                "name": "Sushi",
                "cuisine": "Japanese",
                "image_path": "recipe2.png",
            },
        ),
        Document(
            id="3",
            page_content="Image of French pastries.",
            metadata={
                "name": "Croissant",
                "cuisine": "French",
                "image_path": "recipe3.png",
            },
        ),
    ]

    embeddings = [
        [1.0, 0.0, 0.0],
        [0.8, 0.6, 0.0],
        [0.0, 0.0, 1.0],
    ]

    upsert_documents(collection, documents, embeddings)

    return collection


@pytest.fixture
def populated_database(
    database_path,
    restaurant_collection,
    food_image_collection,
):
    return database_path


@pytest.fixture
def mock_text_embedding(monkeypatch):
    monkeypatch.setattr(
        retriever,
        "embed_text",
        lambda query: [1.0, 0.0],
    )


@pytest.fixture
def mock_image_embedding(monkeypatch):
    monkeypatch.setattr(
        retriever,
        "embed_image",
        lambda image_path: [1.0, 0.0, 0.0],
    )


# ============================================================
# Article retrieval
# ============================================================


def test_retrieve_articles(
    populated_database,
    mock_text_embedding,
):
    results = retrieve_articles(
        query="Italian pizza",
        top_k=3,
        persist_directory=populated_database,
    )

    assert [result["id"] for result in results] == [
        "1000001",
        "1000002",
        "1000003",
    ]

    assert results[0]["distance"] == pytest.approx(
        0.0, abs=1e-6
    )


@pytest.mark.parametrize("top_k", [1, 2, 3, 10])
def test_retrieve_articles_respects_top_k(
    populated_database,
    mock_text_embedding,
    top_k,
):
    results = retrieve_articles(
        query="Restaurant",
        top_k=top_k,
        persist_directory=populated_database,
    )

    assert len(results) == min(top_k, 3)


def test_retrieve_articles_filters_by_location(
    populated_database,
    mock_text_embedding,
):
    results = retrieve_articles(
        query="Restaurant",
        top_k=3,
        where_filter={"location": "Pasadena"},
        persist_directory=populated_database,
    )

    assert [result["id"] for result in results] == [
        "1000001",
        "1000003",
    ]

    assert all(
        result["metadata"]["location"] == "Pasadena"
        for result in results
    )


def test_retrieve_articles_filters_by_food_style(
    populated_database,
    mock_text_embedding,
):
    results = retrieve_articles(
        query="Restaurant",
        where_filter={"food_style": "Japanese"},
        persist_directory=populated_database,
    )

    assert len(results) == 1
    assert results[0]["id"] == "1000002"


def test_retrieve_articles_no_matching_records(
    populated_database,
    mock_text_embedding,
):
    results = retrieve_articles(
        query="Restaurant",
        where_filter={"location": "Cairo"},
        persist_directory=populated_database,
    )

    assert results == []


# ============================================================
# Image retrieval
# ============================================================


def test_retrieve_images_by_image(
    populated_database,
    mock_image_embedding,
):
    results = retrieve_images_by_image(
        image_path=Path("query.png"),
        top_k=3,
        persist_directory=populated_database,
    )

    assert [result["id"] for result in results] == [
        "1",
        "2",
        "3",
    ]

    assert results[0]["distance"] == pytest.approx(
        0.0, abs=1e-6
    )


@pytest.mark.parametrize("top_k", [1, 2, 3, 10])
def test_retrieve_images_respects_top_k(
    populated_database,
    mock_image_embedding,
    top_k,
):
    results = retrieve_images_by_image(
        image_path=Path("query.png"),
        top_k=top_k,
        persist_directory=populated_database,
    )

    assert len(results) == min(top_k, 3)


def test_retrieve_images_filters_by_cuisine(
    populated_database,
    mock_image_embedding,
):
    results = retrieve_images_by_image(
        image_path=Path("query.png"),
        where_filter={"cuisine": "Japanese"},
        persist_directory=populated_database,
    )

    assert len(results) == 1
    assert results[0]["id"] == "2"
    assert results[0]["metadata"]["cuisine"] == "Japanese"


def test_retrieve_images_no_matching_records(
    populated_database,
    mock_image_embedding,
):
    results = retrieve_images_by_image(
        image_path=Path("query.png"),
        where_filter={"cuisine": "Egyptian"},
        persist_directory=populated_database,
    )

    assert results == []


# ============================================================
# Collection selection
# ============================================================


def test_retrievers_use_correct_collections(
    populated_database,
    mock_text_embedding,
    mock_image_embedding,
):
    articles = retrieve_articles(
        query="Pizza",
        persist_directory=populated_database,
    )

    images = retrieve_images_by_image(
        image_path=Path("query.png"),
        persist_directory=populated_database,
    )

    assert {result["id"] for result in articles} == {
        "1000001",
        "1000002",
        "1000003",
    }

    assert {result["id"] for result in images} == {
        "1",
        "2",
        "3",
    }


# ============================================================
# Missing database and collections
# ============================================================


@pytest.mark.parametrize(
    "retrieve, query",
    [
        (retrieve_articles, "Restaurant"),
        (retrieve_images_by_image, Path("query.png")),
    ],
)
def test_retrieval_rejects_missing_database(
    tmp_path,
    retrieve,
    query,
):
    missing_path = tmp_path / "missing_database"

    with pytest.raises(FileNotFoundError):
        retrieve(
            query,
            persist_directory=missing_path,
        )

    assert not missing_path.exists()


def test_retrieve_articles_rejects_missing_collection(
    client,
    database_path,
    mock_text_embedding,
):
    with pytest.raises(NotFoundError):
        retrieve_articles(
            query="Restaurant",
            persist_directory=database_path,
        )

    assert len(client.list_collections()) == 0


def test_retrieve_images_rejects_missing_collection(
    client,
    database_path,
    mock_image_embedding,
):
    with pytest.raises(NotFoundError):
        retrieve_images_by_image(
            image_path=Path("query.png"),
            persist_directory=database_path,
        )

    assert len(client.list_collections()) == 0


# ============================================================
# Empty collections
# ============================================================


def test_retrieve_articles_from_empty_collection(
    client,
    database_path,
    mock_text_embedding,
):
    get_restaurant_collection(client)

    results = retrieve_articles(
        query="Restaurant",
        persist_directory=database_path,
    )

    assert results == []


def test_retrieve_images_from_empty_collection(
    client,
    database_path,
    mock_image_embedding,
):
    get_food_image_collection(client)

    results = retrieve_images_by_image(
        image_path=Path("query.png"),
        persist_directory=database_path,
    )

    assert results == []


# ============================================================
# Embedding failure handling
# ============================================================


def test_retrieve_articles_propagates_embedding_error(
    populated_database,
    monkeypatch,
):
    def failing_embedding(query):
        raise RuntimeError("Text embedding failed.")

    monkeypatch.setattr(
        retriever,
        "embed_text",
        failing_embedding,
    )

    with pytest.raises(
        RuntimeError, match="Text embedding failed"
    ):
        retrieve_articles(
            query="Restaurant",
            persist_directory=populated_database,
        )


def test_retrieve_images_propagates_embedding_error(
    populated_database,
    monkeypatch,
):
    def failing_embedding(image_path):
        raise RuntimeError("Image embedding failed.")

    monkeypatch.setattr(
        retriever,
        "embed_image",
        failing_embedding,
    )

    with pytest.raises(
        RuntimeError, match="Image embedding failed"
    ):
        retrieve_images_by_image(
            image_path=Path("query.png"),
            persist_directory=populated_database,
        )


# ============================================================
# Input validation
# ============================================================


@pytest.mark.parametrize(
    "top_k",
    [0, -1, 1.5, "5", True, None],
)
def test_retrieve_articles_rejects_invalid_top_k(
    populated_database,
    mock_text_embedding,
    top_k,
):
    with pytest.raises(ValueError, match="top_k"):
        retrieve_articles(
            query="Restaurant",
            top_k=top_k,
            persist_directory=populated_database,
        )


@pytest.mark.parametrize(
    "top_k",
    [0, -1, 1.5, "5", True, None],
)
def test_retrieve_images_rejects_invalid_top_k(
    populated_database,
    mock_image_embedding,
    top_k,
):
    with pytest.raises(ValueError, match="top_k"):
        retrieve_images_by_image(
            image_path=Path("query.png"),
            top_k=top_k,
            persist_directory=populated_database,
        )


# ============================================================
# Result structure
# ============================================================


def test_retrieve_articles_result_structure(
    populated_database,
    mock_text_embedding,
):
    results = retrieve_articles(
        query="Pizza",
        top_k=1,
        persist_directory=populated_database,
    )

    assert len(results) == 1

    result = results[0]

    assert set(result) == {
        "id",
        "document",
        "metadata",
        "distance",
    }

    assert result["id"] == "1000001"
    assert result["document"] == (
        "Italian restaurant serving pizza."
    )
    assert result["metadata"]["food_style"] == "Italian"
    assert isinstance(result["distance"], float)


def test_retrieve_images_result_structure(
    populated_database,
    mock_image_embedding,
):
    results = retrieve_images_by_image(
        image_path=Path("query.png"),
        top_k=1,
        persist_directory=populated_database,
    )

    assert len(results) == 1

    result = results[0]

    assert set(result) == {
        "id",
        "document",
        "metadata",
        "distance",
    }

    assert result["id"] == "1"
    assert result["document"] == (
        "Image of an Italian pizza."
    )
    assert result["metadata"]["cuisine"] == "Italian"
    assert result["metadata"]["image_path"] == "recipe1.png"
    assert isinstance(result["distance"], float)
