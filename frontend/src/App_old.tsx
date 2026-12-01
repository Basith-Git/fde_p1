import { useEffect, useState } from 'react';
import { createClient } from '@supabase/supabase-js';
import { ShieldAlert, CheckCircle, AlertTriangle, Clock } from 'lucide-react';

// Initialize Supabase Client
const supabase = createClient(
  import.meta.env.VITE_SUPABASE_URL,
  import.meta.env.VITE_SUPABASE_ANON_KEY
);

interface TriageLog {
  id: string;
  claim_id: string;
  decision: string;
  primary_reason: string;
  confidence_score: number;
  created_at: string;
}

export default function App() {
  const [logs, setLogs] = useState<TriageLog[]>([]);
  const [live, setLive] = useState(false);

  useEffect(() => {
    // 1. Fetch initial historical data
    const fetchLogs = async () => {
      const { data, error } = await supabase
        .from('triage_logs')
        .select('*')
        .order('created_at', { ascending: false });
      if (error) console.error('Fetch triage_logs failed:', error);
      if (data) setLogs(data);
    };
    fetchLogs();

    // 2. Subscribe to Real-time Inserts from the Python Worker
    const subscription = supabase
      .channel('schema-db-changes')
      .on(
        'postgres_changes',
        { event: 'INSERT', schema: 'public', table: 'triage_logs' },
        (payload) => {
          console.log('New AI Decision Received!', payload.new);
          setLogs((current) => [payload.new as TriageLog, ...current]);
        }
      )
      .subscribe((status, err) => {
        console.log('Realtime status:', status, err ?? '');
        setLive(status === 'SUBSCRIBED');
      });

    return () => {
      supabase.removeChannel(subscription);
    };
  }, []);

  const getStatusIcon = (decision: string) => {
    switch (decision) {
      case 'APPROVE': return <CheckCircle className="text-green-500" />;
      case 'DENY': return <ShieldAlert className="text-red-500" />;
      default: return <AlertTriangle className="text-amber-500" />;
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 p-8">
      <div className="max-w-6xl mx-auto">
        <div className="flex items-center justify-between mb-8">
          <h1 className="text-3xl font-bold text-gray-900">FNOL Command Center</h1>
          <div className="flex items-center text-sm text-gray-500">
            <Clock className="w-4 h-4 mr-2" /> {live ? 'Live Updates Active' : 'Connecting…'}
          </div>
        </div>

        <div className="bg-white rounded-lg shadow overflow-hidden">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Status</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Claim ID</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">AI Reasoning</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Confidence</th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              {logs.map((log) => (
                <tr key={log.id} className="hover:bg-gray-50 transition-colors">
                  <td className="px-6 py-4 whitespace-nowrap flex items-center gap-2 font-medium">
                    {getStatusIcon(log.decision)}
                    {log.decision}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900 font-mono">
                    {log.claim_id}
                  </td>
                  <td className="px-6 py-4 text-sm text-gray-600 max-w-md truncate">
                    {log.primary_reason}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                    {(log.confidence_score * 100).toFixed(1)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {logs.length === 0 && (
            <div className="p-8 text-center text-gray-500">No claims processed yet. Waiting for payloads...</div>
          )}
        </div>
      </div>
    </div>
  );
}