# app/api/dependencies.py
from functools import lru_cache
from app.core.ports.queue_client import AbstractQueueClient
from app.core.ports.legacy_client import AbstractLegacyClient
from app.core.ports.policy_repository import AbstractPolicyRepository

from app.data.sqs_client import FlociSQSClient
from app.data.legacy_client import WireMockLegacyClient
from app.data.supabase_repo import RealSupabaseRepository


@lru_cache(maxsize=1)
def get_queue_client() -> AbstractQueueClient:
    return FlociSQSClient()


@lru_cache(maxsize=1)
def get_legacy_client() -> AbstractLegacyClient:
    return WireMockLegacyClient()


@lru_cache(maxsize=1)
def get_policy_repository() -> AbstractPolicyRepository:
    return RealSupabaseRepository()