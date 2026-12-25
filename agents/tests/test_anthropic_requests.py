"""Request bodies the agents send to Claude, captured offline.

Claude 5.6 answers 400 to a forced tool call, to sampling settings and to a
conversation that ends with an assistant message.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from anthropic import AsyncAnthropic
from pydantic_ai import Agent
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.providers.anthropic import AnthropicProvider

from ailine_agents.agents.executor import build_executor_agent
from ailine_agents.agents.planner import build_planner_agent
from ailine_agents.agents.quality_gate import build_quality_gate_agent
from ailine_agents.agents.skill_crafter import build_skill_crafter_agent
from ailine_agents.agents.tutor import build_tutor_agent
from ailine_agents.deps import AgentDeps


def _closed_dicts(node: Any, path: str = "") -> list[str]:
    """Paths of free-form objects whose schema only lets the model answer {}."""
    if isinstance(node, list):
        return [p for i, v in enumerate(node) for p in _closed_dicts(v, f"{path}/{i}")]
    if not isinstance(node, dict):
        return []
    found = [p for k, v in node.items() for p in _closed_dicts(v, f"{path}/{k}")]
    if node.get("type") == "object" and not node.get("properties") and node.get("additionalProperties") is False:
        found.append(path)
    return found


@pytest.mark.parametrize("model_id", ["claude-sonnet-5-6", "claude-opus-5-6"])
@pytest.mark.parametrize(
    "build",
    [
        build_executor_agent,
        build_planner_agent,
        build_quality_gate_agent,
        build_skill_crafter_agent,
        build_tutor_agent,
    ],
)
async def test_agents_send_nothing_claude_5_6_refuses(
    build: Callable[[], Agent[AgentDeps, Any]], model_id: str
) -> None:
    bodies: list[dict[str, Any]] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        """Answer with text that is not valid output, so the retry path runs."""
        body = json.loads(request.content)
        bodies.append(body)
        message = {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": body["model"],
            "content": [],
            "stop_reason": None,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
        text = {"type": "text", "text": "plain"}
        if not body.get("stream"):
            return httpx2.Response(200, json={**message, "content": [text], "stop_reason": "end_turn"})
        events: list[dict[str, Any]] = [
            {"type": "message_start", "message": message},
            {"type": "content_block_start", "index": 0, "content_block": text},
            {"type": "content_block_stop", "index": 0},
            {
                "type": "message_delta",
                "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                "usage": {"output_tokens": 1},
            },
            {"type": "message_stop"},
        ]
        return httpx2.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text="".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events),
        )

    client = AsyncAnthropic(
        api_key="test",
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(reply)),
    )
    model = AnthropicModel(model_id, provider=AnthropicProvider(anthropic_client=client))

    # The transport above is a mock, so nothing here can reach the network.
    with override_allow_model_requests(True), pytest.raises(UnexpectedModelBehavior):
        await build().run(
            "Plan a lesson",
            model=model,
            deps=AgentDeps(teacher_id="t", run_id="r", subject="math"),
        )

    assert len(bodies) >= 2
    for body in bodies:
        assert body["model"] == model_id
        assert body.get("tool_choice", {"type": "auto"})["type"] == "auto"
        assert not {"temperature", "top_p", "top_k"} & body.keys()
        assert body.get("thinking", {"type": "adaptive"})["type"] == "adaptive"
        # Claude generations differ in their default effort, so it is always sent.
        assert body["output_config"]["effort"] == ("high" if build is build_planner_agent else "medium")
        roles = [message["role"] for message in body["messages"]]
        assert roles[0] == "user"
        assert roles[-1] != "assistant"
        # A system entry is only valid right after a user turn.
        assert all(roles[i - 1] == "user" for i, role in enumerate(roles) if role == "system")
        assert _closed_dicts(body) == []
