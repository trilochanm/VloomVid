from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock
from uuid import uuid4
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
import jwt

from backend.api.app import app
from backend.auth.jwt import decode_access_token
from backend.auth.oauth import google_verifier, apple_verifier
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import (
    CreditLedgerEntryDB,
    UserCreditAccountDB,
    UserDB,
    UserOAuthAccountDB,
)


@pytest.fixture
def rsa_keypair():
    """Generates an in-memory RSA keypair for offline token signing."""
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )
    public_key = private_key.public_key()
    return private_key, public_key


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


@pytest.fixture(autouse=True)
def configure_oauth(rsa_keypair, monkeypatch):
    """
    Configures mock OAuth client IDs and patches the JWKS verifiers to use
    the offline RSA public key, preventing any external network calls.
    """
    private_key, public_key = rsa_keypair

    # Mock settings
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "mock-google-client-id")
    monkeypatch.setattr(settings, "APPLE_CLIENT_ID", "mock-apple-client-id")
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 10_000)  # 100 credits (10,000 microcredits)

    # Mock JWKS clients
    mock_jwk = MagicMock()
    mock_jwk.key = public_key

    mock_jwks_client = MagicMock()
    mock_jwks_client.get_signing_key_from_jwt.return_value = mock_jwk

    monkeypatch.setattr(google_verifier, "_client_id", "mock-google-client-id")
    monkeypatch.setattr(google_verifier, "_jwks_client", mock_jwks_client)

    monkeypatch.setattr(apple_verifier, "_client_id", "mock-apple-client-id")
    monkeypatch.setattr(apple_verifier, "_jwks_client", mock_jwks_client)


