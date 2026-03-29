"""
services/orchestrator/vision_client.py
MOD-10: HTTP client for the vision service (IC-05).

Provides:
  analyze_screen(image_b64)   → dict  (IC-05 response)
  format_vision_context(dict) → str   (for LLM prompt injection)

AC5: If the vision service is down, analyze_screen() returns a degraded
response with null fields and logs a warning — no exception propagates.
"""

from __future__ import annotations

import logging

import httpx

logger = logging.getLogger("vision_client")

# IC-05: vision service URL
_VISION_URL = "http://localhost:9001/analyze"
_REQUEST_TIMEOUT = 10.0

# Empty/degraded response shape — always safe to .get() any key
_DEGRADED_RESPONSE: dict = {
    "extracted_code": None,
    "problem_description": None,
    "language": None,
    "errors_detected": [],
}


async def analyze_screen(image_b64: str, task: str = "extract_code") -> dict:
    """
    IC-05: POST a base64-encoded PNG to the vision service.

    Returns the structured analysis dict, or a degraded (all-null) dict
    if the service is unavailable (AC5 graceful degradation).
    """
    if not image_b64:
        return {**_DEGRADED_RESPONSE}

    try:
        async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT) as client:
            resp = await client.post(
                _VISION_URL,
                json={"image_b64": image_b64, "task": task},
            )
            resp.raise_for_status()
            return resp.json()

    except (httpx.ConnectError, httpx.ConnectTimeout):
        # AC5: service not running — log once, return graceful degradation
        logger.warning(
            "Vision service unavailable at %s — continuing without vision context",
            _VISION_URL,
        )
        return {**_DEGRADED_RESPONSE, "error": "VISION_UNAVAILABLE"}

    except httpx.HTTPStatusError as exc:
        logger.warning(
            "Vision service HTTP error %d — continuing without vision context",
            exc.response.status_code,
        )
        return {**_DEGRADED_RESPONSE, "error": f"HTTP_{exc.response.status_code}"}

    except Exception as exc:
        logger.error("Unexpected vision client error: %s", exc)
        return {**_DEGRADED_RESPONSE, "error": str(exc)}


def format_vision_context(vision_result: dict) -> str:
    """
    Format IC-05 response into a compact string for LLM prompt injection.

    Returns an empty string if no useful information is present so the
    caller can skip adding an empty section to the prompt.
    """
    parts: list[str] = []

    problem = vision_result.get("problem_description")
    if problem:
        parts.append(f"PROBLEM STATEMENT: {problem.strip()}")

    language = vision_result.get("language")
    if language:
        parts.append(f"LANGUAGE: {language}")

    code = vision_result.get("extracted_code")
    if code:
        lang_tag = language or ""
        parts.append(f"CANDIDATE'S CURRENT CODE:\n```{lang_tag}\n{code.strip()}\n```")

    errors = vision_result.get("errors_detected") or []
    if errors:
        parts.append("ERRORS VISIBLE: " + ", ".join(str(e) for e in errors))

    return "\n\n".join(parts)


def is_vision_available(vision_result: dict) -> bool:
    """
    Return True if the vision result contains any useful (non-null) data.
    Used by the pipeline to decide whether to prepend vision context.
    """
    return any(
        vision_result.get(k)
        for k in ("extracted_code", "problem_description", "errors_detected")
    )
