import { test, expect } from '@playwright/test';

const UI_URL = process.env.E2E_UI_URL ?? 'http://localhost:5173';
const API_URL = process.env.E2E_API_URL ?? 'http://localhost:8000';
const API_KEY = process.env.FNOL_API_KEY ?? 'fde-dev-secret-key-123';

test.describe('FNOL Live Full-Stack E2E', () => {
  test('ingests claim via API, streams via SSE, overrides, and persists across reload', async ({
    page,
    request,
  }) => {
    // Live worker uses local Ollama embeddings + Gemini + remote Supabase
    test.setTimeout(90_000);

    const claimId = `PW-E2E-${Date.now()}`;
    const justification = `Playwright live E2E override check (${claimId})`;

    // 1. Load live dashboard & verify header, KPIs, and SSE connection
    await page.goto(UI_URL);

    await expect(page.getByText('FNOL Adjuster Command Center')).toBeVisible();
    await expect(page.getByTestId('metric-total')).toBeVisible();
    await expect(page.getByTestId('metric-approved-pct')).toBeVisible();
    await expect(page.getByTestId('metric-escalated')).toBeVisible();
    await expect(page.getByText('SSE Stream Connected')).toBeVisible({ timeout: 15_000 });

    // 2. Submit a real claim to the live FastAPI ingest endpoint (no mocks)
    const ingestRes = await request.post(`${API_URL}/api/v1/claims/ingest`, {
      headers: {
        'Content-Type': 'application/json',
        'X-API-Key': API_KEY,
      },
      data: {
        claim_id: claimId,
        tenant_id: 'TNT-100',
        policy_id: 'POL-5555',
        claim_amount: 1250.0,
        incident_description:
          'Rear bumper scratch in parking lot during Playwright live E2E verification.',
      },
    });

    expect(
      ingestRes.ok(),
      `Ingest failed with status ${ingestRes.status()}: ${await ingestRes.text()}`
    ).toBeTruthy();

    const activeClaimId = ingestRes.headers()['x-claim-id'] || claimId;

    // 3. Assert the triaged claim arrives automatically over SSE (no page.reload!)
    const claimRow = page.getByRole('row').filter({ hasText: activeClaimId });
    await expect(claimRow).toBeVisible({ timeout: 45_000 });
    await expect(claimRow).toContainText('DENY');

    // 4. Open AgentTraceDrawer and launch OverrideModal
    await claimRow.click();

    const overrideTrigger = page.getByRole('button', { name: 'Override Decision' });
    await expect(overrideTrigger).toBeVisible();
    await overrideTrigger.click();

    const dialog = page.getByRole('dialog');
    await expect(dialog).toBeVisible();

    await dialog.getByLabel(/Final Adjuster Decision/i).selectOption('APPROVE');
    await dialog.getByLabel(/Justification Note \(Required\)/i).fill(justification);

    // Watch the live PATCH response before submitting
    const patchPromise = page.waitForResponse(
      (res) =>
        res.url().includes(`/api/v1/claims/${activeClaimId}/override`) &&
        res.request().method() === 'PATCH'
    );

    await dialog.getByRole('button', { name: /Confirm|Save|Submit|Apply/i }).click();

    const patchRes = await patchPromise;
    expect(
      patchRes.ok(),
      `Override PATCH failed with status ${patchRes.status()}: ${await patchRes.text()}`
    ).toBeTruthy();

    await expect(dialog).toBeHidden({ timeout: 10_000 });

    // Close drawer if it stays open after override
    const closeDrawerBtn = page.getByRole('button', { name: 'Close' });
    if (await closeDrawerBtn.isVisible()) {
      await closeDrawerBtn.click();
    }

    // 5. Verify status filter tabs reflect the overridden decision
    await page.getByRole('button', { name: 'APPROVE', exact: true }).click();
    await expect(claimRow).toBeVisible();

    await page.getByRole('button', { name: 'DENY', exact: true }).click();
    await expect(claimRow).toBeHidden();

    await page.getByRole('button', { name: 'ALL', exact: true }).click();
    await expect(claimRow).toBeVisible();

    // 6. Full reload: proves Supabase persistence AND immediate 2s TTL cache invalidation
    await page.reload();
    await expect(page.getByText('SSE Stream Connected')).toBeVisible({ timeout: 15_000 });

    const reloadedRow = page.getByRole('row').filter({ hasText: activeClaimId });
    await expect(reloadedRow).toBeVisible({ timeout: 15_000 });
    await expect(reloadedRow).toContainText('APPROVE');
  });
});