"""Factory: Settings -> Pydantic AI Model instances per tier."""

from __future__ import annotations

from typing import Any

from pydantic_ai.models import Model


def build_pydantic_ai_models(settings: Any) -> dict[str, Model | None]:
    """Build tier-mapped Pydantic AI models from Settings.

    For MVP, all tiers map to the same provider/model.
    Post-MVP: configure per-tier models in Settings.
    """
    provider = settings.llm.provider
    model_name = settings.llm.model
    api_key = settings.llm.api_key or _resolve_key(settings, provider)

    primary = _build_model(provider, model_name, api_key)

    return {
        "cheap": primary,
        "middle": primary,
        "primary": primary,
    }


def _build_model(provider: str, model: str, api_key: str) -> Model | None:
    """Build a Pydantic AI Model from provider/model/key."""
    if not api_key and provider != "fake":
        return None

    if provider == "anthropic":
        from pydantic_ai.models.anthropic import AnthropicModel
        from pydantic_ai.providers.anthropic import AnthropicProvider

        return AnthropicModel(model, provider=AnthropicProvider(api_key=api_key))

    if provider == "openai":
        from pydantic_ai.models.openai import OpenAIResponsesModel
        from pydantic_ai.providers.openai import OpenAIProvider

        return OpenAIResponsesModel(model, provider=OpenAIProvider(api_key=api_key))

    if provider == "openrouter":
        from pydantic_ai.models.openrouter import OpenRouterModel
        from pydantic_ai.providers.openrouter import OpenRouterProvider

        return OpenRouterModel(model, provider=OpenRouterProvider(api_key=api_key))

    if provider == "gemini":
        from pydantic_ai.models.google import GoogleModel
        from pydantic_ai.providers.google import GoogleProvider

        return GoogleModel(model, provider=GoogleProvider(api_key=api_key))

    return None


def _resolve_key(settings: Any, provider: str) -> str:
    """Resolve API key from top-level settings.

    Delegates to the shared container utility to avoid duplication.
    """
    from ailine_runtime.shared.container_adapters import resolve_api_key

    result: str = resolve_api_key(settings, provider)
    return result
