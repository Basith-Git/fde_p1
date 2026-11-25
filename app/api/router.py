# app/api/router.py
from fastapi import APIRouter, Depends, HTTPException, status
from app.auth import verify_api_key
from app.core.models import ClaimRequest
from app.core.ports.queue_client import AbstractQueueClient
from app.api.dependencies import get_queue_client

router = APIRouter(prefix="/api/v1/claims", tags=["FNOL Claims"])

@router.post("/ingest", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(verify_api_key)])
async def ingest_claim(
    claim: ClaimRequest,
    queue_client: AbstractQueueClient = Depends(get_queue_client)
):
    """
    Ingests a new FNOL claim payload and publishes it to the SQS queue 
    for asynchronous agent processing.
    """
    success = await queue_client.publish_claim(claim)
    
    if not success:
        # If SQS is down, fail fast and notify the client
        raise HTTPException(status_code=500, detail="Failed to enqueue claim.")
        
    return {
        "status": "accepted", 
        "claim_id": claim.claim_id,
        "message": "Claim successfully queued for background triage."
    }