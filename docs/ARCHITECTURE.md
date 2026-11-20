# PRISMXP AI Video Generator — System Architecture

**Last Updated:** 2026-10-27  
**Workspace:** `F:\Trilochan\ai-video-generator`  
**Related Documents:**
- [`MODEL_INTEGRATION.md`](file:///f:/Trilochan/ai-video-generator/MODEL_INTEGRATION.md) (Provider model registration & validation details)
- [`frontend/AGENTS.md`](file:///f:/Trilochan/ai-video-generator/frontend/AGENTS.md) (Frontend implementation guidelines & UX rules)
- [`frontend/README.md`](file:///f:/Trilochan/ai-video-generator/frontend/README.md) (Next.js client setup & environment config)
- [`docs/PROJECT_STATE.md`](file:///f:/Trilochan/ai-video-generator/docs/PROJECT_STATE.md) (Current verified project facts & blockers)
- [`docs/DECISIONS.md`](file:///f:/Trilochan/ai-video-generator/docs/DECISIONS.md) (Architecture Decision Records ADR-001 through ADR-008)

---

## 1. System Overview

PRISMXP AI Video Generator is a full-stack generative AI video platform enabling users to generate, render, and manage video outputs across multiple third-party providers (Fal.ai, HeyGen, HuggingFace) or in a local zero-cost mock environment.

```
+-----------------------------------------------------------------------------------------+
|                                    Next.js Frontend                                     |
|                       (React, Tailwind CSS, TypeScript, Lucide UI)                       |
|   - Generation Studio: Text-to-Video, Image-to-Video, Avatar Generation, Mode Selector  |
|   - Real-time Polling & Video Player (Play, Scrub, Download)                            |
|   - Credit Balance Display & Auto-Estimator Modal                                       |
|   - Admin Dashboard: /admin/models (Model Registry & Configuration Manager)             |
+-----------------------------------------------------------------------------------------+
                                           |  REST API (/api/v1)
                                           v
+-----------------------------------------------------------------------------------------+
|                                   FastAPI Application                                   |
|   [backend/api/routes.py]                                                               |
|   - Authentication & User Management (JWT, API Keys, Role Guards)                       |
|   - Model Catalog & Options (/video/models, /video/options)                             |
|   - Video Job Submission & Pre-flight Validation (/video/generate)                      |
|   - Job Status Polling & History (/video/jobs, /video/jobs/{id})                        |
|   - Admin Model Registry Management (/admin/models, /admin/models/{id})                 |
+-----------------------------------------------------------------------------------------+
         |                                |                                   |
         v                                v                                   v
+------------------+             +--------------------+              +--------------------+
|  Pricing Engine  |             | Dual-Layer Registry|              |  Credit & Billing  |
| PricingService   |             | ModelManagement    |              |   CreditService    |
| - Cost estimation|             | - ManagedVideoModel|              | - Microcredit ledger|
| - Margin guards  |             | - Baseline Fallback|              | - Balance checks   |
| - Budget limits  |             | - Anti-resurrect   |              | - Deduct / Refund  |
+------------------+             +--------------------+              +--------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------------+
|                            SQLite Database (SQLAlchemy Async)                           |
|                       Active database file: video_generator.db                          |
|   - users, api_keys, credit_transactions, monthly_budgets                              |
|   - video_jobs (contains snapshot columns: selected_provider, provider_model_id, etc.) |
|   - managed_video_models (schema defined; migration pending execution)                 |
+-----------------------------------------------------------------------------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------------+
|                                   Worker Architecture                                   |
|   Production Worker: backend.worker (Async task runner)                                 |
|   Mock Worker: backend.mock_worker_entry (Autonomous mock loop for zero-cost dev)       |
|                                                                                         |
|   Provider Adapters (backend/services/providers/):                                      |
|   - FalVideoProvider (WAN 2.1, Kling, Seedance 1.0/1.5, Fast Animated)                  |
|   - HeyGenVideoProvider (Interactive avatars, photo talking heads)                      |
|   - HuggingFaceVideoProvider (Custom checkpoints)                                       |
|   - MockVideoProvider (Synthetic video payloads, instant status transitions)            |
+-----------------------------------------------------------------------------------------+
```

---

## 2. Dual-Layer Model Registry

To allow runtime administration (enable/disable, custom pricing, parameter bounds) without restarting services or losing core capability fallback, the model catalog operates on a dual-layer architecture:

```
[Customer Model Query]
          |
          v
+---------------------------------------+
|  Managed Database Layer Available?    |
+---------------------------------------+
       |                         |
     (Yes)                      (No / Missing Table)
       v                         v
+-----------------------------+  +-------------------------------+
| Check managed_video_models  |  | Use In-Memory Baseline Engine |
| in SQLite database          |  | (video_catalog.py & pricing)  |
+-----------------------------+  +-------------------------------+
       |
       +---> Model explicitly DISABLED/ARCHIVED in DB:
       |        -> EXCLUDED from customer catalog.
       |        -> REJECTED if requested directly for new jobs.
       |        -> Anti-resurrection rule: Never falls back to baseline!
       |
       +---> Model ACTIVE in DB:
       |        -> Managed config OVERRIDES baseline defaults.
       |        -> Custom rates, resolutions, durations, and params applied.
       |
       +---> Model has NO record in DB:
                -> Baseline definition from video_catalog.py is offered as fallback.
```

### Key Components:
- **Authoritative Database Layer:** Represented by `ManagedVideoModelDB` in `backend/models/managed_video_model.py`.
- **Administrative Service:** `ModelManagementService` (`backend/services/model_management_service.py`) handles CRUD operations, validation, toggle states (`is_active`), and archiving.
- **In-Memory Fallback Catalog:** `backend/services/video_catalog.py` and `backend/services/pricing_service.py` provide default baseline models (WAN 2.1, Kling, Seedance, HeyGen).
- **Anti-Resurrection Rule (ADR-002):** If a model exists in the database and is marked `is_active = False` or archived, it is permanently suppressed from customer catalog and new submissions. It is never allowed to resurrect from the in-memory fallback.
- **Graceful Degradation (ADR-003):** If the `managed_video_models` table does not exist in the active SQLite database, operations degrade safely to in-memory baselines without failing startup.

---

## 3. Pricing Calculation & Cost Control Guard

PRISMXP employs a strict, fail-closed financial protection model for generation requests.

### Currency & Unit Precision:
- All financial transactions and balances are stored as **microcredits** ($1\text{ credit} = 100\text{ microcredits}$, where $1\text{ credit} = \$0.01$).
- Prevents floating-point rounding errors and ensures exact integer arithmetic ($1\text{ microcredit} = \$0.0001$).

### Margin & Price Formula:
- Baseline provider cost $C_{\text{base}}$ is determined from model configuration (per-second or flat-rate).
- Target retail pricing incorporates a configurable **target gross margin** defaulting to 50% ($2.0\times$ multiplier):
  $$\text{Retail Price} = \frac{\text{Base Provider Cost}}{1 - \text{Margin}} = \frac{C_{\text{base}}}{1 - \text{Margin}}$$
- Configurable globally via `TARGET_GROSS_MARGIN` in application settings (`backend/config.py`).
- For managed models, administrators can specify explicit overrides for unit costs or retail pricing.

### Strict Non-Zero Guard (ADR-004):
- **Missing or invalid pricing is never treated as zero.**
- If a model's cost cannot be resolved, or evaluates to $\le 0$, the request fails closed:
  - Estimated cost: `None`
  - Generation submission: HTTP 400 Bad Request with `"Unable to determine pricing for selected model and configuration"`.

### Credit Checks and Budget Controls:
1. **Pre-flight Check:** Customer balance must be $\ge \text{estimated generation cost}$.
2. **Monthly Budget Cap:** Total spend within calendar month cannot exceed user's configured ceiling.
3. **Reservation:** Microcredits are deducted/reserved upon job submission.
4. **Refund on Failure:** If worker marks job `FAILED`, reserved credits are automatically refunded.

---

## 4. Provider Adapters and Factory Routing

Generations are routed to concrete adapters via `backend/services/providers/video_provider.py` and `backend/services/providers/fal_video_provider.py`.

### Provider Implementations:
- **`FalVideoProvider`:** Interacts with Fal.ai API for models including:
  - WAN 2.1 (Text-to-Video & Image-to-Video)
  - Kling Video 1.5/1.0
  - ByteDance Seedance 1.0/1.5
- **`HeyGenVideoProvider`:** Interacts with HeyGen API for avatar generation:
  - Photo talking avatar
  - Interactive avatar video rendering
- **`HuggingFaceVideoProvider`:** Communicates with HuggingFace Inference Endpoints.
- **`MockVideoProvider`:** Provides zero-network, local synthetic video generation for fast testing and offline development.

### Provider Resolution Logic:
1. Job submission receives customer `model_id`.
2. Model definition resolved from Managed Registry (or baseline fallback).
3. Provider adapter looked up by `provider` field (`fal`, `heygen`, `huggingface`, `mock`).
4. Parameter schema validation applied against model capabilities (resolution, aspect ratio, duration, generation mode).

---

## 5. Job Lifecycle & Snapshot Immutability (ADR-005 & ADR-006)

Jobs maintain immutable execution snapshots to guarantee determinism, auditability, and worker isolation:

```
[Customer Submits Job]
         |
         v
+-------------------------------------------------------+
| Capture Configuration Snapshot:                       |
| - selected_provider (e.g., 'fal')                     |
| - provider_model_id (e.g., 'fal-ai/wan/v2.1/t2v')     |
| - cost_microcredits (e.g., 500,000)                   |
| - generation_params (prompt, resolution, duration...) |
| - status = 'queued'                                   |
+-------------------------------------------------------+
         |
         v
+-------------------------------------------------------+
| Write to SQLite video_jobs table                      |
+-------------------------------------------------------+
         |
         |----------------------------------------------+
         |                                              |
         v                                              v
[Admin Disables Model in DB]                   [Worker Picks Up Job]
   - Future jobs: blocked                        - Reads snapshot from video_jobs
   - Existing job: UNAFFECTED                    - Executes original provider endpoint
                                                 - Cost ledger already settled
```

### Safety Guarantees:
- **Worker Determinism:** Workers read `selected_provider`, `provider_model_id`, and `cost_microcredits` directly from the job record, never re-resolving from the live registry.
- **Deletion Prevention:** A managed model cannot be deleted if historical or active jobs reference its ID. It must be archived instead.

---

## 6. Worker Execution Architecture

The backend supports two worker runtimes:

1. **Production Worker (`backend/worker.py`):**
   - Polls `video_jobs` table for `status = 'queued'`.
   - Dispatches async API requests to real external providers.
   - Polls provider task status until completion or failure.
   - Downloads/records output video URLs and marks job `completed`.

2. **Autonomous Mock Worker (`backend.mock_worker_entry`):**
   - Self-contained background runner for local development and offline testing.
   - Automatically claims queued jobs, simulates rendering lifecycle with timed state updates (`queued` $\to$ `processing` $\to$ `completed`), and attaches valid synthetic video links.
   - Requires zero provider credentials and incurs zero API cost.

---

## 7. Operational Status & Verified Verification

| Component | Architecture Status | Verification Evidence |
|---|---|---|
| In-Memory Model Catalog | Active / Operational | Verified by unit & routing test suites |
| Pricing & Cost Guard | Active / Operational | 71/71 passing backend tests |
| Dual-Layer Registry Service | Implemented / Verified in-memory | `tests/test_phase4_managed_registry_integration.py` (7/7 passed) |
| Managed DB Table Migration | **Pending Execution** | Migration script exists; active DB unmigrated |
| Admin Models UI | **Known Issue (500 Error)** | Under diagnosis (see `NEXT_TASK.md`) |
| Frontend Generation Studio | Active / Operational | 52/52 passing Jest tests |
