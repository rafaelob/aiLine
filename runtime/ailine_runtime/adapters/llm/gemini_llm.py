"""Google Gemini ChatLLM adapter.

Implements the ChatLLM port using the google-genai SDK.
Supports native web search via Google Search grounding tool.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, Any

from ...domain.ports.llm import WebSearchResult, WebSearchSource
from ...shared.config import GEMINI_MODEL
from ...shared.observability import get_logger

if TYPE_CHECKING:
    from google.genai.types import GenerateContentConfig

_log = get_logger("ailine.adapters.llm.gemini")

# Thinking counts toward max_output_tokens. Callers size max_tokens for the
# visible reply, so this room is added on top.
_THINKING_ROOM = 8192


def _config(**settings: Any) -> GenerateContentConfig:
    """Request config with the thinking level set, never left to the default."""
    from google.genai import types

    return types.GenerateContentConfig(
        thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.HIGH),
        **settings,
    )


class GeminiChatLLM:
    """ChatLLM implementation backed by Gemini via google-genai.

    The port's ``temperature`` is accepted but not sent: Google is removing the
    sampling settings from its current models.
    """

    def __init__(self, *, model: str = GEMINI_MODEL, api_key: str = "") -> None:
        from google import genai

        # Strip provider prefix if present (e.g. "google:gemini-helium" → "gemini-helium")
        self._model = (
            model.removeprefix("google:")
            .removeprefix("google-gla:")
            .removeprefix("google-vertex:")
        )
        # Preview models are served on v1beta only; the SDK defaults to v1.
        self._client = genai.Client(
            api_key=api_key or None, http_options={"api_version": "v1beta"}
        )

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def capabilities(self) -> dict[str, Any]:
        return {
            "provider": "gemini",
            "streaming": True,
            "tool_use": True,
            "vision": True,
            "thinking": True,
            "web_search": True,
        }

    async def generate(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float = 1.0,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> str:
        contents = _convert_messages(messages)
        response = await self._client.aio.models.generate_content(
            model=self._model,
            contents=contents,  # type: ignore[arg-type]  # google-genai accepts dict format
            config=_config(max_output_tokens=max_tokens + _THINKING_ROOM),
        )
        return response.text or ""

    async def stream(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float = 1.0,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        contents = _convert_messages(messages)
        response_stream = await self._client.aio.models.generate_content_stream(
            model=self._model,
            contents=contents,  # type: ignore[arg-type]  # google-genai accepts dict format
            config=_config(max_output_tokens=max_tokens + _THINKING_ROOM),
        )
        async for chunk in response_stream:
            if chunk.text:
                yield chunk.text

    async def generate_with_search(
        self,
        query: str,
        *,
        max_results: int = 5,
        **kwargs: Any,
    ) -> WebSearchResult:
        """Search the web using Gemini's Google Search grounding tool."""
        from google.genai import types

        grounding_tool = types.Tool(google_search=types.GoogleSearch())
        response = await self._client.aio.models.generate_content(
            model=self._model,
            contents=query,
            config=_config(tools=[grounding_tool]),
        )

        text = response.text or ""
        sources: list[WebSearchSource] = []

        # Extract grounding metadata from response
        if response.candidates:
            metadata = getattr(response.candidates[0], "grounding_metadata", None)
            if metadata:
                chunks = getattr(metadata, "grounding_chunks", []) or []
                for chunk in chunks:
                    web = getattr(chunk, "web", None)
                    if web:
                        sources.append(
                            WebSearchSource(
                                url=getattr(web, "uri", ""),
                                title=getattr(web, "title", ""),
                                snippet="",
                            )
                        )

        return WebSearchResult(text=text, sources=sources)


def _convert_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert OpenAI-style messages to Gemini contents format."""
    contents: list[dict[str, Any]] = []
    for msg in messages:
        role = "model" if msg.get("role") == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": msg.get("content", "")}]})
    return contents
