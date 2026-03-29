"""
tests/prompts/test_prompts.py
MOD-11: Acceptance criteria tests for the prompts package.

AC1: classify() correctly identifies 10/10 test questions.
AC2: build_messages() returns None for small-talk utterances.
AC3: format_response() produces clean •-prefixed bullets regardless of input format.
AC4: A coding prompt sent to the real LLM returns a response starting with • (integration).
AC5: Small-talk suppresses LLM calls (unit-verified via build_messages returning None).

Run unit tests only (no services required):
    cd services/orchestrator
    pytest ../../tests/prompts/test_prompts.py -v -m "not integration"

Run all (requires vLLM at :8001):
    pytest ../../tests/prompts/test_prompts.py -v
"""

from __future__ import annotations

import os
import sys
import time

import pytest

# ── Path setup ────────────────────────────────────────────────────────────────
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../services/orchestrator"))


# ── AC1: Classifier accuracy — 10/10 test questions ─────────────────────────

class TestClassifier:
    """AC1: classify() must be correct on all 10 benchmark questions."""

    def _c(self, text):
        from prompts.classifier import classify
        return classify(text)

    def _qt(self, name):
        from prompts.classifier import QuestionType
        return QuestionType[name]

    def test_01_two_sum_coding(self):
        from prompts.classifier import QuestionType
        assert self._c("implement a function to solve two sum") == QuestionType.CODING

    def test_02_binary_search_coding(self):
        from prompts.classifier import QuestionType
        assert self._c("write a binary search algorithm") == QuestionType.CODING

    def test_03_leadership_behavioral(self):
        from prompts.classifier import QuestionType
        assert self._c("tell me about a time you showed leadership") == QuestionType.BEHAVIORAL

    def test_04_conflict_behavioral(self):
        from prompts.classifier import QuestionType
        assert self._c("describe a situation where you had to handle conflict at work") == QuestionType.BEHAVIORAL

    def test_05_rate_limiter_system_design(self):
        from prompts.classifier import QuestionType
        assert self._c("design a rate limiter for a distributed API") == QuestionType.SYSTEM_DESIGN

    def test_06_url_shortener_system_design(self):
        from prompts.classifier import QuestionType
        assert self._c("how would you design a url shortener like bit.ly") == QuestionType.SYSTEM_DESIGN

    def test_07_tcp_udp_general_tech(self):
        from prompts.classifier import QuestionType
        assert self._c("what is the difference between TCP and UDP") == QuestionType.GENERAL_TECH

    def test_08_explain_recursion_general_tech(self):
        from prompts.classifier import QuestionType
        assert self._c("can you explain how recursion works") == QuestionType.GENERAL_TECH

    def test_09_hi_small_talk(self):
        from prompts.classifier import QuestionType
        assert self._c("hi how are you") == QuestionType.SMALL_TALK

    def test_10_thanks_small_talk(self):
        from prompts.classifier import QuestionType
        assert self._c("ok sounds good thanks") == QuestionType.SMALL_TALK

    def test_bonus_array_coding(self):
        from prompts.classifier import QuestionType
        assert self._c("given an array of integers find the maximum subarray sum") == QuestionType.CODING

    def test_bonus_tell_me_about_yourself_behavioral(self):
        from prompts.classifier import QuestionType
        assert self._c("tell me about yourself and your background") == QuestionType.BEHAVIORAL

    def test_bonus_design_twitter_system_design(self):
        from prompts.classifier import QuestionType
        assert self._c("design twitter at scale supporting 500 million users") == QuestionType.SYSTEM_DESIGN

    def test_empty_is_small_talk(self):
        from prompts.classifier import QuestionType
        assert self._c("") == QuestionType.SMALL_TALK

    def test_too_short_is_small_talk(self):
        from prompts.classifier import QuestionType
        assert self._c("yes exactly") == QuestionType.SMALL_TALK


# ── AC2: build_messages returns None for small talk ────────────────────────────

