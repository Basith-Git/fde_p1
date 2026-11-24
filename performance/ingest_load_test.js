import http from 'k6/http';
import { check, sleep } from 'k6';

// Simulate 50 concurrent adjusters/systems submitting claims for 30 seconds
export const options = {
  vus: 50,
  duration: '30s',
  thresholds: {
    // 99% of ingestion requests MUST complete in under 50ms
    http_req_duration: ['p(99)<50'], 
    // 100% success rate required
    http_req_failed: ['rate==0.0'],
  },
};

export default function () {
  const payload = JSON.stringify({
    claim_id: `CLM-PERF-${Math.floor(Math.random() * 100000)}`,
    tenant_id: 'TNT-100',
    policy_id: 'POL-5555',
    claim_amount: Math.random() * 2000,
    incident_description: 'Automated load test incident description.'
  });

  const params = {
    headers: { 'Content-Type': 'application/json' },
  };

  const res = http.post('http://localhost:8000/api/v1/claims/ingest', payload, params);

  check(res, {
    'is status 202': (r) => r.status === 202,
  });

  sleep(0.1);
}