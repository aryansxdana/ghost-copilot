# tests/fixtures/

This directory holds test fixtures for GhostCopilot tests.

## sample_coding_screen.png

A synthetic screenshot of a LeetCode-style coding problem with Python code.
Generated automatically on first test run by `tests/vision/conftest.py` using Pillow.

To generate manually:
    python tests/fixtures/generate_fixtures.py

## Usage

```python
# In pytest (see tests/vision/conftest.py):
def test_something(sample_coding_png_b64):
    # sample_coding_png_b64 is the base64-encoded PNG, ready for /analyze
    ...
```
