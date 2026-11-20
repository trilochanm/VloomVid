"""
Diagnostic String Sanitizer for PRISMXP Administration APIs.

Provides server-side sanitization for video job diagnostic strings (such as job
errors and provider request identifiers) before they are serialized to administrative
clients. Prevents leakage of credentials, API tokens, Authorization headers, and signed
URL query parameters while preserving useful error context and without modifying underlying
database records.
"""

from __future__ import annotations

import re
import urllib.parse
from typing import Optional

# Set of query parameter keys that classify a URL as a cloud signed URL.
SIGNED_URL_PARAM_KEYS = frozenset({
    "x-amz-signature",
    "x-amz-credential",
    "x-amz-security-token",
    "x-goog-signature",
    "x-goog-credential",
    "signature",
    "sig",
    "awsaccesskeyid",
    "googleaccessid",
    "key-pair-id",
})

# Sensitive query parameter names whose values must be redacted in non-signed URLs.
SENSITIVE_PARAM_NAMES = frozenset({
    "token",
    "key",
    "api_key",
    "apikey",
    "secret",
    "access_token",
    "auth",
    "auth_token",
    "password",
    "client_secret",
})

# Regex to find URLs with scheme http:// or https://
URL_REGEX = re.compile(r"https?://[^\s\"\'<>]+")

# Regex for Authorization header structures
AUTH_HEADER_REGEX = re.compile(
    r"(?i)(['\"]?authorization['\"]?\s*[:=]\s*['\"]?)(Bearer\s+|Basic\s+)?([^\s'\",;&]+)(['\"]?)"
)

# Regex for standalone Bearer / Basic tokens
BEARER_REGEX = re.compile(r"(?i)\b(bearer\s+)([A-Za-z0-9_\-\.~+/=]{6,})\b")
BASIC_REGEX = re.compile(r"(?i)\b(basic\s+)([A-Za-z0-9+/=]{8,})\b")

# Regex for known API key & token patterns
KNOWN_API_KEY_PATTERNS = [
    # OpenAI / AI Provider secret keys (e.g. sk-..., sk-proj-..., sk-ant-...)
    re.compile(r"\b(sk-[a-zA-Z0-9_\-]{16,})\b"),
    re.compile(r"\b(sk-proj-[a-zA-Z0-9_\-]{16,})\b"),
    re.compile(r"\b(sk-ant-[a-zA-Z0-9_\-]{16,})\b"),
    # Replicate API tokens (r8_...)
    re.compile(r"\b(r8_[a-zA-Z0-9]{20,})\b"),
    # Hugging Face user access tokens (hf_...)
    re.compile(r"\b(hf_[a-zA-Z0-9]{20,})\b"),
    # Fal.ai API keys (fal_key_...)
    re.compile(r"\b(fal_key_[a-zA-Z0-9_\-]{16,})\b"),
    # AWS Access Key IDs
    re.compile(r"\b(AKIA[0-9A-Z]{16})\b"),
    re.compile(r"\b(ASIA[0-9A-Z]{16})\b"),
    # JSON Web Tokens (JWT: header.payload.signature)
    re.compile(r"\b(ey[A-Za-z0-9_-]{15,}\.ey[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,})\b"),
]

# Regex for key-value secret pairs (e.g. api_key: "...", apiKey=..., client_secret='...')
KEY_VALUE_SECRET_REGEX = re.compile(
    r"(?i)\b(api[_-]?key|api[_-]?secret|client[_-]?secret|secret[_-]?key|access[_-]?token|auth[_-]?token|refresh[_-]?token|private[_-]?key)(\s*[:=]\s*)([\'\"]?)([^\s'\",;}{]+)\3"
)

# Regex for standalone signature or credential query parameters outside of full URLs
STANDALONE_QUERY_SIG_REGEX = re.compile(
    r"(?i)(?<=[?&])(Signature|X-Amz-Signature|X-Goog-Signature|sig|AWSAccessKeyId|GoogleAccessId|token|api_key|key|secret|access_token|auth)=([^\s&\"'>]+)"
)


def _redact_url(match: re.Match) -> str:
    """
    Inspects and redacts sensitive query parameters from a matched URL.
    For signed URLs (AWS S3, GCS, Azure, CloudFront), redacts the query parameters entirely.
    For generic URLs, redacts specific secret parameters.
    """
    raw_url = match.group(0)

    # Detach trailing punctuation from sentence context
    trailing = ""
    while raw_url and raw_url[-1] in ".,;:)'>]}":
        trailing = raw_url[-1] + trailing
        raw_url = raw_url[:-1]

    try:
        parsed = urllib.parse.urlsplit(raw_url)
        if not parsed.query:
            return raw_url + trailing

        q_params = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        param_keys_lower = {k.lower() for k, _ in q_params}

        is_signed = bool(param_keys_lower & SIGNED_URL_PARAM_KEYS) or any(
            k.startswith(("x-amz-", "x-goog-")) for k in param_keys_lower
        )

        if is_signed:
            new_url = urllib.parse.urlunsplit(parsed._replace(query="[REDACTED]"))
            return new_url + trailing

        # Check for sensitive individual query parameters
        modified = False
        new_params = []
        for k, v in q_params:
            if k.lower() in SENSITIVE_PARAM_NAMES:
                new_params.append((k, "[REDACTED]"))
                modified = True
            else:
                new_params.append((k, v))

        if modified:
            new_query = "&".join(f"{k}={v}" for k, v in new_params)
            new_url = urllib.parse.urlunsplit(parsed._replace(query=new_query))
            return new_url + trailing

        return raw_url + trailing
    except Exception:
        return raw_url + trailing


def _redact_auth_header(match: re.Match) -> str:
    """
    Redacts the secret token in an Authorization header while preserving the scheme.
    """
    prefix = match.group(1)
    scheme = match.group(2) or ""
    closing_quote = match.group(4) or ""
    return f"{prefix}{scheme}[REDACTED]{closing_quote}"


def sanitize_diagnostic(text: Optional[str]) -> Optional[str]:
    """
    Sanitizes diagnostic strings (such as error messages and provider request IDs)
    by redacting secrets, authorization tokens, API keys, and signed URL query parameters.
    Returns None if text is None.
    """
    if text is None or not isinstance(text, str):
        return text

    if not text.strip():
        return text

    # 1. Sanitize URLs containing signatures or secret query parameters
    sanitized = URL_REGEX.sub(_redact_url, text)

    # 2. Sanitize standalone signed query parameters
    sanitized = STANDALONE_QUERY_SIG_REGEX.sub(r"\1=[REDACTED]", sanitized)

    # 3. Sanitize Authorization headers and standalone Bearer/Basic credentials
    sanitized = AUTH_HEADER_REGEX.sub(_redact_auth_header, sanitized)
    sanitized = BEARER_REGEX.sub(r"\1[REDACTED]", sanitized)
    sanitized = BASIC_REGEX.sub(r"\1[REDACTED]", sanitized)

    # 4. Sanitize known provider API keys and JWT tokens
    for pattern in KNOWN_API_KEY_PATTERNS:
        sanitized = pattern.sub("[REDACTED]", sanitized)

    # 5. Sanitize key-value secret pairs (e.g. api_key: "...")
    sanitized = KEY_VALUE_SECRET_REGEX.sub(r"\1\2\3[REDACTED]\3", sanitized)

    return sanitized
