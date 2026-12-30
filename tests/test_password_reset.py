from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import hashlib
import smtplib
import threading
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from backend.api.app import app
from backend.api.auth_routes import (
    get_password_reset_service,
    request_password_reset as request_password_reset_endpoint,
)
from backend.api.auth_schemas import PasswordResetRequest
from backend.auth.jwt import create_access_token
from backend.auth.password import hash_password, verify_password
from backend.config import settings
from backend.database.connection import Base, get_db
from backend.database.models import (
    PasswordResetTokenDB,
    UserDB,
    UserOAuthAccountDB,
)
from backend.database.password_reset_repository import PasswordResetRepository
from backend.services.email_delivery import EmailDeliveryError
from backend.services.email_delivery import GmailSMTPAdapter
from backend.services.password_reset_service import PasswordResetService


GENERIC_MESSAGE = (
    "If an eligible account exists, password reset instructions will be sent."
)
TEST_JWT_SECRET = "password-reset-test-secret-0123456789"


class FakeEmailSender:
    def __init__(self):
        self.messages = []
        self.fail_delivery = False

    def send_password_reset(
        self,
        *,
        recipient: str,
        reset_url: str,
        expires_in_minutes: int,
    ) -> None:
        if self.fail_delivery:
            raise EmailDeliveryError("Fake SMTP failure.")
        self.messages.append(
            {
                "recipient": recipient,
                "reset_url": reset_url,
                "expires_in_minutes": expires_in_minutes,
            }
        )


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", TEST_JWT_SECRET)


@pytest.fixture
def fake_email_sender():
    return FakeEmailSender()


@pytest.fixture
def client(db, fake_email_sender):
    previous_overrides = app.dependency_overrides.copy()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_password_reset_service] = lambda: (
        PasswordResetService(db, email_sender=fake_email_sender)
    )

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


def create_user(
    db,
    *,
    email: str,
    role: str = "admin",
    is_active: bool = True,
    account_status: str = "active",
    password: str | None = "OldAdminPassword123!",
) -> UserDB:
    user = UserDB(
        id=str(uuid4()),
        email=email,
        password_hash=hash_password(password) if password else None,
        role=role,
        is_active=is_active,
        account_status=account_status,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def request_reset(client, email: str):
    return client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": email},
    )


def reset_token_from_email(sender: FakeEmailSender, index: int = -1) -> str:
    fragment = urlsplit(sender.messages[index]["reset_url"]).fragment
    return parse_qs(fragment)["token"][0]


def confirm_reset(client, token: str, password: str = "NewAdminPassword456!"):
    return client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": password},
    )


@pytest.mark.parametrize(
    ("account_kind", "expected_delivery"),
    [
        ("admin", True),
        ("superadmin", True),
        ("customer", False),
        ("inactive", False),
        ("unknown", False),
    ],
)
def test_request_response_is_generic_and_only_active_admins_receive_email(
    db,
    client,
    fake_email_sender,
    account_kind,
    expected_delivery,
):
    email = "Administrator@Example.com"
    if account_kind != "unknown":
        create_user(
            db,
            email=email,
            role=account_kind if account_kind in ("admin", "superadmin", "customer") else "admin",
            is_active=account_kind != "inactive",
            account_status="active" if account_kind != "inactive" else "suspended",
        )

    response = request_reset(client, email.lower())

    assert response.status_code == 202
    assert response.json() == {"message": GENERIC_MESSAGE}
    assert bool(fake_email_sender.messages) is expected_delivery


def test_request_defers_account_lookup_until_after_response_is_created(
    db,
    fake_email_sender,
):
    user = create_user(db, email="admin@example.com")
    service = PasswordResetService(db, email_sender=fake_email_sender)
    original_lookup = service.repository.get_user_by_email
    lookups = []

    def track_lookup(email):
        lookups.append(email)
        return original_lookup(email)

    service.repository.get_user_by_email = track_lookup

    class CapturingBackgroundTasks:
        def __init__(self):
            self.tasks = []

        def add_task(self, function, *args, **kwargs):
            self.tasks.append((function, args, kwargs))

    background_tasks = CapturingBackgroundTasks()
    request = type(
        "Request",
        (),
        {"client": type("Client", (), {"host": "192.0.2.1"})()},
    )()

    response = request_password_reset_endpoint(
        payload=PasswordResetRequest(email=user.email),
        http_request=request,
        background_tasks=background_tasks,
        service=service,
    )

    assert response.message == GENERIC_MESSAGE
    assert lookups == []
    assert db.scalar(select(PasswordResetTokenDB)) is None
    assert len(background_tasks.tasks) == 1

    function, args, kwargs = background_tasks.tasks[0]
    function(*args, **kwargs)

    assert lookups == [user.email]
    assert len(fake_email_sender.messages) == 1