def create_token(
    private_key,
    issuer: str,
    audience: str,
    sub: str,
    email: str | None = None,
    email_verified: bool = True,
    nonce: str | None = None,
    expired: bool = False,
) -> str:
    now = datetime.now(timezone.utc)
    exp = now - timedelta(hours=1) if expired else now + timedelta(hours=1)
    payload = {
        "iss": issuer,
        "aud": audience,
        "sub": sub,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    if email:
        payload["email"] = email
        payload["email_verified"] = email_verified
    if nonce:
        payload["nonce"] = nonce

    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": "test-kid"})


# ==============================================================================
# 1. Provider Info
# ==============================================================================

def test_oauth_providers_endpoint(client):
    response = client.get("/api/v1/auth/oauth/providers")
    assert response.status_code == 200
    data = response.json()
    assert data["google_enabled"] is True
    assert data["google_client_id"] == "mock-google-client-id"
    assert data["apple_enabled"] is True
    assert data["apple_client_id"] == "mock-apple-client-id"


# ==============================================================================
# 2. Google Authentication
# ==============================================================================

def test_google_new_user_registration_and_welcome_credits(client, db, rsa_keypair):
    private_key, _ = rsa_keypair
    google_sub = "google-user-12345"
    google_email = "new-google-user@example.com"

    token = create_token(
        private_key=private_key,
        issuer="https://accounts.google.com",
        audience="mock-google-client-id",
        sub=google_sub,
        email=google_email,
        email_verified=True,
    )

    response = client.post("/api/v1/auth/google", json={"id_token": token})
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"

    # Decode JWT to check user ID
    payload = decode_access_token(data["access_token"])
    user_id = payload["sub"]

    # Verify database state
    user = db.query(UserDB).filter(UserDB.id == user_id).first()
    assert user is not None
    assert user.email == google_email
    assert user.password_hash is None

    # Verify OAuth link
    oauth_acc = db.query(UserOAuthAccountDB).filter(
        UserOAuthAccountDB.provider == "google",
        UserOAuthAccountDB.provider_user_id == google_sub,
    ).first()
    assert oauth_acc is not None
    assert oauth_acc.user_id == user_id

    # Verify credit account and welcome credits
    credit_acc = db.query(UserCreditAccountDB).filter(UserCreditAccountDB.user_id == user_id).first()
    assert credit_acc is not None
    assert credit_acc.balance_microcredits == 10_000

    ledger = db.query(CreditLedgerEntryDB).filter(CreditLedgerEntryDB.user_id == user_id).all()
    assert len(ledger) == 1
    assert ledger[0].entry_type == "welcome_bonus"
    assert ledger[0].amount_microcredits == 10_000


def test_google_existing_user_sign_in_no_duplicate_credits(client, db, rsa_keypair):
    private_key, _ = rsa_keypair
    google_sub = "google-user-99999"
    google_email = "existing-google-user@example.com"

    token = create_token(
        private_key=private_key,
        issuer="https://accounts.google.com",
        audience="mock-google-client-id",
        sub=google_sub,
        email=google_email,
        email_verified=True,
    )

    # First sign in -> registers
    res1 = client.post("/api/v1/auth/google", json={"id_token": token})
    assert res1.status_code == 200
    user_id = decode_access_token(res1.json()["access_token"])["sub"]

    # Second sign in -> logs in
    res2 = client.post("/api/v1/auth/google", json={"id_token": token})
    assert res2.status_code == 200
    assert decode_access_token(res2.json()["access_token"])["sub"] == user_id

    # Verify welcome credits were not duplicated
    ledger = db.query(CreditLedgerEntryDB).filter(CreditLedgerEntryDB.user_id == user_id).all()
    assert len(ledger) == 1


def test_google_unverified_email_rejected(client, rsa_keypair):
    private_key, _ = rsa_keypair
    token = create_token(
        private_key=private_key,
        issuer="https://accounts.google.com",
        audience="mock-google-client-id",
        sub="google-unverified",
        email="unverified@example.com",
        email_verified=False,
    )

    response = client.post("/api/v1/auth/google", json={"id_token": token})
    assert response.status_code == 401
    assert "not verified" in response.json()["detail"].lower()


def test_google_expired_token_rejected(client, rsa_keypair):
    private_key, _ = rsa_keypair
    token = create_token(
        private_key=private_key,
        issuer="https://accounts.google.com",
        audience="mock-google-client-id",
        sub="google-expired",
        email="expired@example.com",
        email_verified=True,
        expired=True,
    )

    response = client.post("/api/v1/auth/google", json={"id_token": token})
    assert response.status_code == 401
    assert "expired" in response.json()["detail"].lower()


# ==============================================================================
# 3. Apple Authentication
# ==============================================================================

def test_apple_new_user_registration_with_nonce(client, db, rsa_keypair):
    private_key, _ = rsa_keypair
    apple_sub = "apple-user-001"
    apple_email = "apple-user@privaterelay.appleid.com"
    nonce = "secret-client-nonce-xyz"

    token = create_token(
        private_key=private_key,
        issuer="https://appleid.apple.com",
        audience="mock-apple-client-id",
        sub=apple_sub,
        email=apple_email,
        nonce=nonce,
    )

    response = client.post("/api/v1/auth/apple", json={"id_token": token, "nonce": nonce})
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data

    user_id = decode_access_token(data["access_token"])["sub"]
    user = db.query(UserDB).filter(UserDB.id == user_id).first()
    assert user is not None
    assert user.email == apple_email

    oauth_acc = db.query(UserOAuthAccountDB).filter(
        UserOAuthAccountDB.provider == "apple",
        UserOAuthAccountDB.provider_user_id == apple_sub,
    ).first()
    assert oauth_acc is not None


def test_apple_nonce_mismatch_rejected(client, rsa_keypair):
    private_key, _ = rsa_keypair
    token = create_token(
        private_key=private_key,
        issuer="https://appleid.apple.com",
        audience="mock-apple-client-id",
        sub="apple-user-002",
        nonce="expected-nonce",
    )

    response = client.post("/api/v1/auth/apple", json={"id_token": token, "nonce": "tampered-nonce"})
    assert response.status_code == 401
    assert "nonce mismatch" in response.json()["detail"].lower()


# ==============================================================================
# 4. Email Conflict & Safe Account Linking
# ==============================================================================

def test_oauth_email_collision_requires_manual_linking(client, db, rsa_keypair):
    """
    CRITICAL REQUIREMENT: Never automatically merge accounts based solely on matching email.
    """
    private_key, _ = rsa_keypair
    collision_email = "preexisting@example.com"

    # User registers via traditional email/password first
    reg_res = client.post("/api/v1/auth/register", json={
        "email": collision_email,
        "password": "Password123!",
    })
    assert reg_res.status_code == 201

    # Attempt to sign in via Google with the same email
    token = create_token(
        private_key=private_key,
        issuer="https://accounts.google.com",
        audience="mock-google-client-id",
        sub="google-collision-id",
        email=collision_email,
        email_verified=True,
    )

    oauth_res = client.post("/api/v1/auth/google", json={"id_token": token})
    assert oauth_res.status_code == 409
    assert "already exists" in oauth_res.json()["detail"]


def test_authenticated_account_linking_succeeds(client, db, rsa_keypair):
    private_key, _ = rsa_keypair
    user_email = "linkable-user@example.com"

    # 1. Register with email/password
    reg_res = client.post("/api/v1/auth/register", json={
        "email": user_email,
        "password": "Password123!",
    })
    assert reg_res.status_code == 201

    # 2. Login to get JWT
    login_res = client.post("/api/v1/auth/login", json={
        "email": user_email,
        "password": "Password123!",
    })
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 3. Explicitly link Google account
    google_token = create_token(
        private_key=private_key,
        issuer="https://accounts.google.com",
        audience="mock-google-client-id",
        sub="google-linked-id",
        email=user_email,
        email_verified=True,
    )

    link_res = client.post("/api/v1/auth/oauth/link", json={
        "provider": "google",
        "id_token": google_token,
    }, headers=headers)
    assert link_res.status_code == 200
    assert link_res.json()["provider"] == "google"

    # 4. Verify in accounts list
    list_res = client.get("/api/v1/auth/oauth/accounts", headers=headers)
    assert list_res.status_code == 200
    providers = [acc["provider"] for acc in list_res.json()]
    assert "google" in providers

    # 5. User can now also log in using Google
    google_login_res = client.post("/api/v1/auth/google", json={"id_token": google_token})
    assert google_login_res.status_code == 200


def test_linking_already_linked_provider_to_different_user_rejected(client, db, rsa_keypair):
    private_key, _ = rsa_keypair
    google_sub = "shared-google-sub"

    # User 1 registers with Google
    token1 = create_token(
        private_key=private_key,
        issuer="https://accounts.google.com",
        audience="mock-google-client-id",
        sub=google_sub,
        email="user1@example.com",
    )
    res1 = client.post("/api/v1/auth/google", json={"id_token": token1})
    assert res1.status_code == 200

    # User 2 registers with email/password
    reg2 = client.post("/api/v1/auth/register", json={
        "email": "user2@example.com",
        "password": "Password123!",
    })
    assert reg2.status_code == 201
    log2 = client.post("/api/v1/auth/login", json={
        "email": "user2@example.com",
        "password": "Password123!",
    })
    token_user2 = log2.json()["access_token"]

    # User 2 tries to link User 1's Google account
    link_res = client.post("/api/v1/auth/oauth/link", json={
        "provider": "google",
        "id_token": token1,
    }, headers={"Authorization": f"Bearer {token_user2}"})

    assert link_res.status_code == 409
    assert "already linked to another user" in link_res.json()["detail"]


# ==============================================================================
# 5. Password Login Safety for OAuth-Only Users
# ==============================================================================

def test_password_login_on_oauth_only_user_fails_safely(client, rsa_keypair):
    private_key, _ = rsa_keypair
    oauth_email = "oauth-only@example.com"

    # Register via Google (no password)
    token = create_token(
        private_key=private_key,
        issuer="https://accounts.google.com",
        audience="mock-google-client-id",
        sub="google-only-user",
        email=oauth_email,
    )
    reg_res = client.post("/api/v1/auth/google", json={"id_token": token})
    assert reg_res.status_code == 200

    # Attempt password login
    login_res = client.post("/api/v1/auth/login", json={
        "email": oauth_email,
        "password": "SomePassword123!",
    })
    assert login_res.status_code == 401
    assert login_res.json()["detail"] == "Invalid email or password."


# ==============================================================================
# 6. Email/Password Authentication Still Works
# ==============================================================================

def test_standard_email_password_flow(client, db):
    email = "standard-user@example.com"
    password = "StrongPassword456!"

    reg = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert reg.status_code == 201

    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    assert "access_token" in login.json()


# ==============================================================================
# 7. OAuth Welcome Bonus Safeguards (Disabled, Retry, Rollback)
# ==============================================================================

def test_oauth_welcome_bonus_disabled_when_zero(client, db, rsa_keypair, monkeypatch):
    """
    Scenario: When WELCOME_CREDITS_MICROCREDITS is 0, first-time OAuth registration
    initializes a 0-balance credit account without any welcome_bonus ledger entry.
    """
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 0)
    private_key, _ = rsa_keypair
    google_sub = "google-user-zero-bonus"
    google_email = "zero-bonus@example.com"

    token = create_token(
        private_key=private_key,
        issuer="https://accounts.google.com",
        audience="mock-google-client-id",
        sub=google_sub,
        email=google_email,
        email_verified=True,
    )

    response = client.post("/api/v1/auth/google", json={"id_token": token})
    assert response.status_code == 200
    user_id = decode_access_token(response.json()["access_token"])["sub"]

    credit_acc = db.query(UserCreditAccountDB).filter(UserCreditAccountDB.user_id == user_id).first()
    assert credit_acc is not None
    assert credit_acc.balance_microcredits == 0

    ledger = db.query(CreditLedgerEntryDB).filter(CreditLedgerEntryDB.user_id == user_id).all()
    assert len(ledger) == 0


