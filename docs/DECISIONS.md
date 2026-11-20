# PRISMXP AI Video Generator — Architecture Decision Records (ADRs)

**Last Updated:** 2026-10-27  
**Workspace:** `F:\Trilochan\ai-video-generator`  
**Related Documents:**
- [`docs/ARCHITECTURE.md`](file:///f:/Trilochan/ai-video-generator/docs/ARCHITECTURE.md) (System architecture & data flow)
- [`docs/AI_COLLABORATION.md`](file:///f:/Trilochan/ai-video-generator/docs/AI_COLLABORATION.md) (Collaboration roles & safety policies)
- [`docs/PROJECT_STATE.md`](file:///f:/Trilochan/ai-video-generator/docs/PROJECT_STATE.md) (Current verified status & blockers)

---

## Index of Decisions

- [ADR-001: Database-First Dual-Layer Model Precedence](#adr-001-database-first-dual-layer-model-precedence)
- [ADR-002: Intentional Disablement Authority (Anti-Resurrection Rule)](#adr-002-intentional-disablement-authority-anti-resurrection-rule)
- [ADR-003: Graceful Table Absence Fallback for Zero-Downtime Resilience](#adr-003-graceful-table-absence-fallback-for-zero-downtime-resilience)
- [ADR-004: Fail-Closed Pricing Guard for Missing or Non-Positive Rates](#adr-004-fail-closed-pricing-guard-for-missing-or-non-positive-rates)
- [ADR-005: Creation-Time Job Cost and Endpoint Snapshotting](#adr-005-creation-time-job-cost-and-endpoint-snapshotting)
- [ADR-006: Historical Job Integrity & Model Deletion Prevention](#adr-006-historical-job-integrity--model-deletion-prevention)
- [ADR-007: Provider Secret Protection (Zero Plaintext Exposure)](#adr-007-provider-secret-protection-zero-plaintext-exposure)
- [ADR-008: Isolated Autonomous Mock Worker for Offline Development](#adr-008-isolated-autonomous-mock-worker-for-offline-development)
- [ADR-009: Consolidation of HeyGen Under Fal.ai and Retirement of Direct HeyGen UI](#adr-009-consolidation-of-heygen-under-fal-ai-and-retirement-of-direct-heygen-ui)
- [ADR-010: Dynamic Speech-Driven Duration and Avatar Configuration in Fal Provider Adapter](#adr-010-dynamic-speech-driven-duration-and-avatar-configuration-in-fal-provider-adapter)
- [ADR-011: Job Lifecycle Reliability, Request Idempotency, and Stale Job Recovery](#adr-011-job-lifecycle-reliability-request-idempotency-and-stale-job-recovery)

---

## ADR-001: Database-First Dual-Layer Model Precedence

### Context
The application originally relied on hardcoded model definitions in `backend/services/video_catalog.py` and `backend/services/pricing_service.py`. Admins require the ability to register new models, tune parameters, and adjust retail pricing dynamically at runtime without deploying code.

### Decision
Implement a dual-layer precedence system:
1. When available, the active database (`managed_video_models`) is the authoritative source of truth.
2. If a model exists in the database, its active configuration completely overrides any matching in-memory baseline.
3. If a model does not exist in the database, the system falls back to the in-memory baseline catalog.

### Consequences
- **Positive:** Enables zero-downtime administrative updates to model parameters, pricing, and availability.
- **Negative:** Requires careful coordination between DB entities and code fallbacks to avoid schema drift.

---

## ADR-002: Intentional Disablement Authority (Anti-Resurrection Rule)

### Context
If an admin disables or archives a model in the managed database that also exists as a hardcoded baseline (e.g., `wan-2.1-t2v`), falling back to the baseline would unintentionally reactivate the disabled model for customer submissions.

### Decision
Enforce a strict anti-resurrection rule:
- If a model record exists in `managed_video_models` with `is_active = False` or `is_archived = True`, it is explicitly excluded from customer catalog queries (`/video/models`, `/video/options`).
- Direct submission requests (`/video/generate`) for an inactive or archived model are rejected with HTTP 400 Bad Request.
- Baseline fallback is permitted **only** when no database record exists for that model ID.

### Consequences
- **Positive:** Administrative intent is strictly honored; disabled models cannot inadvertently be submitted by users.
- **Negative:** Admins must remember to reactivate a model in the database rather than simply removing code flags.

---

## ADR-003: Graceful Table Absence Fallback for Zero-Downtime Resilience

### Context
During initial deployment, container restarts, or pending migrations, the `managed_video_models` table may not yet exist in SQLite. Crashing on startup or failing every customer request if the table is absent would create unnecessary downtime.

### Decision
Catch SQLite operational errors (`no such table: managed_video_models` or `NoSuchTableError`) inside `ModelManagementService`:
- When the table is absent, log a warning and return baseline in-memory models.
- When the table is present, enforce standard dual-layer precedence and the anti-resurrection rule.
- Never crash the API or worker service simply because the managed table has not yet been migrated.

### Consequences
- **Positive:** Maximum system availability and graceful degradation during phased rollouts.
- **Negative:** Administrative overrides remain inactive until the database migration is explicitly executed.

---

## ADR-004: Fail-Closed Pricing Guard for Missing or Non-Positive Rates

### Context
Generative AI providers bill per second or per generation. If a new or misconfigured model has missing, malformed, or zero pricing, treating the cost as zero could result in customers generating videos for free while the platform incurs external API billing.

### Decision
Implement a strict fail-closed financial guard in `PricingService` and `routes.py`:
- Missing or unresolved pricing is **never** treated as zero ($0.00).
- If retail cost evaluates to $\le 0$ or `None`, the pricing engine returns `None`.
- The generation endpoint (`/video/generate`) validates that `estimated_cost is not None and estimated_cost > 0`. If invalid, the request is rejected immediately with HTTP 400.

### Consequences
- **Positive:** Eliminates accidental financial leakage and unauthorized free usage.
- **Negative:** Misconfigured models cannot be tested by users until valid pricing parameters are supplied.

---

## ADR-005: Creation-Time Job Cost and Endpoint Snapshotting

### Context
Video generation is an asynchronous process that may take minutes or hours. If an admin edits model rates, changes provider routing, or disables a model while a job is queued or processing, re-evaluating pricing or endpoints mid-flight would cause billing discrepancies and worker crashes.

### Decision
Snapshot all critical execution and billing parameters onto `VideoJobDB` at submission time:
- `selected_provider`: The exact provider adapter handling the job (e.g., `fal`).
- `provider_model_id`: The exact remote endpoint/model identifier.
- `cost_microcredits`: The exact microcredits reserved from the user's ledger.
- `generation_params`: Immutable snapshot of resolution, duration, aspect ratio, prompt, and options.
Workers must execute against the snapshot, never re-querying the live catalog for execution parameters.

### Consequences
- **Positive:** Deterministic execution, auditability, and immunity to concurrent admin updates.
- **Negative:** Increased storage per job record (negligible in practice).

---

## ADR-006: Historical Job Integrity & Model Deletion Prevention

### Context
Allowing hard deletion of a `ManagedVideoModelDB` record whose ID is referenced by active or historical `video_jobs` would violate foreign key constraints and corrupt job history.

### Decision
Enforce soft-archival over hard deletion:
- `ModelManagementService.delete_model()` must query `video_jobs` for existing references.
- If references exist, hard deletion is blocked; the model must be archived (`is_archived = True`, `is_active = False`).
- Archived models remain in the database for auditing and historical display but are excluded from active operations.

### Consequences
- **Positive:** Complete data integrity and audit trail preservation.
- **Negative:** The managed models table retains inactive rows indefinitely.

---

## ADR-007: Provider Secret Protection (Zero Plaintext Exposure)

### Context
Provider API keys (`FAL_KEY`, `HEYGEN_API_KEY`, `HF_TOKEN`) and admin secrets must be protected from leakage via API responses, client payloads, logs, and development documentation.

### Decision
Enforce strict boundaries:
- Model management endpoints (`/admin/models`) return masked or scrubbed metadata; secrets are never sent to the browser.
- Customer-facing endpoints (`/video/models`, `/video/options`) receive only safe public attributes (resolutions, durations, credit costs).
- Test suites and AI documentation must never contain real keys or plaintext credentials.

### Consequences
- **Positive:** Prevents credential compromise and complies with security standards.
- **Negative:** Admins cannot inspect existing raw keys via the UI; keys must be updated via secure input fields or environment configs.

---

## ADR-008: Isolated Autonomous Mock Worker for Offline Development

### Context
Running full end-to-end tests and local UI development against live external AI providers incurs costs, consumes rate limits, and requires external internet connectivity.

### Decision
Maintain a fully autonomous, offline mock runtime:
- `backend.mock_worker_entry` runs a standalone loop processing jobs when `VIDEO_PROVIDER=mock`.
- Synthetic video URLs and instant state transitions simulate real provider lifecycles.
- Production and mock worker runtimes share identical database schemas and state machine logic.

### Consequences
- **Positive:** Fast, zero-cost developer workflows and repeatable integration testing.
- **Negative:** Mock testing cannot detect upstream provider API schema shifts; mock fixtures must be kept up to date.

---

## ADR-009: Consolidation of HeyGen Under Fal.ai and Retirement of Direct HeyGen UI

### Context
HeyGen models and digital avatar capabilities (e.g., Avatar 4, Avatar 5 digital twin, image-to-video, video agent) are directly hosted and accessible through Fal.ai using the unified `FAL_KEY`. Maintaining a separate, direct HeyGen integration increases operational overhead, requires managing independent API keys and billing accounts, and complicates the admin model registration workflow. 

### Decision
1. **Consolidate HeyGen under Fal.ai:** Designate Fal.ai as the preferred provider (`is_preferred: true`) for all supported generative video and avatar models, including Fal-hosted HeyGen endpoints (e.g., `fal-ai/heygen/avatar5/digital-twin`).
2. **Retire Direct HeyGen from Active UI:** Remove direct HeyGen (`heygen`) from the active provider choices in the new-model registration modal and filter cards. Keep Hugging Face (`huggingface`) and Offline Mock (`mock`) as distinct, active provider selections.
3. **Preserve Backward Compatibility:** Retain the internal `heygen` provider ID, `HeyGenVideoProvider` adapter class, factory routing, and existing tests intact. Do not delete or rename internal provider symbols. The API continues to accept `heygen` internally for legacy configurations and historical job queries.
4. **Preserve Baseline Catalog:** Retain existing baseline in-memory models (`VIDEO_MODELS["heygen"]`) unchanged until Fal-hosted replacement models are fully registered, validated, and approved.
5. **Deferred Managed Registration:** Introduce Fal-hosted HeyGen avatar endpoints through the managed-model architecture (`managed_video_models`) only after database migration is explicitly authorized.

### Consequences
- **Positive:** Simplifies provider configuration for operators; unifies billing and API credentials under Fal.ai; prevents accidental direct HeyGen registration while preserving complete backward compatibility for historical jobs and test suites.
- **Negative:** Operators cannot register direct HeyGen API endpoints through the UI without explicitly requesting retired providers or using backend APIs. Custom studio avatars trained exclusively on HeyGen's proprietary web dashboard require Fal-supported endpoint equivalents.


---

## ADR-010: Dynamic Speech-Driven Duration and Avatar Configuration in Fal Provider Adapter

### Context
Standard text-to-video models hosted on Fal.ai (e.g. WAN 2.1, Kling, Seedance) accept a discrete integer string `duration` parameter (e.g. `"5"` or `"10"` seconds). In contrast, talking avatar and digital twin endpoints (e.g. `fal-ai/heygen/avatar5/digital-twin`) require an explicit character profile identifier (`avatar`) and calculate output video duration dynamically from prompt script length (speech synthesis word count) or input audio duration. Sending a fixed string timeline duration to HeyGen digital twin endpoints violates upstream request contracts, and omitting `avatar` causes immediate validation rejection (HTTP 422).

### Decision
1. **Dynamic Avatar Parameter Extraction:** Update `FalVideoProvider._build_generation_arguments` to extract `avatar` from `generation_settings["avatar"]` or model-level `adapter_config["default_avatar"]`. If neither is provided for an avatar/HeyGen model, raise an explicit `ValueError`. Never hardcode an assumed avatar profile string.
2. **Dynamic Speech-Driven Duration (Omit Fixed Duration):** Automatically omit the fixed `"duration"` argument when routing to HeyGen/avatar endpoints, or when `adapter_config["omit_duration"]` is configured.
3. **Propagate `adapter_config`:** Add an `adapter_config: dict` field to the `VideoModel` dataclass and enable `_model_for_job` in `backend/worker.py` to populate it from `ManagedVideoModelDB` when resolving jobs from the database.
4. **Preserve Baseline Provider Behavior:** WAN, Kling, and Seedance models continue to inject discrete `"duration"` strings and exclude avatar fields with zero regressions.

### Consequences
- **Positive:** Enables full compatibility with Fal-hosted HeyGen digital twin endpoints without code duplication or hardcoded magic values; keeps existing WAN and Kling generation completely untouched.
- **Negative:** Operators registering avatar models must ensure either user submissions pass an `avatar` setting or the model registration includes a valid `default_avatar` in `adapter_config`.


---

## ADR-011: Job Lifecycle Reliability, Request Idempotency, and Stale Job Recovery

### Context
Asynchronous video generation jobs must be resilient to network disconnects, rapid duplicate customer submissions, competing worker claims, transient upstream provider errors, and unexpected worker restarts. Previously, repeated submissions triggered duplicate credit charges and duplicate job runs; worker restarts left in-flight jobs in permanent `processing` status; and competing workers could reprocess claimed jobs.

### Decision
1. **State Integrity:** Enforce atomic state transitions in `VideoJobRepository.mark_processing` so only `queued` jobs can transition to `processing`. Ensure `worker.process()` returns `VideoJob` domain model and rejects duplicate processing on already-claimed jobs.
2. **Submission Idempotency:** Support `Idempotency-Key` and `X-Idempotency-Key` headers on `/api/v1/videos` and `/api/v1/videos/image-to-video`. Look up existing jobs by `user_id` and idempotency key stored in `generation_settings`. Return existing job record and charges without duplicate ledger deductions or orphaned image uploads.
3. **Stale Job Recovery:** Implement `recover_stale_jobs()` in `JobManager` and `VideoWorker`. When worker restarts or polls periodically, re-queue interrupted jobs that have no `provider_request_id` (up to 3 recovery attempts before failing), and time out jobs exceeding `VIDEO_GENERATION_TIMEOUT_SECONDS` (900s) with automatic credit refund.
4. **Retry Hardening:** Classify socket/network timeout and connection errors as retryable before provider acceptance, while quota and deterministic errors fail closed immediately.

### Consequences
- **Positive:** Zero duplicate charges on retries, automatic recovery from worker restarts, guaranteed credit refunds for abandoned/timed-out generations, and zero schema migrations required.
- **Negative:** Non-idempotent duplicate submissions without an explicit idempotency key continue to be treated as independent generation requests (standard for variation rendering).
