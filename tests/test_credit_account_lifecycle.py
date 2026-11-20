from decimal import Decimal
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import (
    CreditLedgerEntryDB,
    ModelPricingDB,
    UserCreditAccountDB,
    UserDB,
    VideoJobDB,
)
from backend.database.repository import CreditRepository
from backend.services.credit_service import CreditService, MICROCREDITS_PER_CREDIT
from backend.services.pricing_service import PricingService


WAN_MODEL = "fal-ai/wan-25-preview/text-to-video"
WAN_RATES = {"480p": 50000, "720p": 100000, "1080p": 150000}


@pytest.fixture
def client(db):
    """
    Provides a TestClient wired to the isolated in-memory test database,
    mirroring get_db transaction lifecycle and ensuring dependency overrides
    are reliably removed after each test.
    """
    def override_get_db():
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def seed_pricing_record(db):
    """
    Seeds the required pricing record in the isolated test database so that
    video pricing estimates can resolve without depending on external or disk data.
    """
    pricing = ModelPricingDB(
        id=f"wan-pricing-{uuid4().hex}",
        provider="fal",
        model=WAN_MODEL,
        input_type="text",
        output_type="video",
        billing_unit="second",
        billing_quantity=1,
        price_usd_micros=50000,
        generation_mode="text-to-video",
        source="Lifecycle test pricing fixture",
        pricing_parameters={"rates": WAN_RATES},
        is_active=True,
    )
    db.add(pricing)
    db.flush()


def test_new_registration_initializes_zero_credit_account(db, client, monkeypatch):
    """
    Scenario 1: When welcome bonus is disabled (0), new user registration initializes a zero-balance credit account.
    """
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 0)
    email = f"test-lifecycle-{uuid4().hex[:8]}@example.com"
    password = "LifecyclePassword123!"

    # 1. Register new user
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert response.status_code == 201
    user_data = response.json()
    user_id = user_data["id"]

    # 2. Verify UserCreditAccountDB exists with 0 balance
    account = (
        db.query(UserCreditAccountDB)
        .filter(UserCreditAccountDB.user_id == user_id)
        .first()
    )
    assert account is not None, "UserCreditAccountDB record was not created during registration."
    assert account.balance_microcredits == 0, f"Expected 0 balance, got {account.balance_microcredits}"

    # 3. Log in and verify /api/v1/credits/me returns 0
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    credits_res = client.get(
        "/api/v1/credits/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert credits_res.status_code == 200
    credits_data = credits_res.json()
    assert credits_data["balance_microcredits"] == 0
    assert credits_data["balance_credits"] == 0


def test_missing_credit_account_deduction_fails_with_insufficient_credits(db):
    """
    Scenario 2: Missing credit account must raise 'Insufficient credits.', not 'Credit account does not exist.'
    """
    missing_user_id = f"missing-acc-{uuid4().hex[:8]}"
    repo = CreditRepository(db)

    # Confirm account does not exist
    assert repo.get_account(missing_user_id) is None
    assert repo.get_balance(missing_user_id) == 0

    # Deduction should fail with "Insufficient credits."
    with pytest.raises(ValueError) as excinfo:
        repo.deduct_credits(
            user_id=missing_user_id,
            amount_microcredits=1000,
            entry_type="generation",
            reference_id="ref-missing-test",
        )

    assert str(excinfo.value) == "Insufficient credits."

    # Confirm no account was created and no ledger entries exist
    assert repo.get_account(missing_user_id) is None
    assert len(repo.get_ledger(missing_user_id)) == 0


def test_zero_balance_deduction_fails_with_insufficient_credits(db):
    """
    Scenario 3: An existing credit account with zero balance must raise 'Insufficient credits.'
    """
    test_user_id = f"zero-bal-{uuid4().hex[:8]}"
    repo = CreditRepository(db)
    account = repo.create_account(test_user_id)
    db.flush()

    assert account.balance_microcredits == 0
    assert repo.get_balance(test_user_id) == 0

    with pytest.raises(ValueError) as excinfo:
        repo.deduct_credits(
            user_id=test_user_id,
            amount_microcredits=500,
            entry_type="generation",
            reference_id="ref-zero-test",
        )

    assert str(excinfo.value) == "Insufficient credits."
    assert repo.get_balance(test_user_id) == 0
    assert len(repo.get_ledger(test_user_id)) == 0


def test_insufficient_balance_deduction_fails_with_insufficient_credits(db):
    """
    Scenario 4: Account with balance > 0 but less than deduction amount must fail atomically.
    """
    test_user_id = f"low-bal-{uuid4().hex[:8]}"
    repo = CreditRepository(db)
    repo.add_credits(
        user_id=test_user_id,
        amount_microcredits=300,
        entry_type="bonus",
        reference_id="ref-bonus-test",
    )
    db.flush()

    assert repo.get_balance(test_user_id) == 300

    # Attempt to deduct 500 when only 300 available
    with pytest.raises(ValueError) as excinfo:
        repo.deduct_credits(
            user_id=test_user_id,
            amount_microcredits=500,
            entry_type="generation",
            reference_id="ref-over-test",
        )

    assert str(excinfo.value) == "Insufficient credits."

    # Balance must remain unchanged at 300
    assert repo.get_balance(test_user_id) == 300

    # Ledger must only have the initial addition
    ledger = repo.get_ledger(test_user_id)
    assert len(ledger) == 1
    assert ledger[0].amount_microcredits == 300


def test_successful_deduction(db):
    """
    Scenario 5: Successful deduction when balance is sufficient.
    """
    test_user_id = f"succ-bal-{uuid4().hex[:8]}"
    repo = CreditRepository(db)
    repo.add_credits(
        user_id=test_user_id,
        amount_microcredits=1000,
        entry_type="subscription",
        reference_id="ref-sub-test",
    )
    db.flush()

    assert repo.get_balance(test_user_id) == 1000

    # Deduct 400
    entry = repo.deduct_credits(
        user_id=test_user_id,
        amount_microcredits=400,
        entry_type="generation",
        reference_id="ref-deduct-test",
        description="Video generation test",
    )
    db.flush()

    assert entry.amount_microcredits == -400
    assert repo.get_balance(test_user_id) == 600

    # Verify ledger entries
    ledger = repo.get_ledger(test_user_id)
    assert len(ledger) == 2
    total = sum(item.amount_microcredits for item in ledger)
    assert total == 600


def test_video_endpoint_returns_insufficient_credits_for_unfunded_user(db, client, monkeypatch):
    """
    Scenario 6: End-to-end API test verifying a newly registered unfunded user
    attempting video generation receives 400 'Insufficient credits.' rather than
    'Credit account does not exist.'
    """
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 0)
    seed_pricing_record(db)

    email = f"test-e2e-{uuid4().hex[:8]}@example.com"
    password = "E2EPassword123!"

    reg_res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert reg_res.status_code == 201
    user_id = reg_res.json()["id"]

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    video_res = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Test lifecycle video prompt",
            "provider": "fal",
            "model": WAN_MODEL,
            "duration_seconds": 5,
            "resolution": "480p",
            "aspect_ratio": "16:9",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert video_res.status_code == 400
    error_detail = video_res.json().get("detail")
    assert error_detail == "Insufficient credits.", f"Expected 'Insufficient credits.', got '{error_detail}'"

    # Verify no job was persisted
    jobs = db.query(VideoJobDB).filter(VideoJobDB.user_id == user_id).all()
    assert len(jobs) == 0


