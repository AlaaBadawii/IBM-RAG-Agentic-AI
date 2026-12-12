"""Project configuration: filesystem paths and environment settings."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load env vars
load_dotenv()

# File config
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
TEMP_DATA_DIR = DATA_DIR / "temp"
RAW_DATA_FILE = RAW_DATA_DIR / "California-Culinary-Map.txt"
PROCESSED_DATA_FILE = PROCESSED_DATA_DIR / "structured_restaurant.json"
RESTAURANT_BACKUP_PATH = PROCESSED_DATA_FILE.with_suffix(".bak.json")
RAW_RECIPES_PATH = RAW_DATA_DIR / "Recipes.json"
RAW_REVIEWS_PATH = RAW_DATA_DIR / "Synthetic-User-Reviews.json"
RECIPE_IMAGES_DIR = RAW_DATA_DIR / "synthetic_recipe_images"
PROCESSED_RECIPES_PATH = PROCESSED_DATA_DIR / "augmented_food_recipe.json"
PROCESSED_REVIEWS_PATH = PROCESSED_DATA_DIR / "augmented_user_review.json"

# RAG Config
TEXT_EMBEDDING_MODEL = os.environ.get(
    "TEXT_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
)
IMAGE_EMBEDDING_MODEL = os.environ.get(
    "IMAGE_EMBEDDING_MODEL", "openai/clip-vit-base-patch32"
)
VECTOR_STORE_DIR = DATA_DIR / "vector_store"
RESTAURANT_COLLECTION_NAME = "restaurant_articles"
FOOD_IMAGE_COLLECTION_NAME = "food_images"

# Gemini config
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", None)

LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "gemini")
GEMINI_TEXT_MODEL = os.environ.get("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite")
GEMINI_MULTIMODAL_MODEL = os.environ.get("GEMINI_MULTIMODAL_MODEL", "gemini-4-hydrogen")
GEMINI_THINKING_MODEL = os.environ.get("GEMINI_THINKING_MODEL", "gemini-4-neon")
GEMINI_EMBEDDING_MODEL = os.environ.get("GEMINI_EMBEDDING_MODEL", "gemini-embedding-2")
GEMINI_TEXT_THINKING_LEVEL = os.environ.get("GEMINI_TEXT_THINKING_LEVEL", "minimal")
GEMINI_MULTIMODAL_THINKING_LEVEL = os.environ.get(
    "GEMINI_MULTIMODAL_THINKING_LEVEL", "high"
)
GEMINI_AGENT_THINKING_LEVEL = os.environ.get("GEMINI_AGENT_THINKING_LEVEL", "medium")


def require_gemini_api_key() -> str:
    if GEMINI_API_KEY is None:
        raise RuntimeError("Error: Gemini API key is missing")

    api_key = GEMINI_API_KEY.strip()
    if not api_key:
        raise RuntimeError("Error: Gemini API key is missing")
    return api_key
