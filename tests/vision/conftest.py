"""
tests/vision/conftest.py
MOD-10: Shared fixtures for vision service tests.

Generates a sample coding screenshot programmatically using Pillow
so tests work without requiring a real screenshot.
"""

from __future__ import annotations

import base64
import io
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

FIXTURE_DIR = Path(__file__).parent.parent / "fixtures"
FIXTURE_PATH = FIXTURE_DIR / "sample_coding_screen.png"


def _generate_coding_screenshot() -> bytes:
    """
    Generate a simple synthetic 'coding screen' PNG for testing.
    Contains a visible problem title and a Python function.
    Uses PIL default font — no system fonts required.
    """
    W, H = 800, 500
    img = Image.new("RGB", (W, H), color=(30, 30, 30))      # Dark background
    draw = ImageDraw.Draw(img)

    # Title bar
    draw.rectangle([0, 0, W, 40], fill=(50, 50, 50))
    draw.text((10, 10), "1. Two Sum — LeetCode", fill=(220, 220, 220))

    # Problem description
    draw.text((10, 55), "Given an array of integers nums and an integer target,", fill=(200, 200, 200))
    draw.text((10, 75), "return indices of two numbers that add up to target.", fill=(200, 200, 200))

    # Code area
    code_lines = [
        "class Solution:",
        "    def twoSum(self, nums: List[int], target: int) -> List[int]:",
        "        seen = {}",
        "        for i, num in enumerate(nums):",
        "            complement = target - num",
        "            if complement in seen:",
        "                return [seen[complement], i]",
        "            seen[num] = i",
        "        return []",
    ]
    y = 120
    for line in code_lines:
        draw.text((20, y), line, fill=(180, 210, 255))
        y += 22

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture(scope="session")
def sample_coding_png_b64() -> str:
    """Returns base64-encoded PNG of a synthetic coding screen."""
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    if not FIXTURE_PATH.exists():
        png_bytes = _generate_coding_screenshot()
        FIXTURE_PATH.write_bytes(png_bytes)
    return base64.b64encode(FIXTURE_PATH.read_bytes()).decode()
