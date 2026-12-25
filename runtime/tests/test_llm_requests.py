"""Requests the LLM adapters really build, captured offline."""

from __future__ import annotations

import json
from typing import Any

import httpx2
import pytest
from anthropic import AsyncAnthropic

from ailine_runtime.accessibility.gloss_translator import GlossToTextTranslator
from ailine_runtime.adapters.embeddings.gemini_embeddings import GeminiEmbeddings
from ailine_runtime.adapters.llm.anthropic_llm import AnthropicChatLLM
from ailine_runtime.adapters.llm.gemini_llm import GeminiChatLLM
from ailine_runtime.adapters.media.gemini_image_gen import GeminiImageGenerator
from ailine_runtime.shared.config import Settings

_MESSAGE = {
    "id": "msg_1",
    "type": "message",
    "role": "assistant",
    "model": "claude-opus-5-6",
    "content": [
        {"type": "thinking", "thinking": "", "signature": "s"},
        {"type": "text", "text": "ok"},
    ],
    "stop_reason": "end_turn",
    "stop_sequence": None,
    "usage": {"input_tokens": 1, "output_tokens": 1},
}


def _sse(*events: dict[str, Any]) -> str:
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)


def _offline_llm(streaming: bool) -> tuple[AnthropicChatLLM, list[dict[str, Any]]]:
    """An adapter that answers "ok" and the request bodies it sent."""
    bodies: list[dict[str, Any]] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        bodies.append(json.loads(request.content))
        if not streaming:
            return httpx2.Response(200, json=_MESSAGE)
        return httpx2.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text=_sse(
                {"type": "message_start", "message": {**_MESSAGE, "content": []}},
                {
                    "type": "content_block_start",
                    "index": 0,
                    "content_block": {"type": "text", "text": ""},
                },
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": "ok"},
                },
                {"type": "content_block_stop", "index": 0},
                {"type": "message_stop"},
            ),
        )

    llm = AnthropicChatLLM(api_key="test")
    llm._client = AsyncAnthropic(
        api_key="test",
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(reply)),
    )
    return llm, bodies


@pytest.mark.parametrize("streaming", [False, True])
async def test_gloss_translator_sends_its_prompt_as_the_system_parameter(
    streaming: bool,
) -> None:
    """The Messages API refuses a conversation that starts with a system entry."""
    llm, bodies = _offline_llm(streaming)
    translator = GlossToTextTranslator(llm)
    if streaming:
        text = "".join([c async for c in translator.translate_streaming(["EU", "IR"])])
    else:
        text = await translator.translate(["EU", "IR"])

    assert text == "ok"
    (body,) = bodies
    assert body["messages"] == [{"role": "user", "content": "EU IR"}]
    assert body["system"]


@pytest.mark.parametrize("streaming", [False, True])
async def test_anthropic_chat_sends_no_sampling_and_leaves_room_to_think(
    streaming: bool,
) -> None:
    llm, bodies = _offline_llm(streaming)
    messages = [{"role": "user", "content": "oi"}]
    if streaming:
        chunks = [c async for c in llm.stream(messages, temperature=0.3, max_tokens=256)]
        text = "".join(chunks)
    else:
        text = await llm.generate(messages, temperature=0.7, max_tokens=256)

    assert text == "ok"
    (body,) = bodies
    assert body["model"] == "claude-opus-5-6"
    assert not {"temperature", "top_p", "top_k", "tool_choice", "system"} & body.keys()
    assert body["messages"][-1]["role"] == "user"
    # Thinking is always on in Claude 5.6 and counts toward max_tokens.
    assert body["max_tokens"] >= 256 + 4096


def test_gemini_clients_stay_on_v1beta() -> None:
    """The default models are previews, which the SDK's v1 default does not serve."""
    for adapter in (
        GeminiChatLLM(api_key="test"),
        GeminiEmbeddings(api_key="test"),
        GeminiImageGenerator(api_key="test"),
    ):
        assert adapter._client._api_client._http_options.api_version == "v1beta"


@pytest.mark.parametrize("prefix", ["google", "google-gla", "google-vertex"])
def test_gemini_chat_strips_provider_prefix(prefix: str) -> None:
    llm = GeminiChatLLM(model=f"{prefix}:gemini-3-flash-preview", api_key="test")
    assert llm.model_name == "gemini-3-flash-preview"


def test_settings_accept_the_gemini_prefix_saved_by_older_setups(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AILINE_EXECUTOR_MODEL", "google-gla:gemini-3-flash-preview")
    settings = Settings(_env_file=None)
    assert settings.executor_model == "google:gemini-3-flash-preview"