def test_reset_token_is_hashed_and_email_link_uses_fragment(
    db,
    client,
    fake_email_sender,
):
    user = create_user(db, email="admin@example.com")

    response = request_reset(client, user.email)

    assert response.status_code == 202
    assert len(fake_email_sender.messages) == 1
    message = fake_email_sender.messages[0]
    assert message["recipient"] == user.email
    assert message["expires_in_minutes"] == 20
    assert message["reset_url"].startswith(
        "http://localhost:3000/admin/reset-password#token="
    )

    raw_token = reset_token_from_email(fake_email_sender)
    token_record = db.scalar(select(PasswordResetTokenDB))
    assert token_record is not None
    assert token_record.token_hash == hashlib.sha256(
        raw_token.encode("utf-8")
    ).hexdigest()
    assert raw_token not in token_record.token_hash
    assert token_record.user_id == user.id


def test_expired_and_invalid_tokens_are_rejected(
    db,
    client,
    fake_email_sender,
):
    user = create_user(db, email="admin@example.com")
    request_reset(client, user.email)
    raw_token = reset_token_from_email(fake_email_sender)

    token_record = db.scalar(select(PasswordResetTokenDB))
    assert token_record is not None
    token_record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()

    expired = confirm_reset(client, raw_token)
    invalid = confirm_reset(client, "not-a-valid-reset-token")

    assert expired.status_code == 400
    assert invalid.status_code == 400
    assert expired.json() == invalid.json()


def test_reset_is_single_use_and_replaces_previous_outstanding_token(
    db,
    client,
    fake_email_sender,
):
    user = create_user(db, email="admin@example.com")
    request_reset(client, user.email)
    first_token = reset_token_from_email(fake_email_sender)
    request_reset(client, user.email)
    second_token = reset_token_from_email(fake_email_sender)

    first_response = confirm_reset(client, first_token)
    second_response = confirm_reset(client, second_token)
    replay_response = confirm_reset(client, second_token)

    assert first_response.status_code == 400
    assert second_response.status_code == 200
    assert replay_response.status_code == 400
    assert db.scalar(
        select(PasswordResetTokenDB).where(
            PasswordResetTokenDB.token_hash
            == hashlib.sha256(second_token.encode("utf-8")).hexdigest()
        )
    ).consumed_at is not None


def test_successful_reset_preserves_role_oauth_and_invalidates_old_jwt(
    db,
    client,
    fake_email_sender,
):
    user = create_user(db, email="superadmin@example.com", role="superadmin")
    oauth = UserOAuthAccountDB(
        id=str(uuid4()),
        user_id=user.id,
        provider="google",
        provider_user_id="google-reset-test",
        email=user.email,
    )
    db.add(oauth)
    db.commit()

    old_token = create_access_token(user.id, user.auth_token_version)
    request_reset(client, user.email)
    raw_token = reset_token_from_email(fake_email_sender)

    response = confirm_reset(client, raw_token)

    assert response.status_code == 200
    db.refresh(user)
    assert user.role == "superadmin"
    assert user.account_status == "active"
    assert user.auth_token_version == 1
    assert verify_password("NewAdminPassword456!", user.password_hash)
    assert not verify_password("OldAdminPassword123!", user.password_hash)
    assert db.get(UserOAuthAccountDB, oauth.id) is not None

    old_session = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {old_token}"},
    )
    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": "NewAdminPassword456!"},
    )

    assert old_session.status_code == 401
    assert new_login.status_code == 200
    assert jwt.decode(
        new_login.json()["access_token"],
        TEST_JWT_SECRET,
        algorithms=["HS256"],
    )["ver"] == 1


def test_legacy_jwt_without_version_claim_remains_valid_at_version_zero(
    db,
    client,
):
    user = create_user(db, email="legacy-admin@example.com")
    legacy_token = jwt.encode(
        {
            "sub": user.id,
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        TEST_JWT_SECRET,
        algorithm="HS256",
    )

    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {legacy_token}"},
    )

    assert response.status_code == 200


