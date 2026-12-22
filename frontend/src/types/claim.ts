export type TriageDecision = 'APPROVE' | 'DENY' | 'HUMAN_REVIEW';

export type StatusFilter = 'ALL' | TriageDecision;

export interface TriageClaim {
  id: string | number;
  claim_id: string;
  policy_id: string;
  decision: TriageDecision;
  primary_reason: string;
  confidence_score: number;
  policy_clauses_cited: string[] | string | null;
  reasoning_trace: unknown;
  tool_logs: unknown;
  override_reason: string | null;
  created_at: string;
  updated_at?: string | null;
}

export interface PaginatedClaimsResponse {
  claims: TriageClaim[];
  totalCount: number;
}

export interface OverridePayload {
  claimId: string;
  decision: TriageDecision;
  justification: string;
}