# Video model integration

## Models and enablement

WAN 2.5 text-to-video and Kling 2.5 Turbo Pro image-to-video use the existing
fal.ai adapter and provider worker. Seedance 2.5 text-to-video and
image-to-video use the verified fal.ai endpoints
`bytedance/seedance-2.5/text-to-video` and
`bytedance/seedance-2.5/image-to-video`.

Set `FAL_KEY` in the backend environment; never add it to frontend configuration
or log its value. Seedance is disabled by default. Set
`FAL_SEEDANCE_25_ENABLED=true` only after confirming access for the deployed fal
account. Veo 3.1 entries remain disabled until endpoint input schemas and
account access are verified. A disabled model is not accepted by the create API.

WAN 2.5 text-to-video supports 5- and 10-second generations, 480p/720p/1080p,
and 16:9/9:16/1:1 aspect ratios. Resolution and aspect ratio are sent explicitly
to fal.ai and WAN estimates use the selected resolution: $0.05/sec at 480p,
$0.10/sec at 720p, and $0.15/sec at 1080p. An estimate is unavailable if its
resolution is missing or unsupported.

Kling 2.5 Turbo Pro image-to-video supports 5- and 10-second generations at
$0.35 for 5 seconds and $0.07 for each additional second. Its selected endpoint
does not expose controllable audio generation, so the UI and API do not offer
that capability.

## Pricing and limits

Run the Alembic migration before deploying code using the new job/pricing
metadata:

```powershell
alembic upgrade head
```

Then seed model pricing with the existing script:

```powershell
python -m backend.database.seed
```

Seedance pricing is modeled at USD 0.0214 per 1,000 generated tokens, with the
documented token estimate `(height * width * duration_seconds * 24) / 1024`.
The estimate requires an explicit supported resolution and aspect ratio. It is
an estimate, not a provider usage report. The Seedance pricing records include
fal.ai source URLs and should be reviewed against current provider prices before
production billing.

`VIDEO_MAX_JOB_COST_USD` limits estimated provider cost per job (default 5.00).
`VIDEO_MAX_USER_MONTHLY_COST_USD` limits estimated provider cost per user per
calendar month (default 20.00). Values are backend environment variables and
should be set conservatively for testing. Estimates are reserved as persisted
job costs; provider-reported actual usage is not currently returned by the
adapter.

Credit conversion remains 100 microcredits per credit and USD 0.01 per credit.
The pricing service applies a 50% target gross margin when computing customer
value; the API returns the provider-cost estimate separately from charged
credits.

## Automated tests

Run the focused backend tests without paid inference:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests\test_mock_worker_entry.py tests\test_api_worker_e2e.py tests\test_image_video_workflow.py tests\test_worker_retry.py tests\test_fal_pricing_capabilities.py
```

The test suite uses local database fixtures and mocked provider services. It
does not apply migrations or contact fal.ai. Apply schema migrations explicitly
as a deployment operation, not as part of these tests.

## Isolated mock worker (development only)

Never use `backend.worker_entry` for mock testing: it reads the configured
application database and claims the oldest queued job globally. The dedicated
`backend.mock_worker_entry` refuses to start unless all of the following hold:

- `VIDEO_PROVIDER=mock` is explicitly set.
- `DATABASE_URL` and `VIDEO_MOCK_WORKER_DATABASE_URL` identify the same
  absolute, file-backed SQLite database under the project `.mock-worker`
  directory.
- `OUTPUT_DIR` and `VIDEO_MOCK_WORKER_OUTPUT_DIR` identify the same directory
  under `.mock-worker`, separate from the database file.
- The database is new or carries the mock-worker isolation marker created by
  this entry point. An existing unmarked database is rejected.

The mock entry point creates missing tables only in that isolated database; it
does not run migrations. Mock mode bypasses Fal credential gating for the
existing priced WAN/Kling options and routes generation through the local mock
provider, including image-to-video. The mock provider validates that an input
image file exists and creates a synthetic local video; it does not upload the
image or call any inference provider.

Example PowerShell setup from the repository root:

```powershell
$mockDb = Join-Path (Get-Location) '.mock-worker\video_generator.db'
$mockOutput = Join-Path (Get-Location) '.mock-worker\outputs'
$env:DATABASE_URL = 'sqlite:///' + ($mockDb -replace '\\', '/')
$env:VIDEO_MOCK_WORKER_DATABASE_URL = $env:DATABASE_URL
$env:OUTPUT_DIR = $mockOutput
$env:VIDEO_MOCK_WORKER_OUTPUT_DIR = $mockOutput
$env:VIDEO_PROVIDER = 'mock'

# Initialize the isolated schema and safety marker; this does not start a worker.
.\.venv\Scripts\python.exe -m backend.mock_worker_entry --initialize-only

# After creating/queuing test jobs in this isolated database, process at most one.
.\.venv\Scripts\python.exe -m backend.mock_worker_entry --once
```

The continuous mock loop is available by omitting `--once`, but only against
the same validated `.mock-worker` database and output directory. Ensure that
the development API, if used to create test jobs, is configured with these
same `DATABASE_URL`, `OUTPUT_DIR`, and `VIDEO_PROVIDER` values. The production
worker entry point must not be used for this workflow.

## Real-provider smoke tests

There is no automatic paid smoke-test command. Do not run real generation in
CI. Any future smoke-test workflow must require explicit operator opt-in, an
available provider credential, a supported shortest duration, and a hard
maximum spend before submitting a provider request. Confirm account access and
record actual provider cost and latency before enabling a model for customers.
