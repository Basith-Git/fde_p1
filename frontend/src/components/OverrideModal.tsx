import { useEffect, useState } from 'react';
import type { DecisionType, TriageClaim } from '../types/claim';

interface OverrideModalProps {
  claim: TriageClaim | null;
  onClose: () => void;
  onSubmitOverride: (claimId: string, decision: DecisionType, justification: string) => void;
}

export function OverrideModal({ claim, onClose, onSubmitOverride }: OverrideModalProps) {
  const [decision, setDecision] = useState<DecisionType>('APPROVE');
  const [justification, setJustification] = useState('');
  const [error, setError] = useState('');

  const isDirty = justification.trim().length > 0;

  useEffect(() => {
    if (claim) {
      setDecision(claim.decision);
      setJustification('');
      setError('');
    }
  }, [claim]);

  // Guard against accidental tab close when justification has unsaved edits
  useEffect(() => {
    if (!claim || !isDirty) return;
    const handleBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => window.removeEventListener('beforeunload', handleBeforeUnload);
  }, [claim, isDirty]);

  if (!claim) return null;

  const handleAttemptClose = () => {
    if (isDirty && !window.confirm('Discard unsaved override justification?')) {
      return;
    }
    onClose();
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (justification.trim().length < 5) {
      setError('Mandatory justification note (at least 5 characters) is required.');
      return;
    }
    onSubmitOverride(claim.claim_id, decision, justification.trim());
    onClose();
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="override-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <form onSubmit={handleSubmit} className="bg-white rounded-lg shadow-xl max-w-md w-full p-6 space-y-4">
        <h2 id="override-modal-title" className="text-lg font-bold text-gray-900">
          Manual Override: {claim.claim_id}
        </h2>

        <div>
          <label htmlFor="override-decision" className="block text-sm font-medium text-gray-700 mb-1">
            Final Adjuster Decision
          </label>
          <select
            id="override-decision"
            value={decision}
            onChange={(e) => setDecision(e.target.value as DecisionType)}
            className="w-full border border-gray-300 rounded-md p-2 text-sm"
          >
            <option value="APPROVE">APPROVE</option>
            <option value="DENY">DENY</option>
            <option value="HUMAN_REVIEW">HUMAN_REVIEW</option>
          </select>
        </div>

        <div>
          <label htmlFor="override-justification" className="block text-sm font-medium text-gray-700 mb-1">
            Justification Note (Required)
          </label>
          <textarea
            id="override-justification"
            rows={3}
            value={justification}
            onChange={(e) => setJustification(e.target.value)}
            placeholder="Document policy exception or adjuster findings..."
            className="w-full border border-gray-300 rounded-md p-2 text-sm"
          />
          {error && <p className="text-xs text-red-600 mt-1">{error}</p>}
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={handleAttemptClose}
            className="px-4 py-2 text-sm text-gray-700 border rounded hover:bg-gray-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded hover:bg-blue-700"
          >
            Confirm Override
          </button>
        </div>
      </form>
    </div>
  );
}