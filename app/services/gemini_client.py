import json
import logging
from typing import Any

from google import genai
from google.genai import types

from app.core.config import Settings
from app.core.exceptions import AIServiceError
from app.dtos.analysis import StatementFile

logger = logging.getLogger(__name__)


class GeminiClient:
    """Thin adapter around the Gemini SDK; the only place that knows about it."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._client = genai.Client(
            vertexai=True,
            project=settings.gcp_project,
            location=settings.gcp_location,
        )

    async def generate_json(
        self, statements: list[StatementFile], prompt: str
    ) -> dict[str, Any]:
        parts = [
            types.Part.from_bytes(data=s.content, mime_type="application/pdf")
            for s in statements
        ]
        parts.append(types.Part.from_text(text=prompt))

        try:
            response = await self._client.aio.models.generate_content(
                model=self._settings.gemini_model,
                contents=[types.Content(role="user", parts=parts)],
                config=types.GenerateContentConfig(
                    temperature=self._settings.temperature,
                    max_output_tokens=self._settings.max_output_tokens,
                    response_mime_type="application/json",
                    thinking_config=types.ThinkingConfig(thinking_level="MINIMAL"),
                ),
            )
        except Exception as exc:
            logger.exception("Gemini request failed")
            raise AIServiceError(f"Bank analysis failed: {exc}") from exc

        if not response.text:
            raise AIServiceError("Empty AI response.")

        try:
            return json.loads(response.text)
        except json.JSONDecodeError as exc:
            raise AIServiceError("AI returned invalid JSON.") from exc
