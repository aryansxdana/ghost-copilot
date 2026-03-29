# 🤖 Agent Protocol — GhostCopilot

> Every agent working on any module MUST read this file before writing a single line of code.

---

## Core Principle

Each module is **fully self-contained**. An agent assigned to MOD-05 must be able to complete it knowing only:
1. This `AGENT_PROTOCOL.md`
2. `INTERFACES.md` (the API contracts)
3. `modules/MOD-05_*.md` (its own module file)

**An agent must NEVER need to read another module's source code to do its job.**

---

## Agent Assignment Instruction Format

When you are assigned a module, you will receive an instruction like:

```
You are working on GhostCopilot project. Your assignment is MOD-03.
Read AGENT_PROTOCOL.md, INTERFACES.md, and modules/MOD-03_audio-capture.md.
Complete all implementation tasks, meet all acceptance criteria, then output the Agent Handoff Prompt.
```

---

## Agent Rules (Non-Negotiable)

### R1 — Read Before Write
Before writing any code, read your full module file end-to-end. Understand inputs, outputs, and interface contracts.

### R2 — Honor the Interface Contracts
Your module's inputs and outputs are defined in `INTERFACES.md`. You MUST NOT change the port numbers, data formats, or API schemas defined there. If you believe a contract is wrong, document it in `DECISIONS_LOG.md` and flag it — do not change it unilaterally.

### R3 — Self-Contained Output
Every file you create must be self-contained. No file should import from another module's directory. Cross-module communication happens ONLY via the network interfaces defined in `INTERFACES.md`.

### R4 — Status Updates
When you begin a task, mark it `IN_PROGRESS` in `MODULE_STATUS.md`.
When you finish, mark it `DONE`.
If you are blocked, mark it `BLOCKED` and write the blocker.

### R5 — Decision Logging
If you make any architectural decision not covered in the module spec (e.g., choosing a library version, picking between two approaches), log it in `DECISIONS_LOG.md` immediately.

### R6 — Acceptance Criteria Are Binary
Each module has acceptance criteria. They are pass/fail. Do not mark a module DONE unless every criterion passes. Document test results.

### R7 — Handoff Prompt Is Mandatory
The last output of every agent session MUST be the Agent Handoff Prompt from the bottom of the module file, filled in with actual results. This is the only way the next agent gets started.

---

## Module Status Lifecycle

```
NOT_STARTED → IN_PROGRESS → REVIEW → DONE
                   ↓
                BLOCKED (with blocker description)
```

---

## File Creation Rules

- All module source code goes in: `src/<module-slug>/`
- All config files go in: `config/`
- All Docker/container definitions go in: `docker/`
- All test files go in: `tests/<module-slug>/`
- Documentation updates go in the module's own `.md` file

---

## What An Agent Handoff Looks Like

At the end of your work, you output exactly this block (filled in):

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-XX — [Module Name]
COMPLETION DATE  : [DATE]
STATUS           : DONE / BLOCKED

DELIVERABLES CREATED:
- [list of files created]

ACCEPTANCE CRITERIA RESULTS:
- [criterion 1]: PASS/FAIL
- [criterion 2]: PASS/FAIL

DECISIONS MADE (logged in DECISIONS_LOG.md):
- [any decisions]

NEXT MODULE(S) UNLOCKED: MOD-YY, MOD-ZZ

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTION:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
You are working on the GhostCopilot project (Ultra-Low Latency Stealth AI Interview Copilot).

Your assignment is MOD-YY — [Next Module Name].

Before starting:
1. Read: AGENT_PROTOCOL.md
2. Read: INTERFACES.md
3. Read: modules/MOD-YY_[slug].md

Complete all implementation tasks in order, meet all acceptance criteria,
update MODULE_STATUS.md, log decisions in DECISIONS_LOG.md,
then output the Agent Handoff Prompt found at the bottom of your module file.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

---

## Parallel Execution Rules

Some modules can run in parallel. Check the dependency graph:

```
MOD-00 (Bootstrap)
   ├── MOD-01 (Stealth Window)     ──┐
   ├── MOD-03 (Audio Capture)     ──┤
   ├── MOD-05 (Parakeet ASR)      ──┤── All can start after MOD-00
   ├── MOD-06 (LLM Inference)     ──┤
   └── MOD-07 (RAG Store)         ──┘
         │
MOD-02 (Overlay UI)   ← needs MOD-01
MOD-04 (VAD)          ← needs MOD-03
MOD-09 (WebSocket)    ← needs MOD-01, MOD-08
MOD-08 (Orchestrator) ← needs MOD-05, MOD-06, MOD-07
MOD-10 (Screen Cap)   ← needs MOD-01, MOD-06
MOD-11 (Prompts)      ← needs MOD-07, MOD-06
MOD-12 (Hotkeys)      ← needs MOD-01, MOD-02
MOD-13 (Testing)      ← needs ALL
MOD-14 (Packaging)    ← needs MOD-13
```

**Maximum parallelism after MOD-00:** Up to 5 agents simultaneously on MOD-01, MOD-03, MOD-05, MOD-06, MOD-07.