def test_rate_limits_apply_to_requests_and_confirmation(
    client,
    fake_email_sender,
):
    for _ in range(3):
        assert request_reset(client, "unknown@example.com").status_code == 202
    request_limited = request_reset(client, "unknown@example.com")
    assert request_limited.status_code == 429

    for _ in range(5):
        assert confirm_reset(client, "invalid-limited-token").status_code == 400
    confirmation_limited = confirm_reset(client, "invalid-limited-token")
    assert confirmation_limited.status_code == 429
    assert fake_email_sender.messages == []


def test_smtp_failure_keeps_generic_request_response(
    db,
    client,
    fake_email_sender,
    caplog,
):
    create_user(db, email="admin@example.com")
    fake_email_sender.fail_delivery = True

    response = request_reset(client, "admin@example.com")

    assert response.status_code == 202
    assert response.json() == {"message": GENERIC_MESSAGE}
    assert "admin@example.com" not in caplog.text
    assert "reset_url" not in caplog.text


def test_gmail_adapter_uses_starttls_and_sends_reset_email(monkeypatch):
    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            calls.append(("connect", host, port, timeout))

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def ehlo(self):
            calls.append(("ehlo",))

        def starttls(self, *, context):
            calls.append(("starttls", context))

        def login(self, username, password):
            calls.append(("login", username, password))

        def send_message(self, message: EmailMessage):
            calls.append(("send", message))

    monkeypatch.setattr("backend.services.email_delivery.smtplib.SMTP", FakeSMTP)
    monkeypatch.setattr(settings, "MAIL_PROVIDER", "gmail")
    monkeypatch.setattr(settings, "MAIL_HOST", "smtp.gmail.com")
    monkeypatch.setattr(settings, "MAIL_PORT", 587)
    monkeypatch.setattr(settings, "MAIL_USERNAME", "admin@example.com")
    monkeypatch.setattr(settings, "MAIL_PASSWORD", "fake-app-password")
    monkeypatch.setattr(settings, "MAIL_FROM_EMAIL", "no-reply@example.com")
    monkeypatch.setattr(settings, "MAIL_FROM_NAME", "TRELON")
    monkeypatch.setattr(settings, "MAIL_USE_TLS", True)

    GmailSMTPAdapter().send_password_reset(
        recipient="admin@example.com",
        reset_url="http://localhost:3000/admin/reset-password#token=fake-token",
        expires_in_minutes=20,
    )

    names = [call[0] for call in calls]
    assert names.index("starttls") < names.index("login") < names.index("send")
    sent_message = next(call[1] for call in calls if call[0] == "send")
    assert sent_message["Subject"] == "TRELON Admin Password Reset"
    assert "20 minutes" in sent_message.get_content()
    assert "fake-token" in sent_message.get_content()


def test_gmail_adapter_wraps_smtp_failures_without_logging_secrets(monkeypatch):
    class FailingSMTP:
        def __init__(self, *args, **kwargs):
            raise smtplib.SMTPConnectError(421, b"temporary failure")

    monkeypatch.setattr("backend.services.email_delivery.smtplib.SMTP", FailingSMTP)
    monkeypatch.setattr(settings, "MAIL_PROVIDER", "gmail")
    monkeypatch.setattr(settings, "MAIL_HOST", "smtp.gmail.com")
    monkeypatch.setattr(settings, "MAIL_PORT", 587)
    monkeypatch.setattr(settings, "MAIL_USERNAME", "admin@example.com")
    monkeypatch.setattr(settings, "MAIL_PASSWORD", "fake-app-password")
    monkeypatch.setattr(settings, "MAIL_FROM_EMAIL", "no-reply@example.com")
    monkeypatch.setattr(settings, "MAIL_USE_TLS", True)

    with pytest.raises(EmailDeliveryError) as error:
        GmailSMTPAdapter().send_password_reset(
            recipient="admin@example.com",
            reset_url="http://localhost:3000/reset#token=fake-token",
            expires_in_minutes=20,
        )

    assert "fake-app-password" not in str(error.value)
    assert "fake-token" not in str(error.value)


def test_reset_transaction_rolls_back_token_and_password_on_commit_failure(
    db,
    fake_email_sender,
    monkeypatch,
):
    user = create_user(db, email="admin@example.com")
    service = PasswordResetService(db, email_sender=fake_email_sender)
    delivery = service.request_password_reset(
        email=user.email,
        ip_address="192.0.2.1",
    )
    service.deliver_reset_email(delivery)
    raw_token = reset_token_from_email(fake_email_sender)
    old_hash = user.password_hash

    original_commit = db.commit
    commit_calls = 0

    def fail_reset_commit():
        nonlocal commit_calls
        commit_calls += 1
        if commit_calls == 2:
            raise RuntimeError("Simulated reset transaction failure.")
        original_commit()

    monkeypatch.setattr(db, "commit", fail_reset_commit)

    with pytest.raises(RuntimeError, match="Simulated reset transaction failure"):
        service.confirm_password_reset(
            raw_token=raw_token,
            new_password="NewAdminPassword456!",
            ip_address="192.0.2.1",
        )

    db.refresh(user)
    token_record = db.scalar(select(PasswordResetTokenDB))
    assert user.password_hash == old_hash
    assert user.auth_token_version == 0
    assert token_record is not None
    assert token_record.consumed_at is None


