# AI Collaboration Framework & Handoff Protocol

**Project:** PRISMXP AI Video Generator  
**Workspace:** `F:\Trilochan\ai-video-generator`  
**Last Updated:** October 27, 2026  

---

## 1. Purpose & Core Objective

This framework establishes a reliable, persistent, and verifiable collaboration protocol between:
* **User:** Product Owner, Technical Lead, and Sole Approval Authority.
* **ChatGPT:** Software Architect, Systems Planner, and Reviewer.
* **Antigravity:** Implementer, Codebase Specialist, and Test Executor.

The objective is to eliminate context loss across agent sessions, enforce rigorous quality gates, prevent regressions, and ensure that all development proceeds from verified checkpoints.

---

## 2. Roles, Responsibilities & Authority

```mermaid
flowchart LR
    User(["User<br/>(Product Owner & Lead)"])
    ChatGPT["ChatGPT<br/>(Architect & Planner)"]
    Antigravity["Antigravity<br/>(Implementer & Tester)"]

    User -->|Sets Priorities & Approves Task| ChatGPT
    ChatGPT -->|Authors NEXT_TASK.md & Reviews Evidence| Antigravity
    Antigravity -->|Executes Code & Runs Tests| Antigravity
    Antigravity -->|Reports Results & Updates PROJECT_STATE.md| User
    User -->|Final Approval & Next Task Authorization| ChatGPT
```