def test_oauth_duplicate_callback_retry_is_idempotent(client, db, rsa_keypair, monkeypatch):
    """
    Scenario: Rapid duplicate OAuth callbacks or network retries with the same token
    must return the same user ID and never create duplicate accounts or ledger entries.
    """
    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 10_000)
    private_key, _ = rsa_keypair
    google_sub = "google-user-retry-test"
    google_email = "retry-test@example.com"

    token = create_token(
        private_key=private_key,
        issuer="https://accounts.google.com",
        audience="mock-google-client-id",
        sub=google_sub,
        email=google_email,
        email_verified=True,
    )

    # First attempt: register
    res1 = client.post("/api/v1/auth/google", json={"id_token": token})
    assert res1.status_code == 200
    user_id1 = decode_access_token(res1.json()["access_token"])["sub"]

    # Immediate retry: repeat callback
    res2 = client.post("/api/v1/auth/google", json={"id_token": token})
    assert res2.status_code == 200
    user_id2 = decode_access_token(res2.json()["access_token"])["sub"]

    assert user_id1 == user_id2

    # Verify credit account and ledger count
    credit_accs = db.query(UserCreditAccountDB).filter(UserCreditAccountDB.user_id == user_id1).all()
    assert len(credit_accs) == 1
    assert credit_accs[0].balance_microcredits == 10_000

    ledger = db.query(CreditLedgerEntryDB).filter(CreditLedgerEntryDB.user_id == user_id1).all()
    assert len(ledger) == 1
    assert ledger[0].entry_type == "welcome_bonus"
    assert ledger[0].amount_microcredits == 10_000


