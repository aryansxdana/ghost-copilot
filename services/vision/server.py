"""
services/vision/server.py
MOD-10: Vision service — FastAPI wrapper for the multimodal LLM (IC-05).

Endpoint: POST /analyze
  Request:  { "image_b64": "<base64-PNG>", "task": "extract_code | describe_problem" }
  Response: { "extracted_code": "...", "problem_description": "...",
              "language": "...", "errors_detected": [...] }

The service forwards the image to the vLLM multimodal endpoint (port 8001)
using the OpenAI vision message format and parses the structured JSON response.

AC5: If vLLM is unavailable, the service returns a degraded (null-field)
response rather than raising an HTTP error — the orchestrator can continue
without vision context.

Privacy: all processing is localhost-only; no image data ever leaves the machine.
"""

from __future__ import annotations

import json
import logging
import os
import re

import httpx
import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel

logger = logging.getLogger("vision-service")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

# ── Config ────────────────────────────────────────────────────────────────────
VLLM_URL: str = os.getenv("VLLM_URL", "http://localhost:8001/v1/chat/completions")
VISION_MODEL: str = os.getenv("VISION_MODEL", "qwen2-vl-7b")
VISION_PORT: int = int(os.getenv("VISION_PORT", "9001"))
REQUEST_TIMEOUT: float = 15.0

# ── Prompt templates ──────────────────────────────────────────────────────────
_PROMPTS: dict[str, str] = {
    "extract_code": (
        "Look at this screenshot carefully. Extract the following information:\n"
        "1. The complete code visible in any editor, IDE, or code block\n"
        "2. The problem description or task title (e.g. LeetCode problem text)\n"
        "3. The programming language being used\n"
        "4. Any visible error messages, test failures, or console output\n\n"
        "Respond ONLY with valid JSON in this exact format — no other text:\n"
        '{"extracted_code": "...", "problem_description": "...", '
        '"language": "...", "errors_detected": [...]}\n'
        "Use null for any field that is not visible in the screenshot."
    ),
    "describe_problem": (
        "Describe the coding problem shown in this screenshot in 2 concise sentences. "
        "Focus on what the candidate is being asked to implement or solve."
    ),
}

_EMPTY_RESPONSE: dict = {
    "extracted_code": None,
    "problem_description": None,
    "language": None,
    "errors_detected": [],
}

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(title="GhostCopilot Vision Service", version="1.0.0")


class AnalyzeRequest(BaseModel):
    image_b64: str
    task: str = "extract_code"


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "ghostcopilot-vision", "model": VISION_MODEL}


@app.post("/analyze")
async def analyze(req: AnalyzeRequest) -> dict:
    """
    IC-05: Analyze a base64-encoded screenshot with the multimodal LLM.

    Returns structured JSON with extracted code, problem description, language,
    and any detected errors. All null fields are returned rather than omitted
    so the orchestrator can safely access any key without KeyError.
    """
    prompt = _PROMPTS.get(req.task, _PROMPTS["extract_code"])

    payload = {
        "model": VISION_MODEL,
        "max_tokens": 512,
        "temperature": 0.1,   # Low temp for structured extraction
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{req.image_b64}",
                            "detail": "high",
                        },
                    },
                    {"type": "text", "text": prompt},
                ],
            }
        ],
    }

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await client.post(VLLM_URL, json=payload)
            response.raise_for_status()
            data = response.json()

        raw_text: str = data["choices"][0]["message"]["content"]
        logger.debug("Vision model raw output: %r", raw_text[:200])

        if req.task == "describe_problem":
            return {**_EMPTY_RESPONSE, "problem_description": raw_text.strip()}

        # Parse JSON from model output — model may wrap it in markdown code fences
        return _parse_json_response(raw_text)

    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        # AC5: vLLM unavailable → return degraded response, don't raise
        logger.warning("Vision model unavailable (vLLM not reachable): %s", exc)
        return {**_EMPTY_RESPONSE, "error": "vision_model_unavailable"}

    except httpx.HTTPStatusError as exc:
        logger.warning("vLLM returned HTTP %d: %s", exc.response.status_code, exc)
        return {**_EMPTY_RESPONSE, "error": f"vllm_http_{exc.response.status_code}"}

    except Exception as exc:
        logger.error("Vision analyze error: %s", exc)
        return {**_EMPTY_RESPONSE, "error": str(exc)}


def _parse_json_response(text: str) -> dict:
    """
    Extract a JSON object from the model's response text.
    Handles markdown code fences, leading/trailing prose, etc.
    Falls back to returning the raw text as problem_description.
    """
    # Strip markdown code fences if present
    text = re.sub(r"```(?:json)?\s*", "", text).strip().rstrip("`").strip()

    # Try the whole string first
    try:
        obj = json.loads(text)
        return _normalise(obj)
    except json.JSONDecodeError:
        pass

    # Find the first {...} block
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            obj = json.loads(match.group())
            return _normalise(obj)
        except json.JSONDecodeError:
            pass

    # Complete parse failure — return text as problem_description
    logger.warning("Could not parse JSON from vision model output; returning raw text")
    return {**_EMPTY_RESPONSE, "problem_description": text[:500]}


def _normalise(obj: dict) -> dict:
    """Ensure all required keys exist with correct types."""
    return {
        "extracted_code":      obj.get("extracted_code"),
        "problem_description": obj.get("problem_description"),
        "language":            obj.get("language"),
        "errors_detected":     obj.get("errors_detected") or [],
    }


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    uvicorn.run("server:app", host="0.0.0.0", port=VISION_PORT, log_level="info")
