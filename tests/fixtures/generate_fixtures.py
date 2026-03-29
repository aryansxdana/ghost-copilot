#!/usr/bin/env python3
"""
tests/fixtures/generate_fixtures.py
MOD-10 + MOD-13: Generates ALL test fixture files needed by the test suite.

Run once before running any test suite:
    python tests/fixtures/generate_fixtures.py

Requires:
    pip install Pillow numpy
"""

from __future__ import annotations

import struct
import sys
import wave
from pathlib import Path

# ---------------------------------------------------------------------------
# Pillow import (for the coding screenshot)
# ---------------------------------------------------------------------------
try:
    from PIL import Image, ImageDraw
except ImportError:
    print("Pillow not installed. Run: pip install Pillow")
    sys.exit(1)

# ---------------------------------------------------------------------------
# numpy import (for WAV synthesis)
# ---------------------------------------------------------------------------
try:
    import numpy as np
except ImportError:
    print("numpy not installed. Run: pip install numpy")
    sys.exit(1)

FIXTURE_DIR = Path(__file__).parent


# ── WAV helpers ──────────────────────────────────────────────────────────────

def _write_wav(path: Path, pcm_int16: "np.ndarray", sample_rate: int = 16000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "w") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sample_rate)
        f.writeframes(pcm_int16.astype(np.int16).tobytes())
    print(f"✓ Generated: {path}  ({path.stat().st_size:,} bytes)")


def generate_speech_wav(
    output_path: Path,
    duration_s: float = 5.0,
    freq: float = 440.0,
    sample_rate: int = 16000,
) -> None:
    """
    Synthesise a 5-second tone with amplitude-modulated envelope to mimic
    speech-like energy variation.  The Silero VAD should detect this as
    active speech (probability > 0.7) since it has sustained energy at a
    human-voice frequency.

    PCM16, 16 kHz, mono — exactly what IC-06 and IC-02 expect.
    """
    t = np.linspace(0, duration_s, int(sample_rate * duration_s), endpoint=False)
    # Slow 2 Hz amplitude modulation — imitates natural speech rhythm
    envelope = np.sin(2 * np.pi * 2.0 * t) * 0.4 + 0.6   # range [0.2, 1.0]
    signal = np.sin(2 * np.pi * freq * t) * envelope
    # Scale to full 16-bit range with small head-room
    pcm = (signal * 28000).astype(np.int16)
    _write_wav(output_path, pcm, sample_rate)


def generate_silence_speech_wav(
    output_path: Path,
    speech_s: float = 3.0,
    silence_s: float = 2.0,
    freq: float = 440.0,
    sample_rate: int = 16000,
) -> None:
    """
    3 s of speech followed by 2 s of silence.
    Used to validate that VAD fires an end-of-utterance event.
    """
    speech_samples = int(sample_rate * speech_s)
    silence_samples = int(sample_rate * silence_s)
    t = np.linspace(0, speech_s, speech_samples, endpoint=False)
    speech = (np.sin(2 * np.pi * freq * t) * 28000).astype(np.int16)
    silence = np.zeros(silence_samples, dtype=np.int16)
    _write_wav(output_path, np.concatenate([speech, silence]), sample_rate)


# ── Coding screenshot (MOD-10) ────────────────────────────────────────────────

def generate_coding_screen(output_path: Path) -> None:
    """Generate a synthetic coding screenshot with problem text and Python code."""
    W, H = 900, 560
    img = Image.new("RGB", (W, H), color=(30, 30, 30))
    draw = ImageDraw.Draw(img)

    # ── Title bar ──────────────────────────────────────────────
    draw.rectangle([0, 0, W, 44], fill=(45, 45, 48))
    draw.text((12, 12), "1. Two Sum  ●  Easy  —  LeetCode", fill=(204, 204, 204))

    # ── Problem description ────────────────────────────────────
    draw.text((12, 58),  "Given an array of integers nums and an integer target,",           fill=(200, 200, 200))
    draw.text((12, 78),  "return indices of the two numbers such that they add up to target.", fill=(200, 200, 200))
    draw.text((12, 100), "You may assume each input has exactly one solution.",               fill=(180, 180, 180))
    draw.text((12, 120), "Example: Input: nums = [2,7,11,15], target = 9  →  Output: [0,1]", fill=(160, 160, 160))

    # ── Divider ────────────────────────────────────────────────
    draw.line([(0, 145), (W, 145)], fill=(70, 70, 70), width=1)

    # ── Code area label ────────────────────────────────────────
    draw.text((12, 152), "Solution.py", fill=(130, 180, 130))

    # ── Code lines ────────────────────────────────────────────
    code_lines = [
        ("class Solution:",                                                       (86,  156, 214)),
        ("    def twoSum(self, nums: List[int], target: int) -> List[int]:",      (220, 220, 170)),
        ("        seen = {}  # num -> index",                                     (106, 153, 85)),
        ("        for i, num in enumerate(nums):",                                (220, 220, 170)),
        ("            complement = target - num",                                 (156, 220, 254)),
        ("            if complement in seen:",                                    (220, 220, 170)),
        ("                return [seen[complement], i]",                          (156, 220, 254)),
        ("            seen[num] = i",                                             (156, 220, 254)),
        ("        return []  # No solution found",                                (106, 153, 85)),
    ]
    y = 175
    for line_text, color in code_lines:
        draw.text((20, y), line_text, fill=color)
        y += 24

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(output_path), format="PNG")
    print(f"✓ Generated: {output_path}  ({output_path.stat().st_size:,} bytes)")


