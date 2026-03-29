"""
services/orchestrator/llm_client.py
MOD-08: HTTP streaming client for vLLM (IC-03).

Sends a chat completion request to the OpenAI-compatible vLLM endpoint
and yields tokens as they arrive via Server-Sent Events (SSE).
"""

from __future__ import annotations

import json
import logging
from typing import AsyncGenerator

import httpx

from config import LLM_URL, LLM_MODEL, OPENAI_API_KEY

logger = logging.getLogger(__name__)

# IC-03: default generation parameters
_DEFAULT_MAX_TOKENS = 512
_DEFAULT_TEMPERATURE = 0.3
_REQUEST_TIMEOUT = 30.0


async def stream_completion(
    messages: list[dict],
    max_tokens: int = _DEFAULT_MAX_TOKENS,
    temperature: float = _DEFAULT_TEMPERATURE,
) -> AsyncGenerator[str, None]:
    """
    Stream chat completion tokens from vLLM (IC-03).

    Yields each token string as it arrives.
    Falls back to cloud (OpenAI) if OPENAI_API_KEY is set and local vLLM
    is unavailable (GAP-04 BYOK support).

    Args:
        messages: OpenAI-format message list (system + user turns).
        max_tokens: Maximum tokens to generate.
        temperature: Sampling temperature.

    Yields:
        Individual token strings.
    """
    payload = {
        "model": LLM_MODEL,
        "stream": True,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": messages,
    }

    try:
        async for token in _stream_from_url(LLM_URL, payload, headers={}):
            yield token
        return
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        logger.warning("Local vLLM unavailable (%s); checking cloud fallback", exc)

    # GAP-04: BYOK cloud fallback
    if OPENAI_API_KEY:
        cloud_url = "https://api.openai.com/v1/chat/completions"
        cloud_payload = {**payload, "model": "gpt-4o-mini"}
        headers = {"Authorization": f"Bearer {OPENAI_API_KEY}"}
        logger.info("Using OpenAI cloud fallback")
        async for token in _stream_from_url(cloud_url, cloud_payload, headers=headers):
            yield token
    else:
        logger.error("Local vLLM down and no OPENAI_API_KEY set; cannot generate response")


async def _stream_from_url(
    url: str,
    payload: dict,
    headers: dict,
) -> AsyncGenerator[str, None]:
    """
    Core SSE streaming logic against any OpenAI-compatible endpoint.
    Raises httpx.ConnectError if the host is unreachable.
    """
    async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT) as client:
        async with client.stream("POST", url, json=payload, headers=headers) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                line = line.strip()
                if not line or not line.startswith("data: "):
                    continue
                data_str = line[6:]  # strip "data: "
                if data_str == "[DONE]":
                    break
                try:
                    data = json.loads(data_str)
                    token = data["choices"][0]["delta"].get("content", "")
                    if token:
                        yield token
                except (json.JSONDecodeError, KeyError, IndexError):
                    continue
