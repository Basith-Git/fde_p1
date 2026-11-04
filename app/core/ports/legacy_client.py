# app/core/ports/legacy_client.py
from abc import ABC, abstractmethod

class AbstractLegacyClient(ABC):
    """Interface contract for legacy identity and fraud verification."""
    
    @abstractmethod
    async def verify_identity(self, tenant_id: str, policy_id: str) -> bool:
        """Verifies policyholder status against external systems."""
        pass