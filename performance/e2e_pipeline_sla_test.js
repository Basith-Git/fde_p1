import http from 'k6/http';
import { check, sleep } from 'k6';
import { Trend, Rate } from 'k6/metrics';

// Custom metrics to track async worker performance
const e2eTriageDuration = new Trend('e2e_triage_duration_ms');
const triageCompletionRate = new Rate('triage_completion_rate');

const API_BASE = 'http://localhost:8000';
const API_KEY = __ENV.API_KEY || 'fde-dev-secret-key-123';
const SUPABASE_URL = __ENV.SUPABASE_URL;
const SUPABASE_KEY = __ENV.SUPABASE_KEY;

export const options = {
  // Controlled concurrency calibrated for local Ollama LLM inference
  scenarios: {
    async_pipeline_burst: {
      executor: 'per-vu-iterations',
      vus: 3,
      iterations: 4, // 12 total claims processed end-to-end
      maxDuration: '5m',
    },
  },
  thresholds: {
    triage_completion_rate: ['rate==1.0'],     // 100% of claims must reach Supabase
    e2e_triage_duration_ms: ['p(95)<25000'],   // 95% triaged within 25s (local LLM bound)
  },
};

export default function () {
  const claimId = `CLM-SLA-${__VU}-${__ITER}-${Date.now()}`;
  const startTime = Date.now();

  // 1. Ingest claim into FastAPI -> SQS
  const ingestRes = http.post(
    `${API_BASE}/api/v1/claims/ingest`,
    JSON.stringify({
      claim_id: claimId,
      tenant_id: 'TNT-100',
      policy_id: 'POL-5555',
      claim_amount: 1250.0,
      incident_description: 'Burst pipe caused water damage to kitchen flooring.',
    }),
    {
      headers: {
        'Content-Type': 'application/json',
        'X-API-Key': API_KEY,
      },
    }
  );

  check(ingestRes, { 'ingested 202': (r) => r.status === 202 });

  // 2. Poll Supabase triage_logs until worker persists the AI decision
  let completed = false;
  const maxWaitMs = 45000;

  while (Date.now() - startTime < maxWaitMs) {
    const dbRes = http.get(
      `${SUPABASE_URL}/rest/v1/triage_logs?claim_id=eq.${claimId}&select=claim_id,decision`,
      {
        headers: {
          apikey: SUPABASE_KEY,
          Authorization: `Bearer ${SUPABASE_KEY}`,
        },
      }
    );

    if (dbRes.status === 200) {
      const rows = dbRes.json();
      if (rows && rows.length > 0) {
        completed = true;
        e2eTriageDuration.add(Date.now() - startTime);
        break;
      }
    }
    sleep(1);
  }

  triageCompletionRate.add(completed);
  check(completed, { 'claim persisted in triage_logs': (c) => c === true });
}