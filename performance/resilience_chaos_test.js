import http from 'k6/http';
import { check, sleep } from 'k6';

const API_BASE = 'http://localhost:8000';
const WIREMOCK_ADMIN = 'http://localhost:8080/__admin'; // Adjust port if your WireMock differs
const VALID_API_KEY = __ENV.API_KEY || 'fde-dev-secret-key-123';

export const options = {
  scenarios: {
    // 1. Hostile / Invalid Traffic Flood
    security_and_schema_flood: {
      executor: 'constant-vus',
      vus: 20,
      duration: '20s',
      exec: 'testSecurityAndValidation',
    },
    // 2. Valid Traffic During WireMock Degradation
    degraded_downstream_traffic: {
      executor: 'constant-vus',
      vus: 10,
      duration: '20s',
      exec: 'testDegradedIngestion',
    },
  },
  thresholds: {
    // Even under chaos + invalid traffic, gateway latency must stay ultra-low
    'http_req_duration{scenario:degraded_downstream_traffic}': ['p(99)<60'],
    'http_req_duration{scenario:security_and_schema_flood}': ['p(99)<30'],
  },
};

// Inject WireMock latency before the test starts
export function setup() {
  http.post(
    `${WIREMOCK_ADMIN}/settings`,
    JSON.stringify({ fixedDelay: 2500 }),
    { headers: { 'Content-Type': 'application/json' } }
  );
}

export function testSecurityAndValidation() {
  // Case 1: Unauthorized request (missing/bad X-API-Key)
  const unauthRes = http.post(
    `${API_BASE}/api/v1/claims/ingest`,
    JSON.stringify({ claim_id: 'CLM-HACK' }),
    { headers: { 'Content-Type': 'application/json', 'X-API-Key': 'wrong-key' } }
  );
  check(unauthRes, { 'rejected 401': (r) => r.status === 401 });

  // Case 2: Valid key, corrupted payload schema
  const badSchemaRes = http.post(
    `${API_BASE}/api/v1/claims/ingest`,
    JSON.stringify({ claim_id: 'CLM-BAD', claim_amount: 'NOT_A_NUMBER' }),
    { headers: { 'Content-Type': 'application/json', 'X-API-Key': VALID_API_KEY } }
  );
  check(badSchemaRes, { 'rejected 422': (r) => r.status === 422 });

  sleep(0.1);
}

export function testDegradedIngestion() {
  const res = http.post(
    `${API_BASE}/api/v1/claims/ingest`,
    JSON.stringify({
      claim_id: `CLM-CHAOS-${Math.floor(Math.random() * 100000)}`,
      tenant_id: 'TNT-100',
      policy_id: 'POL-5555',
      claim_amount: 800.0,
      incident_description: 'Wind damage to roof shingles during storm.',
    }),
    { headers: { 'Content-Type': 'application/json', 'X-API-Key': VALID_API_KEY } }
  );

  check(res, { 'accepted 202 despite WireMock lag': (r) => r.status === 202 });
  sleep(0.2);
}

// Reset WireMock delay to 0ms after test completes
export function teardown() {
  http.post(
    `${WIREMOCK_ADMIN}/settings`,
    JSON.stringify({ fixedDelay: 0 }),
    { headers: { 'Content-Type': 'application/json' } }
  );
}