def test_existing_login_password_change_and_admin_authorization_work(
    db,
    client,
):
    admin = create_user(db, email="admin@example.com", role="admin")
    customer = create_user(db, email="customer@example.com", role="customer")

    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": "OldAdminPassword123!"},
    )
    assert login_response.status_code == 200
    admin_token = login_response.json()["access_token"]

    admin_access = client.get(
        "/api/v1/admin/overview",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    customer_access = client.get(
        "/api/v1/admin/overview",
        headers={
            "Authorization": f"Bearer {create_access_token(customer.id, 0)}"
        },
    )
    assert admin_access.status_code == 200
    assert customer_access.status_code == 403

    password_change = client.post(
        "/api/v1/users/me/password",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "current_password": "OldAdminPassword123!",
            "new_password": "ChangedAdminPassword789!",
        },
    )
    assert password_change.status_code == 200


def test_concurrent_token_consumption_has_only_one_winner():
    database_name = f"reset_concurrency_{uuid4().hex}"
    engine = create_engine(
        f"sqlite:///file:{database_name}?mode=memory&cache=shared&uri=true",
        connect_args={"check_same_thread": False, "timeout": 10},
        poolclass=NullPool,
    )
    keeper = engine.connect()
    Base.metadata.create_all(bind=engine)
    sessions = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    user_id = str(uuid4())
    raw_token = "concurrent-test-token"
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)

    setup = sessions()
    try:
        user = UserDB(
            id=user_id,
            email="concurrent-admin@example.com",
            password_hash=hash_password("OldAdminPassword123!"),
            role="admin",
            is_active=True,
            account_status="active",
        )
        setup.add(user)
        setup.add(
            PasswordResetTokenDB(
                id=str(uuid4()),
                user_id=user_id,
                token_hash=token_hash,
                created_at=now,
                expires_at=now + timedelta(minutes=20),
            )
        )
        setup.commit()
    finally:
        setup.close()

    barrier = threading.Barrier(2)

    def consume():
        session = sessions()
        try:
            barrier.wait(timeout=5)
            repository = PasswordResetRepository(session)
            result = repository.consume_token(
                token_hash=token_hash,
                now=datetime.now(timezone.utc),
            )
            if result is None:
                session.rollback()
                return False
            session.commit()
            return True
        finally:
            session.close()

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: consume(), range(2)))
        assert sorted(results) == [False, True]
    finally:
        keeper.close()
        engine.dispose()


def test_customer_password_reset_flow_and_role_isolation(
    db,
    client,
    fake_email_sender,
):
    customer = create_user(db, email="shopper@example.com", role="customer")
    admin = create_user(db, email="boss@example.com", role="admin")

    # 1. Customer requests reset via customer endpoint -> receives /reset-password#token=...
    req_res = client.post(
        "/api/v1/auth/customer/password-reset/request",
        json={"email": customer.email},
    )
    assert req_res.status_code == 202
    assert len(fake_email_sender.messages) == 1
    sent = fake_email_sender.messages[0]
    assert sent["recipient"] == customer.email
    assert "/reset-password#token=" in sent["reset_url"]
    assert "/admin/reset-password" not in sent["reset_url"]

    raw_token = sent["reset_url"].split("#token=", 1)[1]

    # 2. Admin cannot be reset via customer endpoint (role isolation preserved)
    admin_res = client.post(
        "/api/v1/auth/customer/password-reset/request",
        json={"email": admin.email},
    )
    assert admin_res.status_code == 202
    assert len(fake_email_sender.messages) == 1  # No email sent for admin

    # 3. Customer confirms new password and logs in with it
    confirm_res = client.post(
        "/api/v1/auth/customer/password-reset/confirm",
        json={"token": raw_token, "new_password": "NewCustomerPass2027!"},
    )
    assert confirm_res.status_code == 200

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": customer.email, "password": "NewCustomerPass2027!"},
    )
    assert login_res.status_code == 200
    assert login_res.json()["access_token"]
