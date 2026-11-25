# app/api/auth.py
import os
from fastapi import Security, HTTPException, status
from fastapi.security import APIKeyHeader
from dotenv import load_dotenv

load_dotenv()

# The header key clients must send (e.g., X-API-Key: your-secret-token)
API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=True)
VALID_API_KEY = os.getenv("API_KEY", "fde-dev-secret-key-123")

async def verify_api_key(api_key_header: str = Security(API_KEY_HEADER)):
    if api_key_header != VALID_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API Key",
        )
    return api_key_header