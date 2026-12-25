"""Reasoning settings of the agents beyond what the Claude request test covers."""

from __future__ import annotations

import json
from typing import Any

import httpx2
import pytest
from ailine_runtime.shared.config import Settings
from google import genai
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider

from ailine_agents.agents.executor import build_executor_agent
from ailine_agents.agents.planner import build_planner_agent, get_planner_agent, reset_planner_agent
from ailine_agents.deps import AgentDeps


@pytest.mark.parametrize("build", [build_executor_agent, build_planner_agent])
async def test_agents_ask_gemini_for_high_thinking(build: Any) -> None:
    configs: list[dict[str, Any]] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        configs.append(json.loads(request.content)["generationConfig"])
        content = {"role": "model", "parts": [{"text": "plain"}]}
        return httpx2.Response(200, json={"candidates": [{"content": content, "finishReason": "STOP"}]})

    client = genai.Client(
        api_key="test",
        http_options={"httpx_async_client": httpx2.AsyncClient(transport=httpx2.MockTransport(reply))},
    )
    model = GoogleModel("gemini-helium", provider=GoogleProvider(client=client))

    # The transport above is a mock, so nothing here can reach the network.
    with override_allow_model_requests(True), pytest.raises(UnexpectedModelBehavior):
        await build().run("Plan a lesson", model=model, deps=AgentDeps(teacher_id="t", run_id="r"))

    assert configs
    for config in configs:
        assert config["thinkingConfig"]["thinking_level"] == "HIGH"


def test_planner_effort_setting_reaches_the_planner(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "ailine_runtime.shared.config.get_settings",
        lambda: Settings(_env_file=None, planner_effort="low"),
    )
    reset_planner_agent()
    try:
        settings = get_planner_agent().model_settings
        assert isinstance(settings, dict)
        assert settings["thinking"] == "low"
    finally:
        reset_planner_agent()
