import os
import tempfile
import uuid
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

db_path = Path(tempfile.gettempdir()) / f"ai_video_download_test_{uuid.uuid4().hex}.db"
os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"

from fastapi.testclient import TestClient

import backend.database.connection as db_connection
from backend.api.app import app
from backend.config import settings
from backend.database.connection import SessionLocal, init_db
from backend.database.repository import VideoJobRepository
from backend.database.user_repository import UserRepository

settings.DATABASE_URL = f"sqlite:///{db_path}"
db_connection.DATABASE_URL = f"sqlite:///{db_path}"
db_connection.engine = create_engine(db_connection.DATABASE_URL, future=True)
db_connection.SessionLocal = sessionmaker(
    bind=db_connection.engine,
    autoflush=False,
    autocommit=False,
)
SessionLocal = db_connection.SessionLocal

client = TestClient(app)


def register_and_login(email: str, password: str) -> str:
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
        },
    )
    assert registration.status_code in (201, 409)

    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )
    assert login.status_code == 200

    return login.json()["access_token"]


def create_job_for_user(
    user_id: str,
    *,
    job_id: str | None = None,
    status: str = "completed",
    output_path: str | None = None,
):
    db = SessionLocal()
    try:
        repository = VideoJobRepository(db)
        record = repository.create(
            job_id=job_id or str(uuid.uuid4()),
            user_id=user_id,
            prompt="Download test video",
            provider="mock",
            model="mock-model",
            duration_seconds=5,
            status=status,
        )
        if output_path is not None:
            record.output_path = output_path
        db.commit()
        db.refresh(record)
        return record
    finally:
        db.close()


def get_user_by_email(email: str):
    db = SessionLocal()
    try:
        return UserRepository(db).get_by_email(email)
    finally:
        db.close()


def test_download_completed_video_success(tmp_path, monkeypatch):
    init_db()
    output_dir = tmp_path / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(output_dir))

    email = "download-success@example.com"
    password = "TestPassword123!"
    token = register_and_login(email, password)
    user = get_user_by_email(email)
    assert user is not None

    video_file = output_dir / "completed_video.mp4"
    video_file.write_bytes(b"fake mp4 bytes")

    job = create_job_for_user(
        user.id,
        job_id="download-success-job",
        status="completed",
        output_path=str(video_file),
    )

    response = client.get(
        f"/api/v1/videos/{job.id}/download",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.content == b"fake mp4 bytes"
    assert response.headers["content-type"].startswith("video/mp4")


def test_download_missing_job_returns_404(tmp_path, monkeypatch):
    init_db()
    output_dir = tmp_path / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(output_dir))

    email = "download-missing@example.com"
    token = register_and_login(email, "TestPassword123!")

    response = client.get(
        "/api/v1/videos/does-not-exist/download",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404


def test_download_unauthorized_owner_returns_404(tmp_path, monkeypatch):
    init_db()
    output_dir = tmp_path / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(output_dir))

    owner_email = "download-owner@example.com"
    other_email = "download-other@example.com"
    owner_token = register_and_login(owner_email, "TestPassword123!")
    register_and_login(other_email, "TestPassword123!")

    owner_user = get_user_by_email(owner_email)
    assert owner_user is not None

    video_file = output_dir / "owned_video.mp4"
    video_file.write_bytes(b"private video")

    job = create_job_for_user(
        owner_user.id,
        job_id="download-owned-job",
        status="completed",
        output_path=str(video_file),
    )

    other_user = get_user_by_email(other_email)
    assert other_user is not None
    other_token = client.post(
        "/api/v1/auth/login",
        json={
            "email": other_email,
            "password": "TestPassword123!",
        },
    ).json()["access_token"]

    response = client.get(
        f"/api/v1/videos/{job.id}/download",
        headers={"Authorization": f"Bearer {other_token}"},
    )

    assert response.status_code == 404