class TestBuildMessages:

    def test_small_talk_returns_none(self):
        """AC2: build_messages returns (None, SMALL_TALK) for short/casual utterances."""
        from prompts import build_messages, QuestionType
        msgs, qtype = build_messages("hi", "", "", [])
        assert msgs is None
        assert qtype == QuestionType.SMALL_TALK

    def test_ok_returns_none(self):
        from prompts import build_messages, QuestionType
        msgs, qtype = build_messages("ok sounds good", "", "", [])
        assert msgs is None
        assert qtype == QuestionType.SMALL_TALK

    def test_coding_returns_messages(self):
        """Coding question produces a 2-message list."""
        from prompts import build_messages, QuestionType
        msgs, qtype = build_messages(
            question="implement two sum",
            resume_snippet="Python developer with 3 years experience",
            jd_snippet="Backend engineer role",
            rag_context=["Experience with hash maps and algorithms"],
        )
        assert qtype == QuestionType.CODING
        assert msgs is not None
        assert len(msgs) == 2
        assert msgs[0]["role"] == "system"
        assert msgs[1]["role"] == "user"

    def test_coding_user_prompt_contains_brute_force(self):
        """AC-module: coding user prompt instructs brute-force first."""
        from prompts import build_messages, QuestionType
        msgs, _ = build_messages(
            "implement a binary search function", "Python dev", "SWE role", []
        )
        assert msgs is not None
        user_content = msgs[1]["content"]
        assert "brute" in user_content.lower() or "brute-force" in user_content.lower()

    def test_behavioral_prompt_contains_star(self):
        """Behavioral user prompt includes STAR method."""
        from prompts import build_messages
        msgs, _ = build_messages(
            "tell me about a time you led a project",
            "5 years experience", "Senior engineer role", [],
        )
        assert msgs is not None
        user_content = msgs[1]["content"].upper()
        assert "STAR" in user_content or "SITUATION" in user_content

    def test_system_design_prompt_contains_scale(self):
        """System design user prompt mentions requirements/scale."""
        from prompts import build_messages
        msgs, _ = build_messages(
            "design a distributed rate limiter",
            "Backend engineer", "Platform role", [],
        )
        assert msgs is not None
        user_content = msgs[1]["content"].lower()
        assert "scale" in user_content or "require" in user_content

    def test_vision_context_injected(self):
        """Vision context string appears in user prompt when provided."""
        from prompts import build_messages
        msgs, _ = build_messages(
            "implement two sum",
            "Python dev", "SWE role", [],
            vision_context="CANDIDATE'S CURRENT CODE:\n```python\ndef foo(): pass\n```",
        )
        assert msgs is not None
        assert "foo" in msgs[1]["content"]

    def test_transcript_tail_injected(self):
        """Last transcript turns appear at the top of the user prompt."""
        from prompts import build_messages
        tail = [
            {"speaker": "interviewer", "text": "What is your preferred language?"},
            {"speaker": "candidate",   "text": "I mostly use Python."},
        ]
        msgs, _ = build_messages(
            "implement two sum", "Python dev", "SWE role", [],
            transcript_tail=tail,
        )
        assert msgs is not None
        assert "Python" in msgs[1]["content"]
        assert "RECENT CONVERSATION" in msgs[1]["content"]

    def test_resume_trimmed(self):
        """Very long resume is trimmed and does not blow up."""
        from prompts import build_messages
        long_resume = ("word " * 1000).strip()
        msgs, _ = build_messages("implement two sum", long_resume, "SWE role", [])
        assert msgs is not None
        # System prompt should not contain the full 1000-word resume
        assert msgs[0]["content"].count("word") <= 260  # allow for _MAX_RESUME_WORDS

    def test_empty_rag_context_handled(self):
        """build_messages works with no RAG chunks."""
        from prompts import build_messages
        msgs, _ = build_messages("explain recursion", "Dev", "Role", [])
        assert msgs is not None


# ── AC3: format_response normalisation ────────────────────────────────────────

