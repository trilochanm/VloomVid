"""
Targeted tests for diagnostic string sanitization (Phase 4.2).

Validates that server-side sanitization redacts:
1. API-key/token patterns (OpenAI, Replicate, Hugging Face, Fal.ai, AWS, JWTs).
2. Authorization values (Bearer, Basic, Authorization headers).
3. Signed URL query parameters (AWS S3, GCS, Azure, CloudFront).
While preserving non-secret error context, standard request IDs, and UUIDs.
"""

import pytest
from backend.api.sanitizer import sanitize_diagnostic


def test_sanitize_diagnostic_none_and_empty():
    assert sanitize_diagnostic(None) is None
    assert sanitize_diagnostic("") == ""
    assert sanitize_diagnostic("   ") == "   "


def test_sanitize_diagnostic_preserves_safe_diagnostics():
    safe_msgs = [
        "Resource quota exceeded for customer account.",
        "Generation timed out after 60 seconds.",
        "Provider error: model 'wan2.2' is temporarily overloaded.",
        "req_987654",
        "123e4567-e89b-12d3-a456-426614174000",
        "fal_req_abc123-def456",
    ]
    for msg in safe_msgs:
        assert sanitize_diagnostic(msg) == msg


def test_sanitize_diagnostic_redacts_signed_url_query_parameters():
    # AWS S3 signed URL
    s3_err = (
        "Failed to download input image from "
        "https://my-bucket.s3.us-west-2.amazonaws.com/uploads/photo.jpg?"
        "AWSAccessKeyId=AKIAIOSFODNN7EXAMPLE&Signature=vjbyPxybdZaNmGa%2ByT272YEAiv4%3D&Expires=1141889120: "
        "HTTP 403 Forbidden"
    )
    sanitized_s3 = sanitize_diagnostic(s3_err)
    assert "AKIAIOSFODNN7EXAMPLE" not in sanitized_s3
    assert "vjbyPxybdZaNmGa" not in sanitized_s3
    assert "https://my-bucket.s3.us-west-2.amazonaws.com/uploads/photo.jpg?[REDACTED]: HTTP 403 Forbidden" in sanitized_s3

    # Google Cloud Storage signed URL
    gcs_err = (
        "GCS download timeout: "
        "https://storage.googleapis.com/assets-prod/video_in.mp4?"
        "X-Goog-Algorithm=GOOG4-RSA-SHA256&X-Goog-Credential=sa%40proj.iam.gserviceaccount.com&"
        "X-Goog-Signature=abcdef0123456789&X-Goog-Expires=3600"
    )
    sanitized_gcs = sanitize_diagnostic(gcs_err)
    assert "abcdef0123456789" not in sanitized_gcs
    assert "sa%40proj.iam.gserviceaccount.com" not in sanitized_gcs
    assert "https://storage.googleapis.com/assets-prod/video_in.mp4?[REDACTED]" in sanitized_gcs

    # Azure Blob SAS URL
    azure_err = (
        "Upload failed for https://account.blob.core.windows.net/container/output.mp4?"
        "sp=r&st=2026-10-26T00:00:00Z&se=2026-10-26T08:00:00Z&sig=secretAzureSig12345"
    )
    sanitized_azure = sanitize_diagnostic(azure_err)
    assert "secretAzureSig12345" not in sanitized_azure
    assert "https://account.blob.core.windows.net/container/output.mp4?[REDACTED]" in sanitized_azure


def test_sanitize_diagnostic_redacts_authorization_values():
    auth_header = 'Request failed with headers: {"Authorization": "Bearer secret_jwt_token_12345"}'
    sanitized_header = sanitize_diagnostic(auth_header)
    assert "secret_jwt_token_12345" not in sanitized_header
    assert '{"Authorization": "Bearer [REDACTED]"}' in sanitized_header

    standalone_bearer = "Upstream returned 401 using Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.e30.t-IDNac"
    sanitized_bearer = sanitize_diagnostic(standalone_bearer)
    assert "eyJhbGciOi" not in sanitized_bearer
    assert "Bearer [REDACTED]" in sanitized_bearer

    basic_auth = "Basic authentication failed for Basic dXNlcm5hbWU6cGFzc3dvcmQ="
    sanitized_basic = sanitize_diagnostic(basic_auth)
    assert "dXNlcm5hbWU6cGFzc3dvcmQ=" not in sanitized_basic
    assert "Basic [REDACTED]" in sanitized_basic


def test_sanitize_diagnostic_redacts_api_key_patterns():
    # OpenAI / AI Provider keys
    openai_err = "Invalid API key: sk-proj-1234567890abcdef1234567890abcdef"
    assert "sk-proj-" not in sanitize_diagnostic(openai_err)
    assert "Invalid API key: [REDACTED]" == sanitize_diagnostic(openai_err)

    # Replicate token
    replicate_err = "Replicate authentication failed with token r8_1234567890abcdef1234567890"
    assert "r8_" not in sanitize_diagnostic(replicate_err)
    assert "Replicate authentication failed with token [REDACTED]" == sanitize_diagnostic(replicate_err)

    # Hugging Face token
    hf_err = "HuggingFace rate limited token hf_1234567890abcdef1234567890"
    assert "hf_" not in sanitize_diagnostic(hf_err)
    assert "HuggingFace rate limited token [REDACTED]" == sanitize_diagnostic(hf_err)

    # Fal.ai key
    fal_err = "Fal key fal_key_9876543210abcdef12345 has insufficient balance"
    assert "fal_key_" not in sanitize_diagnostic(fal_err)
    assert "Fal key [REDACTED] has insufficient balance" == sanitize_diagnostic(fal_err)

    # AWS Access Key
    aws_err = "SignatureDoesNotMatch for AKIAIOSFODNN7EXAMPLE"
    assert "AKIAIOSFODNN7EXAMPLE" not in sanitize_diagnostic(aws_err)
    assert "SignatureDoesNotMatch for [REDACTED]" == sanitize_diagnostic(aws_err)


def test_sanitize_diagnostic_redacts_key_value_assignments():
    kv_err = 'Provider error payload: apiKey="secret_key_12345", client_secret=\'secret_client_67890\''
    sanitized = sanitize_diagnostic(kv_err)
    assert "secret_key_12345" not in sanitized
    assert "secret_client_67890" not in sanitized
    assert 'apiKey="[REDACTED]"' in sanitized
    assert "client_secret='[REDACTED]'" in sanitized


def test_sanitize_diagnostic_provider_request_id():
    # Standard request ID preserved
    assert sanitize_diagnostic("req_987654") == "req_987654"
    assert sanitize_diagnostic("c683b544-7756-42d8-bf91-fb45fbbab100") == "c683b544-7756-42d8-bf91-fb45fbbab100"

    # Request ID with accidentally embedded key/token
    req_with_token = "req_12345?token=secret_tok_998877"
    assert "secret_tok_998877" not in sanitize_diagnostic(req_with_token)
    assert "token=[REDACTED]" in sanitize_diagnostic(req_with_token)
