"""OpenAI ChatLLM adapter.

Implements the ChatLLM port with the Responses API of the OpenAI Python SDK.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from ...domain.ports.llm import WebSearchResult, WebSearchSource
from ...shared.observability import get_logger

_log = get_logger("ailine.adapters.llm.openai")

# Reasoning counts toward max_output_tokens. Callers size max_tokens for the
# visible reply, so this room is added on top.
_REASONING_ROOM = 8192


def _raise_failure(error: Any) -> None:
    """Raise a model failure, which the SDK returns as an ordinary result."""
    message = getattr(error, "message", None) or "no reason given"
    raise RuntimeError(f"OpenAI response failed: {message}")


class OpenAIChatLLM:
    """ChatLLM implementation backed by OpenAI's Responses API.

    The port's ``temperature`` is accepted but not sent: the current reasoning
    models refuse sampling settings. Responses are never stored at the provider.
    When provider is "openrouter", the client is configured with the
    OpenRouter base URL and required HTTP-Referer header.
    """

    def __init__(
        self,
        *,
        model: str = "gpt-6-luna",
        api_key: str = "",
        provider: str = "openai",
    ) -> None:
        from openai import AsyncOpenAI

        # Strip provider prefix if present (e.g. "openai:gpt-6-luna" → "gpt-6-luna")
        self._model = model.removeprefix("openai:").removeprefix("openrouter:")
        self._provider = provider
        self._api_key = api_key

        kwargs: dict = {}
        if api_key:
            kwargs["api_key"] = api_key
        if provider == "openrouter":
            kwargs["base_url"] = "https://openrouter.ai/api/v1"
            kwargs["default_headers"] = {
                "HTTP-Referer": "https://ailine.app",
            }

        self._client = AsyncOpenAI(**kwargs)

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def capabilities(self) -> dict[str, Any]:
        # Web search only available on native OpenAI (not OpenRouter)
        return {
            "provider": self._provider,
            "streaming": True,
            "tool_use": True,
            "vision": True,
            "web_search": self._provider == "openai",
        }

    async def generate(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float = 1.0,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> str:
        response = await self._client.responses.create(
            model=self._model,
            input=messages,  # type: ignore[arg-type]  # SDK accepts dict messages
            max_output_tokens=max_tokens + _REASONING_ROOM,
            store=False,
            **kwargs,
        )
        if response.status == "failed":
            _raise_failure(response.error)
        return str(response.output_text)

    async def stream(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float = 1.0,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        events: Any = await self._client.responses.create(
            model=self._model,
            input=messages,  # type: ignore[arg-type]  # SDK accepts dict messages
            max_output_tokens=max_tokens + _REASONING_ROOM,
            store=False,
            stream=True,
            **kwargs,
        )
        async for event in events:
            # OpenRouter documents its text event as response.content_part.delta.
            if event.type in (
                "response.output_text.delta",
                "response.content_part.delta",
            ):
                yield event.delta
            elif event.type == "response.failed":
                _raise_failure(event.response.error)
            elif event.type == "error":
                _raise_failure(event)

    async def generate_with_search(
        self,
        query: str,
        *,
        max_results: int = 5,
        **kwargs: Any,
    ) -> WebSearchResult:
        """Search the web using the Responses API web_search tool."""
        if self._provider != "openai":
            return WebSearchResult(
                text="Web search not available via OpenRouter.",
                sources=[],
            )

        response = await self._client.responses.create(
            model=self._model,
            tools=[{"type": "web_search"}],
            input=query,
            store=False,
        )

        text_parts: list[str] = []
        sources: list[WebSearchSource] = []

        for item in response.output:
            if getattr(item, "type", None) == "message":
                for content in getattr(item, "content", []):
                    if getattr(content, "type", None) == "output_text":
                        text_parts.append(content.text)
                        # Extract annotations/citations
                        for ann in getattr(content, "annotations", []) or []:
                            if getattr(ann, "type", None) == "url_citation":
                                sources.append(
                                    WebSearchSource(
                                        url=ann.url,
                                        title=getattr(ann, "title", ""),
                                        snippet="",
                                    )
                                )

        # Deduplicate sources by URL
        seen_urls: set[str] = set()
        unique_sources: list[WebSearchSource] = []
        for src in sources:
            if src.url not in seen_urls:
                seen_urls.add(src.url)
                unique_sources.append(src)

        return WebSearchResult(
            text=" ".join(text_parts) if text_parts else response.output_text,
            sources=unique_sources,
        )
