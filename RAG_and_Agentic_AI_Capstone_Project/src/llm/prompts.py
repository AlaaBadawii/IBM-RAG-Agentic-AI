"""Prompt templates for restaurant extraction and JSON repair."""
import json

from src.schemas.restaurant import Restaurant

EXAMPLE_OUTPUT = {
    "name": "Mar de Cortez",
    "location": "Santa Monica",
    "type": "casual taqueria",
    "food_style": "Baja-style seafood",
    "rating": 4.2,
    "price_range": 1,
    "signatures": ["beer-battered snapper tacos", "zesty octopus ceviche"],
    "vibe": "salt-air energy",
    "environment": (
        "a premier sun-drenched spot for open-air dining near the pier."
    ),
    "shortcomings": [],
}

EXAMPLE_OUTPUT_JSON = json.dumps(EXAMPLE_OUTPUT, indent=2)
RESTAURANT_SCHEMA_JSON = json.dumps(Restaurant.model_json_schema(), indent=2)

def build_extraction_prompts(restaurant_paragraph: str, example_paragraph: str) -> tuple[str, str]:
    """Builds the system and user prompts for restaurant extraction.

    Args:
        restaurant_paragraph (str): The paragraph describing the restaurant.
        example_paragraph (str): An example paragraph to guide the extraction.

    Returns:
        tuple[str, str]: A tuple containing the system prompt and user prompt.
    """

    system_prompt = (
        "You are a strict data extraction engine. Extract structured restaurant "
        "attributes from unstructured text and return ONLY a single valid JSON object.\n"
        "Rules:\n"
        "- Output raw JSON only. Do NOT wrap the output in markdown fences (```json) "
        "or add any commentary.\n"
        "- Follow the provided JSON schema exactly.\n"
        "- For `price_range`, convert dollar signs (e.g., $, $$, $$$) into an integer "
        "representing the number of dollar signs (1, 2, 3).\n"
        "- Use `null` for missing optional fields (`rating`, `price_range`, `vibe`).\n"
        "- Use an empty list `[]` if no `signatures` or `shortcomings` are mentioned."
    )

    user_prompt = (
        f"Extract the following information from the given paragraph:\n\n"
        f"Expected JSON Format:\n{RESTAURANT_SCHEMA_JSON}\n\n"
        f"Example of how to extract information:\n{example_paragraph}\n\n"
        f"Restaurant Description: {restaurant_paragraph}\n\n"
        f"Example of extracted information:\n{EXAMPLE_OUTPUT_JSON}\n\n"
        "Please provide the extracted information in JSON format."
    )

    return system_prompt, user_prompt



def build_json_repair_prompts(candidate_json_input: str, error_message: str) -> tuple[str, str]:
    """Builds the system and user prompts for repairing invalid JSON.

    Args:
        candidate_json_input (str): The candidate JSON input that needs repair.
        error_message (str): The error message indicating why the JSON is invalid.

    Returns:
        tuple[str, str]: A tuple containing the system prompt and user prompt.
    """

    system_prompt = (
        "You are a strict JSON repair engine. Repair the provided JSON to make it valid "
        "according to the specified schema.\n"
        "Rules:\n"
        "- Preserve all original facts from the candidate JSON"
        "- Output raw JSON only. Do NOT wrap the output in markdown fences (```json) "
        "or add any commentary.\n"
        "- Follow the provided JSON schema exactly.\n"
        "- Ensure all required fields are present and correctly formatted.\n"
        "- Use `null` for missing optional fields (`rating`, `price_range`, `vibe`).\n"
        "- Use an empty list `[]` if no `signatures` or `shortcomings` are mentioned."
    )

    user_prompt = (
        f"Repair the following invalid JSON input:\n\n"
        f"Candidate JSON Input:\n{candidate_json_input}\n\n"
        f"Error Message: {error_message}\n\n"
        f"Expected JSON Format:\n{RESTAURANT_SCHEMA_JSON}\n\n"
        "Please provide the repaired JSON in valid format."
    )

    return system_prompt, user_prompt

def build_recipe_caption_prompts(food_name: str) -> tuple[str, str]:
    """Return (system_msg, user_prompt) for captioning a recipe dish image."""
    system_msg = (
        "You are an expert culinary visual analyst. Describe food images objectively, "
        "concisely, and accurately based only on visible details—focusing on key ingredients, "
        "cooking style, texture, colors, garnish, plating/presentation, and portion size. "
        "Do not speculate about taste or unseen ingredients."
    )
    user_prompt = (
        f"Provide a clear, concise 2-3 sentence visual description of this dish: {food_name}. "
        "Highlight the visible ingredients, preparation/cooking style, and how it is plated."
    )
    return system_msg, user_prompt


def build_review_caption_prompts(review_text: str) -> tuple[str, str]:
    """Return (system_msg, user_prompt) for captioning a user review image using review context."""
    system_msg = (
        "You are a culinary expert analyzing customer dining photos alongside their written reviews. "
        "Generate a concise, informative description of the image that captures visible food, drink, "
        "or ambiance details while aligning with the context and sentiment of the customer's review."
    )
    user_prompt = (
        f'Customer review context:\n"{review_text}"\n\n'
        "Describe this photo in 2-3 concise sentences, connecting what is visually shown in the image "
        "with the details and dining experience mentioned in the customer's review."
    )
    return system_msg, user_prompt