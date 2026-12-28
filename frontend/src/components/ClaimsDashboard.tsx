import { useCallback, useMemo, useState } from 'react';
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import { AlertCircle, RefreshCw, Wifi, WifiOff } from 'lucide-react';
import { useEventSource } from '../hooks/useEventSource';
import type {
  OverridePayload,
  PaginatedClaimsResponse,
  StatusFilter,
  TriageClaim,
} from '../types/claim';
import { AgentTraceDrawer } from './AgentTraceDrawer';
import { ClaimsTable } from './ClaimsTable';
import { OverrideModal } from './OverrideModal';

// const API_BASE = 'http://localhost:8000/api/v1/claims';
const API_BASE = '/api/v1/claims';
const PAGE_SIZE = 20;

type ClaimsQueryKey = readonly ['claims', number, number, StatusFilter];

async function fetchClaimsPage(
  page: number,
  pageSize: number,
  statusFilter: StatusFilter
): Promise<PaginatedClaimsResponse> {
  const params = new URLSearchParams({
    limit: String(pageSize),
    offset: String((page - 1) * pageSize),
  });

  if (statusFilter !== 'ALL') {
    params.set('status', statusFilter);
  }

  const res = await fetch(`${API_BASE}?${params.toString()}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch claims (HTTP ${res.status})`);
  }

  const rows = (await res.json()) as TriageClaim[];
  const headerTotal = res.headers.get('X-Total-Count');
  const parsedTotal = headerTotal !== null ? Number(headerTotal) : NaN;
  const totalCount = Number.isFinite(parsedTotal) ? parsedTotal : rows.length;

  return { claims: rows, totalCount };
}

