# app/api/dependencies.py
from app.core.ports.queue_client import AbstractQueueClient
from app.core.ports.legacy_client import AbstractLegacyClient
from app.core.ports.policy_repository import AbstractPolicyRepository

from app.data.sqs_client import FlociSQSClient
from app.data.legacy_client import WireMockLegacyClient
from app.data.supabase_repo_mock import MockSupabaseRepository
from app.data.supabase_repo import RealSupabaseRepository


# In a production environment, you might use lru_cache to reuse instances
def get_queue_client() -> AbstractQueueClient:
    return FlociSQSClient()

def get_legacy_client() -> AbstractLegacyClient:
    return WireMockLegacyClient()

def get_policy_repository() -> AbstractPolicyRepository:
    return RealSupabaseRepository() # Instantiating the real DB connection