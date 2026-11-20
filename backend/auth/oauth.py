from dataclasses import dataclass
import hashlib
from typing import Any
import jwt
from jwt import PyJWKClient, PyJWTError

from backend.config import settings


class OAuthVerificationError(Exception):
    """Raised when OAuth identity token verification fails."""
    pass


@dataclass
class VerifiedOAuthUser:
    provider: str
    provider_user_id: str
    email: str | None
    email_verified: bool
    raw_claims: dict[str, Any]


class GoogleTokenVerifier:
    """
    Verifies Google ID tokens (OIDC) against Google's JWKS.
    """

    JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
    ALLOWED_ISSUERS = ["https://accounts.google.com", "accounts.google.com"]

    def __init__(self, jwks_client: PyJWKClient | None = None, client_id: str | None = None):
        self._client_id = client_id or settings.GOOGLE_CLIENT_ID
        self._jwks_client = jwks_client

    @property
    def jwks_client(self) -> PyJWKClient:
        if self._jwks_client is None:
            self._jwks_client = PyJWKClient(self.JWKS_URL)
        return self._jwks_client

    def verify(self, id_token: str) -> VerifiedOAuthUser:
        client_id = self._client_id
        if not client_id:
            raise OAuthVerificationError("Google sign-in is not configured on this server.")

        try:
            signing_key = self.jwks_client.get_signing_key_from_jwt(id_token)
            payload = jwt.decode(
                id_token,
                signing_key.key,
                algorithms=["RS256"],
                audience=client_id,
                options={"require": ["exp", "iss", "sub"]},
            )
        except PyJWTError as e:
            raise OAuthVerificationError(f"Invalid Google ID token: {str(e)}") from e
        except Exception as e:
            raise OAuthVerificationError(f"Failed to verify Google token: {str(e)}") from e

        issuer = payload.get("iss")
        if issuer not in self.ALLOWED_ISSUERS:
            raise OAuthVerificationError(f"Invalid Google token issuer: {issuer}")

        provider_user_id = payload.get("sub")
        if not provider_user_id:
            raise OAuthVerificationError("Google token missing sub claim.")

        email = payload.get("email")
        email_verified = payload.get("email_verified")
        # In Google OIDC, email_verified should be boolean True or string "true"
        is_verified = (email_verified is True) or (isinstance(email_verified, str) and email_verified.lower() == "true")

        if email and not is_verified:
            raise OAuthVerificationError("Google email address is not verified.")

        return VerifiedOAuthUser(
            provider="google",
            provider_user_id=provider_user_id,
            email=email.lower().strip() if email else None,
            email_verified=is_verified,
            raw_claims=payload,
        )


class AppleTokenVerifier:
    """
    Verifies Apple identity tokens (Sign in with Apple) against Apple's JWKS.
    """

    JWKS_URL = "https://appleid.apple.com/auth/keys"
    ALLOWED_ISSUER = "https://appleid.apple.com"

    def __init__(self, jwks_client: PyJWKClient | None = None, client_id: str | None = None):
        self._client_id = client_id or settings.APPLE_CLIENT_ID
        self._jwks_client = jwks_client

    @property
    def jwks_client(self) -> PyJWKClient:
        if self._jwks_client is None:
            self._jwks_client = PyJWKClient(self.JWKS_URL)
        return self._jwks_client

    def verify(self, identity_token: str, nonce: str | None = None) -> VerifiedOAuthUser:
        client_id = self._client_id
        if not client_id:
            raise OAuthVerificationError("Apple sign-in is not configured on this server.")

        try:
            signing_key = self.jwks_client.get_signing_key_from_jwt(identity_token)
            payload = jwt.decode(
                identity_token,
                signing_key.key,
                algorithms=["RS256"],
                audience=client_id,
                issuer=self.ALLOWED_ISSUER,
                options={"require": ["exp", "iss", "sub"]},
            )
        except PyJWTError as e:
            raise OAuthVerificationError(f"Invalid Apple identity token: {str(e)}") from e
        except Exception as e:
            raise OAuthVerificationError(f"Failed to verify Apple token: {str(e)}") from e

        provider_user_id = payload.get("sub")
        if not provider_user_id:
            raise OAuthVerificationError("Apple token missing sub claim.")

        # Nonce verification if expected
        if nonce:
            token_nonce = payload.get("nonce")
            # Apple returns the raw nonce or sha256 hex depending on client authorization request
            sha256_nonce = hashlib.sha256(nonce.encode("utf-8")).hexdigest()
            if token_nonce != nonce and token_nonce != sha256_nonce:
                raise OAuthVerificationError("Apple token nonce mismatch.")

        email = payload.get("email")
        email_verified = payload.get("email_verified")
        is_verified = (
            email_verified is True
            or (isinstance(email_verified, str) and email_verified.lower() == "true")
        )

        return VerifiedOAuthUser(
            provider="apple",
            provider_user_id=provider_user_id,
            email=email.lower().strip() if email else None,
            email_verified=is_verified,
            raw_claims=payload,
        )


# Default module-level instances
google_verifier = GoogleTokenVerifier()
apple_verifier = AppleTokenVerifier()
