# app/core/models.py
from pydantic import BaseModel, Field
from typing import Literal, List, Dict, Any, Optional

class ClaimRequest(BaseModel):
    claim_id: str = Field(..., description="Unique identifier for the claim")
    tenant_id: str = Field(..., description="ID of the insurance client")
    policy_id: str = Field(..., description="Policy number associated with the claim")
    claim_amount: float = Field(..., gt=0, description="Requested claim amount in USD")
    # incident_description: str = Field(..., description="Unstructured text describing the loss")
    incident_description: str = Field(..., min_length=5, max_length=2000)

class PolicyContext(BaseModel):
    policy_id: str
    coverage_limit: float
    active_clauses: List[str]

class TriageDecision(BaseModel):
    claim_id: str
    decision: Literal["APPROVE", "DENY", "HUMAN_REVIEW"]
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    primary_reason: str
    policy_clauses_cited: List[str]

class OverrideRequest(BaseModel):
    decision: str  # "APPROVE" | "DENY" | "HUMAN_REVIEW"
    justification: str
