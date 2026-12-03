# app/data/sqs_client.py
import json
import os
import boto3
from app.core.models import ClaimRequest
from app.core.ports.queue_client import AbstractQueueClient

class FlociSQSClient(AbstractQueueClient):
    """Concrete implementation for publishing to Floci SQS."""
    
    def __init__(self):
        # self.endpoint = os.getenv("AWS_ENDPOINT_URL", "http://localhost:4566")
        endpoint_url = os.getenv("AWS_ENDPOINT_URL", "http://localhost:4566")
        # Floci defaults to account 000000000000
        self.queue_url = f"{endpoint_url}/000000000000/fnol-triage-queue"
        self.sqs = boto3.client(
            "sqs",
            endpoint_url=endpoint_url,
            region_name="us-east-1",
            aws_access_key_id="test",
            aws_secret_access_key="test"
        )

    async def publish_claim(self, claim: ClaimRequest) -> bool:
        try:
            self.sqs.send_message(
                QueueUrl=self.queue_url,
                MessageBody=claim.model_dump_json()
            )
            return True
        except Exception as e:
            # In a real FDE environment, this is logged via structlog
            print(f"Failed to publish to SQS: {e}")
            return False

    async def receive_messages(self, max_messages: int = 1) -> list[tuple[str, str]]:
        response = self.sqs.receive_message(
            QueueUrl=self.queue_url,
            MaxNumberOfMessages=max_messages,
            WaitTimeSeconds=5  # Long polling
        )
        messages = response.get("Messages", [])
        return [(msg["ReceiptHandle"], msg["Body"]) for msg in messages]

    async def delete_message(self, receipt_handle: str) -> bool:
        self.sqs.delete_message(
            QueueUrl=self.queue_url,
            ReceiptHandle=receipt_handle
        )
        return True    