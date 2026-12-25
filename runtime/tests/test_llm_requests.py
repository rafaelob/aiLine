"""Requests the LLM adapters really build, captured offline."""

from __future__ import annotations

import base64
import json
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import MagicMock

import httpx2
import pytest
from anthropic import AsyncAnthropic
from google import genai
from openai import AsyncOpenAI

from ailine_runtime.accessibility.gloss_translator import GlossToTextTranslator
from ailine_runtime.adapters.embeddings.gemini_embeddings import GeminiEmbeddings
from ailine_runtime.adapters.llm import anthropic_llm
from ailine_runtime.adapters.llm.anthropic_llm import AnthropicChatLLM
from ailine_runtime.adapters.llm.gemini_llm import GeminiChatLLM
from ailine_runtime.adapters.llm.openai_llm import OpenAIChatLLM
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


_REFUSAL = {
    **_MESSAGE,
    "content": [],
    "stop_reason": "refusal",
    "stop_details": {"type": "refusal", "category": "cyber", "explanation": "no"},
}


def _offline_llm(
    streaming: bool, message: dict[str, Any] = _MESSAGE
) -> tuple[AnthropicChatLLM, list[dict[str, Any]]]:
    """An adapter that answers *message* and the request bodies it sent."""
    bodies: list[dict[str, Any]] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        bodies.append(json.loads(request.content))
        if not streaming:
            return httpx2.Response(200, json=message)
        return httpx2.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text=_sse(
                {"type": "message_start", "message": {**message, "content": []}},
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
                {
                    "type": "message_delta",
                    "delta": {
                        "stop_reason": message["stop_reason"],
                        "stop_sequence": None,
                        "stop_details": message.get("stop_details"),
                    },
                    "usage": {"output_tokens": 1},
                },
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
    # The API default differs between Claude generations, so it is always sent.
    assert body["output_config"] == {"effort": "medium"}


async def test_anthropic_search_sends_the_effort() -> None:
    llm, bodies = _offline_llm(streaming=False)
    assert (await llm.generate_with_search("BNCC")).text == "ok"
    assert bodies[0]["output_config"] == {"effort": "medium"}


@pytest.mark.parametrize("call", ["generate", "stream", "generate_with_search"])
async def test_anthropic_refusal_is_an_error_not_an_empty_answer(call: str) -> None:
    llm, _ = _offline_llm(streaming=call == "stream", message=_REFUSAL)
    messages = [{"role": "user", "content": "oi"}]
    with pytest.raises(RuntimeError, match="cyber"):
        if call == "stream":
            async for _chunk in llm.stream(messages):
                pass
        elif call == "generate":
            await llm.generate(messages)
        else:
            await llm.generate_with_search("oi")


@pytest.mark.parametrize("streaming", [False, True])
async def test_anthropic_logs_the_model_that_answered(
    streaming: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = MagicMock()
    monkeypatch.setattr(anthropic_llm, "_log", log)
    llm, _ = _offline_llm(streaming, {**_MESSAGE, "model": "claude-served"})
    messages = [{"role": "user", "content": "oi"}]
    if streaming:
        async for _chunk in llm.stream(messages):
            pass
    else:
        await llm.generate(messages)

    log.info.assert_called_once()
    assert log.info.call_args.kwargs["model"] == "claude-served"
    assert log.info.call_args.kwargs["requested"] == "claude-opus-5-6"


def _offline_genai(
    reply: dict[str, Any], *, streaming: bool = False
) -> tuple[genai.Client, list[httpx2.Request]]:
    requests: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        if streaming:
            return httpx2.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text=f"data: {json.dumps(reply)}\n\n",
            )
        return httpx2.Response(200, json=reply)

    transport = httpx2.MockTransport(handle)
    client = genai.Client(
        api_key="test",
        http_options={
            "api_version": "v1beta",
            "httpx_client": httpx2.Client(transport=transport),
            "httpx_async_client": httpx2.AsyncClient(transport=transport),
        },
    )
    return client, requests


@pytest.mark.parametrize("call", ["generate", "stream", "generate_with_search"])
async def test_gemini_chat_sets_the_thinking_level_and_no_sampling(call: str) -> None:
    llm = GeminiChatLLM(api_key="test")
    llm._client, requests = _offline_genai(
        {
            "candidates": [
                {
                    "content": {"role": "model", "parts": [{"text": "ok"}]},
                    "finishReason": "STOP",
                }
            ]
        },
        streaming=call == "stream",
    )
    messages = [{"role": "user", "content": "oi"}]
    if call == "stream":
        stream: AsyncIterator[str] = llm.stream(messages, temperature=0.3, max_tokens=256)
        text = "".join([c async for c in stream])
    elif call == "generate":
        text = await llm.generate(messages, temperature=0.7, max_tokens=256)
    else:
        text = (await llm.generate_with_search("oi")).text

    assert text == "ok"
    (request,) = requests
    assert "/v1beta/models/gemini-helium:" in request.url.path
    config = json.loads(request.content)["generationConfig"]
    # The SDK passes this object through in snake_case; the API reads both spellings.
    assert config["thinkingConfig"] == {"thinking_level": "HIGH"}
    assert not {"temperature", "topP", "topK"} & config.keys()
    # Thinking counts toward the output limit.
    if call != "generate_with_search":
        assert config["maxOutputTokens"] >= 256 + 4096


def _image_reply(*steps: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "int_1",
        "object": "interaction",
        "model": "gemini-nano-banana-3",
        "status": "completed",
        "created": "2026-12-25T00:00:00Z",
        "updated": "2026-12-25T00:00:00Z",
        "steps": list(steps),
    }


async def test_image_generator_asks_for_png_and_stores_nothing() -> None:
    generator = GeminiImageGenerator(api_key="test")
    image = {
        "type": "image",
        "mime_type": "image/png",
        "data": base64.b64encode(b"png-bytes").decode(),
    }
    generator._client, requests = _offline_genai(
        _image_reply({"type": "model_output", "content": [image]})
    )

    result = await generator.generate("a leaf", aspect_ratio="4:3", size="2K")

    assert result == b"png-bytes"
    (request,) = requests
    assert request.url.path == "/v1beta/interactions"
    body = json.loads(request.content)
    assert body["model"] == "gemini-nano-banana-3"
    assert "a leaf" in json.dumps(body["input"])
    assert body["store"] is False
    # The media endpoint promises PNG; the model answers JPEG when not asked.
    assert body["response_format"] == {
        "type": "image",
        "mime_type": "image/png",
        "aspect_ratio": "4:3",
        "image_size": "2K",
    }


async def test_image_generator_raises_when_no_image_comes_back() -> None:
    generator = GeminiImageGenerator(api_key="test")
    text = {"type": "text", "text": "I cannot draw that"}
    generator._client, _ = _offline_genai(
        _image_reply({"type": "model_output", "content": [text]})
    )
    with pytest.raises(RuntimeError, match="no image"):
        await generator.generate("a leaf")


def test_gemini_clients_stay_on_v1beta() -> None:
    """The SDK defaults to v1; the image model and the older ids need v1beta."""
    for adapter in (
        GeminiChatLLM(api_key="test"),
        GeminiEmbeddings(api_key="test"),
        GeminiImageGenerator(api_key="test"),
    ):
        assert adapter._client._api_client._http_options.api_version == "v1beta"


@pytest.mark.parametrize("prefix", ["google", "google-gla", "google-vertex"])
def test_gemini_chat_strips_provider_prefix(prefix: str) -> None:
    llm = GeminiChatLLM(model=f"{prefix}:gemini-helium", api_key="test")
    assert llm.model_name == "gemini-helium"


def test_settings_accept_the_gemini_prefix_saved_by_older_setups(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AILINE_EXECUTOR_MODEL", "google-gla:gemini-helium")
    settings = Settings(_env_file=None)
    assert settings.executor_model == "google:gemini-helium"


_RESPONSE = {
    "id": "resp_1",
    "object": "response",
    "created_at": 1,
    "model": "gpt-6-luna",
    "status": "completed",
    "error": None,
    "output": [
        {"id": "rs_1", "type": "reasoning", "summary": []},
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "status": "completed",
            "content": [{"type": "output_text", "text": "ok", "annotations": []}],
        },
    ],
    "parallel_tool_calls": True,
    "tool_choice": "auto",
    "tools": [],
}
_FAILED = {
    **_RESPONSE,
    "status": "failed",
    "output": [],
    "error": {"code": "server_error", "message": "model crashed"},
}


def _offline_openai(
    reply: httpx2.Response, provider: str = "openai"
) -> tuple[OpenAIChatLLM, list[httpx2.Request]]:
    requests: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return reply

    llm = OpenAIChatLLM(api_key="test", provider=provider)
    llm._client = AsyncOpenAI(
        api_key="test",
        base_url=llm._client.base_url,
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handle)),
    )
    return llm, requests