class TestFormatResponse:

    def test_dash_bullets_normalised(self):
        """AC3: dash bullets become •"""
        from prompts import format_response
        result = format_response("- Use a hashmap\n- O(n) time")
        assert "•" in result
        assert "-" not in result

    def test_star_bullets_normalised(self):
        from prompts import format_response
        result = format_response("* First point\n* Second point")
        lines = [l for l in result.splitlines() if l.strip()]
        assert all(l.startswith("•") for l in lines)

    def test_numbered_list_normalised(self):
        from prompts import format_response
        result = format_response("1. First\n2. Second\n3. Third")
        lines = [l for l in result.splitlines() if l.strip()]
        assert all(l.startswith("•") for l in lines)

    def test_plain_prose_gets_bullet(self):
        """Prose lines without any bullet prefix get • prepended."""
        from prompts import format_response
        result = format_response("Return the indices\nO(n) time complexity")
        lines = [l for l in result.splitlines() if l.strip()]
        assert all(l.startswith("•") for l in lines)

    def test_mixed_format_normalised(self):
        from prompts import format_response
        raw = "- Use a hashmap\n* O(n) time complexity\nReturn the indices"
        result = format_response(raw)
        assert result.count("•") == 3

    def test_empty_lines_skipped(self):
        from prompts import format_response
        result = format_response("- Point one\n\n\n- Point two")
        assert result.count("•") == 2

    def test_max_bullets_enforced(self):
        """More than 6 bullets are truncated."""
        from prompts import format_response
        raw = "\n".join(f"- Point {i}" for i in range(10))
        result = format_response(raw)
        assert result.count("•") <= 6

    def test_duplicates_removed(self):
        """Near-duplicate lines (same first 40 chars) are de-duplicated."""
        from prompts import format_response
        raw = "- Use a hashmap to store elements\n- Use a hashmap to store elements"
        result = format_response(raw)
        assert result.count("•") == 1

    def test_already_bullet_unchanged(self):
        """Lines already starting with • are not double-prefixed."""
        from prompts import format_response
        result = format_response("• Already a bullet\n• Another one")
        lines = [l for l in result.splitlines() if l.strip()]
        assert all(l.startswith("• ") and not l.startswith("• • ") for l in lines)

    def test_estimate_tokens(self):
        from prompts import estimate_tokens
        assert estimate_tokens("hello world") == 1   # 2 words × 0.75 = 1 (int)
        assert estimate_tokens("one two three four") == 3


# ── AC4/AC5: Integration test — real LLM ──────────────────────────────────────

@pytest.mark.integration
@pytest.mark.asyncio
async def test_ac4_coding_prompt_returns_bullets():
    """
    AC4: A coding prompt sent to the real LLM (vLLM at :8001) returns
    a response that starts with • after format_response() is applied.
    """
    from llm_client import stream_completion
    from prompts import build_messages, format_response, QuestionType

    msgs, qtype = build_messages(
        question="implement a function to find the two sum problem",
        resume_snippet="Python backend engineer with 4 years experience in algorithms",
        jd_snippet="Software engineer role requiring strong algorithmic thinking",
        rag_context=["Experienced with hash maps and two-pointer techniques"],
    )

    assert qtype == QuestionType.CODING
    assert msgs is not None

    start = time.monotonic()
    raw_tokens: list[str] = []
    async for token in stream_completion(msgs, max_tokens=300):
        raw_tokens.append(token)

    elapsed = time.monotonic() - start
    full_text = "".join(raw_tokens)
    formatted  = format_response(full_text)

    assert len(raw_tokens) > 0, "LLM returned no tokens"
    assert "•" in formatted, f"Formatted response has no bullets: {formatted!r}"
    first_real_line = next((l for l in formatted.splitlines() if l.strip()), "")
    assert first_real_line.startswith("•"), f"First line doesn't start with •: {first_real_line!r}"
    assert elapsed < 3.0, f"LLM took {elapsed:.1f}s — exceeds 3s target"
    print(f"\nLLM latency: {elapsed*1000:.0f}ms")
    print(f"Formatted output:\n{formatted}")


@pytest.mark.integration
def test_ac5_small_talk_no_llm_call():
    """
    AC5 (structural): build_messages returns None for small talk,
    so the pipeline never calls stream_completion().
    """
    from prompts import build_messages, QuestionType

    for utterance in ("hi", "ok thanks", "yes exactly", "sounds good", "got it"):
        msgs, qtype = build_messages(utterance, "", "", [])
        assert msgs is None, f"Expected None for small talk: {utterance!r}"
        assert qtype == QuestionType.SMALL_TALK
