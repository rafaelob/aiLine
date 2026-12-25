"""The setup wizard writes the same default models that Settings uses."""

from __future__ import annotations

import pytest

from ailine_runtime.api.routers.setup_schemas import SetupConfig
from ailine_runtime.api.routers.setup_service import AGENT_MODELS
from ailine_runtime.shared.config import Settings


@pytest.mark.parametrize(
    ("agent", "field"),
    [
        ("planner", "planner_model"),
        ("executor", "executor_model"),
        ("qg", "qg_model"),
        ("tutor", "tutor_model"),
    ],
)
def test_wizard_defaults_match_settings(agent: str, field: str) -> None:
    expected = Settings.model_fields[field].default
    assert SetupConfig.model_fields[field].default == expected
    assert AGENT_MODELS[agent]["default"] == expected
