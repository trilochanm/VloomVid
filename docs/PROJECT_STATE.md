# Project State & Verified Status

**Project:** PRISMXP AI Video Generator  
**Workspace:** `F:\Trilochan\ai-video-generator`  
**Last Updated:** October 29, 2026  
**Status Baseline:** HeyGen Video & FLUX 3 Max Integration Complete  

---

## 1. Verified Facts vs. Assumptions Matrix

| Status Category | Definition |
| :--- | :--- |
| **Verified Fact** | Directly confirmed via file inspection, directory listing, or passing automated test suites in `.venv`. |
| **Assumption** | Inferred from code structure or comments, but not directly proven by end-to-end runtime execution. |
| **Requires Runtime Verification** | Code exists, but has a reported failure or has not been exercised against the live SQLite database. |

---

## 2. Model Scope & Eligibility Status Matrix

| Model | Baseline Identifier | Registry Status | Generation Mode | Upstream Fal.ai Endpoint | Pricing Status | Capabilities & Constraints | Mock E2E Test | Customer Selectable | External Blocker / Gating |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **heygen-video** | `heygen-video` | Active | `text-to-video` | `heygen/heygen-video/text-to-video` | Verified ($0.034/s -> 34 cr @ 5s) | Durations: 5s, 10s, 15s; Res: 720p native; AR: 16:9, 9:16, 1:1; Native Audio: Yes; Dialogue: Yes; adapter omits avatar & duration | **PASSED** | **YES** | None |
| **ovi** | `ovi` | Active | `text-to-video`, `image-to-video` | `fal-ai/ovi`, `fal-ai/ovi/image-to-video` | Verified ($0.20 flat / video -> 40 cr) | Durations: 5s; Res: none; AR: none; Native Audio: Yes; Dialogue: Yes; adapter omits duration & generate_audio | **PASSED** (T2V & I2V) | **YES** | None |
| **wan** | `wan` | Active | `text-to-video` | `fal-ai/wan-25-preview/text-to-video` | Verified ($0.05-$0.15/s by resolution) | Durations: 5s, 10s; Res: 480p, 720p, 1080p; AR: 16:9, 9:16, 1:1; Audio: No | **PASSED** | **YES** | None |
| **flux-3-max** | `flux-3-max` | Active | `text-to-video` | `blackforestlabs/flux-3-max/text-to-video` | Verified ($0.170/s @ 720p -> 170 cr; $0.290/s @ 1080p -> 290 cr) | Durations: 5s, 10s; Res: 720p, 1080p; AR: 16:9, 9:16, 1:1; Native Audio: Yes; Image-to-video: Disabled | **PASSED** | **YES** | None |
| **kling** | `kling` | Active | `image-to-video` | `fal-ai/kling-video/v2.5-turbo/pro/image-to-video` | Verified ($0.07/s, $0.35/5s) | Durations: 5s, 10s; Res: none (fixed); AR: none; Audio: No | **PASSED** | **YES** | None |
| **seedance-2.5** | `seedance-2.5` | Active | `text-to-video` | `bytedance/seedance-2.5/us/text-to-video` | Verified token rate ($0.0214 / 1k tokens -> 369.79 cr @ 4s 720p) | Durations: 4-30s; Res: 480p, 720p; AR: 6 ratios; Audio: Yes; I2V: Disabled | **PASSED** (T2V) | **YES** | Active with US regional endpoint; verified token math |
| **seedance** (legacy) | `seedance` | Disabled (Retired) | N/A | `fal-ai/bytedance/seedance/v1/pro/text-to-video` | Unverified | Retired endpoint | N/A | **NO** (Fail-closed) | Endpoint deprecated; superseded by Seedance 2.5 |
| **veo** (legacy) | `veo` | Disabled (Retired) | N/A | `fal-ai/veo3` | Legacy rate | Retired endpoint | N/A | **NO** (Fail-closed) | Endpoint deprecated |
| **veo-3.1-fast** | `veo-3.1-fast` | Registered (Gated) | `text-to-video` | `fal-ai/veo3.1/fast` | Verified ($0.10-$0.35/s by res/audio) | Durations: 4s, 6s, 8s; Res: 720p, 1080p, 4K; AR: 16:9, 9:16; Audio: Yes; I2V: Disabled; `s` suffix & `4k` normalized | **PASSED** (Unit/Pricing/Serialization) | **NO** (Fail-closed) | Gated by `FAL_VEO_31_FAST_ENABLED=False`; deprecates Nov 17, 2026; requires Google Veo whitelist |
| **veo-3.1-standard** | `veo-3.1-standard` | Disabled | `text-to-video`, `image-to-video` | `fal-ai/veo3.1`, `fal-ai/veo3.1/image-to-video` | Unverified | Requires Google Veo whitelist | N/A | **NO** (Fail-closed) | Requires Google Veo account access on Fal.ai & verified pricing |

