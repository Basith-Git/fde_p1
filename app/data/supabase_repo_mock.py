# app/data/supabase_repo.py
from app.core.models import PolicyContext
from app.core.ports.policy_repository import AbstractPolicyRepository

class MockSupabaseRepository(AbstractPolicyRepository):
    """Mock database implementation for rapid API scaffolding."""
    
    async def get_policy_context(self, policy_id: str, tenant_id: str) -> PolicyContext:
        return PolicyContext(
            policy_id=policy_id,
            coverage_limit=5000.0,
            active_clauses=["WATER_DAMAGE_COVERED", "FIRE_COVERED"]
        )