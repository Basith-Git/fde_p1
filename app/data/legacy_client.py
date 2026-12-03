# app/data/legacy_client.py
import os
import httpx
from app.core.ports.legacy_client import AbstractLegacyClient

class WireMockLegacyClient(AbstractLegacyClient):
    """Concrete implementation for third-party identity verification."""
    
    def __init__(self):
        # self.base_url = os.getenv("WIREMOCK_URL", "http://localhost:8080")
        self.base_url = os.getenv("LEGACY_API_URL", "http://localhost:8080")
        
    async def verify_identity(self, tenant_id: str, policy_id: str) -> bool:
        async with httpx.AsyncClient() as client:
            # Hitting the mock URL
            response = await client.get(f"{self.base_url}/api/v1/legacy/verify/{tenant_id}/{policy_id}")
            if response.status_code == 200:
                return response.json().get("verified", False)
            return False