# app/core/ports/policy_repository.py
from abc import ABC, abstractmethod
from app.core.models import PolicyContext, TriageDecision

class AbstractPolicyRepository(ABC):
    """Interface contract for policy data retrieval."""
    
    @abstractmethod
    async def get_policy_context(self, policy_id: str, tenant_id: str) -> PolicyContext:
        """Retrieves exact coverage limits and clauses for a specific policy."""
        pass

    @abstractmethod
    async def save_triage_decision(self, decision: TriageDecision) -> bool:
        """Persists the final agent decision to the database."""
        pass