def _event_stream(*events: dict[str, Any]) -> httpx2.Response:
    return httpx2.Response(
        200, headers={"content-type": "text/event-stream"}, text=_sse(*events)
    )


@pytest.mark.parametrize("provider", ["openai", "openrouter"])
@pytest.mark.parametrize("streaming", [False, True])
async def test_openai_chat_uses_the_responses_api(
    streaming: bool, provider: str
) -> None:
    delta = {
        "type": "response.output_text.delta",
        "item_id": "msg_1",
        "output_index": 1,
        "content_index": 0,
        "logprobs": [],
    }
    reply = (
        _event_stream(
            {"type": "response.created", "response": {**_RESPONSE, "output": []}},
            {**delta, "delta": "o"},
            {**delta, "delta": "k"},
            {"type": "response.completed", "response": _RESPONSE},
        )
        if streaming
        else httpx2.Response(200, json=_RESPONSE)
    )
    llm, requests = _offline_openai(reply, provider)
    messages = [
        {"role": "system", "content": "Seja breve."},
        {"role": "user", "content": "oi"},
    ]
    if streaming:
        chunks = [c async for c in llm.stream(messages, temperature=0.3, max_tokens=256)]
        assert chunks == ["o", "k"]
    else:
        assert await llm.generate(messages, temperature=0.7, max_tokens=256) == "ok"

    (request,) = requests
    body = json.loads(request.content)
    assert request.url.path.endswith("/v1/responses")
    assert body["input"] == messages
    # Student conversations are not kept at the provider; OpenRouter refuses store=true.
    assert body["store"] is False
    # GPT-6 models refuse sampling settings, and reasoning counts toward the limit.
    assert not {"temperature", "top_p", "max_tokens", "messages"} & body.keys()
    assert body["max_output_tokens"] >= 256 + 4096


async def test_openai_generate_raises_when_the_response_failed() -> None:
    llm, _ = _offline_openai(httpx2.Response(200, json=_FAILED))
    with pytest.raises(RuntimeError, match="model crashed"):
        await llm.generate([{"role": "user", "content": "oi"}])


@pytest.mark.parametrize(
    "event",
    [
        {"type": "response.failed", "response": _FAILED},
        {"type": "error", "code": "server_error", "message": "model crashed"},
    ],
)
async def test_openai_stream_raises_when_the_response_failed(
    event: dict[str, Any],
) -> None:
    """The SDK hands both events over as ordinary ones."""
    llm, _ = _offline_openai(_event_stream(event))
    with pytest.raises(RuntimeError, match="model crashed"):
        async for _chunk in llm.stream([{"role": "user", "content": "oi"}]):
            pass


async def test_openai_search_uses_the_current_tool_and_stores_nothing() -> None:
    llm, requests = _offline_openai(httpx2.Response(200, json=_RESPONSE))
    result = await llm.generate_with_search("BNCC")

    assert result.text == "ok"
    body = json.loads(requests[0].content)
    assert body["tools"] == [{"type": "web_search"}]
    assert body["store"] is False