def test_registration_rolls_back_user_if_credit_account_creation_fails(
    db, client, monkeypatch
):
    """
    Scenario 7: Simulates credit-account creation failure during registration.
    Verifies that the entire transaction is rolled back, leaving neither
    the user record nor a partial credit account in the database.
    """
    def mock_create_account(self, user_id):
        raise RuntimeError("Simulated failure during credit account initialization")

    monkeypatch.setattr(CreditRepository, "create_account", mock_create_account)

    email = f"test-rollback-{uuid4().hex[:8]}@example.com"
    password = "RollbackPassword123!"

    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )

    # Registration must fail (HTTP 500)
    assert response.status_code == 500

    # Verify no user record remains in the database
    user = db.query(UserDB).filter(UserDB.email == email).first()
    assert user is None, "Pending user was not rolled back after credit account initialization failure."

    # Verify no credit account remains
    accounts = db.query(UserCreditAccountDB).all()
    assert len(accounts) == 0, f"Expected 0 credit accounts, found {len(accounts)}"


def test_welcome_bonus_enabled_grants_100_credits_exactly_once(db, client, monkeypatch):
    """
    Scenario 8: When WELCOME_CREDITS_MICROCREDITS is set to 10,000 (100 credits),
    new registration receives exactly 100 customer credits and a single welcome_bonus ledger entry.
    """
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 10_000)
    email = f"test-bonus-enabled-{uuid4().hex[:8]}@example.com"
    password = "BonusPassword123!"

    reg_res = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert reg_res.status_code == 201
    user_id = reg_res.json()["id"]

    # Verify credit account has 10,000 microcredits (100 credits)
    account = db.query(UserCreditAccountDB).filter(UserCreditAccountDB.user_id == user_id).first()
    assert account is not None
    assert account.balance_microcredits == 10_000

    # Verify ledger has exactly 1 entry for welcome bonus
    ledger = db.query(CreditLedgerEntryDB).filter(CreditLedgerEntryDB.user_id == user_id).all()
    assert len(ledger) == 1
    assert ledger[0].entry_type == "welcome_bonus"
    assert ledger[0].amount_microcredits == 10_000
    assert ledger[0].reference_id == f"welcome_{user_id}"

    # Log in and check /api/v1/credits/me
    login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    credits_res = client.get("/api/v1/credits/me", headers={"Authorization": f"Bearer {token}"})
    assert credits_res.status_code == 200
    data = credits_res.json()
    assert data["balance_microcredits"] == 10_000
    assert data["balance_credits"] == 100


