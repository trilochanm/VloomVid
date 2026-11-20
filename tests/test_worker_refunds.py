from uuid import uuid4

from backend.database.models import CreditLedgerEntryDB
from backend.models.video_job import JobStatus
from backend.services.credit_service import CreditService
from backend.services.job_manager import JobManager
from backend.worker import VideoWorker


class FailingVideoService:
    def generate(self, prompt, *, model, duration_seconds):
        raise RuntimeError("Simulated permanent provider failure")


class SuccessfulVideoService:
    def generate(self, prompt, *, model, duration_seconds):
        return "mock-output.mp4"


def create_charged_job(db, *, user_id: str, charge: int = 2000):
    credits = CreditService(db)
    credits.grant_credits(
        user_id=user_id,
        amount_microcredits=10000,
        entry_type="subscription",
        reference_id=f"seed-{uuid4()}",
    )

    job = JobManager(db).create_job(
        user_id=user_id,
        prompt="A mock video",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
    )
    credits.charge_credits(
        user_id=user_id,
        amount_microcredits=charge,
        reference_id=job.id,
        description="Video generation",
    )
    db.commit()
    return job


def test_terminal_failure_refunds_only_its_charge_once(db):
    user_id = f"refund-user-{uuid4().hex}"
    job = create_charged_job(db, user_id=user_id)
    job_id = str(job.id)
    credits = CreditService(db)

    credits.charge_credits(
        user_id=user_id,
        amount_microcredits=1000,
        reference_id="unrelated-job",
        description="Unrelated generation",
    )
    db.commit()

    worker = VideoWorker(
        db=db,
        video_service=FailingVideoService(),
        max_retries=0,
        retry_delay=0,
    )
    result = worker.process(job_id)

    assert result.status == JobStatus.FAILED
    assert credits.get_balance(user_id) == 9000

    first_refund = credits.refund_failed_generation(job_id)
    second_refund = credits.refund_failed_generation(job_id)

    assert first_refund is not None
    assert second_refund is not None
    assert first_refund.id == second_refund.id
    assert first_refund.entry_type == "refund"
    assert first_refund.reference_id == job_id
    assert first_refund.amount_microcredits == 2000

    refunds = (
        db.query(CreditLedgerEntryDB)
        .filter(
            CreditLedgerEntryDB.entry_type == "refund",
            CreditLedgerEntryDB.reference_id == job_id,
        )
        .all()
    )
    assert len(refunds) == 1

    job_ledger = [
        entry
        for entry in credits.repository.get_ledger(user_id)
        if entry.reference_id == job_id
    ]
    assert {entry.entry_type for entry in job_ledger} == {
        "generation",
        "refund",
    }
    assert sum(entry.amount_microcredits for entry in job_ledger) == 0


def test_successful_generation_is_not_refunded(db):
    user_id = f"success-user-{uuid4().hex}"
    job = create_charged_job(db, user_id=user_id)

    worker = VideoWorker(
        db=db,
        video_service=SuccessfulVideoService(),
        max_retries=0,
        retry_delay=0,
    )
    result = worker.process(job.id)

    assert result.status == JobStatus.COMPLETED
    assert CreditService(db).get_balance(user_id) == 8000
    assert (
        db.query(CreditLedgerEntryDB)
        .filter(
            CreditLedgerEntryDB.entry_type == "refund",
            CreditLedgerEntryDB.reference_id == job.id,
        )
        .count()
        == 0
    )