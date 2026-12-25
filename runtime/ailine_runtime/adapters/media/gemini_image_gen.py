"""Gemini image generation adapter.

Provides AI-generated educational illustrations using Google's Nano Banana
model via the google-genai SDK.  The synchronous ``interactions.create`` call
is offloaded to a thread so the event loop is never blocked.
"""

from __future__ import annotations

import asyncio
import base64
from typing import TYPE_CHECKING

from ...shared.observability import get_logger

if TYPE_CHECKING:
    from google.genai import Client

_log = get_logger("ailine.adapters.media.image_gen")

# Educational prompt templates for consistent, high-quality output.
STYLE_TEMPLATES: dict[str, str] = {
    "educational_illustration": (
        "A clear, colorful educational illustration showing {prompt}. "
        "Clean vector style, suitable for students, with labeled elements. "
        "High quality, professional."
    ),
    "infographic": (
        "A professional infographic about {prompt}. Clean layout with icons, "
        "data visualization, and clear typography. Educational and accessible."
    ),
    "diagram": (
        "A precise educational diagram of {prompt}. Clean lines, labeled "
        "components, arrows showing relationships. Suitable for textbook."
    ),
    "cartoon": (
        "A friendly, engaging cartoon illustration of {prompt}. Warm colors, "
        "inclusive characters, suitable for young learners."
    ),
    "photo_realistic": (
        "A high-quality photorealistic image of {prompt}. "
        "4K HDR, professional photography."
    ),
}

_IMAGE_MODEL = "gemini-nano-banana-3"
_VALID_ASPECT_RATIOS = {"1:1", "3:4", "4:3", "9:16", "16:9"}
_VALID_SIZES = {"1K", "2K"}


class GeminiImageGenerator:
    """Generate educational images using Google's Gemini image model.

    Satisfies the ``ImageGenerator`` protocol from ``domain.ports.media``.

    Parameters
    ----------
    api_key:
        Google API key.  When empty the SDK falls back to the
        ``GOOGLE_API_KEY`` env var or application-default credentials.
    """

    def __init__(self, *, api_key: str = "") -> None:
        from google import genai

        # The SDK defaults to v1; keep the API version these models are used on.
        self._client: Client = genai.Client(
            api_key=api_key or None, http_options={"api_version": "v1beta"}
        )

    async def generate(
        self,
        prompt: str,
        *,
        aspect_ratio: str = "16:9",
        style: str = "educational_illustration",
        size: str = "1K",
    ) -> bytes:
        """Generate an image from *prompt* and return raw PNG bytes.

        The synchronous ``interactions.create`` SDK method is executed in a
        separate thread via ``asyncio.to_thread`` to avoid blocking.

        Raises
        ------
        ValueError
            If *aspect_ratio* or *size* are not supported values.
        RuntimeError
            If the API returns no image.
        """
        if aspect_ratio not in _VALID_ASPECT_RATIOS:
            raise ValueError(
                f"Invalid aspect_ratio '{aspect_ratio}'. "
                f"Must be one of {sorted(_VALID_ASPECT_RATIOS)}."
            )
        if size not in _VALID_SIZES:
            raise ValueError(
                f"Invalid size '{size}'. Must be one of {sorted(_VALID_SIZES)}."
            )

        template = STYLE_TEMPLATES.get(
            style, STYLE_TEMPLATES["educational_illustration"]
        )
        full_prompt = template.format(prompt=prompt)

        _log.info(
            "image_gen.request",
            style=style,
            aspect_ratio=aspect_ratio,
            size=size,
            prompt_preview=prompt[:80],
        )

        image_bytes = await asyncio.to_thread(
            self._sync_generate, full_prompt, aspect_ratio, size
        )

        _log.info("image_gen.success", byte_length=len(image_bytes))
        return image_bytes

    # -- private sync helper (runs in thread) ---------------------------------

    def _sync_generate(self, full_prompt: str, aspect_ratio: str, size: str) -> bytes:
        interaction = self._client.interactions.create(
            model=_IMAGE_MODEL,
            input=full_prompt,
            store=False,
            response_format={
                "type": "image",
                "mime_type": "image/png",
                "aspect_ratio": aspect_ratio,
                "image_size": size,
            },
        )
        # The SDK types this as "interaction or stream"; only the first has an image.
        image = getattr(interaction, "output_image", None)
        if image is None or not image.data:
            raise RuntimeError("Gemini returned no image")
        return base64.b64decode(image.data)
