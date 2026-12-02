import json
from pathlib import Path

from src.pipelines.multimodal import (
    caption_recipe_record,
    caption_review_record,
    parse_image_urls,
    process_recipes_batch,
)


class FakeVisionClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, bytes, str]] = []

    def chat_with_image(
        self,
        system_msg: str,
        user_prompt: str,
        image_bytes: bytes,
        mime_type: str = "image/jpeg",
        max_retries: int = 3,
    ) -> str:
        self.calls.append((system_msg, user_prompt, image_bytes, mime_type))
        return "A golden-brown Margherita pizza topped with melted mozzarella and fresh basil."


def test_parse_image_urls_from_stringified_list() -> None:
    raw = "['https://example.com/a.jpg', 'https://example.com/b.png']"
    assert parse_image_urls(raw) == [
        "https://example.com/a.jpg",
        "https://example.com/b.png",
    ]
    assert parse_image_urls("[]") == []
    assert parse_image_urls(None) == []


def test_caption_recipe_record(tmp_path: Path) -> None:
    img_path = tmp_path / "recipe1.png"
    img_path.write_bytes(b"fake-png-bytes")

    recipe = {"id": 1, "name": "Classic Margherita Pizza", "cuisine": "Italian"}
    client = FakeVisionClient()

    enriched = caption_recipe_record(recipe, tmp_path, client)  # type: ignore[arg-type]
    assert "image_description" in enriched
    assert "Margherita" in enriched["image_description"]
    assert client.calls[0][3] == "image/png"


def test_caption_review_record() -> None:
    review = {
        "reviewId": 900000001,
        "title": "Cozy greenhouse vibe",
        "text": "The lavender-rubbed chicken is unique.",
        "images": "['https://example.com/dish.jpg']",
    }
    client = FakeVisionClient()

    def fake_fetcher(url: str) -> tuple[bytes, str]:
        return b"fake-jpeg-bytes", "image/jpeg"

    enriched = caption_review_record(review, client, image_fetcher=fake_fetcher)  # type: ignore[arg-type]
    assert len(enriched["image_captions"]) == 1
    assert len(client.calls) == 1


def test_process_recipes_batch_resumes_from_checkpoint(tmp_path: Path) -> None:
    (tmp_path / "recipe1.png").write_bytes(b"img1")
    (tmp_path / "recipe2.png").write_bytes(b"img2")

    out_path = tmp_path / "augmented.json"
    out_path.write_text(
        json.dumps([{"id": 1, "name": "Pizza", "image_description": "Cached caption"}]),
        encoding="utf-8",
    )

    recipes = [{"id": 1, "name": "Pizza"}, {"id": 2, "name": "Pasta"}]
    client = FakeVisionClient()

    results = process_recipes_batch(recipes, tmp_path, out_path, client)  # type: ignore[arg-type]
    assert len(results) == 2
    assert results[0]["image_description"] == "Cached caption"
    assert len(client.calls) == 1  # Only recipe 2 called the API
