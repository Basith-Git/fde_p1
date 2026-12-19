# app/data/sqs_client.py
import os
import boto3
from app.core.models import ClaimRequest
from app.core.telemetry import get_logger
from app.core.ports.queue_client import AbstractQueueClient

logger = get_logger("fnol.sqs")


class FlociSQSClient(AbstractQueueClient):
    """Concrete implementation for publishing to Floci SQS."""

    def __init__(self):
        endpoint_url = os.getenv("AWS_ENDPOINT_URL", "http://localhost:4566")
        self.queue_url = os.getenv(
            "SQS_QUEUE_URL", f"{endpoint_url}/000000000000/fnol-triage-queue"
        )
        self.sqs = boto3.client(
            "sqs",
            endpoint_url=endpoint_url,
            region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "test"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "test"),
        )

    async def publish_claim(self, claim: ClaimRequest) -> bool:
        try:
            self.sqs.send_message(
                QueueUrl=self.queue_url,
                MessageBody=claim.model_dump_json(),
                MessageAttributes={
                    "claim_id": {
                        "StringValue": claim.claim_id,
                        "DataType": "String",
                    }
                },
            )
            logger.info("claim_enqueued_to_sqs", queue_url=self.queue_url)
            return True
        except Exception as e:
            logger.error("sqs_publish_failed", error=str(e), exc_info=True)
            return False

    async def receive_messages(self, max_messages: int = 1, wait_time: int = 5) -> list:
        response = self.sqs.receive_message(
            QueueUrl=self.queue_url,
            MaxNumberOfMessages=max_messages,
            WaitTimeSeconds=wait_time,
            MessageAttributeNames=["All"],
        )
        return response.get("Messages", [])

    async def delete_message(self, receipt_handle: str) -> bool:
        self.sqs.delete_message(
            QueueUrl=self.queue_url,
            ReceiptHandle=receipt_handle,
        )
        return True