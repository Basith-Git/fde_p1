// load-tests/fnol-load-test.js
import http from "k6/http";
import { check, sleep } from "k6";
import exec from "k6/execution";

const BASE_URL = __ENV.BASE_URL || "http://host.docker.internal:8000";
const GET_PATH = __ENV.GET_PATH || "/api/v1/claims";
const POST_PATH = __ENV.POST_PATH || "/api/v1/claims/ingest";
const TENANT_ID = __ENV.TENANT_ID || "TNT-100";
const POLICY_ID = __ENV.POLICY_ID || "POL-5555";
const API_KEY_HEADER = __ENV.API_KEY_HEADER || "X-API-Key";
const API_KEY = __ENV.API_KEY || "";

const INCIDENTS = [
  "Rear bumper scratch in parking lot",
  "Cracked windshield from highway gravel",
  "Minor dent on passenger side door",
  "Tail light lens broken while backing up",
  "Side mirror clipped in tight garage",
];

function getHeaderIgnoreCase(headers, targetName) {
  const lower = targetName.toLowerCase();
  const key = Object.keys(headers).find((k) => k.toLowerCase() === lower);
  return key ? headers[key] : undefined;
}

function buildHeaders(includeJson = false) {
  const headers = {};
  if (includeJson) {
    headers["Content-Type"] = "application/json";
  }
  if (API_KEY) {
    headers[API_KEY_HEADER] = API_KEY;
  }
  return headers;
}

export const options = {
  scenarios: {
    // 1. Safe read-path load (drives API Request Rate with zero LLM calls)
    read_load: {
      executor: "ramping-vus",
      exec: "runReadCheck",
      startVUs: 0,
      stages: [
        { duration: "10s", target: 5 },
        { duration: "20s", target: 5 },
        { duration: "10s", target: 0 },
      ],
      gracefulRampDown: "5s",
    },
    // 2. Small controlled write burst (spikes Floci SQS Queue Depth safely)
    claim_burst: {
      executor: "shared-iterations",
      exec: "submitClaim",
      vus: 3,
      iterations: 10,
      maxDuration: "30s",
      startTime: "5s",
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.01"],
    "http_req_duration{scenario:read_load}": ["p(95)<500"],
    "http_req_duration{scenario:claim_burst}": ["p(95)<1500"],
    checks: ["rate>0.95"],
  },
};

export function runReadCheck() {
  const res = http.get(`${BASE_URL}${GET_PATH}`, {
    headers: buildHeaders(false),
  });
  check(res, {
    "GET status is 200": (r) => r.status === 200,
  });
  sleep(0.5);
}

export function submitClaim() {
  const iter = exec.scenario.iterationInTest;
  const payload = JSON.stringify({
    claim_id: `K6-CLM-${iter + 1}-${Date.now()}`,
    tenant_id: TENANT_ID,
    policy_id: POLICY_ID,
    claim_amount: 500 + ((iter % 5) + 1) * 150,
    incident_description: INCIDENTS[iter % INCIDENTS.length],
  });

  // Intentionally omit X-Claim-ID so FastAPI middleware generates it automatically
  const res = http.post(`${BASE_URL}${POST_PATH}`, payload, {
    headers: buildHeaders(true),
  });

  check(res, {
    "POST status is 200 or 202": (r) => r.status === 200 || r.status === 202,
    "X-Claim-ID header auto-generated": (r) =>
      Boolean(getHeaderIgnoreCase(r.headers, "x-claim-id")),
  });

  sleep(0.5);
}