# ── Sample resume (MOD-13) ────────────────────────────────────────────────────

SAMPLE_RESUME = """\
ALEX JORDAN
alex.jordan@email.com  |  github.com/alexjordan  |  linkedin.com/in/alexjordan  |  (555) 867-5309

SUMMARY
Results-driven Software Engineer with 5+ years of experience designing and delivering high-performance
distributed systems, real-time data pipelines, and cloud-native microservices. Adept at full-stack
development, with deep expertise in Python, Go, and TypeScript. Passionate about developer tooling,
low-latency systems, and making complex technology accessible through elegant APIs.

TECHNICAL SKILLS
Languages:    Python (expert), Go, TypeScript, Rust, Java, C++
Frameworks:   FastAPI, React, gRPC, Node.js, Electron, SQLAlchemy
Databases:    PostgreSQL, SQLite, Redis, Elasticsearch, Chroma (vector)
Cloud:        AWS (EC2, S3, Lambda, RDS, ECS), GCP (GKE, Cloud Run), Docker, Kubernetes
ML/AI:        PyTorch, ONNX, Hugging Face Transformers, LangChain, vLLM
Tools:        Git, GitHub Actions, Terraform, Prometheus, Grafana, Datadog

EXPERIENCE

Senior Software Engineer — AcmeCorp, San Francisco, CA                  Mar 2022 – Present
• Designed a real-time audio transcription service using NVIDIA NeMo, cutting latency from 1.2s
  to 320ms for a 10-second audio window; served 8 000 concurrent users in production.
• Led migration of a monolithic Python service to 12 FastAPI microservices, reducing deployment
  cycle time by 60% and increasing fault isolation significantly.
• Built a vector search pipeline (Chroma + sentence-transformers) for semantic code search,
  improving developer retrieval precision from 42% to 87%.
• Mentored 4 junior engineers, conducted weekly architecture reviews, and drove adoption of
  automated integration testing across 3 teams.

Software Engineer — NovaTech Labs, Austin, TX                           Jun 2019 – Feb 2022
• Implemented a WebSocket-based streaming inference server (Rust + Tokio) delivering sub-50ms
  first-byte latency for LLM token streaming.
• Developed a cross-platform Electron desktop application with a React overlay and stealth
  window capabilities for enterprise compliance monitoring.
• Created an automated CI/CD pipeline with GitHub Actions + Docker that cut release time from
  2 days to under 4 hours.
• Optimised SQL query plans in PostgreSQL, reducing p99 API latency from 820ms to 110ms.

Software Engineering Intern — Bright Systems, Seattle, WA               May 2018 – Aug 2018
• Built a Python ETL pipeline ingesting 50 GB of daily click-stream data into Redshift.
• Wrote unit and integration tests (pytest) achieving 94% coverage on the analytics module.

EDUCATION
B.S. Computer Science — University of Texas at Austin                    May 2019
GPA: 3.82 / 4.0  |  Dean's List (all semesters)
Relevant coursework: Operating Systems, Distributed Systems, ML Systems, Algorithms

PROJECTS
GhostCopilot (personal)  — Electron + FastAPI + Rust stealth AI interview assistant with
  sub-500ms end-to-end latency using Parakeet ASR, vLLM (Qwen3-8B), and Silero VAD.

PATENTS & PUBLICATIONS
• "Low-Latency Audio Transcription at Scale" — internal AcmeCorp technical report, 2023.
"""


def generate_sample_resume(output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(SAMPLE_RESUME, encoding="utf-8")
    word_count = len(SAMPLE_RESUME.split())
    print(f"✓ Generated: {output_path}  ({word_count} words, {output_path.stat().st_size:,} bytes)")


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    print("Generating GhostCopilot test fixtures…\n")
    generate_speech_wav(FIXTURE_DIR / "sample_speech_5s.wav")
    generate_silence_speech_wav(FIXTURE_DIR / "sample_speech_silence.wav")
    generate_coding_screen(FIXTURE_DIR / "sample_coding_screen.png")
    generate_sample_resume(FIXTURE_DIR / "sample_resume.txt")
    print("\nAll fixtures generated. ✓")


if __name__ == "__main__":
    main()
