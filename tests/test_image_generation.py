from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from backend.api.app import app
from backend.auth.dependencies import get_current_user
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import UserDB
from backend.providers.exceptions import VideoProviderError
from backend.services.credit_service import CreditService, MICROCREDITS_PER_CREDIT
from backend.services.image_catalog import (
    estimate_image_cost,
    get_image_model,
    list_image_models,
)
from backend.services.image_generation_service import ImageGenerationService


@pytest.fixture
def image_test_env(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "mock")
    monkeypatch.setattr(settings, "FAL_KEY", "test-fal-key")
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(tmp_path / "outputs"))
    monkeypatch.setattr(settings, "TARGET_GROSS_MARGIN", Decimal("0.50"))

    user = UserDB(
        id=f"img-user-{uuid4().hex[:8]}",
        email=f"img-{uuid4().hex[:8]}@example.com",
        password_hash="unused",
    )
    other_user = UserDB(
        id=f"img-other-{uuid4().hex[:8]}",
        email=f"img-other-{uuid4().hex[:8]}@example.com",
        password_hash="unused",
    )
    db.add_all([user, other_user])
    db.commit()

    credit_service = CreditService(db)
    credit_service.grant_credits(
        user_id=user.id,
        amount_microcredits=50 * MICROCREDITS_PER_CREDIT,
        entry_type="grant",
        reference_id=f"seed-{user.id}",
        description="Test credits",
    )

    active_user = {"user": user}

    def _override_db():
        yield db

    def _override_user():
        return active_user["user"]

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user
    try:
        yield {
            "client": TestClient(app),
            "db": db,
            "user": user,
            "other_user": other_user,
            "active_user": active_user,
            "credit_service": credit_service,
            "output_dir": Path(tmp_path / "outputs" / "images"),
        }
    finally:
        app.dependency_overrides.clear()


def test_image_catalog_profitability_and_megapixel_bounds():
    models = list_image_models()
    assert [m.model for m in models] == [
        "flux-schnell",
        "z-image-turbo",
        "flux-dev",
        "recraft-v3",
    ]

    for spec in models:
        for tier in spec.supported_quality_tiers:
            for ar in spec.supported_aspect_ratios:
                est = estimate_image_cost(
                    spec,
                    aspect_ratio=ar,
                    quality_tier=tier,
                    num_images=1,
                    target_gross_margin=Decimal("0.50"),
                )
                assert est.gross_margin_pct >= 50.0, f"{spec.model} {tier} {ar} margin < 50%"
                if tier == "standard":
                    assert est.megapixels == 1
                else:
                    assert est.megapixels == 2

    # Verify exact expected credit prices for 1 standard image
    assert estimate_image_cost(get_image_model("flux-schnell"), quality_tier="standard").customer_credits == 1
    assert estimate_image_cost(get_image_model("z-image-turbo"), quality_tier="standard").customer_credits == 1
    assert estimate_image_cost(get_image_model("flux-dev"), quality_tier="standard").customer_credits == 5
    assert estimate_image_cost(get_image_model("recraft-v3"), quality_tier="standard").customer_credits == 8


def test_get_image_options_and_fail_closed_without_key(image_test_env, monkeypatch):
    client = image_test_env["client"]

    res = client.get("/api/v1/images/options?aspect_ratio=16:9&num_images=2")
    assert res.status_code == 200
    body = res.json()
    assert len(body["models"]) == 4
    # Sorted ascending by standard credit cost
    costs = [min(m["estimated_credits_by_tier"].values()) for m in body["models"]]
    assert costs == sorted(costs)
    # 2 images of flux-schnell standard -> 2 credits
    schnell = next(m for m in body["models"] if m["model"] == "flux-schnell")
    assert schnell["estimated_credits_by_tier"]["standard"] == 2

    # Without FAL_KEY and not in mock mode, models must fail closed
    monkeypatch.setattr(settings, "VIDEO_PROVIDER", "fal")
    monkeypatch.setattr(settings, "FAL_KEY", "")
    res_closed = client.get("/api/v1/images/options")
    assert res_closed.status_code == 200
    assert res_closed.json()["models"] == []
    assert len(res_closed.json()["unavailable_models"]) == 4


