"""How much the agents ask the model to reason, whichever provider serves it."""

from __future__ import annotations

from typing import cast

from pydantic_ai.settings import ModelSettings, ThinkingEffort


def reasoning_settings(effort: ThinkingEffort = "medium") -> ModelSettings:
    """Always send the level: the providers' defaults change between generations.

    ``thinking`` is Pydantic AI's cross-provider setting (Claude receives it as
    ``output_config.effort``). Gemini runs at ``high``; only Google's model class
    reads its key.
    """
    return cast(
        ModelSettings,
        {"thinking": effort, "google_thinking_config": {"thinking_level": "HIGH"}},
    )
