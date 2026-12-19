"""Ollama helpers for summaries and sentiment interpretation."""

import json
from typing import Any

from app.core.logging import get_logger
from app.services.ollama_service import OllamaService

logger = get_logger(__name__)


async def ollama_status(service: OllamaService) -> str:
    return "ok" if await service.is_available() else "unavailable"


async def interpret_with_ollama(service: OllamaService, prompt: str) -> dict[str, Any]:
    """Ask Ollama for JSON. Return status instead of inventing model output."""

    if not await service.is_available():
        return {"status": "unavailable", "data": None, "error": "Ollama is not reachable"}
    try:
        raw = await service.generate(prompt)
    except Exception as exc:  # noqa: BLE001
        logger.warning("ollama_generate_failed", error=str(exc))
        return {"status": "unavailable", "data": None, "error": str(exc)}
    parsed = _extract_json(raw)
    if parsed is None:
        return {"status": "unparsed", "data": None, "error": "Ollama response was not valid JSON", "raw": raw[:1000]}
    return {"status": "ok", "data": parsed, "error": None}


def _extract_json(raw: str) -> dict[str, Any] | None:
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        payload = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None
