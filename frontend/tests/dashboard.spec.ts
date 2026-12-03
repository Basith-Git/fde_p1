import { test, expect } from '@playwright/test';

const FIXTURE_CLAIMS = [
  {
    id: 'uuid-1',
    claim_id: 'CLM-1001',
    policy_id: 'POL-5555',
    decision: 'APPROVE',
    primary_reason: 'Covered under WATER_DAMAGE_COVERED.',
    confidence_score: 0.96,
    policy_clauses_cited: ['WATER_DAMAGE_COVERED'],
    reasoning_trace: [{ step: 1, action: 'Policy Check', rationale: 'Within $5,000 limit.' }],
    tool_logs: [{ tool: 'match_policies', status: 'OK' }],
    created_at: '2026-12-01T06:00:00Z',
  },
  {
    id: 'uuid-2',
    claim_id: 'CLM-1002',
    policy_id: 'POL-5555',
    decision: 'HUMAN_REVIEW',
    primary_reason: 'Ambiguous structural cause.',
    confidence_score: 0.62,
    policy_clauses_cited: ['WIND_DAMAGE_COVERED'],
    reasoning_trace: [{ step: 1, action: 'Escalation', rationale: 'Low confidence score.' }],
    tool_logs: [{ tool: 'match_policies', status: 'OK' }],
    created_at: '2026-12-01T06:05:00Z',
  },
];

test.describe('FNOL Adjuster Command Center', () => {
  test.beforeEach(async ({ page }) => {
    // 1. Intercept SSE stream cleanly
    await page.route('**/api/v1/claims/stream', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        body: '',
      });
    });

    // 2. Intercept TanStack Query initial fetch & override PATCH
    await page.route('**/api/v1/claims', async (route) => {
      await route.fulfill({ json: FIXTURE_CLAIMS });
    });

    await page.route('**/api/v1/claims/*/override', async (route) => {
      const body = route.request().postDataJSON();
      await route.fulfill({
        json: { ...FIXTURE_CLAIMS[1], decision: body.decision, override_reason: body.justification },
      });
    });
  });

  test('renders KPI metrics, trace drawer, and handles scoped override dialogs', async ({ page }) => {
    await page.goto('http://localhost:5173');

    // Verify top-level KPI counters
    await expect(page.getByTestId('metric-total')).toHaveText('2');
    await expect(page.getByTestId('metric-approved-pct')).toHaveText('50.0%');
    await expect(page.getByTestId('metric-escalated')).toHaveText('1');

    // Open AgentTraceDrawer for escalated claim
    await page.getByRole('row', { name: /CLM-1002/ }).click();
    const drawer = page.getByRole('dialog', { name: 'Agent Reasoning Trace' });
    await expect(drawer).toBeVisible();
    await expect(drawer.getByText('WIND_DAMAGE_COVERED')).toBeVisible();

    // Open OverrideModal
    await drawer.getByRole('button', { name: 'Override Decision' }).click();
    const modal = page.getByRole('dialog', { name: /Manual Override: CLM-1002/i });
    await expect(modal).toBeVisible();

    // Enter unsaved justification and test scoped native confirm dismissal
    await modal.getByLabel('Justification Note (Required)').fill('Drafting note...');
    page.once('dialog', async (dialog) => {
      expect(dialog.message()).toContain('Discard unsaved override justification?');
      await dialog.dismiss(); // Keep modal open
    });
    await modal.getByRole('button', { name: 'Cancel' }).click();
    await expect(modal).toBeVisible();

    // Submit valid override and verify optimistic UI update
    await modal.getByLabel('Final Adjuster Decision').selectOption('DENY');
    await modal.getByLabel('Justification Note (Required)').fill('Excluded pre-existing foundation crack.');
    await modal.getByRole('button', { name: 'Confirm Override' }).click();

    await expect(modal).toBeHidden();
    await expect(page.getByTestId('metric-escalated')).toHaveText('0');
  });
});