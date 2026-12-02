"""Provider-agnostic LLM client backed by google-genai."""

import logging
import re
import time

from google import genai
from google.genai import types
from google.genai.errors import APIError

from src.config import (
    GEMINI_TEXT_MODEL,
    require_gemini_api_key,
)

logger = logging.getLogger(__name__)


class LLMClient:
    def __init__(
        self,
        model: str = GEMINI_TEXT_MODEL,
        thinking_level: str | None = None,
    ) -> None:
        self.model = model
        self.thinking_level = thinking_level
        self._client = genai.Client(api_key=require_gemini_api_key())

    def _build_config(self, system_msg: str) -> types.GenerateContentConfig:
        level = (
            types.ThinkingLevel(self.thinking_level)
            if isinstance(self.thinking_level, str)
            else self.thinking_level
        )
        return types.GenerateContentConfig(
            system_instruction=system_msg,
            thinking_config=(
                types.ThinkingConfig(thinking_level=level)
                if level is not None
                else None
            ),
        )

    def _generate_with_retry(
        self,
        system_msg: str,
        contents: str | types.Content,
        max_retries: int = 3,
    ) -> str:
        config = self._build_config(system_msg)
        last_error: Exception | None = None

        for attempt in range(max_retries):
            try:
                response = self._client.models.generate_content(
                    model=self.model,
                    contents=contents,
                    config=config,
                )
                if not response.text or not response.text.strip():
                    raise RuntimeError("Gemini returned an empty response.")
                return response.text.strip()
            except (
                APIError,
                RuntimeError,
                ValueError,
                TimeoutError,
                ConnectionError,
            ) as e:
                last_error = e
                logger.warning("Attempt %d failed: %s", attempt + 1, e)
                if attempt < max_retries - 1:
                    if isinstance(e, APIError) and getattr(e, "code", None) == 429:
                        match = re.search(r"retry in (\d+(?:\.\d+)?)s", str(e))
                        wait_seconds = float(match.group(1)) + 1.0 if match else 60.0
                    else:
                        wait_seconds = float(2**attempt)
                    time.sleep(wait_seconds)

        raise RuntimeError(
            f"Failed to get a valid response from Gemini after {max_retries} attempts."
        ) from last_error

    def chat(self, system_msg: str, user_prompt: str, max_retries: int = 3) -> str:
        """Send a text prompt to the Gemini API and return the stripped response."""
        return self._generate_with_retry(system_msg, user_prompt, max_retries)

    def chat_with_image(
        self,
        system_msg: str,
        user_prompt: str,
        image_bytes: bytes,
        mime_type: str = "image/jpeg",
        max_retries: int = 3,
    ) -> str:
        """Send a multimodal prompt (text + image bytes) and return the stripped response."""
        image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
        content = types.Content(
            role="user",
            parts=[types.Part.from_text(text=user_prompt), image_part],
        )
        return self._generate_with_retry(
            system_msg, content, max_retries
        )
