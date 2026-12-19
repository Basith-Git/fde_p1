import { X, ShieldCheck, Cpu, Terminal } from 'lucide-react';
import type { TriageClaim } from '../types/claim';

interface AgentTraceDrawerProps {
  claim: TriageClaim | null;
  onClose: () => void;
  onOpenOverride: (claim: TriageClaim) => void;
}

export function AgentTraceDrawer({ claim, onClose, onOpenOverride }: AgentTraceDrawerProps) {
  if (!claim) return null;

  return (
    <div
      role="dialog"
      aria-label="Agent Reasoning Trace"
      className="fixed inset-0 z-40 flex justify-end bg-black/40"
    >
      <div className="w-full max-w-xl bg-white h-screen max-h-screen shadow-2xl flex flex-col overflow-hidden">
        <div className="p-6 space-y-6 flex-1 min-h-0 overflow-y-auto">
          <div className="flex items-center justify-between border-b pb-4">
            <div>
              <span className="text-xs font-mono text-gray-500">{claim.policy_id}</span>
              <h2 className="text-xl font-bold text-gray-900">{claim.claim_id}</h2>
            </div>
            <button onClick={onClose} aria-label="Close drawer" className="p-2 text-gray-500 hover:text-gray-800">
              <X className="w-5 h-5" />
            </button>
          </div>

          <div className="bg-gray-50 p-4 rounded-lg border">
            <div className="flex justify-between items-center mb-2">
              <span className="text-xs font-semibold uppercase text-gray-500">AI Decision & Confidence</span>
              <span className="text-sm font-bold text-gray-900">
                {claim.decision} ({(claim.confidence_score * 100).toFixed(1)}%)
              </span>
            </div>
            <p className="text-sm text-gray-700">{claim.primary_reason}</p>
            {claim.override_reason && (
              <div className="mt-3 pt-3 border-t text-xs text-amber-800 bg-amber-50 p-2 rounded">
                <strong>Manual Override Note:</strong> {claim.override_reason}
              </div>
            )}
          </div>

          <div>
            <h3 className="text-sm font-semibold text-gray-800 flex items-center gap-2 mb-2">
              <ShieldCheck className="w-4 h-4 text-blue-600" /> Retrieved Policy Clauses
            </h3>
            <div className="flex flex-wrap gap-2">
              {(claim.policy_clauses_cited || []).map((clause, idx) => (
                <span key={idx} className="px-2.5 py-1 bg-blue-50 text-blue-800 font-mono text-xs rounded border border-blue-200">
                  {clause}
                </span>
              ))}
            </div>
          </div>

          <div>
            <h3 className="text-sm font-semibold text-gray-800 flex items-center gap-2 mb-2">
              <Cpu className="w-4 h-4 text-purple-600" /> Step-by-Step Reasoning Trace
            </h3>
            <ol className="space-y-2 border-l-2 border-purple-200 pl-4">
              {(claim.reasoning_trace || []).map((step) => (
                <li key={step.step} className="text-sm">
                  <span className="font-semibold text-gray-900">Step {step.step}: {step.action}</span>
                  {step.rationale && <p className="text-gray-600 text-xs mt-0.5">{step.rationale}</p>}
                </li>
              ))}
            </ol>
          </div>

          <div>
            <h3 className="text-sm font-semibold text-gray-800 flex items-center gap-2 mb-2">
              <Terminal className="w-4 h-4 text-gray-700" /> Raw Tool Invocation Logs
            </h3>
            <pre className="bg-gray-900 text-green-400 p-3 rounded text-xs overflow-x-auto">
              {JSON.stringify(claim.tool_logs || [], null, 2)}
            </pre>
          </div>
        </div>

        <div className="p-4 border-t bg-gray-50 flex justify-end gap-3 shrink-0">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border rounded hover:bg-gray-100"
          >
            Close
          </button>
          <button
            type="button"
            onClick={() => onOpenOverride(claim)}
            className="px-4 py-2 text-sm font-medium text-white bg-amber-600 rounded hover:bg-amber-700"
          >
            Override Decision
          </button>
        </div>
      </div>
    </div>
  );
}