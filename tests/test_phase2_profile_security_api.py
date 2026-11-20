import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.auth.dependencies import get_current_user
from backend.auth.jwt import create_access_token
from backend.auth.password import hash_password, verify_password
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import UserDB, UserOAuthAccountDB
from backend.database.user_repository import UserRepository

RESTRICTED_AUTH_SECRETS = [
    "password_hash",
    "password",
    "access_token",
    "refresh_token",
    "secret",
    "token",
    "provider_user_id",
]


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setattr(
        settings,
        "JWT_SECRET_KEY",
        "phase2-profile-test-secret-0123456789",
    )


@pytest.fixture
def profile_fixture(db):
    # User 1: Standard user with password
    user_pass = UserDB(
        id="user-pass-uuid",
        email="password_user@example.com",
        password_hash=hash_password("OldPassword123!"),
        is_active=True,
    )

    # User 2: OAuth-only user (no password)
    user_oauth = UserDB(
        id="user-oauth-uuid",
        email="oauth_user@example.com",
        password_hash=None,
        is_active=True,
    )

    # User 3: Hybrid user (has password and linked Google account)
    user_hybrid = UserDB(
        id="user-hybrid-uuid",
        email="hybrid_user@example.com",
        password_hash=hash_password("HybridPass123!"),
        is_active=True,
    )

    db.add_all([user_pass, user_oauth, user_hybrid])
    db.flush()

    # Add OAuth link for user_oauth and user_hybrid
    oauth_link1 = UserOAuthAccountDB(
        id="oauth-link-1",
        user_id=user_oauth.id,
        provider="google",
        provider_user_id="google-uid-12345",
        email="oauth_user@example.com",
    )
    oauth_link2 = UserOAuthAccountDB(
        id="oauth-link-2",
        user_id=user_hybrid.id,
        provider="apple",
        provider_user_id="apple-uid-67890",
        email="hybrid_user@example.com",
    )
    db.add_all([oauth_link1, oauth_link2])
    db.commit()

    return user_pass, user_oauth, user_hybrid, db


def test_profile_endpoint_requires_auth():
    with TestClient(app) as client:
        res = client.get("/api/v1/users/me")
        assert res.status_code == 401


