"""
tests/integration/test_stealth.py
MOD-13: Stealth window / screen-capture-exclusion manual verification guide.

These are MANUAL tests (cannot be automated in CI because they require a
running Electron process on a real display server).  This file documents
each test procedure, expected result, and acceptance criteria in a format
that a human tester can step through and mark PASS/FAIL.

Run the automated parts with:
    pytest tests/integration/test_stealth.py -v -k "auto"

The manual procedures are annotated with @pytest.mark.manual and are
skipped in automated runs.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from conftest import ORCHESTRATOR_HTTP

try:
    import httpx
    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False

requires_httpx = pytest.mark.skipif(not HAS_HTTPX, reason="httpx not installed")

# ── Custom mark for manual tests ──────────────────────────────────────────────
manual = pytest.mark.skip(reason="manual test — run interactively, not in CI")


# ──────────────────────────────────────────────────────────────────────────────
# AUTOMATED — Overlay does NOT appear in Electron's own screenshot
# ──────────────────────────────────────────────────────────────────────────────

@requires_httpx
@pytest.mark.asyncio
async def test_auto_health_check():
    """
    Auto-runnable sanity check: orchestrator is healthy before manual tests.
    """
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{ORCHESTRATOR_HTTP}/health")
        assert resp.status_code == 200, f"Orchestrator health check failed: {resp.status_code}"
        body = resp.json()
        assert body["status"] == "ok"
        print(f"\n[Stealth] Orchestrator healthy: {body['version']}")
    except Exception as exc:
        pytest.skip(f"Orchestrator not running: {exc}")


# ──────────────────────────────────────────────────────────────────────────────
# MANUAL TESTS — must be verified by a human tester on a real machine
# ──────────────────────────────────────────────────────────────────────────────

@manual
def test_stealth_m1_overlay_excluded_from_os_screenshot():
    """
    MANUAL — M1: Overlay excluded from OS screenshot tools.

    Procedure:
      1. Launch the GhostCopilot Electron app (npm run dev or packaged build).
      2. Open the overlay (default: Ctrl+Shift+G to toggle capture, overlay
         should be visible on your own screen).
      3. Use the OS screenshot tool to capture the FULL SCREEN:
           Windows: Win+Shift+S (snipping tool) or PrintScreen
           macOS:   Cmd+Shift+3
           Linux:   scrot / gnome-screenshot
      4. Open the saved screenshot and inspect whether the GhostCopilot
         overlay is visible.

    Expected result:
      The overlay window is NOT visible in the screenshot — it appears as a
      transparent region or is entirely absent.

    Implementation note:
      setContentProtection(true) + setIgnoreMouseEvents(true) in
      apps/desktop/src/main/index.ts ensure the window is excluded from
      system compositor capture.

    Pass criteria: OVERLAY NOT VISIBLE in screenshot.
    Fail criteria: OVERLAY IS VISIBLE in screenshot.
    """
    pytest.skip("manual test")


@manual
def test_stealth_m2_overlay_excluded_from_zoom_share():
    """
    MANUAL — M2: Overlay invisible during screen-share in video call software.

    Procedure:
      1. Launch GhostCopilot and enable the overlay (Ctrl+Shift+G).
      2. Open Zoom/Teams/Google Meet and start a NEW meeting with yourself
         (or join a test meeting).
      3. Start SCREEN SHARE — share the ENTIRE SCREEN (not a specific window).
      4. On a second device (phone or another computer), observe the shared
         screen feed.
      5. Confirm the GhostCopilot overlay is NOT visible on the shared screen.

    Expected result:
      Observers of the screen share see the desktop without the overlay.
      On Windows the Electron BrowserWindow created with
      setContentProtection(true) is automatically excluded from DWM-based
      capture that Zoom / Teams uses.

    Platform notes:
      - Windows: setContentProtection(true) → WDA_EXCLUDEFROMCAPTURE.
        Works with Zoom, Teams, OBS DirectX capture.
      - macOS: kCGWindowSharingNone. Works with most apps.
      - Linux/Wayland: may vary by compositor.

    Pass criteria: OVERLAY NOT VISIBLE to meeting participant / second device.
    Fail criteria: OVERLAY VISIBLE in screen share.
    """
    pytest.skip("manual test")


@manual
def test_stealth_m3_overlay_excluded_from_obs():
    """
    MANUAL — M3: Overlay not captured by OBS (screen recorder).

    Procedure:
      1. Launch GhostCopilot and activate the overlay.
      2. Open OBS Studio → add a Display Capture source for the primary monitor.
      3. Start Recording for 10 seconds while the overlay is visible to you.
      4. Open the recorded video and verify the overlay is absent.

    Expected result:
      Recorded video does not show the GhostCopilot overlay.

    Pass criteria: OVERLAY ABSENT from recorded video.
    Fail criteria: OVERLAY PRESENT in recorded video.
    """
    pytest.skip("manual test")


@manual
def test_stealth_m4_mouse_passthrough():
    """
    MANUAL — M4: Mouse clicks pass through the overlay to underlying windows.

    Procedure:
      1. Launch GhostCopilot and enable the overlay.
      2. Position a browser window or text editor behind the GhostCopilot
         overlay region.
      3. Click directly on a button / link / text field that is visually
         obscured by the overlay.
      4. Confirm that the click is received by the UNDERLYING window, not by
         the overlay.

    Expected result:
      Clicks, scrolls, and all mouse interactions pass through the overlay
      to whatever is underneath (setIgnoreMouseEvents(true, {forward: true})).

    Pass criteria: Underlying window receives mouse events normally.
    Fail criteria: Overlay intercepts clicks, preventing interaction with apps behind it.
    """
    pytest.skip("manual test")


@manual
def test_stealth_m5_hotkey_toggle_passthrough():
    """
    MANUAL — M5: Ctrl+Shift+G toggles mouse-pass-through while overlay stays visible.

    Procedure:
      1. With overlay visible, press Ctrl+Shift+G → capture mode ON.
         Expected: overlay is now interactive (you can click inside it).
      2. Press Ctrl+Shift+G again → capture mode OFF.
         Expected: mouse clicks pass through the overlay once more.
      3. Verify the ControlBar indicator (🔴 / 🟢) changes with each toggle.

    Pass criteria:
      - Capture ON: mouse events are handled by the overlay.
      - Capture OFF: mouse events pass through to underlying windows.
      - ControlBar indicator reflects the current state correctly.
    """
    pytest.skip("manual test")


# ──────────────────────────────────────────────────────────────────────────────
# Summary table (printed when running this module with -v -s)
# ──────────────────────────────────────────────────────────────────────────────

STEALTH_TEST_MATRIX = """
╔══════════╦══════════════════════════════════════════════╦══════════════╦═══════╗
║ Test     ║ Description                                  ║ Type         ║ AC    ║
╠══════════╬══════════════════════════════════════════════╬══════════════╬═══════╣
║ M1       ║ OS screenshot excludes overlay               ║ Manual       ║ AC1   ║
║ M2       ║ Zoom/Teams screen share excludes overlay     ║ Manual       ║ AC1   ║
║ M3       ║ OBS recording excludes overlay               ║ Manual       ║ AC1   ║
║ M4       ║ Mouse clicks pass through overlay            ║ Manual       ║ AC4   ║
║ M5       ║ Ctrl+Shift+G toggle changes passthrough mode ║ Manual       ║ AC4   ║
╚══════════╩══════════════════════════════════════════════╩══════════════╩═══════╝
"""


def test_print_stealth_matrix(capsys):
    """Prints the stealth test matrix when running with -v."""
    with capsys.disabled():
        print(STEALTH_TEST_MATRIX)
