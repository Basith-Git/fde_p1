export type DecisionType = 'APPROVE' | 'DENY' | 'HUMAN_REVIEW';

export interface TraceStep {
  step: number;
  action: string;
  status?: string;
  clauses?: string[];
  rationale?: string;
}

export interface TriageClaim {
  id: string;
  claim_id: string;
  policy_id: string;
  decision: DecisionType;
  primary_reason: string;
  confidence_score: number;
  policy_clauses_cited: string[];
  reasoning_trace: TraceStep[];
  tool_logs: Record<string, unknown>[];
  override_reason?: string | null;
  created_at: string;
}