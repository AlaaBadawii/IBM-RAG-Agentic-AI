"""Unit tests for the structurer's fence-stripping and repair loop."""

import json

import pytest

from src.pipelines.structurer import strip_json_fences, structure_restaurant

VALID_JSON = json.dumps(
    {
        "name": "Mar de Cortez",
        "location": "Santa Monica",
        "type": "casual taqueria",
        "food_style": "Baja-style seafood",
        "rating": 4.2,
        "price_range": 1,
        "signatures": ["beer-battered snapper tacos", "zesty octopus ceviche"],
        "vibe": "salt-air energy",
        "environment": "a premier sun-drenched spot for open-air dining near the pier.",
        "shortcomings": [],
    }
)


class FakeLLMClient:
    """A fake LLM client for testing purposes."""

    def __init__(self, responses: list[str]) -> None:
        self.responses = list(responses)
        self.call_count: int = 0

    def chat(self, system_msg: str, user_prompt: str, max_retries: int = 3) -> str:
        """Return the next response in the list."""
        self.call_count += 1
        return self.responses.pop(0)


def test_strip_json_fences() -> None:
    """Removes markdown code fences regardless of casing or extra whitespace."""
    assert strip_json_fences(VALID_JSON) == VALID_JSON
    assert strip_json_fences(f"```json\n{VALID_JSON}\n```") == VALID_JSON
    assert strip_json_fences(f"```JSON\n{VALID_JSON}\n```") == VALID_JSON
    assert strip_json_fences(f"```\n{VALID_JSON}\n```") == VALID_JSON


def test_structure_restaurant_happy_path() -> None:
    """Validates fenced JSON on the first attempt without triggering repair."""
    fake_client = FakeLLMClient([f"```json\n{VALID_JSON}\n```"])

    result = structure_restaurant(
        restaurant_paragraph="Some restaurant description.",
        example_paragraph="Some example description.",
        client=fake_client,  # type: ignore[arg-type]
    )

    assert result.name == "Mar de Cortez"
    assert result.price_range == 1
    assert fake_client.call_count == 1


def test_structure_restaurant_repairs_invalid_json() -> None:
    """Recovers when the first response fails validation and the repair succeeds."""
    broken_json = '{"name": "Mar de Cortez"}'  # missing required fields
    fake_client = FakeLLMClient([broken_json, VALID_JSON])

    result = structure_restaurant(
        restaurant_paragraph="Some restaurant description.",
        example_paragraph="Some example description.",
        client=fake_client,  # type: ignore[arg-type]
        max_repair_attempts=2,
    )

    assert result.name == "Mar de Cortez"
    assert fake_client.call_count == 2


def test_structure_restaurant_max_retries_exceeded() -> None:
    """Raises ValueError after exhausting all repair attempts."""
    fake_client = FakeLLMClient(["not json", "still bad", "broken again"])

    with pytest.raises(ValueError, match="Failed to validate"):
        structure_restaurant(
            restaurant_paragraph="Some restaurant description.",
            example_paragraph="Some example description.",
            client=fake_client,  # type: ignore[arg-type]
            max_repair_attempts=2,
        )

    assert fake_client.call_count == 3