def test_generate_image_charges_credits_serves_file_and_enforces_ownership(image_test_env):
    client = image_test_env["client"]
    credit_service = image_test_env["credit_service"]
    user = image_test_env["user"]

    before_balance = credit_service.get_balance(user.id)

    res = client.post(
        "/api/v1/images",
        headers={"Idempotency-Key": "idem-img-001"},
        json={
            "prompt": "Minimalist amber glass bottle on marble",
            "model": "z-image-turbo",
            "aspect_ratio": "1:1",
            "quality_tier": "hd",
            "num_images": 2,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "completed"
    assert data["model"] == "z-image-turbo"
    assert data["charged_credits"] == 4  # 2 MP * $0.005 * 2 = $0.02 -> 50% margin = 4 cr
    assert len(data["image_urls"]) == 2

    after_balance = credit_service.get_balance(user.id)
    assert before_balance - after_balance == 4 * MICROCREDITS_PER_CREDIT

    # Idempotent replay must NOT charge again
    replay = client.post(
        "/api/v1/images",
        headers={"Idempotency-Key": "idem-img-001"},
        json={
            "prompt": "Minimalist amber glass bottle on marble",
            "model": "z-image-turbo",
            "aspect_ratio": "1:1",
            "quality_tier": "hd",
            "num_images": 2,
        },
    )
    assert replay.status_code == 200
    assert replay.json()["job_id"] == data["job_id"]
    assert credit_service.get_balance(user.id) == after_balance

    # Owner can download the generated PNG
    file_res = client.get(data["image_urls"][0])
    assert file_res.status_code == 200
    assert file_res.headers["content-type"].startswith("image/png")
    assert file_res.content.startswith(b"\x89PNG\r\n\x1a\n")

    # Owner can list and inspect the job
    list_res = client.get("/api/v1/images")
    assert list_res.status_code == 200
    assert any(j["job_id"] == data["job_id"] for j in list_res.json()["jobs"])

    # Another user cannot access the job or file
    image_test_env["active_user"]["user"] = image_test_env["other_user"]
    assert client.get(f"/api/v1/images/{data['job_id']}").status_code == 404
    assert client.get(data["image_urls"][0]).status_code == 404


def test_generate_image_insufficient_credits_fails_cleanly(image_test_env):
    client = image_test_env["client"]
    # Switch to other_user who has 0 credits
    image_test_env["active_user"]["user"] = image_test_env["other_user"]

    res = client.post(
        "/api/v1/images",
        json={
            "prompt": "Luxury perfume ad",
            "model": "flux-schnell",
            "aspect_ratio": "1:1",
            "quality_tier": "standard",
            "num_images": 1,
        },
    )
    assert res.status_code == 400
    assert "credit" in res.json()["detail"].lower()


def test_generate_image_refunds_credits_on_provider_failure(image_test_env):
    db = image_test_env["db"]
    user = image_test_env["user"]
    credit_service = image_test_env["credit_service"]

    class _FailingProvider:
        def generate(self, **_kwargs):
            raise VideoProviderError("Simulated upstream fal.ai outage")

    before_balance = credit_service.get_balance(user.id)
    service = ImageGenerationService(db, provider=_FailingProvider())

    with pytest.raises(VideoProviderError):
        service.generate_image(
            user_id=user.id,
            prompt="Product shot",
            model="flux-dev",
            aspect_ratio="16:9",
            quality_tier="standard",
            num_images=1,
        )

    # Full automatic refund restores exact balance
    assert credit_service.get_balance(user.id) == before_balance
    jobs = service.list_jobs_for_user(user.id)
    assert jobs[0].status == "failed"
    assert "Simulated upstream" in (jobs[0].error or "")