def test_welcome_bonus_disabled_when_zero(db, client, monkeypatch):
    """
    Scenario 9: When WELCOME_CREDITS_MICROCREDITS is 0, registration initializes
    a 0-balance account without any welcome bonus ledger entry.
    """
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 0)
    email = f"test-bonus-disabled-{uuid4().hex[:8]}@example.com"
    password = "BonusPassword123!"

    reg_res = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert reg_res.status_code == 201
    user_id = reg_res.json()["id"]

    account = db.query(UserCreditAccountDB).filter(UserCreditAccountDB.user_id == user_id).first()
    assert account is not None
    assert account.balance_microcredits == 0

    ledger = db.query(CreditLedgerEntryDB).filter(CreditLedgerEntryDB.user_id == user_id).all()
    assert len(ledger) == 0

    login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    token = login_res.json()["access_token"]
    credits_res = client.get("/api/v1/credits/me", headers={"Authorization": f"Bearer {token}"})
    data = credits_res.json()
    assert data["balance_microcredits"] == 0
    assert data["balance_credits"] == 0


def test_registration_rolls_back_user_account_and_bonus_on_bonus_failure(db, client, monkeypatch):
    """
    Scenario 10: If an error occurs during welcome-bonus grant, the entire transaction
    rolls back, leaving no user, credit account, or ledger entry.
    """
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 10_000)

    original_add = CreditRepository.add_credits
    def mock_add_credits(self, user_id, amount_microcredits, entry_type, **kwargs):
        if entry_type == "welcome_bonus":
            raise RuntimeError("Simulated failure adding welcome bonus")
        return original_add(self, user_id, amount_microcredits, entry_type, **kwargs)

    monkeypatch.setattr(CreditRepository, "add_credits", mock_add_credits)

    email = f"test-bonus-fail-{uuid4().hex[:8]}@example.com"
    password = "BonusPassword123!"

    response = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert response.status_code == 500

    # Verify complete rollback
    user = db.query(UserDB).filter(UserDB.email == email).first()
    assert user is None
    accounts = db.query(UserCreditAccountDB).all()
    assert len(accounts) == 0
    ledger = db.query(CreditLedgerEntryDB).all()
    assert len(ledger) == 0


def test_existing_users_receive_no_bonus_on_login_or_duplicate_registration(db, client, monkeypatch):
    """
    Scenario 11: Existing users receive no bonus on login or repeated registration requests.
    """
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 0)
    email = f"test-existing-{uuid4().hex[:8]}@example.com"
    password = "ExistingPassword123!"

    reg_res = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert reg_res.status_code == 201
    user_id = reg_res.json()["id"]

    # Now enable welcome bonus in settings
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 10_000)

    # Login must NOT grant bonus
    login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    credits_res = client.get("/api/v1/credits/me", headers={"Authorization": f"Bearer {token}"})
    assert credits_res.json()["balance_credits"] == 0

    # Duplicate registration must return 409 and not grant bonus
    dup_res = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert dup_res.status_code == 409

    # Balance remains 0 and ledger empty
    account = db.query(UserCreditAccountDB).filter(UserCreditAccountDB.user_id == user_id).first()
    assert account.balance_microcredits == 0
    ledger = db.query(CreditLedgerEntryDB).filter(CreditLedgerEntryDB.user_id == user_id).all()
    assert len(ledger) == 0


