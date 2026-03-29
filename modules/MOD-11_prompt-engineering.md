# MOD-11: System Prompt & Response Formatter

## Module Identity
- **ID:** MOD-11
- **Status:** NOT_STARTED
- **Dependencies:** MOD-07 (RAG store for context), MOD-06 (LLM model is known — Qwen3-8B)
- **Dependents:** MOD-08 (orchestrator imports prompt builders), MOD-13 (tests prompt quality)

## Mission
Design, implement, and test the prompt engineering layer that transforms interview transcripts + RAG context into high-quality, actionable LLM responses. Also implement the response post-processor that formats raw LLM output into clean bullet points for the overlay UI.

---

## Context (Self-Contained)

### Why This Module Exists
Prompt engineering is not trivial. A poorly worded system prompt produces verbose, slow, or unusable hints. This module owns all prompt templates and ensures that:
- Behavioral questions get STAR-framework hints
- Coding questions get algorithm + complexity hints
- System design questions get component breakdown hints
- Small talk / non-questions get no response (conserve tokens)

### Question Classification
Before generating a response, the pipeline classifies the question type:
```
BEHAVIORAL    → "Tell me about a time when..."
CODING        → "Implement a function that..."
SYSTEM_DESIGN → "Design a distributed..."
GENERAL_TECH  → "Explain how X works..."
SMALL_TALK    → "How are you doing?"  → NO RESPONSE
```

### Response Format Target
```markdown
• **Core Idea**: Use a HashMap to track seen elements
• **Approach**: Iterate once, store complements as keys
• **Complexity**: O(n) time, O(n) space
• **Edge Cases**: Empty array returns [], single element
• **Mention**: "I'd start with brute force to show reasoning"
```

---

## Files to Create / Modify

```
services/orchestrator/
├── prompts/
│   ├── __init__.py
│   ├── classifier.py          ← Question type classifier
│   ├── templates.py           ← All prompt templates
│   ├── builder.py             ← Assembles final prompt from parts
│   └── formatter.py           ← Post-processes LLM output
└── rag/
    └── prompts.py             ← REPLACE with import from prompts/templates.py
```

---

## Implementation Tasks

- [ ] **T1** — Create `services/orchestrator/prompts/classifier.py`:
  ```python
  from enum import Enum

  class QuestionType(Enum):
      BEHAVIORAL = "behavioral"
      CODING = "coding"
      SYSTEM_DESIGN = "system_design"
      GENERAL_TECH = "general_tech"
      SMALL_TALK = "small_talk"
      UNKNOWN = "unknown"

  CODING_SIGNALS = [
      "implement", "write a function", "code", "algorithm", "solve",
      "given an array", "return", "output", "function that", "write code",
      "leetcode", "complexity", "big o", "optimize"
  ]
  BEHAVIORAL_SIGNALS = [
      "tell me about a time", "describe a situation", "give me an example",
      "how did you handle", "walk me through a time", "have you ever",
      "greatest strength", "greatest weakness", "why do you want"
  ]
  SYSTEM_DESIGN_SIGNALS = [
      "design a system", "architect", "scale", "distributed",
      "design twitter", "design uber", "how would you build", "microservices",
      "load balancer", "database design", "api design"
  ]
  TECH_SIGNALS = [
      "explain", "what is", "what are", "difference between",
      "how does", "why does", "when would you use", "pros and cons"
  ]

  def classify(text: str) -> QuestionType:
      t = text.lower()
      if len(t.split()) < 5:
          return QuestionType.SMALL_TALK
      if any(s in t for s in CODING_SIGNALS):
          return QuestionType.CODING
      if any(s in t for s in BEHAVIORAL_SIGNALS):
          return QuestionType.BEHAVIORAL
      if any(s in t for s in SYSTEM_DESIGN_SIGNALS):
          return QuestionType.SYSTEM_DESIGN
      if any(s in t for s in TECH_SIGNALS):
          return QuestionType.GENERAL_TECH
      if "?" in t:
          return QuestionType.UNKNOWN
      return QuestionType.SMALL_TALK
  ```