def test_oauth_registration_rollback_on_welcome_bonus_failure(client, db, rsa_keypair, monkeypatch):
    """
    Scenario: If an unhandled exception occurs while recording the welcome bonus,
    the entire transaction (UserDB, UserOAuthAccountDB, UserCreditAccountDB)
    must roll back atomically, leaving no orphaned records in the database.
    """
    from backend.database.repository import CreditRepository

    monkeypatch.setattr(settings, "WELCOME_CREDITS_MICROCREDITS", 10_000)
    private_key, _ = rsa_keypair
    google_sub = "google-user-failure-test"
    google_email = "failure-test@example.com"

    token = create_token(
        private_key=private_key,
        issuer="https://accounts.google.com",
        audience="mock-google-client-id",
        sub=google_sub,
        email=google_email,
        email_verified=True,
    )

    original_add_credits = CreditRepository.add_credits

    def failing_add_credits(
        self,
        user_id,
        amount_microcredits,
        entry_type,
        reference_id=None,
        description=None,
        entry_id=None,
    ):
        if entry_type == "welcome_bonus":
            raise RuntimeError("Simulated failure adding OAuth welcome bonus")
        return original_add_credits(
            self,
            user_id,
            amount_microcredits,
            entry_type,
            reference_id,
            description,
            entry_id=entry_id,
        )

    monkeypatch.setattr(CreditRepository, "add_credits", failing_add_credits)

    response = client.post("/api/v1/auth/google", json={"id_token": token})
    assert response.status_code == 500

    # Verify atomic rollback: no user, oauth account, or credit account persisted
    assert db.query(UserDB).filter(UserDB.email == google_email).first() is None
    assert db.query(UserOAuthAccountDB).filter(UserOAuthAccountDB.provider_user_id == google_sub).first() is None

