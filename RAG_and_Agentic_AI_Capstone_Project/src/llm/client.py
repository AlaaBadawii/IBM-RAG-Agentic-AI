"""Provider-agnostic LLM client backed by google-genai."""
import logging
import time

from google import genai
from google.genai import types
from google.genai.errors import APIError

from src.config import (
    GEMINI_TEXT_MODEL,
    GEMINI_TEXT_THINKING_LEVEL,
    require_gemini_api_key,
)

logger = logging.getLogger(__name__)


class LLMClient:
    def __init__(
        self,
        model: str = GEMINI_TEXT_MODEL,
        thinking_level: str | None = GEMINI_TEXT_THINKING_LEVEL,
    ) -> None:
        self.model = model
        self.thinking_level = thinking_level
        self._client = genai.Client(api_key=require_gemini_api_key())

    def chat(self, system_msg: str, user_prompt: str, max_retries: int = 3) -> str:
        thinking_level = (
            types.ThinkingLevel(self.thinking_level)
            if isinstance(self.thinking_level, str)
            else self.thinking_level
        )
        config = types.GenerateContentConfig(
            system_instruction=system_msg,
            thinking_config=(
                types.ThinkingConfig(thinking_level=thinking_level)
                if thinking_level is not None
                else None
            ),
        )

        last_error: Exception | None = None
        for attempt in range(max_retries):
            try:
                response = self._client.models.generate_content(
                    model=self.model, contents=user_prompt, config=config
                )

                if not response.text or not response.text.strip():
                    raise RuntimeError("Gemini Returned an empty response")

                return response.text.strip()

            except (
                APIError,
                RuntimeError,
                ValueError,
                TimeoutError,
                ConnectionError,
            ) as e:
                last_error = e
                logger.warning(f"Attempt {attempt + 1} failed: {e}")
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)  # Exponential backoff

        raise RuntimeError(
            f"Failed to get a valid response from Gemini after {max_retries} attempts."
        ) from last_error