- [ ] **T2** — Create `services/orchestrator/prompts/templates.py` with all prompt templates:

  ```python
  BASE_SYSTEM = """You are GhostCopilot, a silent AI interview assistant.
  You provide ONLY bullet-point hints — never full answers, never code blocks.
  Maximum 5 bullet points. Each bullet is one concise sentence.
  The candidate must sound human. Never mention AI or assistants.

  CANDIDATE PROFILE:
  {resume_snippet}

  TARGET ROLE:
  {jd_snippet}"""

  CODING_USER = """Interview question (CODING): {question}

  Relevant background: {context}

  Provide exactly 4-5 bullet points:
  • Start with the brute force approach and its complexity
  • Give the optimal approach and key insight
  • State time and space complexity of optimal solution
  • List 2 edge cases to mention
  • Optional: suggest how to open your answer ("I'd start by...")
  Format: bullet points starting with •, no sub-bullets."""

  BEHAVIORAL_USER = """Interview question (BEHAVIORAL): {question}

  Relevant experience from background: {context}

  Provide exactly 4 bullet points using STAR method:
  • Situation: [suggest a relevant situation from their background]
  • Task: [what responsibility they had]
  • Action: [3 specific actions they took]
  • Result: [measurable outcome to claim]
  Format: bullet points starting with •"""

  SYSTEM_DESIGN_USER = """Interview question (SYSTEM DESIGN): {question}

  Relevant background: {context}

  Provide 5 bullet points as a design checklist:
  • Clarify requirements (scale: users/QPS, features: core vs nice-to-have)
  • High-level components (list 3-4 key services/components)
  • Data model (key entities and relationships)
  • Bottleneck to address (e.g., read-heavy → caching layer)
  • Trade-off to mention (e.g., consistency vs availability)
  Format: bullet points starting with •"""

  GENERAL_TECH_USER = """Interview question (TECHNICAL): {question}

  Relevant background: {context}

  Provide 3-4 bullet points:
  • Core definition in one sentence
  • How/why it works (mechanism)
  • When to use it (vs alternative)
  • Real example from experience if possible
  Format: bullet points starting with •"""

  UNKNOWN_USER = """Interview question: {question}

  Relevant background: {context}

  Provide 3-4 bullet points addressing the question directly.
  Format: bullet points starting with •"""
  ```

- [ ] **T3** — Create `services/orchestrator/prompts/builder.py`:
  ```python
  from .classifier import classify, QuestionType
  from .templates import (BASE_SYSTEM, CODING_USER, BEHAVIORAL_USER,
                          SYSTEM_DESIGN_USER, GENERAL_TECH_USER, UNKNOWN_USER)

  USER_TEMPLATES = {
      QuestionType.CODING: CODING_USER,
      QuestionType.BEHAVIORAL: BEHAVIORAL_USER,
      QuestionType.SYSTEM_DESIGN: SYSTEM_DESIGN_USER,
      QuestionType.GENERAL_TECH: GENERAL_TECH_USER,
      QuestionType.UNKNOWN: UNKNOWN_USER,
  }

  def build_messages(
      question: str,
      resume_snippet: str,
      jd_snippet: str,
      rag_context: list[str],
      vision_context: str = "",
      transcript_tail: list[dict] = None
  ) -> tuple[list[dict], QuestionType]:
      """
      Returns (messages_list, question_type).
      Returns (None, SMALL_TALK) if question should not trigger LLM.
      """
      q_type = classify(question)
      if q_type == QuestionType.SMALL_TALK:
          return None, q_type

      system = BASE_SYSTEM.format(
          resume_snippet=resume_snippet[:1200],
          jd_snippet=jd_snippet[:600]
      )

      context_str = "\n".join(f"- {c}" for c in rag_context)
      if vision_context:
          context_str = f"{vision_context}\n\n{context_str}"

      template = USER_TEMPLATES.get(q_type, UNKNOWN_USER)
      user_msg = template.format(question=question, context=context_str)

      # Append last 3 turns of transcript for conversational context
      if transcript_tail:
          turns = "\n".join(
              f"{'Interviewer' if t['speaker']=='interviewer' else 'Candidate'}: {t['text']}"
              for t in transcript_tail[-3:]
          )
          user_msg = f"RECENT CONVERSATION:\n{turns}\n\n{user_msg}"

      return [
          {"role": "system", "content": system},
          {"role": "user", "content": user_msg}
      ], q_type
  ```

