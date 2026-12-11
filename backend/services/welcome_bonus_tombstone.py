"""HMAC-fingerprinted welcome-bonus tombstones to prevent repeat bonus harvesting
after account deletion while preserving user privacy (no raw PII stored)."""

from __future__ import annotations

import hashlib
import hmac
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database.models import WelcomeBonusTombstoneDB


def _tombstone_secret() -> bytes:
    secret = (
        getattr(settings, "WELCOME_BONUS_HMAC_SECRET", None)
        or settings.JWT_SECRET_KEY
    )
    return secret.encode("utf-8")


def compute_email_hmac(email: str) -> str:
    normalized = email.strip().lower()
    return hmac.new(
        _tombstone_secret(),
        f"email:{normalized}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def compute_oauth_hmac(provider: str, provider_user_id: str) -> str:
    normalized = f"{provider.strip().lower()}:{provider_user_id.strip()}"
    return hmac.new(
        _tombstone_secret(),
        f"oauth:{normalized}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _collect_fingerprints(
    *,
    email: str | None = None,
    oauth_identities: list[tuple[str, str]] | None = None,
) -> list[tuple[str, str]]:
    fingerprints: list[tuple[str, str]] = []
    if email and email.strip() and not email.strip().lower().endswith("@deleted.local"):
        fingerprints.append(("email", compute_email_hmac(email)))
    for provider, provider_user_id in oauth_identities or []:
        if provider and provider_user_id:
            fingerprints.append(
                ("oauth", compute_oauth_hmac(provider, provider_user_id))
            )
    return fingerprints


def has_claimed_welcome_bonus(
    db: Session,
    *,
    email: str | None = None,
    oauth_identities: list[tuple[str, str]] | None = None,
) -> bool:
    """Return True if any provided email or OAuth identity already has a
    welcome-bonus tombstone."""
    fingerprints = _collect_fingerprints(
        email=email,
        oauth_identities=oauth_identities,
    )
    if not fingerprints:
        return False

    hashes = [fp_hash for _, fp_hash in fingerprints]
    existing = db.scalar(
        select(WelcomeBonusTombstoneDB.id)
        .where(WelcomeBonusTombstoneDB.identity_hmac.in_(hashes))
        .limit(1)
    )
    return existing is not None


def record_welcome_bonus_tombstones(
    db: Session,
    *,
    email: str | None = None,
    oauth_identities: list[tuple[str, str]] | None = None,
) -> None:
    """Idempotently record HMAC tombstones for the given identities inside
    savepoints so duplicate inserts never abort an outer PostgreSQL transaction."""
    fingerprints = _collect_fingerprints(
        email=email,
        oauth_identities=oauth_identities,
    )
    for identity_type, identity_hmac in fingerprints:
        exists = db.scalar(
            select(WelcomeBonusTombstoneDB.id)
            .where(WelcomeBonusTombstoneDB.identity_hmac == identity_hmac)
            .limit(1)
        )
        if exists is not None:
            continue
        try:
            with db.begin_nested():
                db.add(
                    WelcomeBonusTombstoneDB(
                        id=str(uuid4()),
                        identity_hmac=identity_hmac,
                        identity_type=identity_type,
                    )
                )
                db.flush()
        except IntegrityError:
            # Concurrently recorded by another transaction; savepoint rolled back safely.
            continue
