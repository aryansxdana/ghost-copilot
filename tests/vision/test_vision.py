"""
tests/vision/test_vision.py
MOD-10: Acceptance criteria tests for the Vision Service.

AC1: captureScreenRegion() returns a valid base64 PNG (Electron — tested via IPC, not here)
AC2: /analyze responds with valid JSON in < 10 seconds.
AC3: Given a coding screenshot, extracted_code or problem_description is non-null.
AC4: Periodic capture doesn't leak memory (tested structurally — no setInterval running after stop)
AC5: Vision service down → vision_client returns degraded response, orchestrator continues.

Run unit tests (no external services):
    cd services/orchestrator
    pytest ../../tests/vision/test_vision.py -v -m "not integration"

Run all tests (requires vision service at :9001):
    pytest ../../tests/vision/test_vision.py -v
"""

from __future__ import annotations

import asyncio
import base64
import io
import os
import sys
import time

import pytest

# ── Path setup ────────────────────────────────────────────────────────────────
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../services/orchestrator"))


# ── Unit tests — vision_client.py (no network required) ──────────────────────

class TestVisionClient:

    @pytest.mark.asyncio
    async def test_ac5_degraded_response_when_service_down(self):
        """AC5: analyze_screen returns null-field dict when vision service is unreachable."""
        from vision_client import analyze_screen

        # Port 19999 — nothing should be listening here
        import vision_client as vc
        original_url = vc._VISION_URL
        vc._VISION_URL = "http://localhost:19999/analyze"

        try:
            result = await analyze_screen("fakeb64data")
        finally:
            vc._VISION_URL = original_url

        assert isinstance(result, dict)
        # All data fields must be present (even if null)
        assert "extracted_code" in result
        assert "problem_description" in result
        assert "errors_detected" in result
        # Must not raise — graceful degradation
        assert result.get("error") == "VISION_UNAVAILABLE"

    def test_format_vision_context_empty(self):
        """format_vision_context with all-null result returns empty string."""
        from vision_client import format_vision_context

        result = format_vision_context({
            "extracted_code": None,
            "problem_description": None,
            "language": None,
            "errors_detected": [],
        })
        assert result == ""

    def test_format_vision_context_with_code(self):
        """format_vision_context includes code block and language."""
        from vision_client import format_vision_context

        result = format_vision_context({
            "extracted_code": "def twoSum(nums, target):\n    pass",
            "problem_description": "Two Sum problem",
            "language": "python",
            "errors_detected": [],
        })
        assert "CANDIDATE'S CURRENT CODE" in result
        assert "```python" in result
        assert "twoSum" in result
        assert "PROBLEM STATEMENT" in result

    def test_format_vision_context_with_errors(self):
        """format_vision_context includes error list."""
        from vision_client import format_vision_context

        result = format_vision_context({
            "extracted_code": None,
            "problem_description": None,
            "language": None,
            "errors_detected": ["NameError: name 'x' is not defined"],
        })
        assert "ERRORS VISIBLE" in result
        assert "NameError" in result

    def test_is_vision_available_true(self):
        """is_vision_available returns True when any data field is set."""
        from vision_client import is_vision_available

        assert is_vision_available({"extracted_code": "print('hi')", "errors_detected": []})
        assert is_vision_available({"problem_description": "Some problem", "errors_detected": []})
        assert is_vision_available({"errors_detected": ["SyntaxError"]})

    def test_is_vision_available_false(self):
        """is_vision_available returns False for degraded (all-null) response."""
        from vision_client import is_vision_available

        assert not is_vision_available({
            "extracted_code": None,
            "problem_description": None,
            "errors_detected": [],
        })


class TestVisionServerParsing:
    """Unit tests for the JSON parsing logic in server.py (no HTTP required)."""

    def test_parse_clean_json(self):
        """_parse_json_response handles clean JSON output."""
        # Import the parsing function directly
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../services/vision"))
        from server import _parse_json_response

        raw = '{"extracted_code": "def foo(): pass", "problem_description": "Foo problem", "language": "python", "errors_detected": []}'
        result = _parse_json_response(raw)
        assert result["extracted_code"] == "def foo(): pass"
        assert result["language"] == "python"

    def test_parse_json_with_markdown_fences(self):
        """_parse_json_response strips markdown code fences."""
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../services/vision"))
        from server import _parse_json_response

        raw = '```json\n{"extracted_code": "x = 1", "problem_description": null, "language": "python", "errors_detected": []}\n```'
        result = _parse_json_response(raw)
        assert result["extracted_code"] == "x = 1"

    def test_parse_json_embedded_in_prose(self):
        """_parse_json_response finds JSON buried in prose text."""
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../services/vision"))
        from server import _parse_json_response

        raw = 'Here is the extracted information: {"extracted_code": "pass", "problem_description": "Test", "language": null, "errors_detected": []} Hope that helps!'
        result = _parse_json_response(raw)
        assert result["problem_description"] == "Test"

    def test_parse_json_complete_failure_returns_fallback(self):
        """_parse_json_response returns fallback when JSON is unparseable."""
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../services/vision"))
        from server import _parse_json_response

        result = _parse_json_response("Sorry, I could not extract anything useful.")
        assert result["extracted_code"] is None
        assert "could not extract" in (result.get("problem_description") or "")


# ── Integration tests (require vision service running at :9001) ───────────────

@pytest.mark.integration
@pytest.mark.asyncio
async def test_ac2_analyze_returns_valid_json(sample_coding_png_b64):
    """AC2: /analyze responds with valid JSON in < 10 seconds."""
    import httpx

    start = time.monotonic()
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.post("http://localhost:9001/analyze", json={
            "image_b64": sample_coding_png_b64,
            "task": "extract_code",
        })
    elapsed = time.monotonic() - start

    assert resp.status_code == 200
    body = resp.json()

    assert "extracted_code" in body
    assert "problem_description" in body
    assert "language" in body
    assert "errors_detected" in body
    assert isinstance(body["errors_detected"], list)
    assert elapsed < 10.0, f"Vision response took {elapsed:.1f}s — exceeds 10s limit"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_ac3_extracted_code_or_description_non_null(sample_coding_png_b64):
    """AC3: Given a coding screenshot, at least one of extracted_code or problem_description is non-null."""
    import httpx

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post("http://localhost:9001/analyze", json={
            "image_b64": sample_coding_png_b64,
            "task": "extract_code",
        })

    body = resp.json()
    has_code = bool(body.get("extracted_code"))
    has_desc = bool(body.get("problem_description"))

    assert has_code or has_desc, (
        f"Expected at least extracted_code or problem_description to be non-null; "
        f"got: {body}"
    )

    if has_code:
        # Extracted code should look code-like (has some Python keywords or symbols)
        code = body["extracted_code"]
        code_indicators = ["def ", "return", "for ", "if ", "class ", "=", ":"]
        assert any(ind in code for ind in code_indicators), (
            f"Extracted code does not look like Python: {code[:100]}"
        )


@pytest.mark.integration
def test_health_endpoint():
    """Vision service /health returns 200."""
    import httpx
    resp = httpx.get("http://localhost:9001/health", timeout=5.0)
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