---

## 3. Component Implementation Status

### 3.1. Registry & Catalog Integration
* **HeyGen Video on Fal.ai (`heygen-video`):** Registered with `fal_model_id="heygen/heygen-video/text-to-video"`, $0.034/s rate, `adapter_config={"requires_avatar": False, "omit_duration": True, "omit_generate_audio": True}`. Decoupled from talking avatar requirements.
* **FLUX 3 Max on Fal.ai (`flux-3-max`):** Registered with `fal_model_id="blackforestlabs/flux-3-max/text-to-video"`, standard rates ($0.170/s @ 720p, $0.290/s @ 1080p), `supports_text_to_video=True`, `supports_image_to_video=False`.
* **Dynamic Catalog Accessors (`backend/services/video_catalog.py`):** Derived dynamically from `list_models()`.
* **Pricing Service & Database Seed (`backend/services/pricing_service.py`, `backend/database/seed.py`):**
  * Seeded `fal_heygen_video_text` ($0.034/s) and `fal_flux_3_max_text` ($0.170/s @ 720p, $0.290/s @ 1080p).
  * Strict fail-closed pricing invariant preserved: models without active pricing in `ModelPricingDB` or `ManagedVideoModelDB` raise `ValueError` and are never exposed as free ($0.00).


### 3.3. Job Lifecycle Reliability & Worker Resilience (Phase 2 Architecture)
* **Job State Machine:** Enforced atomic transitions (`queued` -> `processing` -> `completed` / `failed` / `cancelled`). Prohibited invalid transitions from terminal states. `VideoWorker.process()` strictly returns `VideoJob` domain model.
* **Submission Idempotency Guard:** `POST /api/v1/videos` and `POST /api/v1/videos/image-to-video` accept `Idempotency-Key` and `X-Idempotency-Key`. Re-submitting returns the active/completed job without duplicate ledger deductions or duplicate worker executions. Image-to-video idempotency cleans up redundant duplicate uploads immediately.
* **Duplicate Worker Claim & Execution Prevention:** `mark_processing` enforces that only `status == 'queued'` jobs can be claimed. Competing workers attempting to start or reprocess claimed jobs receive `ValueError` without spawning redundant generation tasks.
* **Transient Error Retry & Recovery:** Network timeouts, socket resets, and transient provider outages are retried up to `max_retries` with exponential backoff before external request acceptance. Quota errors and provider-accepted jobs fail closed immediately.
* **Stale & Interrupted Job Recovery:** `JobManager.recover_stale_jobs()` automatically runs on `WorkerLoop.start()` and periodically during polling. Re-queues unaccepted interrupted jobs after worker restarts; automatically fails and refunds abandoned jobs exceeding `VIDEO_GENERATION_TIMEOUT_SECONDS` (900s).
* **Refund Invariance & Idempotency:** Credit refund entries use deterministic UUID5 namespace hashes, guaranteeing exact single-refund execution even under repeated failure triggers.

### 3.2. Customer Interface (`frontend/app/VideoGenerator.tsx`)
* **Workflow Mode Separation:**
  * **Text-to-Video Selector:** `heygen-video` (34 cr), `ovi` (40 cr), `wan` (100 cr), `flux-3-max` (170 cr). Ordered in strictly ascending customer credit cost.
  * **Image-to-Video Selector:** `ovi` (40 cr), `kling` (70 cr).
* **Decoupled UI Controls:** Resolution and aspect ratio dropdowns are omitted for models without resolution choices (Ovi, Kling, HeyGen Video). Audio checkbox renders independently when `selectedOption.supports_audio === true`.

---

## 4. Test Verification Evidence

### Backend Pytest Suites
Command:
```powershell
.venv\Scripts\python.exe -m pytest tests/test_customer_model_options.py tests/test_heygen_flux_fal_integration.py tests/test_seedance_integration.py tests/test_fal_pricing_capabilities.py tests/test_heygen_routing.py tests/test_image_video_workflow.py tests/test_admin_model_management.py tests/test_fal_heygen_adapter.py tests/test_phase4_managed_registry_integration.py
```
* **Result:** **124 passed**, 1 warning in 21.38s (Exit code 0).

### Frontend Test Suites (Node Test Runner)
Command:
```powershell
npm --prefix frontend test
```
* **Result:** **72 passed**, 0 failed across all suites in 615ms (Exit code 0).

### TypeScript Compilation Check
Command:
```powershell
node frontend/node_modules/typescript/bin/tsc --project frontend/tsconfig.json --noEmit
```
* **Result:** **0 errors**, exited with code 0.
