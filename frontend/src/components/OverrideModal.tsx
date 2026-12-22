import { useEffect, useState, type FormEvent } from 'react';
import { AlertTriangle, X } from 'lucide-react';
import type { TriageClaim, TriageDecision } from '../types/claim';

interface OverrideModalProps {
  claim: TriageClaim | null;
  isSubmitting: boolean;
  onClose: () => void;
  onSubmit: (decision: TriageDecision, justification: string) => void;
}

export function OverrideModal({
  claim,
  isSubmitting,
  onClose,
  onSubmit,
}: OverrideModalProps) {
  const [decision, setDecision] = useState<TriageDecision>('HUMAN_REVIEW');
  const [justification, setJustification] = useState('');
  const [validationError, setValidationError] = useState<string | null>(null);
  const [showDiscardConfirm, setShowDiscardConfirm] = useState(false);

  useEffect(() => {
    if (claim) {
      setDecision(claim.decision);
      setJustification(claim.override_reason ?? '');
      setValidationError(null);
      setShowDiscardConfirm(false);
    }
  }, [claim]);

  if (!claim) return null;

  const isDirty =
    decision !== claim.decision ||
    justification.trim() !== (claim.override_reason ?? '').trim();

  const requestClose = () => {
    if (isSubmitting) return;
    if (isDirty) {
      setShowDiscardConfirm(true);
    } else {
      onClose();
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = justification.trim();
    if (!trimmed) {
      setValidationError('A justification note is required before saving.');
      return;
    }
    setValidationError(null);
    onSubmit(decision, trimmed);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div
        className="fixed inset-0 bg-slate-900/50"
        onClick={requestClose}
        aria-hidden="true"
      />

      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="override-modal-title"
        className="relative z-10 w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-2xl"
      >
        <div className="mb-4 flex items-start justify-between">
          <div>
            <h2
              id="override-modal-title"
              className="text-lg font-bold text-slate-900"
            >
              Override AI Decision
            </h2>
            <p className="mt-0.5 font-mono text-xs text-slate-500">
              {claim.claim_id}
            </p>
          </div>
          <button
            type="button"
            onClick={requestClose}
            aria-label="Close modal"
            className="rounded-md p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="override-decision"
              className="mb-1.5 block text-sm font-medium text-slate-700"
            >
              Final Adjuster Decision
            </label>
            <select
              id="override-decision"
              value={decision}
              onChange={(e) => setDecision(e.target.value as TriageDecision)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
            >
              <option value="APPROVE">APPROVE</option>
              <option value="DENY">DENY</option>
              <option value="HUMAN_REVIEW">HUMAN_REVIEW</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="override-justification"
              className="mb-1.5 block text-sm font-medium text-slate-700"
            >
              Justification Note (Required)
            </label>
            <textarea
              id="override-justification"
              rows={4}
              value={justification}
              onChange={(e) => {
                setJustification(e.target.value);
                if (validationError) setValidationError(null);
              }}
              placeholder="Document the policy evidence or adjuster rationale..."
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
            />
            {validationError && (
              <p role="alert" className="mt-1 text-xs font-medium text-rose-600">
                {validationError}
              </p>
            )}
          </div>

          {showDiscardConfirm && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              <div className="flex items-center gap-1.5 font-semibold">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                <span>You have unsaved changes. Discard them?</span>
              </div>
              <div className="mt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowDiscardConfirm(false)}
                  className="rounded-md border border-amber-300 bg-white px-2.5 py-1 font-medium text-amber-900 hover:bg-amber-100"
                >
                  Keep Editing
                </button>
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-md bg-rose-600 px-2.5 py-1 font-medium text-white hover:bg-rose-700"
                >
                  Discard Changes
                </button>
              </div>
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={requestClose}
              disabled={isSubmitting}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {isSubmitting ? 'Saving...' : 'Confirm Override'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}