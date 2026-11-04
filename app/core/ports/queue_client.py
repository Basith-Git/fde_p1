# app/core/ports/queue_client.py
from abc import ABC, abstractmethod
from typing import List, Tuple
from app.core.models import ClaimRequest

class AbstractQueueClient(ABC):
    @abstractmethod
    async def publish_claim(self, claim: ClaimRequest) -> bool:
        pass

    @abstractmethod
    async def receive_messages(self, max_messages: int = 1) -> List[Tuple[str, str]]:
        """Returns a list of tuples containing (receipt_handle, message_body)."""
        pass

    @abstractmethod
    async def delete_message(self, receipt_handle: str) -> bool:
        """Removes the message from the queue after successful processing."""
        pass