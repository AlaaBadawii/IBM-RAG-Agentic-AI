from functools import lru_cache

from sentence_transformers import SentenceTransformer

from src.config import TEXT_EMBEDDING_MODEL


@lru_cache(maxsize=1)
def get_text_embedding_model() -> SentenceTransformer:
    """
    Get the text embedding model.

    Returns:
        SentenceTransformer: The text embedding model.
    """
    return SentenceTransformer(TEXT_EMBEDDING_MODEL)


def embed_text(text: str) -> list[float]:
    """Generate a normalized embedding for a single text."""
    if not text or not text.strip():
        raise ValueError("Text must be a non-empty string.")

    model = get_text_embedding_model()
    embedding = model.encode(
        text,
        normalize_embeddings=True,
        convert_to_numpy=True,
    )
    return embedding.tolist()


def embed_texts(
    texts: list[str],
    batch_size: int = 32,
) -> list[list[float]]:
    """Generate normalized embeddings for multiple texts."""
    if batch_size <= 0:
        raise ValueError("Batch size must be a positive integer.")

    if not texts:
        return []

    if any(not text or not text.strip() for text in texts):
        raise ValueError("All texts must be non-empty strings.")

    model = get_text_embedding_model()
    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
    )
    return embeddings.tolist()
