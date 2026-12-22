import os

from dotenv import load_dotenv
from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

load_dotenv()

API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=True)
VALID_API_KEY = os.getenv("API_KEY") or os.getenv("FNOL_API_KEY") or "fde-dev-secret-key-123"


async def verify_api_key(api_key_header: str = Security(API_KEY_HEADER)) -> str:
    if api_key_header != VALID_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API Key",
        )
    return api_key_header
