import { ChevronLeft, ChevronRight, Loader2 } from 'lucide-react';
import type { StatusFilter, TriageClaim, TriageDecision } from '../types/claim';

interface ClaimsTableProps {
  claims: TriageClaim[];
  statusFilter: StatusFilter;
  onFilterChange: (filter: StatusFilter) => void;
  onSelectClaim: (claim: TriageClaim) => void;
  page: number;
  pageSize: number;
  totalCount: number;
  totalPages: number;
  isFetching: boolean;
  isPlaceholderData: boolean;
  onPageChange: (nextPage: number) => void;
}

const FILTER_OPTIONS: StatusFilter[] = ['ALL', 'APPROVE', 'DENY', 'HUMAN_REVIEW'];

function getBadgeClasses(decision: TriageDecision): string {
  switch (decision) {
    case 'APPROVE':
      return 'border-emerald-200 bg-emerald-100 text-emerald-800';
    case 'DENY':
      return 'border-rose-200 bg-rose-100 text-rose-800';
    case 'HUMAN_REVIEW':
      return 'border-amber-200 bg-amber-100 text-amber-800';
  }
}

function formatConfidence(score: number | null | undefined): string {
  if (score === null || score === undefined || !Number.isFinite(score)) {
    return '—';
  }
  const pct = score <= 1 ? score * 100 : score;
  return `${pct.toFixed(1)}%`;
}

function formatTimestamp(raw: string): string {
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) return raw;
  return parsed.toLocaleString();
}

export function ClaimsTable({
  claims,
  statusFilter,
  onFilterChange,
  onSelectClaim,
  page,
  pageSize,
  totalCount,
  totalPages,
  isFetching,
  isPlaceholderData,
  onPageChange,
}: ClaimsTableProps) {
  const startRow = totalCount === 0 ? 0 : (page - 1) * pageSize + 1;
  const endRow = Math.min(page * pageSize, totalCount);

  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
        <div className="flex items-center gap-2">
          <h2 className="text-base font-semibold text-slate-900">Triage Queue</h2>
          {isFetching && (
            <Loader2 className="h-4 w-4 animate-spin text-slate-400" />
          )}
        </div>

        <div
          role="group"
          aria-label="Filter claims by decision"
          className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1"
        >
          {FILTER_OPTIONS.map((option) => {
            const active = statusFilter === option;
            return (
              <button
                key={option}
                type="button"
                aria-pressed={active}
                onClick={() => onFilterChange(option)}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                  active
                    ? 'bg-slate-900 text-white shadow-sm'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {option}
              </button>
            );
          })}
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
          <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-5 py-3">Claim ID</th>
              <th className="px-5 py-3">Policy ID</th>
              <th className="px-5 py-3">Decision</th>
              <th className="px-5 py-3">Confidence</th>
              <th className="px-5 py-3">Timestamp</th>
            </tr>
          </thead>
          <tbody
            className={`divide-y divide-slate-100 bg-white ${
              isPlaceholderData ? 'opacity-60' : ''
            }`}
          >
            {claims.length === 0 ? (
              <tr>
                <td
                  colSpan={5}
                  className="px-5 py-10 text-center text-sm text-slate-500"
                >
                  No claims found for the selected filter.
                </td>
              </tr>
            ) : (
              claims.map((claim) => (
                <tr
                  key={claim.claim_id}
                  tabIndex={0}
                  onClick={() => onSelectClaim(claim)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onSelectClaim(claim);
                    }
                  }}
                  className="cursor-pointer transition hover:bg-slate-50 focus:bg-slate-50 focus:outline-none"
                >
                  <td className="whitespace-nowrap px-5 py-3.5 font-mono text-xs font-medium text-slate-900">
                    {claim.claim_id}
                  </td>
                  <td className="whitespace-nowrap px-5 py-3.5 text-slate-600">
                    {claim.policy_id}
                  </td>
                  <td className="whitespace-nowrap px-5 py-3.5">
                    <span
                      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${getBadgeClasses(
                        claim.decision
                      )}`}
                    >
                      {claim.decision}
                    </span>
                  </td>
                  <td className="whitespace-nowrap px-5 py-3.5 text-slate-700">
                    {formatConfidence(claim.confidence_score)}
                  </td>
                  <td className="whitespace-nowrap px-5 py-3.5 text-xs text-slate-500">
                    {formatTimestamp(claim.created_at)}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50 px-5 py-3 text-xs text-slate-600">
        <span>
          Showing <strong>{startRow}</strong>–<strong>{endRow}</strong> of{' '}
          <strong>{totalCount}</strong> claims
        </span>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onPageChange(Math.max(1, page - 1))}
            disabled={page <= 1}
            className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            Previous
          </button>

          <span className="px-2 font-medium text-slate-700">
            Page {page} of {totalPages}
          </span>

          <button
            type="button"
            onClick={() => {
              if (!isPlaceholderData && page < totalPages) {
                onPageChange(page + 1);
              }
            }}
            disabled={isPlaceholderData || page >= totalPages}
            className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Next
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}