### 2.1. The User (Product Owner & Technical Lead)
* Holds **final approval authority** on all task definitions, architectural changes, database migrations, and deployments.
* Approves the single active task in [`docs/NEXT_TASK.md`](file:///f:/Trilochan/ai-video-generator/docs/NEXT_TASK.md) before implementation begins.
* Signs off on completed milestones after reviewing verification reports.

### 2.2. ChatGPT (Software Architect & Planner)
* Defines system architecture, data models, and API contracts.
* Breaks product requirements into bounded, verifiable, single-task specifications.
* Authors and refines [`docs/NEXT_TASK.md`](file:///f:/Trilochan/ai-video-generator/docs/NEXT_TASK.md) with explicit scope boundaries, preconditions, and acceptance criteria.
* Reviews test output artifacts and verification evidence produced by Antigravity.
* Identifies architectural risks, technical debt, and design trade-offs.

### 2.3. Antigravity (Implementer & Tester)
* Reads handoff documentation at the start of every session before touching code.
* Implements strictly within the boundaries specified in [`docs/NEXT_TASK.md`](file:///f:/Trilochan/ai-video-generator/docs/NEXT_TASK.md).
* Refuses to perform out-of-scope refactoring or unapproved modifications.
* Runs focused automated test suites and captures exact commands, outputs, and exit codes.
* Updates [`docs/PROJECT_STATE.md`](file:///f:/Trilochan/ai-video-generator/docs/PROJECT_STATE.md) with verified facts upon task completion.
* Halts execution and requests clarification whenever an ambiguity, regression, or blocker arises.

---

## 3. The 5-Step Continuous Handoff Lifecycle

Every task must progress through these five discrete steps:

```
[ Step 1: Planning ] ──> [ Step 2: User Approval ] ──> [ Step 3: Implementation ] ──> [ Step 4: Verification ] ──> [ Step 5: Review & Handoff ]
     (ChatGPT)                    (User)                        (Antigravity)                  (Antigravity)                 (ChatGPT & User)
```

### Step 1: Planning (ChatGPT)
* ChatGPT drafts or updates [`docs/NEXT_TASK.md`](file:///f:/Trilochan/ai-video-generator/docs/NEXT_TASK.md) containing:
  1. Exact task title and objective.
  2. Strict file whitelist (files allowed to be changed).
  3. Preconditions and safety checks.
  4. Numbered implementation steps.
  5. Acceptance criteria checklist.
  6. Concrete verification commands (pytest, npm test, etc.).
* Sets `Status: Awaiting approval`.

### Step 2: User Approval (User)
* The User reviews [`docs/NEXT_TASK.md`](file:///f:/Trilochan/ai-video-generator/docs/NEXT_TASK.md).
* If changes are needed, the User requests revisions from ChatGPT.
* Once satisfied, the User sets `Status: Approved` and prompts Antigravity to proceed.

### Step 3: Implementation (Antigravity)
* Antigravity reads [`docs/AI_COLLABORATION.md`](file:///f:/Trilochan/ai-video-generator/docs/AI_COLLABORATION.md), [`docs/PROJECT_STATE.md`](file:///f:/Trilochan/ai-video-generator/docs/PROJECT_STATE.md), and [`docs/NEXT_TASK.md`](file:///f:/Trilochan/ai-video-generator/docs/NEXT_TASK.md).
* Modifies only the files permitted in the approved task scope.
* Never touches database migration runners, production credentials, or unrelated modules.

### Step 4: Focused Verification (Antigravity)
* Antigravity executes the exact test and verification commands defined in [`docs/NEXT_TASK.md`](file:///f:/Trilochan/ai-video-generator/docs/NEXT_TASK.md).
* Runs only relevant test suites to preserve execution speed and avoid noisy failures.
* Verifies zero regressions across related suites.

### Step 5: Review & Handoff (Antigravity → ChatGPT → User)
* Antigravity updates [`docs/PROJECT_STATE.md`](file:///f:/Trilochan/ai-video-generator/docs/PROJECT_STATE.md) with verified test evidence and marks completed items.
* Antigravity reports:
  * Files modified.
  * Exact test commands and verbatim results.
  * Known uncertainties or remaining risks.
* ChatGPT reviews the report against architectural criteria and prepares the next task draft in [`docs/NEXT_TASK.md`](file:///f:/Trilochan/ai-video-generator/docs/NEXT_TASK.md).
* Antigravity stops and waits for User approval.

---

## 4. Strict Safety Boundaries & Prohibitions

These rules must never be violated under any circumstances:

1. **No Secret Exposure:**
   * Never commit, log, print, or record API keys or secret values (`FAL_KEY`, `HEYGEN_API_KEY`, `HF_TOKEN`, `JWT_SECRET`, database passwords) in documentation, code, or command outputs.
2. **No Unapproved Database Migrations:**
   * Never execute `alembic upgrade` or modify the active production SQLite database (`video_generator.db`) without explicit, standalone User authorization.
3. **No Paid Real-Provider Calls:**
   * Never call paid inference endpoints (Fal.ai, HeyGen, Hugging Face) during automated testing. All tests must use local test databases and mocked provider adapters.
4. **No Unapproved Git Operations:**
   * Git is currently **not initialized** in this workspace. Never run `git init`, `git reset`, `git checkout`, or delete untracked files unless explicitly instructed by the User.
5. **No Scope Creep:**
   * Do not refactor existing working code outside the whitelist defined in [`docs/NEXT_TASK.md`](file:///f:/Trilochan/ai-video-generator/docs/NEXT_TASK.md).
6. **Fact vs. Assumption Discipline:**
   * Clearly distinguish verified facts (backed by inspected code or passing tests) from assumptions and items requiring live runtime verification.
7. **Single Active Task Constraint:**
   * Only **one** task may be active in [`docs/NEXT_TASK.md`](file:///f:/Trilochan/ai-video-generator/docs/NEXT_TASK.md) at any time.

---

## 5. Required Starting Checklist for Antigravity

At the beginning of each turn or new task invocation, Antigravity MUST:
1. Verify workspace directory is `F:\Trilochan\ai-video-generator`.
2. Read [`docs/NEXT_TASK.md`](file:///f:/Trilochan/ai-video-generator/docs/NEXT_TASK.md) to confirm task status is **Approved**.
3. Read [`docs/PROJECT_STATE.md`](file:///f:/Trilochan/ai-video-generator/docs/PROJECT_STATE.md) to understand current verified baselines.
4. If task status is not Approved or instructions are ambiguous, stop immediately and ask the User.
