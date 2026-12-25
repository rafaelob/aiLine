"""Tests for the Settings -> Pydantic AI model factory."""

from __future__ import annotations

import pytest

from ailine_agents.model_selection.providers import _build_model


@pytest.mark.parametrize(
    ("provider", "model", "system", "host"),
    [
        ("anthropic", "claude-sonnet-5-6", "anthropic", "api.anthropic.com"),
        ("openai", "gpt-5.2", "openai", "api.openai.com"),
        ("openrouter", "openai/gpt-5.2", "openrouter", "openrouter.ai"),
        ("gemini", "gemini-3-flash-preview", "google", "googleapis.com"),
    ],
)
def test_build_model_for_each_provider(provider: str, model: str, system: str, host: str) -> None:
    built = _build_model(provider, model, "test-key")
    assert built is not None
    assert built.model_name == model
    assert built.system == system
    assert host in str(built.base_url)


def test_openai_uses_the_responses_api() -> None:
    from pydantic_ai.models.openai import OpenAIResponsesModel

    assert isinstance(_build_model("openai", "gpt-5.2", "k"), OpenAIResponsesModel)


def test_build_model_without_key_returns_none() -> None:
    assert _build_model("anthropic", "claude-sonnet-5-6", "") is None