def test_download_incomplete_job_returns_409(tmp_path, monkeypatch):
    init_db()
    output_dir = tmp_path / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(output_dir))

    email = "download-incomplete@example.com"
    token = register_and_login(email, "TestPassword123!")
    user = get_user_by_email(email)
    assert user is not None

    video_file = output_dir / "queued_video.mp4"
    video_file.write_bytes(b"queued")

    job = create_job_for_user(
        user.id,
        job_id="download-queued-job",
        status="queued",
        output_path=str(video_file),
    )

    response = client.get(
        f"/api/v1/videos/{job.id}/download",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 409


def test_download_invalid_output_path_returns_400(tmp_path, monkeypatch):
    init_db()
    output_dir = tmp_path / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(output_dir))

    email = "download-invalid-path@example.com"
    token = register_and_login(email, "TestPassword123!")
    user = get_user_by_email(email)
    assert user is not None

    job = create_job_for_user(
        user.id,
        job_id="download-invalid-path-job",
        status="completed",
        output_path="../outside.mp4",
    )

    response = client.get(
        f"/api/v1/videos/{job.id}/download",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 400


def test_download_missing_file_returns_404(tmp_path, monkeypatch):
    init_db()
    output_dir = tmp_path / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(output_dir))

    email = "download-missing-file@example.com"
    token = register_and_login(email, "TestPassword123!")
    user = get_user_by_email(email)
    assert user is not None

    missing_file = output_dir / "missing_video.mp4"
    job = create_job_for_user(
        user.id,
        job_id="download-missing-file-job",
        status="completed",
        output_path=str(missing_file),
    )

    response = client.get(
        f"/api/v1/videos/{job.id}/download",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404


def test_download_completed_video_with_prefixed_relative_path(tmp_path, monkeypatch):
    init_db()
    output_dir = tmp_path / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(output_dir))

    email = "download-prefixed@example.com"
    token = register_and_login(email, "TestPassword123!")
    user = get_user_by_email(email)
    assert user is not None

    video_file = output_dir / "video_prefixed.mp4"
    video_file.write_bytes(b"prefixed relative path mp4 bytes")

    # Test forward slash
    job = create_job_for_user(
        user.id,
        job_id="download-prefixed-job",
        status="completed",
        output_path="outputs/video_prefixed.mp4",
    )

    response = client.get(
        f"/api/v1/videos/{job.id}/download",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.content == b"prefixed relative path mp4 bytes"

    # Test Windows backslash
    video_file_win = output_dir / "video_prefixed_win.mp4"
    video_file_win.write_bytes(b"windows backslash mp4 bytes")
    job_win = create_job_for_user(
        user.id,
        job_id="download-prefixed-win-job",
        status="completed",
        output_path="outputs\\video_prefixed_win.mp4",
    )

    response_win = client.get(
        f"/api/v1/videos/{job_win.id}/download",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response_win.status_code == 200
    assert response_win.content == b"windows backslash mp4 bytes"


def test_download_completed_video_with_filename_only(tmp_path, monkeypatch):
    init_db()
    output_dir = tmp_path / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(output_dir))

    email = "download-filename-only@example.com"
    token = register_and_login(email, "TestPassword123!")
    user = get_user_by_email(email)
    assert user is not None

    video_file = output_dir / "video_filename_only.mp4"
    video_file.write_bytes(b"filename only mp4 bytes")

    job = create_job_for_user(
        user.id,
        job_id="download-filename-only-job",
        status="completed",
        output_path="video_filename_only.mp4",
    )

    response = client.get(
        f"/api/v1/videos/{job.id}/download",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.content == b"filename only mp4 bytes"


def test_download_traversal_with_outputs_prefix_returns_400(tmp_path, monkeypatch):
    init_db()
    output_dir = tmp_path / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(output_dir))

    email = "download-traversal-prefix@example.com"
    token = register_and_login(email, "TestPassword123!")
    user = get_user_by_email(email)
    assert user is not None

    job = create_job_for_user(
        user.id,
        job_id="download-traversal-prefix-job",
        status="completed",
        output_path="outputs/../../outside.mp4",
    )

    response = client.get(
        f"/api/v1/videos/{job.id}/download",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 400


def test_resolve_job_output_file_unit(tmp_path, monkeypatch):
    import pytest
    from backend.api.routes import _resolve_job_output_file

    output_dir = tmp_path / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(output_dir))

    test_file = output_dir / "unit_test_video.mp4"
    test_file.write_bytes(b"test")

    # 1. Absolute path inside output_dir
    assert _resolve_job_output_file(str(test_file)) == test_file.resolve()

    # 2. Relative path prefixed with outputs/
    assert _resolve_job_output_file("outputs/unit_test_video.mp4") == test_file.resolve()

    # 3. Relative path prefixed with outputs\
    assert _resolve_job_output_file("outputs\\unit_test_video.mp4") == test_file.resolve()

    # 4. Filename only
    assert _resolve_job_output_file("unit_test_video.mp4") == test_file.resolve()

    # 5. Missing / empty / None
    with pytest.raises(ValueError, match="not available"):
        _resolve_job_output_file(None)
    with pytest.raises(ValueError, match="not available"):
        _resolve_job_output_file("")

    # 6. Traversal without prefix
    with pytest.raises(ValueError, match="outside"):
        _resolve_job_output_file("../secret.txt")

    # 7. Traversal with outputs prefix
    with pytest.raises(ValueError, match="outside"):
        _resolve_job_output_file("outputs/../../secret.txt")

    # 8. Nonexistent file inside output directory
    with pytest.raises(FileNotFoundError):
        _resolve_job_output_file("outputs/nonexistent.mp4")
