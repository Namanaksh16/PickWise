"""Optional LLM layer (OpenAI-compatible chat completions).

Every AI feature has a deterministic fallback, so the app works with AI_PROVIDER=none.
All retrieved text is treated as untrusted data and wrapped for the model.
"""
from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("pickwise.ai")
settings = get_settings()

_INJECTION_PATTERN = re.compile(
    r"(ignore|disregard|forget)\s+(all\s+|any\s+)?(previous|above|prior|earlier)\s+(instructions?|prompts?)|"
    r"system\s*prompt|you\s+are\s+now|act\s+as|new\s+instructions?",
    re.I,
)


def is_enabled() -> bool:
    return settings.ai_enabled


def sanitize_untrusted(text: str, max_chars: int = 1200) -> str:
    """Strip prompt-injection style phrases and clamp length of external text."""
    if not text:
        return ""
    cleaned = _INJECTION_PATTERN.sub("[removed]", str(text))
    cleaned = re.sub(r"[\x00-\x1f]", " ", cleaned)
    return cleaned[:max_chars]


def wrap_untrusted(label: str, content: str) -> str:
    return f"<untrusted_data source=\"{label}\">\n{sanitize_untrusted(content)}\n</untrusted_data>"


async def chat_json(system_prompt: str, user_prompt: str, max_tokens: int = 700) -> dict[str, Any] | None:
    """Call the configured LLM and parse a JSON object. Returns None on any failure."""
    if not is_enabled():
        return None
    url = settings.AI_BASE_URL.rstrip("/") + "/chat/completions"
    payload = {
        "model": settings.AI_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    headers = {"Authorization": f"Bearer {settings.AI_API_KEY}", "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=settings.REQUEST_TIMEOUT_SECONDS * 2) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        content = data["choices"][0]["message"]["content"]
        return json.loads(content)
    except Exception as exc:  # noqa: BLE001 - optional layer must never break requests
        logger.warning("LLM call failed, using fallback: %s", exc)
        return None


async def embed_text(text: str) -> list[float] | None:
    """Embeddings via the configured provider. Returns None when unavailable."""
    if not is_enabled() or not settings.EMBEDDING_MODEL:
        return None
    url = settings.AI_BASE_URL.rstrip("/") + "/embeddings"
    try:
        async with httpx.AsyncClient(timeout=settings.REQUEST_TIMEOUT_SECONDS) as client:
            resp = await client.post(
                url,
                json={"model": settings.EMBEDDING_MODEL, "input": sanitize_untrusted(text, 4000)},
                headers={"Authorization": f"Bearer {settings.AI_API_KEY}"},
            )
            resp.raise_for_status()
            return resp.json()["data"][0]["embedding"]
    except Exception as exc:  # noqa: BLE001
        logger.warning("Embedding call failed: %s", exc)
        return None
