"""
GhostCopilot VAD package.

Public API (matches IC-07):
    SileroVAD        — low-level 30ms chunk → probability
    UtteranceBuffer  — full pipeline: ingest_50ms → (prob, is_eou) → flush()
"""

from .silero_vad import SileroVAD
from .utterance_buffer import UtteranceBuffer

__all__ = ["SileroVAD", "UtteranceBuffer"]
