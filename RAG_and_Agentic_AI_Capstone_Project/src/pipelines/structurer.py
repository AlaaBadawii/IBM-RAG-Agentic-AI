"""Turn raw paragraphs into validated RestaurantRecord objects."""
import re

from pydantic import ValidationError

from src.llm.client import LLMClient
from src.llm.prompts import build_extraction_prompts, build_json_repair_prompts
from src.schemas.restaurant import Restaurant


def strip_json_fences(raw_text: str) -> str:
    """Strips markdown code fences from a raw text string."""
    match = re.search(
        r"```(?:json)?\s*(.*?)\s*```",
        raw_text,
        flags=re.DOTALL | re.IGNORECASE,
    )
    return match.group(1).strip() if match else raw_text.strip()


def structure_restaurant(
    restaurant_paragraph: str,
    example_paragraph: str,
    client: LLMClient,
    max_repair_attempts: int = 3,
) -> Restaurant:
    """Extract and validate a restaurant record from a paragraph.

    Args:
        restaurant_paragraph: The paragraph containing restaurant information.
        example_paragraph: An example paragraph used to guide extraction.
        client: The LLM client used for extraction and JSON repair.
        max_repair_attempts: Maximum number of validation repair attempts.

    Returns:
        The validated restaurant record.

    Raises:
        ValueError: If the extracted JSON cannot be validated after repairs.
    """
    system_prompt, user_prompt = build_extraction_prompts(
        restaurant_paragraph, example_paragraph
    )

    # Step 1: Extract structured data from the restaurant paragraph
    raw_output = client.chat(system_prompt, user_prompt)
    structured_output = strip_json_fences(raw_output)

    # Step 2: Validate and repair the structured output if necessary
    last_error: ValidationError | None = None
    for attempt in range(max_repair_attempts + 1):
        try:
            return Restaurant.model_validate_json(structured_output)
        except ValidationError as e:
            last_error = e
            if attempt < max_repair_attempts:
                repair_system_prompt, repair_user_prompt = build_json_repair_prompts(
                    structured_output, e.json()
                )
                raw_output = client.chat(repair_system_prompt, repair_user_prompt)
                structured_output = strip_json_fences(raw_output)

    raise ValueError(
        f"Failed to validate the structured output after {max_repair_attempts} repair attempts."
    ) from last_error
