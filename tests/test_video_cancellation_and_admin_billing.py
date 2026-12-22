"""Isolated verification for Features 3 & 4:
- Feature 3: User-initiated video job cancellation (queued & processing Fal),
  atomic credit refund, worker mid-flight cancellation guard, and SSE live stream.
- Feature 4: Admin Billing, Revenue, Orders, Subscriptions, Webhooks & Audited
  Versioned Plan Catalog Management APIs (RBAC + Billing v1.0 invariants).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.api.app import app
from backend.auth.jwt import create_access_token
from backend.auth.password import hash_password
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import (
    AdminAuditLogDB,
    Base,
    PaymentOrderDB,
    PaymentWebhookEventDB,
    PlanDB,
    PlanPriceDB,
    UserDB,
    UserSubscriptionDB,
    VideoJobDB,
)
from backend.database.repository import CreditRepository, VideoJobRepository
from backend.providers.fal import FalVideoProvider
from backend.worker import VideoWorker


@pytest.fixture
def client(db):
    def override_get_db():
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app, raise_server_exceptions=False) as tc:
            yield tc
    finally:
        app.dependency_overrides.pop(get_db, None)


def _create_user(db, *, role: str = "customer", credits_micro: int = 50_000):
    uid = str(uuid4())
    user = UserDB(
        id=uid,
        email=f"{role}-{uid[:8]}@example.com",
        password_hash=hash_password("StrongPass123!"),
        role=role,
        account_status="active",
        is_active=True,
    )
    db.add(user)
    db.flush()
    repo = CreditRepository(db)
    repo.create_account(uid)
    if credits_micro > 0:
        repo.add_credits(
            user_id=uid,
            amount_microcredits=credits_micro,
            entry_type="welcome_bonus",
            reference_id=f"welcome:{uid}",
            description="Test balance",
        )
    db.commit()
    return user, create_access_token(uid)


# =============================================================================
# FEATURE 3: VIDEO JOB CANCELLATION, WORKER RACE GUARD & LIVE SSE STREAM
# =============================================================================


def test_cancel_queued_and_fal_processing_jobs_refunds_credits_once(
    client, db, monkeypatch
):
    user, token = _create_user(db, credits_micro=20_000)
    other_user, other_token = _create_user(db, credits_micro=20_000)
    repo = CreditRepository(db)

    # 1. Queued job with 5,000 microcredits charged -> balance 15,000
    queued_id = str(uuid4())
    VideoJobRepository(db).create(
        job_id=queued_id,
        user_id=user.id,
        prompt="Queued sunset mountain scene",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
        status="queued",
    )
    repo.deduct_credits(
        user_id=user.id,
        amount_microcredits=5_000,
        entry_type="generation",
        reference_id=queued_id,
        description="Generation charge",
    )
    db.commit()
    assert repo.get_balance(user.id) == 15_000

    # Other user cannot cancel someone else's job (404 ownership isolation)
    not_theirs = client.post(
        f"/api/v1/videos/{queued_id}/cancel",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert not_theirs.status_code == 404
    assert repo.get_balance(user.id) == 15_000

    # Owner cancels queued job -> status='cancelled' and 5,000 microcredits refunded!
    cancel_res = client.post(
        f"/api/v1/videos/{queued_id}/cancel",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"
    assert repo.get_balance(user.id) == 20_000

    # Second cancel on already-cancelled job returns 409 and never double-refunds
    repeat_res = client.post(
        f"/api/v1/videos/{queued_id}/cancel",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert repeat_res.status_code == 409
    assert repo.get_balance(user.id) == 20_000

    # 2. Processing Fal job with provider_request_id
    proc_id = str(uuid4())
    proc_job = VideoJobRepository(db).create(
        job_id=proc_id,
        user_id=user.id,
        prompt="Processing cyberpunk street",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
        status="processing",
    )
    proc_job.provider_request_id = "fal-req-777"
    repo.deduct_credits(
        user_id=user.id,
        amount_microcredits=7_500,
        entry_type="generation",
        reference_id=proc_id,
        description="Generation charge",
    )
    db.commit()
    assert repo.get_balance(user.id) == 12_500

    # 2a. If Fal upstream cancellation fails, return 502 and DO NOT refund prematurely
    def failing_fal_cancel(*, model_id: str, request_id: str):
        raise RuntimeError("Upstream Fal gateway timeout")

    monkeypatch.setattr(FalVideoProvider, "cancel_request", staticmethod(failing_fal_cancel))
    fail_cancel = client.post(
        f"/api/v1/videos/{proc_id}/cancel",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert fail_cancel.status_code == 502
    db.refresh(proc_job)
    assert proc_job.status == "processing"
    assert repo.get_balance(user.id) == 12_500

    # 2b. When Fal upstream cancellation succeeds, mark cancelled & refund atomically
    cancelled_requests: list[tuple[str, str]] = []
    monkeypatch.setattr(
        FalVideoProvider,
        "cancel_request",
        staticmethod(lambda *, model_id, request_id: cancelled_requests.append((model_id, request_id))),
    )
    ok_cancel = client.post(
        f"/api/v1/videos/{proc_id}/cancel",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ok_cancel.status_code == 200
    assert ok_cancel.json()["status"] == "cancelled"
    assert cancelled_requests == [("fal-ai/wan-25-preview/text-to-video", "fal-req-777")]
    assert repo.get_balance(user.id) == 20_000


def test_worker_mid_flight_cancellation_discards_output_and_preserves_cancelled_state(
    tmp_path: Path, monkeypatch
):
    db_file = tmp_path / "worker_cancel_race.sqlite"
    out_dir = tmp_path / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(out_dir))

    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    try:
        job_id = str(uuid4())
        user_id = str(uuid4())

        with SessionFactory() as seed_db:
            seed_db.add(
                UserDB(
                    id=user_id,
                    email=f"race-{user_id[:6]}@example.com",
                    password_hash="hash",
                    is_active=True,
                )
            )
            seed_db.flush()
            repo = CreditRepository(seed_db)
            repo.add_credits(
                user_id=user_id,
                amount_microcredits=10_000,
                entry_type="welcome_bonus",
                reference_id="seed",
            )
            VideoJobRepository(seed_db).create(
                job_id=job_id,
                user_id=user_id,
                prompt="Mid-flight cancelled generation",
                provider="mock",
                model="mock-model",
                duration_seconds=5,
                status="queued",
            )
            repo.deduct_credits(
                user_id=user_id,
                amount_microcredits=4_000,
                entry_type="generation",
                reference_id=job_id,
            )
            seed_db.commit()

        generated_mp4 = out_dir / f"{job_id}.mp4"

        class _MidFlightCancelledVideoService:
            def generate(self, **kwargs):
                # Write MP4 file while user concurrently cancels the job in another session!
                generated_mp4.write_bytes(b"fake-mp4-bytes")
                with SessionFactory() as cancel_sess:
                    VideoJobRepository(cancel_sess).mark_cancelled(job_id, commit=False)
                    CreditRepository(cancel_sess).refund_failed_generation(job_id)
                    cancel_sess.commit()
                return str(generated_mp4)

        worker = VideoWorker(
            db_factory=SessionFactory,
            video_service=_MidFlightCancelledVideoService(),
        )
        result = worker.process_next()
        assert result is not None
        assert result.status.value == "cancelled"
        assert not generated_mp4.exists(), "Orphaned MP4 must be cleaned up when cancelled mid-flight"

        with SessionFactory() as check_db:
            row = check_db.get(VideoJobDB, job_id)
            assert row is not None and row.status == "cancelled"
            assert row.output_path is None
            assert CreditRepository(check_db).get_balance(user_id) == 10_000
    finally:
        engine.dispose()


def test_video_sse_events_endpoint_streams_customer_safe_status_and_enforces_ownership(
    client, db
):
    user, token = _create_user(db)
    _, other_token = _create_user(db)

    job_id = str(uuid4())
    job = VideoJobRepository(db).create(
        job_id=job_id,
        user_id=user.id,
        prompt="SSE live stream check",
        provider="fal",
        model="fal-ai/wan-25-preview/text-to-video",
        duration_seconds=5,
        status="completed",
        estimated_cost_usd_micros=250_000,
        cost_status="estimated",
    )
    job.output_path = "outputs/done.mp4"
    job.provider_request_id = "internal-req-secret"
    db.commit()

    # Unauthenticated & wrong-user rejected
    assert client.get(f"/api/v1/videos/{job_id}/events").status_code == 401
    assert (
        client.get(
            f"/api/v1/videos/{job_id}/events",
            headers={"Authorization": f"Bearer {other_token}"},
        ).status_code
        == 404
    )

    # Owner receives text/event-stream frame and stream terminates cleanly on terminal status
    res = client.get(
        f"/api/v1/videos/{job_id}/events?max_events=3&poll_interval_ms=100",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    body_text = res.text
    assert "event: status" in body_text
    data_line = next(
        line for line in body_text.splitlines() if line.startswith("data: ")
    )
    payload = json.loads(data_line[len("data: ") :])
    assert payload["job_id"] == job_id
    assert payload["status"] == "completed"
    # Strictly customer-safe: no internal cost or provider_request_id leakage
    assert "estimated_cost_usd_micros" not in payload
    assert "provider_request_id" not in payload


# =============================================================================
# FEATURE 4: ADMIN BILLING, REVENUE, SWEEPS & PLAN CATALOG MANAGEMENT
# =============================================================================


def test_admin_billing_rbac_overview_directories_plan_rotation_and_audit_logs(
    client, db, monkeypatch
):
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_admin_key")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp_super_secret_do_not_leak")
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", "whsec_super_secret_do_not_leak")

    customer, customer_token = _create_user(db, role="customer", credits_micro=0)
    admin, admin_token = _create_user(db, role="admin", credits_micro=0)

    db.add(PlanDB(id="free", name="Free", monthly_credits=100, price_cents=0, is_active=True))
    db.commit()

    # 1. RBAC enforcement: 401 unauthenticated, 403 non-admin customer
    assert client.get("/api/v1/admin/billing/overview").status_code == 401
    assert (
        client.get(
            "/api/v1/admin/billing/overview",
            headers={"Authorization": f"Bearer {customer_token}"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/admin/billing/plans",
            headers={"Authorization": f"Bearer {customer_token}"},
            json={
                "id": "studio",
                "name": "Studio",
                "monthly_credit_release": 2500,
                "monthly_amount_cents": 2499,
                "reason": "Unauthorized attempt",
            },
        ).status_code
        == 403
    )

    # 2. Admin creates a new paid plan ('studio') with monthly & annual pricing
    create_plan_res = client.post(
        "/api/v1/admin/billing/plans",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "id": "studio",
            "name": "Studio",
            "monthly_credit_release": 2500,
            "monthly_amount_cents": 2499,
            "annual_amount_cents": 23990,
            "currency": "USD",
            "is_active": True,
            "reason": "Launch Studio tier with monthly and annual USD pricing",
        },
    )
    assert create_plan_res.status_code == 201
    created_plan = create_plan_res.json()
    assert created_plan["id"] == "studio"
    assert created_plan["effective_monthly_credit_release"] == 2500
    assert len(created_plan["active_prices"]) == 2

    # Public /api/v1/plans catalog immediately serves the new plan!
    public_plans = client.get("/api/v1/plans").json()
    studio_public = next(p for p in public_plans if p["id"] == "studio")
    assert studio_public["price_cents"] == 2499
    assert len(studio_public["prices"]) == 2

    # 3. Admin rotates Studio pricing (v1 -> v2) while keeping monthly & annual credit releases synced
    update_plan_res = client.put(
        "/api/v1/admin/billing/plans/studio",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "monthly_credit_release": 3000,
            "monthly_amount_cents": 2999,
            "annual_amount_cents": 28790,
            "reason": "Upgrade Studio allowance to 3000 monthly credits",
        },
    )
    assert update_plan_res.status_code == 200
    updated_plan = update_plan_res.json()
    assert updated_plan["effective_monthly_credit_release"] == 3000
    assert len(updated_plan["active_prices"]) == 2
    assert len(updated_plan["price_history"]) == 4  # 2 inactive v1 + 2 active v2
    for active_p in updated_plan["active_prices"]:
        assert active_p["version"] == 2
        assert active_p["monthly_credit_release"] == 3000

    # 4. Seed paid & refunded orders, ended subscription, and webhook event -> verify overview & sweep
    now = datetime.now(timezone.utc)
    ended_sub_id = str(uuid4())
    db.add(
        UserSubscriptionDB(
            id=ended_sub_id,
            user_id=customer.id,
            plan_id="studio",
            status="active",
            started_at=now - timedelta(days=31),
            current_period_start=now - timedelta(days=31),
            current_period_end=now - timedelta(hours=2),
        )
    )
    db.add_all(
        [
            PaymentOrderDB(
                id=str(uuid4()),
                user_id=customer.id,
                plan_id="studio",
                plan_price_id="studio:monthly:v2",
                billing_interval="monthly",
                provider="razorpay",
                provider_order_id="order_paid_admin_1",
                provider_payment_id="pay_paid_admin_1",
                provider_signature="sig_must_never_leak",
                subscription_id=ended_sub_id,
                amount_cents=2999,
                currency="USD",
                status="paid",
                paid_at=now - timedelta(days=2),
            ),
            PaymentOrderDB(
                id=str(uuid4()),
                user_id=customer.id,
                plan_id="studio",
                plan_price_id="studio:monthly:v1",
                billing_interval="monthly",
                provider="razorpay",
                provider_order_id="order_rfnd_admin_2",
                provider_payment_id="pay_rfnd_admin_2",
                provider_signature="sig_must_never_leak_2",
                amount_cents=2499,
                currency="USD",
                status="refunded",
            ),
            PaymentWebhookEventDB(
                id=str(uuid4()),
                provider="razorpay",
                event_id="evt_admin_check_1",
                event_type="payment.captured",
                provider_order_id="order_paid_admin_1",
                provider_payment_id="pay_paid_admin_1",
                status="processed",
            ),
        ]
    )
    db.commit()

    overview_res = client.get(
        "/api/v1/admin/billing/overview",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert overview_res.status_code == 200
    ov = overview_res.json()
    assert ov["razorpay_key_configured"] is True
    assert ov["razorpay_webhook_configured"] is True
    assert ov["paid_orders_count"] == 1
    assert ov["net_revenue_cents"] == 2999
    assert ov["refunded_orders_count"] == 1
    assert ov["refunded_cents"] == 2499
    assert ov["gross_collected_cents"] == 5498
    assert ov["processed_webhook_events"] == 1
    assert "rzp_super_secret_do_not_leak" not in json.dumps(ov)
    assert "whsec_super_secret_do_not_leak" not in json.dumps(ov)

    orders_res = client.get(
        f"/api/v1/admin/billing/orders?search={customer.email}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert orders_res.status_code == 200
    assert orders_res.json()["total"] == 2
    assert "sig_must_never_leak" not in json.dumps(orders_res.json())

    wh_res = client.get(
        "/api/v1/admin/billing/webhooks",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert wh_res.status_code == 200
    assert wh_res.json()["total"] == 1

    # 5. Trigger manual subscription lifecycle sweep via admin endpoint -> expires ended_sub_id & logs audit
    sweep_res = client.post(
        "/api/v1/admin/billing/sweep-subscriptions",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"reason": "Verify admin lifecycle sweep expires ended Studio subscription"},
    )
    assert sweep_res.status_code == 200
    assert sweep_res.json()["expired"] == 1
    assert db.get(UserSubscriptionDB, ended_sub_id).status == "expired"

    subs_res = client.get(
        "/api/v1/admin/billing/subscriptions?status=expired",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert subs_res.status_code == 200
    assert subs_res.json()["total"] == 1

    # Confirm all 3 admin actions were immutably recorded in AdminAuditLogDB
    audit_actions = [
        log.action
        for log in db.scalars(
            select(AdminAuditLogDB).where(AdminAuditLogDB.admin_user_id == admin.id)
        ).all()
    ]
    assert "admin.billing.create_plan" in audit_actions
    assert "admin.billing.update_plan" in audit_actions
    assert "admin.billing.sweep_subscriptions" in audit_actions
