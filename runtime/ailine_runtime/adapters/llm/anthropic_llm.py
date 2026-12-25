"""Anthropic ChatLLM adapter.

Implements the ChatLLM port using the Anthropic Python SDK.
Supports native web search via the web_search_20250305 server tool.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from anthropic import AsyncAnthropic
from anthropic.types import Message, OutputConfigParam

from ...domain.ports.llm import WebSearchResult, WebSearchSource
from ...shared.observability import get_logger

_log = get_logger("ailine.adapters.llm.anthropic")

# Claude 5.6 always thinks, and thinking counts toward max_tokens. Callers size
# max_tokens for the visible reply, so this room is added on top.
_THINKING_ROOM = 8192

# Sent on every call: the API default differs between Claude generations.
_EFFORT: OutputConfigParam = {"effort": "medium"}


def _split_system(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Move system entries, which the port allows, to the ``system`` parameter.

    The Messages API refuses a conversation that starts with a system entry.
    """
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    request: dict[str, Any] = {"messages": [m for m in messages if m["role"] != "system"]}
    if system:
        request["system"] = system
    return request


class AnthropicChatLLM:
    """ChatLLM implementation backed by Anthropic's Messages API.

    The port's ``temperature`` is accepted but not sent: Claude 5.6 refuses
    sampling settings and the SDK no longer has the argument.
    """

    def __init__(self, *, model: str = "claude-opus-5-6", api_key: str = "") -> None:
        # Strip provider prefix if present (e.g. "anthropic:claude-opus-5-6" → "claude-opus-5-6")
        self._model = model.removeprefix("anthropic:")
        self._client = AsyncAnthropic(api_key=api_key) if api_key else AsyncAnthropic()

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def capabilities(self) -> dict[str, Any]:
        return {
            "provider": "anthropic",
            "streaming": True,
            "tool_use": True,
            "vision": True,
            "web_search": True,
            "max_output_tokens": 8192,
        }

    def _check(self, response: Message) -> None:
        """Log the model that answered and raise when Claude refused.

        A refusal is a normal 200 with little or no content, so without this
        the caller would take it for an empty answer.
        """
        _log.info("anthropic.response", requested=self._model, model=response.model)
        if response.stop_reason == "refusal":
            category = getattr(response.stop_details, "category", None)
            raise RuntimeError(f"Claude refused the request (category: {category})")

    async def generate(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float = 1.0,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> str:
        response = await self._client.messages.create(
            model=self._model,
            max_tokens=max_tokens + _THINKING_ROOM,
            output_config=_EFFORT,
            **_split_system(messages),
            **kwargs,
        )
        self._check(response)
        for block in response.content:
            if hasattr(block, "text"):
                return block.text  # type: ignore[no-any-return]
        return ""

    async def stream(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float = 1.0,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        async with self._client.messages.stream(
            model=self._model,
            max_tokens=max_tokens + _THINKING_ROOM,
            output_config=_EFFORT,
            **_split_system(messages),
            **kwargs,
        ) as stream:
            async for text in stream.text_stream:
                yield text
            self._check(await stream.get_final_message())

    async def generate_with_search(
        self,
        query: str,
        *,
        max_results: int = 5,
        **kwargs: Any,
    ) -> WebSearchResult:
        """Search the web using Anthropic's native web_search_20250305 tool."""
        response = await self._client.messages.create(
            model=self._model,
            max_tokens=4096 + _THINKING_ROOM,
            output_config=_EFFORT,
            messages=[{"role": "user", "content": query}],
            tools=[
                {
                    "type": "web_search_20250305",
                    "name": "web_search",
                    "max_uses": max_results,
                }
            ],
        )
        self._check(response)

        text_parts: list[str] = []
        sources: list[WebSearchSource] = []

        for block in response.content:
            if getattr(block, "type", None) == "text" and hasattr(block, "text"):
                text_parts.append(block.text)  # type: ignore[union-attr]
                # Extract citations if present
                for citation in getattr(block, "citations", []) or []:
                    if getattr(citation, "type", None) == "web_search_result_location":
                        sources.append(
                            WebSearchSource(
                                url=citation.url,
                                title=getattr(citation, "title", ""),
                                snippet=getattr(citation, "cited_text", ""),
                            )
                        )
            elif getattr(block, "type", None) == "web_search_tool_result":
                for result in getattr(block, "content", []) or []:
                    if getattr(result, "type", None) == "web_search_result":
                        sources.append(
                            WebSearchSource(
                                url=result.url,
                                title=getattr(result, "title", ""),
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
            text=" ".join(text_parts),
            sources=unique_sources,
        )


assert isinstance(AnthropicChatLLM, type), "AnthropicChatLLM must be a class"
