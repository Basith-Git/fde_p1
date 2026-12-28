import hmac
import hashlib
import os
import time

from dotenv import load_dotenv
from fastapi import HTTPException, Query, Security, status
from fastapi.security import APIKeyHeader

load_dotenv()

API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=False)
STREAM_TOKEN_TTL_SECONDS = int(os.getenv("STREAM_TOKEN_TTL_SECONDS", "60"))


def get_configured_api_key() -> str:
    api_key = (os.getenv("API_KEY") or os.getenv("FNOL_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError(
            "Missing required API_KEY environment variable. Refusing to start with a default secret."
        )
    return api_key


async def verify_api_key(api_key_header: str | None = Security(API_KEY_HEADER)) -> str:
    try:
        expected = get_configured_api_key()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Server authentication is not configured.",
        ) from exc

    if not api_key_header or not hmac.compare_digest(api_key_header, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API Key",
        )
    return api_key_header


def create_stream_token(ttl_seconds: int = STREAM_TOKEN_TTL_SECONDS) -> tuple[str, int]:
    secret = get_configured_api_key().encode("utf-8")
    expires_at = int(time.time()) + ttl_seconds
    payload = str(expires_at).encode("utf-8")
    sig = hmac.new(secret, payload, hashlib.sha256).hexdigest()
    return f"{expires_at}.{sig}", expires_at


async def verify_stream_token(
    token: str | None = Query(None),
    api_key_header: str | None = Security(API_KEY_HEADER),
) -> str:
    """Allow X-API-Key header for CLI/tests or short-lived HMAC ?token= for browser EventSource."""
    try:
        expected = get_configured_api_key()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Server authentication is not configured.",
        ) from exc

    if api_key_header and hmac.compare_digest(api_key_header, expected):
        return "header"

    if not token or "." not in token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing stream token.",
        )

    expires_raw, supplied_sig = token.split(".", 1)
    if not expires_raw.isdigit():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed stream token.",
        )

    expires_at = int(expires_raw)
    if time.time() > expires_at:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Stream token has expired.",
        )

    expected_sig = hmac.new(
        expected.encode("utf-8"),
        expires_raw.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(supplied_sig, expected_sig):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid stream token signature.",
        )
    return "token"