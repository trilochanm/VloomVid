# Next Task Specification

**Current Task:** TASK-2026-10-31-01: Architecture Phase 2 — Job Lifecycle Reliability & Worker Resilience  
**Status:** **Completed — Ready for Product Owner Signoff**  
**Assigned Roles:**
- **Product Owner & Technical Lead:** User (Final Approval Authority)
- **Implementer & Tester:** Antigravity

---

## 1. Summary of Completed Milestone: Job Lifecycle Reliability

### 1.1. Verified Lifecycle Hardenings
- **Job State Machine Integrity:** Enforced atomic state transitions in `VideoJobRepository` so that only `queued` jobs can transition to `processing`. Terminal states (`completed`, `failed`, `cancelled`) strictly reject invalid transitions. `VideoWorker.process()` returns `VideoJob` domain entity across all completion states.
- **Duplicate Protection & Submission Idempotency:** Added support for `Idempotency-Key` and `X-Idempotency-Key` headers on `POST /api/v1/videos` and `POST /api/v1/videos/image-to-video`. Lookups prevent duplicate charges and duplicate job generation. Idempotent image-to-video submissions safely unlink redundant uploaded images.
- **Worker Concurrency & Re-execution Guard:** Prevented competing worker threads/processes from claiming or reprocessing already-active jobs.
- **Transient Provider Failure Retry:** Network disconnects, connection errors, and provider timeouts are retried up to `max_retries` with exponential backoff prior to provider acceptance. Quota errors fail closed immediately.
- **Worker Restart Resilience & Stale Job Recovery:** Added `recover_stale_jobs()` to `JobManager` and `VideoWorker`, hooked into `WorkerLoop.start()` and periodic poll. Restarts safely re-queue orphaned jobs lacking provider request IDs, while jobs exceeding `VIDEO_GENERATION_TIMEOUT_SECONDS` (900s) are failed and refunded.
- **Refund Invariance:** All terminal failures trigger automated refunds via deterministic UUID5 ledger references, ensuring zero duplicate refunds.

---

## 2. Test Verification Evidence

- **Dedicated Lifecycle Reliability Suite:** `tests/test_phase2_job_lifecycle_reliability.py` (12/12 passed in 3.93s).
- **Core Worker & Regression Suites:** 150/150 passed across all 16 test files in 16.89s (`test_customer_model_options.py`, `test_heygen_flux_fal_integration.py`, `test_seedance_integration.py`, `test_fal_pricing_capabilities.py`, `test_heygen_routing.py`, `test_image_video_workflow.py`, `test_admin_model_management.py`, `test_fal_heygen_adapter.py`, `test_phase4_managed_registry_integration.py`, `test_seedance_veo_fast_registration.py`, `test_worker_lifecycle.py`, `test_worker_refunds.py`, `test_worker_retry.py`, `test_worker_phase4.py`, `test_worker_loop.py`, `test_phase2_job_lifecycle_reliability.py`).
- **Frontend Suites:** 72/72 passed in 630ms (exit code 0).
- **Frontend TypeScript Compilation:** 0 errors (exit code 0).
- **Zero Paid Generation Requests:** All tests executed using non-billable local mocks and isolated test databases.

---

## 3. Next Recommended Task

**Task Identifier:** TASK-2026-11-01-01: Admin Model Management Table Migration & End-to-End Live Validation  
**Objective:** Execute the pending Alembic database migration to create `managed_video_models` on the active SQLite database (`video_generator.db`), and verify the Admin Model Management UI (`/admin/models`) end-to-end.  
**Precondition:** Requires explicit user approval prior to running database migration on `video_generator.db`.