export function ClaimsDashboard() {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('ALL');
  const [page, setPage] = useState(1);
  const [selectedClaim, setSelectedClaim] = useState<TriageClaim | null>(null);
  const [overrideClaim, setOverrideClaim] = useState<TriageClaim | null>(null);
  const [bannerError, setBannerError] = useState<string | null>(null);

  const queryKey: ClaimsQueryKey = ['claims', page, PAGE_SIZE, statusFilter];

  const {
    data,
    isPending,
    isError,
    error,
    isFetching,
    isPlaceholderData,
    refetch,
  } = useQuery({
    queryKey,
    queryFn: () => fetchClaimsPage(page, PAGE_SIZE, statusFilter),
    placeholderData: keepPreviousData,
  });

  const claims = data?.claims ?? [];
  const totalCount = data?.totalCount ?? 0;
  const totalPages = Math.max(1, Math.ceil(totalCount / PAGE_SIZE));

  const handleIncomingClaim = useCallback(
    (incoming: TriageClaim) => {
      const entries = queryClient.getQueriesData<PaginatedClaimsResponse>({
        queryKey: ['claims'],
      });

      for (const [key, existing] of entries) {
        if (!existing || !Array.isArray(key) || key[0] !== 'claims') continue;

        const keyPage = key[1] as number;
        const keyPageSize = key[2] as number;
        const keyStatus = key[3] as StatusFilter;

        const matchesFilter =
          keyStatus === 'ALL' || keyStatus === incoming.decision;
        if (!matchesFilter) continue;

        const alreadyPresent = existing.claims.some(
          (row) => row.claim_id === incoming.claim_id
        );

        if (alreadyPresent) {
          queryClient.setQueryData<PaginatedClaimsResponse>(key, {
            ...existing,
            claims: existing.claims.map((row) =>
              row.claim_id === incoming.claim_id ? incoming : row
            ),
          });
        } else {
          const nextClaims =
            keyPage === 1
              ? [incoming, ...existing.claims].slice(0, keyPageSize)
              : existing.claims;
          queryClient.setQueryData<PaginatedClaimsResponse>(key, {
            claims: nextClaims,
            totalCount: existing.totalCount + 1,
          });
        }
      }
    },
    [queryClient]
  );

  const { isConnected } = useEventSource(`${API_BASE}/stream`, handleIncomingClaim);

  const overrideMutation = useMutation({
    mutationFn: async ({
      claimId,
      decision,
      justification,
    }: OverridePayload): Promise<TriageClaim> => {
      const res = await fetch(
        `${API_BASE}/${encodeURIComponent(claimId)}/override`,
        {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ decision, justification }),
        }
      );

      if (!res.ok) {
        const detail = await res.text();
        throw new Error(detail || `Override failed (HTTP ${res.status})`);
      }

      return (await res.json()) as TriageClaim;
    },
    onMutate: async ({ claimId, decision, justification }) => {
      setBannerError(null);
      await queryClient.cancelQueries({ queryKey: ['claims'] });

      const previousEntries =
        queryClient.getQueriesData<PaginatedClaimsResponse>({
          queryKey: ['claims'],
        });
      const previousSelected = selectedClaim;

      for (const [key, existing] of previousEntries) {
        if (!existing || !Array.isArray(key) || key[0] !== 'claims') continue;

        const keyStatus = key[3] as StatusFilter;
        const target = existing.claims.find((row) => row.claim_id === claimId);
        if (!target) continue;

        const updatedRow: TriageClaim = {
          ...target,
          decision,
          override_reason: justification,
        };

        if (keyStatus !== 'ALL' && keyStatus !== decision) {
          queryClient.setQueryData<PaginatedClaimsResponse>(key, {
            claims: existing.claims.filter((row) => row.claim_id !== claimId),
            totalCount: Math.max(0, existing.totalCount - 1),
          });
        } else {
          queryClient.setQueryData<PaginatedClaimsResponse>(key, {
            ...existing,
            claims: existing.claims.map((row) =>
              row.claim_id === claimId ? updatedRow : row
            ),
          });
        }
      }

      if (selectedClaim?.claim_id === claimId) {
        setSelectedClaim({
          ...selectedClaim,
          decision,
          override_reason: justification,
        });
      }

      return { previousEntries, previousSelected };
    },
    onError: (err, _variables, context) => {
      if (context) {
        for (const [key, snapshot] of context.previousEntries) {
          queryClient.setQueryData(key, snapshot);
        }
        setSelectedClaim(context.previousSelected);
      }
      setBannerError(
        err instanceof Error ? err.message : 'Failed to override claim decision.'
      );
    },
    onSuccess: (updated) => {
      setOverrideClaim(null);
      setSelectedClaim((current) =>
        current?.claim_id === updated.claim_id ? updated : current
      );
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ['claims'] });
    },
  });

  const handleFilterChange = (nextFilter: StatusFilter) => {
    setStatusFilter(nextFilter);
    setPage(1);
  };

  const kpis = useMemo(() => {
    const pageCount = claims.length;
    const approvedCount = claims.filter((c) => c.decision === 'APPROVE').length;
    const escalatedCount = claims.filter(
      (c) => c.decision === 'HUMAN_REVIEW'
    ).length;
    const approvedPct =
      pageCount > 0 ? ((approvedCount / pageCount) * 100).toFixed(1) : '0.0';

    return { approvedPct, escalatedCount };
  }, [claims]);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
        <header className="mb-6 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              FNOL Adjuster Command Center
            </h1>
            <p className="mt-1 text-sm text-slate-500">
              Real-time AI claim triage queue with human-in-the-loop override controls
            </p>
          </div>

          <div className="flex items-center gap-3">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${
                isConnected
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                  : 'border-amber-200 bg-amber-50 text-amber-700'
              }`}
            >
              {isConnected ? (
                <Wifi className="h-3.5 w-3.5" />
              ) : (
                <WifiOff className="h-3.5 w-3.5" />
              )}
              {isConnected ? 'SSE Stream Connected' : 'Connecting Stream...'}
            </span>

            <button
              type="button"
              onClick={() => void refetch()}
              disabled={isFetching}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${isFetching ? 'animate-spin' : ''}`}
              />
              Refresh
            </button>
          </div>
        </header>

        <section className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Total FNOLs
            </p>
            <p
              data-testid="metric-total"
              className="mt-2 text-3xl font-bold text-slate-900"
            >
              {totalCount}
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Auto-Approved % (Page)
            </p>
            <p
              data-testid="metric-approved-pct"
              className="mt-2 text-3xl font-bold text-emerald-600"
            >
              {kpis.approvedPct}%
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Escalated Count (Page)
            </p>
            <p
              data-testid="metric-escalated"
              className="mt-2 text-3xl font-bold text-amber-600"
            >
              {kpis.escalatedCount}
            </p>
          </div>
        </section>

        {bannerError && (
          <div
            role="alert"
            className="mb-4 flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
          >
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{bannerError}</span>
          </div>
        )}

        {isError ? (
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
            {error instanceof Error ? error.message : 'Unable to load claims.'}
          </div>
        ) : isPending ? (
          <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500 shadow-sm">
            Loading triage queue...
          </div>
        ) : (
          <ClaimsTable
            claims={claims}
            statusFilter={statusFilter}
            onFilterChange={handleFilterChange}
            onSelectClaim={setSelectedClaim}
            page={page}
            pageSize={PAGE_SIZE}
            totalCount={totalCount}
            totalPages={totalPages}
            isFetching={isFetching}
            isPlaceholderData={isPlaceholderData}
            onPageChange={setPage}
          />
        )}

        <AgentTraceDrawer
          claim={selectedClaim}
          onClose={() => setSelectedClaim(null)}
          onOverrideClick={(claim) => setOverrideClaim(claim)}
        />

        <OverrideModal
          claim={overrideClaim}
          isSubmitting={overrideMutation.isPending}
          onClose={() => setOverrideClaim(null)}
          onSubmit={(decision, justification) => {
            if (!overrideClaim) return;
            overrideMutation.mutate({
              claimId: overrideClaim.claim_id,
              decision,
              justification,
            });
          }}
        />
      </div>
    </div>
  );
}