def test_credit_conversion_and_wan_pricing_calculation(db):
    """
    Scenario 12: Verify audited credit unit conversion (1 credit = 100 microcredits = $0.01)
    and WAN 5s @ 720p provider cost ($0.50) and customer charge (100 credits = 10,000 microcredits).
    """
    seed_pricing_record(db)
    credit_service = CreditService(db)
    pricing_service = PricingService(db)

    # Unit conversion checks
    assert MICROCREDITS_PER_CREDIT == 100
    assert credit_service.dollars_to_microcredits(Decimal("0.01")) == 100  # 1 credit
    assert credit_service.dollars_to_microcredits(Decimal("1.00")) == 10_000  # 100 credits
    assert credit_service.dollars_to_microcredits(Decimal("0.50")) == 5_000  # 50 credits

    # WAN 5s 720p calculation
    usage_qty, provider_cost, customer_value, pricing = pricing_service.estimate_request(
        provider="fal",
        model=WAN_MODEL,
        generation_mode="text-to-video",
        duration_seconds=5,
        resolution="720p",
        aspect_ratio="16:9",
        generate_audio=False,
    )
    assert usage_qty == Decimal("5")
    assert provider_cost == Decimal("0.500000")  # $0.10/s * 5s = $0.50
    assert customer_value == Decimal("1.000000")  # $0.50 / (1 - 0.50) = $1.00

    charged_microcredits = credit_service.dollars_to_microcredits(customer_value)
    assert charged_microcredits == 10_000
    charged_credits = float(Decimal(charged_microcredits) / Decimal("100"))
    assert charged_credits == 100.0


def test_wan_generation_insufficient_and_sufficient_balances(db, client, monkeypatch):
    """
    Scenario 13: With 100 credits (10,000 microcredits), a user can generate one WAN 5s 720p video (100 credits).
    Subsequent attempts with 0 balance fail with 400 'Insufficient credits.'
    """
    seed_pricing_record(db)
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 10_000)

    email = f"test-wan-gen-{uuid4().hex[:8]}@example.com"
    password = "WanGenPassword123!"

    reg_res = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert reg_res.status_code == 201

    login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    token = login_res.json()["access_token"]

    # First generation consumes the 100 welcome credits -> SUCCESS
    vid_res1 = client.post(
        "/api/v1/videos",
        json={
            "prompt": "First WAN video generation",
            "provider": "fal",
            "model": WAN_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert vid_res1.status_code == 200
    res1_data = vid_res1.json()
    assert res1_data["charged_credits"] == 100.0
    assert "customer_value_usd" not in res1_data

    # Complete the first job so it no longer consumes active concurrency capacity
    from backend.database.repository import VideoJobRepository
    VideoJobRepository(db).mark_processing(res1_data["job_id"])
    VideoJobRepository(db).mark_completed(res1_data["job_id"], output_path="outputs/wan_first.mp4")

    # Balance is now 0 credits
    cred_res = client.get("/api/v1/credits/me", headers={"Authorization": f"Bearer {token}"})
    assert cred_res.json()["balance_credits"] == 0
    assert cred_res.json()["balance_microcredits"] == 0

    # Second generation fails due to 0 balance -> 400 Insufficient credits
    vid_res2 = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Second WAN video generation",
            "provider": "fal",
            "model": WAN_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert vid_res2.status_code == 400
    assert vid_res2.json()["detail"] == "Insufficient credits."


def test_job_and_monthly_cost_limit_safeguards(db, client, monkeypatch):
    """
    Scenario 14: Verifies VIDEO_MAX_JOB_COST_USD and VIDEO_MAX_USER_MONTHLY_COST_USD safeguards remain enforced.
    """
    seed_pricing_record(db)
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 100_000)

    email = f"test-limits-{uuid4().hex[:8]}@example.com"
    password = "LimitsPassword123!"

    reg_res = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert reg_res.status_code == 201

    login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    token = login_res.json()["access_token"]

    # 1. Test per-job cost limit safeguard (lower to $0.40; WAN provider cost is $0.50)
    monkeypatch.setattr(settings, "VIDEO_MAX_JOB_COST_USD", 0.40)
    res_job_limit = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Exceeds job limit",
            "provider": "fal",
            "model": WAN_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_job_limit.status_code == 400
    assert "exceeds the per-job testing budget" in res_job_limit.json()["detail"]

    # 2. Test monthly cost limit safeguard
    monkeypatch.setattr(settings, "VIDEO_MAX_JOB_COST_USD", 5.0)
    monkeypatch.setattr(settings, "VIDEO_MAX_USER_MONTHLY_COST_USD", 0.40)
    res_monthly_limit = client.post(
        "/api/v1/videos",
        json={
            "prompt": "Exceeds monthly limit",
            "provider": "fal",
            "model": WAN_MODEL,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_monthly_limit.status_code == 400
    assert "exceeds the monthly testing budget" in res_monthly_limit.json()["detail"]
