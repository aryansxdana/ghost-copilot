"""
tests/websocket/conftest.py
MOD-09: pytest configuration for async WebSocket tests.
"""
import pytest

# Allow pytest-asyncio to auto-detect async test functions
pytest_plugins = ("pytest_asyncio",)
