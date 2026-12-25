"""Tests for the SkillCrafter agent builder."""

from __future__ import annotations

from pydantic_ai.models import Model

from ailine_agents.agents.skill_crafter import build_skill_crafter_agent


def test_default_model_name() -> None:
    agent = build_skill_crafter_agent()
    assert isinstance(agent.model, Model)
    assert agent.model.model_name == "claude-sonnet-5-6"
