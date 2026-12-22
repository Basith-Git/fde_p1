import { useEffect } from 'react';
import { FileText, ShieldAlert, Wrench, X } from 'lucide-react';
import type { TriageClaim } from '../types/claim';

interface AgentTraceDrawerProps {
  claim: TriageClaim | null;
  onClose: () => void;
  onOverrideClick: (claim: TriageClaim) => void;
}

function formatTraceContent(value: unknown): string {
  if (value === null || value === undefined || value === '') {
    return 'No records available.';
  }
  if (typeof value === 'string') return value;
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function normalizeClauses(value: string[] | string | null | undefined): string[] {
  if (!value) return [];
  if (Array.isArray(value)) return value.map(String);
  return [value];
}

export function AgentTraceDrawer({
  claim,
  onClose,
  onOverrideClick,
}: AgentTraceDrawerProps) {
  useEffect(() => {
    if (!claim) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [claim, onClose]);

  if (!claim) return null;

  const clauses = normalizeClauses(claim.policy_clauses_cited);
  const confidencePct =
    claim.confidence_score <= 1
      ? (claim.confidence_score * 100).toFixed(1)
      : claim.confidence_score.toFixed(1);

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div
        className="fixed inset-0 bg-slate-900/40"
        onClick={onClose}
        aria-hidden="true"
      />

      <aside
        role="complementary"
        aria-label="Agent Trace Details"
        className="relative z-50 flex h-full w-full max-w-lg flex-col bg-white shadow-xl"
      >
        <div className="flex items-start justify-between border-b border-slate-200 px-6 py-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Agent Trace Drawer
            </p>
            <h2 className="mt-0.5 font-mono text-base font-bold text-slate-900">
              {claim.claim_id}
            </h2>
            <p className="text-xs text-slate-500">
              Policy: {claim.policy_id} · Confidence: {confidencePct}%
            </p>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5 text-sm">
          <section>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Decision Summary
            </h3>
            <p className="mt-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-slate-800">
              {claim.primary_reason || 'No primary reason recorded.'}
            </p>
          </section>

          {claim.override_reason && (
            <section>
              <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-amber-700">
                <ShieldAlert className="h-3.5 w-3.5" />
                Manual Override Justification
              </h3>
              <p className="mt-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-900">
                {claim.override_reason}
              </p>
            </section>
          )}

          <section>
            <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
              <FileText className="h-3.5 w-3.5" />
              Policy Clauses Cited
            </h3>
            {clauses.length === 0 ? (
              <p className="mt-2 text-xs text-slate-500">No clauses cited.</p>
            ) : (
              <ul className="mt-2 space-y-1.5">
                {clauses.map((clause, idx) => (
                  <li
                    key={`${clause}-${idx}`}
                    className="rounded-md border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700"
                  >
                    {clause}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Reasoning Trace
            </h3>
            <pre className="mt-2 overflow-x-auto whitespace-pre-wrap rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
              {formatTraceContent(claim.reasoning_trace)}
            </pre>
          </section>

          <section>
            <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
              <Wrench className="h-3.5 w-3.5" />
              Tool Logs
            </h3>
            <pre className="mt-2 overflow-x-auto whitespace-pre-wrap rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
              {formatTraceContent(claim.tool_logs)}
            </pre>
          </section>
        </div>

        <div className="flex items-center justify-end gap-3 border-t border-slate-200 bg-slate-50 px-6 py-4">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
          >
            Close
          </button>
          <button
            type="button"
            onClick={() => onOverrideClick(claim)}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
          >
            Override Decision
          </button>
        </div>
      </aside>
    </div>
  );
}