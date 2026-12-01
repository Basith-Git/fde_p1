import type { TriageClaim, DecisionType } from '../types/claim';

interface ClaimsTableProps {
  claims: TriageClaim[];
  statusFilter: DecisionType | 'ALL';
  onFilterChange: (filter: DecisionType | 'ALL') => void;
  onSelectClaim: (claim: TriageClaim) => void;
}

const BADGE_STYLES: Record<DecisionType, string> = {
  APPROVE: 'bg-green-100 text-green-800 border-green-300',
  DENY: 'bg-red-100 text-red-800 border-red-300',
  HUMAN_REVIEW: 'bg-amber-100 text-amber-800 border-amber-300',
};

export function ClaimsTable({
  claims,
  statusFilter,
  onFilterChange,
  onSelectClaim,
}: ClaimsTableProps) {
  const filtered =
    statusFilter === 'ALL' ? claims : claims.filter((c) => c.decision === statusFilter);

  return (
    <div className="bg-white rounded-lg shadow border border-gray-200">
      <div className="p-4 border-b border-gray-200 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-gray-800">Triage Queue</h2>
        <div className="flex gap-2">
          {(['ALL', 'APPROVE', 'DENY', 'HUMAN_REVIEW'] as const).map((status) => (
            <button
              key={status}
              onClick={() => onFilterChange(status)}
              className={`px-3 py-1 rounded text-xs font-medium border transition-colors ${
                statusFilter === status
                  ? 'bg-gray-900 text-white border-gray-900'
                  : 'bg-white text-gray-600 border-gray-300 hover:bg-gray-50'
              }`}
            >
              {status}
            </button>
          ))}
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-gray-200">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Claim ID</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Policy ID</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Status</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Confidence</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Timestamp</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200 bg-white">
            {filtered.map((claim) => (
              <tr
                key={claim.id}
                onClick={() => onSelectClaim(claim)}
                className="hover:bg-blue-50/50 cursor-pointer transition-colors"
              >
                <td className="px-6 py-4 whitespace-nowrap font-mono text-sm font-medium text-gray-900">
                  {claim.claim_id}
                </td>
                <td className="px-6 py-4 whitespace-nowrap font-mono text-sm text-gray-600">
                  {claim.policy_id}
                </td>
                <td className="px-6 py-4 whitespace-nowrap">
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
                      BADGE_STYLES[claim.decision]
                    }`}
                  >
                    {claim.decision}
                  </span>
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-700">
                  {(claim.confidence_score * 100).toFixed(1)}%
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                  {new Date(claim.created_at).toLocaleString()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {filtered.length === 0 && (
          <div className="p-8 text-center text-gray-500 text-sm">No claims match the selected filter.</div>
        )}
      </div>
    </div>
  );
}