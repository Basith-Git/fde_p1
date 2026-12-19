import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Radio } from 'lucide-react';
import { type DecisionType, type TriageClaim } from '../types/claim';
import { useEventSource } from '../hooks/useEventSource';
import { ClaimsTable } from './ClaimsTable';
import { AgentTraceDrawer } from './AgentTraceDrawer';
import { OverrideModal } from './OverrideModal';

const API_BASE = 'http://localhost:8000/api/v1/claims';
const API_KEY = import.meta.env.VITE_API_KEY || 'fde-dev-secret-key-123';

export function ClaimsDashboard() {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState<DecisionType | 'ALL'>('ALL');
  const [selectedClaim, setSelectedClaim] = useState<TriageClaim | null>(null);
  const [overrideTarget, setOverrideTarget] = useState<TriageClaim | null>(null);

  const { connected } = useEventSource(`${API_BASE}/stream`);

  const { data: claims = [], isLoading } = useQuery<TriageClaim[]>({
    queryKey: ['claims'],
    queryFn: async () => {
      const res = await fetch(API_BASE);
      if (!res.ok) throw new Error('Failed to load claims');
      return res.json();
    },
    refetchOnWindowFocus: true,
  });

  // Optimistic update mutation for adjuster manual overrides
  const overrideMutation = useMutation({
    mutationFn: async ({
      claimId,
      decision,
      justification,
    }: {
      claimId: string;
      decision: DecisionType;
      justification: string;
    }) => {
      const res = await fetch(`${API_BASE}/${claimId}/override`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          'X-API-Key': API_KEY,
          'X-Claim-ID': claimId,
        },
        body: JSON.stringify({ decision, justification }),
      });
      if (!res.ok) throw new Error('Override failed');
      return res.json();
    },
    onMutate: async ({ claimId, decision, justification }) => {
      await queryClient.cancelQueries({ queryKey: ['claims'] });
      const previous = queryClient.getQueryData<TriageClaim[]>(['claims']);
      queryClient.setQueryData<TriageClaim[]>(['claims'], (old = []) =>
        old.map((c) =>
          c.claim_id === claimId ? { ...c, decision, override_reason: justification } : c
        )
      );
      return { previous };
    },
    onError: (_err, _vars, context) => {
      if (context?.previous) {
        queryClient.setQueryData(['claims'], context.previous);
      }
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['claims'] });
    },
  });

  const totalFnols = claims.length;
  const approvedCount = claims.filter((c) => c.decision === 'APPROVE').length;
  const escalatedCount = claims.filter((c) => c.decision === 'HUMAN_REVIEW').length;
  const autoApprovedPct = totalFnols > 0 ? ((approvedCount / totalFnols) * 100).toFixed(1) : '0.0';

  return (
    <div className="min-h-screen bg-gray-50 p-8">
      <div className="max-w-6xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-3xl font-bold text-gray-900">FNOL Adjuster Command Center</h1>
          <span
            className={`inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-medium ${
              connected ? 'bg-green-100 text-green-800' : 'bg-gray-200 text-gray-600'
            }`}
          >
            <Radio className="w-3.5 h-3.5" />
            {connected ? 'SSE Stream Connected' : 'Connecting Stream...'}
          </span>
        </div>

        {/* Real-Time Metric Counters */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="bg-white p-5 rounded-lg shadow border border-gray-200">
            <p className="text-xs font-medium text-gray-500 uppercase">Total FNOLs</p>
            <p data-testid="metric-total" className="text-3xl font-bold text-gray-900 mt-1">
              {totalFnols}
            </p>
          </div>
          <div className="bg-white p-5 rounded-lg shadow border border-gray-200">
            <p className="text-xs font-medium text-gray-500 uppercase">Auto-Approved %</p>
            <p data-testid="metric-approved-pct" className="text-3xl font-bold text-green-600 mt-1">
              {autoApprovedPct}%
            </p>
          </div>
          <div className="bg-white p-5 rounded-lg shadow border border-gray-200">
            <p className="text-xs font-medium text-gray-500 uppercase">Escalated Count</p>
            <p data-testid="metric-escalated" className="text-3xl font-bold text-amber-600 mt-1">
              {escalatedCount}
            </p>
          </div>
        </div>

        {isLoading ? (
          <div className="p-8 text-center text-gray-500">Loading triage queue...</div>
        ) : (
          <ClaimsTable
            claims={claims}
            statusFilter={statusFilter}
            onFilterChange={setStatusFilter}
            onSelectClaim={setSelectedClaim}
          />
        )}

        <AgentTraceDrawer
          claim={selectedClaim}
          onClose={() => setSelectedClaim(null)}
          onOpenOverride={(claim) => {
            setSelectedClaim(null);
            setOverrideTarget(claim);
          }}
        />

        <OverrideModal
          claim={overrideTarget}
          onClose={() => setOverrideTarget(null)}
          onSubmitOverride={(claimId, decision, justification) =>
            overrideMutation.mutate({ claimId, decision, justification })
          }
        />
      </div>
    </div>
  );
}