- [ ] **T4** — Create `services/orchestrator/prompts/formatter.py`:
  ```python
  import re

  def format_response(raw_text: str) -> str:
      """
      Post-processes raw LLM output into clean bullet points.
      Handles cases where model uses -, *, •, numbers, or no bullets.
      """
      lines = raw_text.strip().split('\n')
      cleaned = []
      
      for line in lines:
          line = line.strip()
          if not line:
              continue
          # Normalize bullet formats to •
          line = re.sub(r'^[-*–•]\s+', '• ', line)
          line = re.sub(r'^\d+[.)]\s+', '• ', line)
          # If line has no bullet, add one (model might output raw sentences)
          if not line.startswith('•'):
              line = f'• {line}'
          cleaned.append(line)
      
      # Remove duplicates while preserving order
      seen = set()
      result = []
      for line in cleaned:
          key = line.lower()[:40]
          if key not in seen:
              seen.add(key)
              result.append(line)
      
      return '\n'.join(result[:6])  # Max 6 bullets

  def estimate_tokens(text: str) -> int:
      """Rough estimate: ~0.75 tokens per word."""
      return int(len(text.split()) * 0.75)
  ```

- [ ] **T5** — Create `services/orchestrator/prompts/__init__.py` exporting `build_messages`, `format_response`, `classify`, `QuestionType`.

- [ ] **T6** — Update `services/orchestrator/pipeline.py`'s `_trigger_llm()` to use `build_messages()` from this module instead of the inline prompt construction from MOD-08.

- [ ] **T7** — Write `tests/prompts/test_prompts.py`:
  ```python
  from services.orchestrator.prompts import classify, QuestionType, build_messages, format_response

  def test_classifier():
      assert classify("implement a binary search algorithm") == QuestionType.CODING
      assert classify("tell me about a time you handled conflict") == QuestionType.BEHAVIORAL
      assert classify("design a URL shortener") == QuestionType.SYSTEM_DESIGN
      assert classify("hi how are you") == QuestionType.SMALL_TALK

  def test_build_messages_coding():
      msgs, qtype = build_messages(
          question="Implement two sum",
          resume_snippet="Python developer, 3 years",
          jd_snippet="Backend engineer role",
          rag_context=["Experience with hash maps and algorithms"]
      )
      assert qtype == QuestionType.CODING
      assert msgs is not None
      assert any("brute force" in m["content"] for m in msgs)

  def test_small_talk_returns_none():
      msgs, qtype = build_messages("hi", "", "", [])
      assert msgs is None
      assert qtype == QuestionType.SMALL_TALK

  def test_formatter():
      raw = "- Use a hashmap\n* O(n) time complexity\nReturn the indices"
      result = format_response(raw)
      assert result.count('•') == 3
      assert not result.startswith('-')
  ```

- [ ] **T8** — Update `MODULE_STATUS.md`.

---

## Prompt Quality Benchmarks

Run these manually to assess prompt quality (document results in `DECISIONS_LOG.md`):

| Question | Expected Response Quality |
|---------|--------------------------|
| "Implement two sum" | 4-5 bullets: brute force O(n²), hashmap O(n), edge cases |
| "Tell me about a time you showed leadership" | STAR format, 4 bullets |
| "Design a rate limiter" | Clarify → components → data model → bottleneck → trade-off |
| "What is the difference between TCP and UDP?" | Definition, mechanism, when to use, example |

---

## Acceptance Criteria

- [ ] AC1: `classify()` correctly classifies 10/10 test questions with the right type.
- [ ] AC2: `build_messages()` returns `None` for "hi", "thanks", "ok sounds good".
- [ ] AC3: `format_response()` produces clean `•`-prefixed bullets regardless of input format.
- [ ] AC4: A coding prompt sent to the real LLM returns a response starting with `•` within 3 seconds.
- [ ] AC5: Small-talk classification prevents LLM calls, reducing unnecessary token usage.

---

## ⚡ Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-11 — System Prompt & Response Formatter
STATUS           : [DONE / BLOCKED]

DELIVERABLES CREATED:
- services/orchestrator/prompts/ (all files)
- tests/prompts/test_prompts.py

CLASSIFIER ACCURACY: [X/10 test questions correct]
FORMAT OUTPUT SAMPLE:
[paste one example formatted response here]

NEXT MODULES UNLOCKED: MOD-13 (once MOD-10, MOD-12 also done)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTION:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Check MODULE_STATUS.md.
Once MOD-10, MOD-11, and MOD-12 are all DONE, trigger MOD-13:

"Your assignment is MOD-13 — Integration & Latency Testing.
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-13_testing.md"
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
