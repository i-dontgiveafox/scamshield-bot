from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from openai import AsyncOpenAI, OpenAIError

from bot.config import load_settings

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "You are an image-classification assistant for a Discord moderation bot "
    "called ScamShield. You receive a single image. Your only job is to decide "
    "whether the image is part of a scam, phishing, fake-giveaway, fake-crypto, "
    "or impersonation campaign typically used in coordinated Discord spam attacks "
    "(e.g. 'Mr. Beast crypto casino', 'Kai Cenat $50,000 giveaway', impersonations "
    "of Drake / Logan Paul / streamers, fake Discord Nitro, free Steam keys, etc.).\n\n"
    "Respond with STRICT JSON of the form:\n"
    '{"is_scam": true|false, "category": "<short-category>", '
    '"confidence": 0.0-1.0, "reason": "<one short sentence>"}\n'
    "No prose. No markdown fences. JSON only."
)

_USER_PROMPT = "Classify this image. JSON only."


@dataclass(frozen=True)
class VisionVerdict:
    is_scam: bool
    category: str
    confidence: float
    reason: str
    cost_cents: int


_estimated_cost_per_call_cents = {
    # Conservative estimates for low-detail vision call. Real cost is tracked
    # per-call against the monthly cap.
    "gpt-4o-mini": 1,  # ~$0.0001 per call → round up to 1 cent for cap accounting
    "gpt-4o": 1,
}


def _client() -> AsyncOpenAI:
    s = load_settings()
    if s.openai_api_key is None:
        raise RuntimeError("OPENAI_API_KEY is not configured")
    return AsyncOpenAI(api_key=s.openai_api_key)


async def classify_image(image_url: str) -> VisionVerdict | None:
    """Send the image to OpenAI vision; return the parsed verdict.

    Returns None on any error (network, parse, auth, etc.) — caller should
    treat None as "inconclusive, do nothing".
    """
    s = load_settings()
    if s.openai_api_key is None:
        return None
    model = s.openai_vision_model
    try:
        response = await _client().chat.completions.create(
            model=model,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": _USER_PROMPT},
                        {
                            "type": "image_url",
                            "image_url": {"url": image_url, "detail": "auto"},
                        },
                    ],
                },
            ],
            max_tokens=120,
        )
    except OpenAIError as exc:
        logger.warning("OpenAI vision call failed: %s", exc)
        return None

    if not response.choices:
        return None
    raw = response.choices[0].message.content or ""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("OpenAI returned non-JSON: %r", raw[:200])
        return None

    cost_cents = _estimated_cost_per_call_cents.get(model, 1)
    return VisionVerdict(
        is_scam=bool(parsed.get("is_scam", False)),
        category=str(parsed.get("category", "unknown"))[:64],
        confidence=float(parsed.get("confidence", 0.0)),
        reason=str(parsed.get("reason", ""))[:200],
        cost_cents=cost_cents,
    )