def test_profile_endpoint_returns_safe_details(profile_fixture):
    user_pass, user_oauth, user_hybrid, db = profile_fixture

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            token = create_access_token(user_pass.id)
            res = client.get(
                "/api/v1/users/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert res.status_code == 200
            data = res.json()

            assert data["id"] == user_pass.id
            assert data["email"] == user_pass.email
            assert data["has_password"] is True
            assert data["oauth_providers"] == []
            assert "created_at" in data

            # Strict negative leak check
            for secret in RESTRICTED_AUTH_SECRETS:
                assert secret not in data, f"Leaked sensitive field '{secret}' in user profile"
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_profile_endpoint_oauth_only_and_hybrid(profile_fixture):
    _, user_oauth, user_hybrid, db = profile_fixture

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            # OAuth-only user
            token_oauth = create_access_token(user_oauth.id)
            res_oauth = client.get(
                "/api/v1/users/me",
                headers={"Authorization": f"Bearer {token_oauth}"},
            )
            assert res_oauth.status_code == 200
            data_oauth = res_oauth.json()
            assert data_oauth["id"] == user_oauth.id
            assert data_oauth["has_password"] is False
            assert data_oauth["oauth_providers"] == ["google"]

            # Hybrid user
            token_hybrid = create_access_token(user_hybrid.id)
            res_hybrid = client.get(
                "/api/v1/users/me",
                headers={"Authorization": f"Bearer {token_hybrid}"},
            )
            assert res_hybrid.status_code == 200
            data_hybrid = res_hybrid.json()
            assert data_hybrid["has_password"] is True
            assert data_hybrid["oauth_providers"] == ["apple"]
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_password_change_requires_auth():
    with TestClient(app) as client:
        res = client.post(
            "/api/v1/users/me/password",
            json={"current_password": "any", "new_password": "NewPassword123!"},
        )
        assert res.status_code == 401


@pytest.mark.parametrize("http_method", ["post", "put"])
def test_password_change_success(profile_fixture, http_method):
    user_pass, _, _, db = profile_fixture

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            token = create_access_token(user_pass.id)

            # Change password with correct current password
            request_password_change = getattr(client, http_method)
            res = request_password_change(
                "/api/v1/users/me/password",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "current_password": "OldPassword123!",
                    "new_password": "FreshNewPassword123!",
                },
            )
            assert res.status_code == 200
            assert res.json()["status"] == "success"

            # Verify in DB that password hash changed and verifies new password
            db.refresh(user_pass)
            assert verify_password("FreshNewPassword123!", user_pass.password_hash) is True
            assert verify_password("OldPassword123!", user_pass.password_hash) is False
            assert user_pass.auth_token_version == 1

            old_session = client.get(
                "/api/v1/users/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert old_session.status_code == 401

            # Verify login endpoint accepts new password and rejects old
            login_new = client.post(
                "/api/v1/auth/login",
                json={"email": user_pass.email, "password": "FreshNewPassword123!"},
            )
            assert login_new.status_code == 200
            fresh_token = login_new.json()["access_token"]
            fresh_session = client.get(
                "/api/v1/users/me",
                headers={"Authorization": f"Bearer {fresh_token}"},
            )
            assert fresh_session.status_code == 200

            login_old = client.post(
                "/api/v1/auth/login",
                json={"email": user_pass.email, "password": "OldPassword123!"},
            )
            assert login_old.status_code == 401
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_password_change_rolls_back_hash_and_token_version_on_commit_failure(
    profile_fixture,
    monkeypatch,
):
    user_pass, _, _, db = profile_fixture
    old_password_hash = user_pass.password_hash

    def fail_commit_after_flush():
        db.flush()
        raise RuntimeError("Simulated password update commit failure.")

    monkeypatch.setattr(db, "commit", fail_commit_after_flush)
    with pytest.raises(
        RuntimeError,
        match="Simulated password update commit failure",
    ):
        UserRepository(db).update_password_hash(
            user_id=user_pass.id,
            password_hash=hash_password("FreshNewPassword123!"),
        )

    db.refresh(user_pass)
    assert user_pass.password_hash == old_password_hash
    assert user_pass.auth_token_version == 0


def test_password_change_incorrect_current_password_rejected(profile_fixture):
    user_pass, _, _, db = profile_fixture

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            token = create_access_token(user_pass.id)
            res = client.post(
                "/api/v1/users/me/password",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "current_password": "WrongPassword999!",
                    "new_password": "BrandNewPassword123!",
                },
            )
            assert res.status_code == 400
            assert "Current password is incorrect" in res.json()["detail"]

            # Original password remains unchanged
            db.refresh(user_pass)
            assert verify_password("OldPassword123!", user_pass.password_hash) is True
            assert user_pass.auth_token_version == 0
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_password_change_identical_password_rejected(profile_fixture):
    user_pass, _, _, db = profile_fixture

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            token = create_access_token(user_pass.id)
            res = client.post(
                "/api/v1/users/me/password",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "current_password": "OldPassword123!",
                    "new_password": "OldPassword123!",
                },
            )
            assert res.status_code == 400
            assert "cannot be the same" in res.json()["detail"]
            db.refresh(user_pass)
            assert user_pass.auth_token_version == 0
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_password_change_short_password_rejected(profile_fixture):
    user_pass, _, _, db = profile_fixture

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            token = create_access_token(user_pass.id)
            res = client.post(
                "/api/v1/users/me/password",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "current_password": "OldPassword123!",
                    "new_password": "short",
                },
            )
            assert res.status_code == 422  # Pydantic validation error for min_length 8
            db.refresh(user_pass)
            assert user_pass.auth_token_version == 0
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_password_change_oauth_only_account_rejected(profile_fixture):
    _, user_oauth, _, db = profile_fixture

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            token = create_access_token(user_oauth.id)
            res = client.post(
                "/api/v1/users/me/password",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "current_password": "any",
                    "new_password": "BrandNewPassword123!",
                },
            )
            assert res.status_code == 400
            assert "external sign-in provider" in res.json()["detail"]
            assert "passwordless" in res.json()["detail"]
            db.refresh(user_oauth)
            assert user_oauth.auth_token_version == 0
    finally:
        app.dependency_overrides.pop(get_db, None)
