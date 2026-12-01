import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import type { TriageClaim } from '../types/claim';
// import { TriageClaim } from '../types/claim'; // old not working, using type import instead

export function useEventSource(url: string) {
  const [connected, setConnected] = useState(false);
  const queryClient = useQueryClient();

  useEffect(() => {
    const eventSource = new EventSource(url);

    eventSource.onopen = () => setConnected(true);
    eventSource.onerror = () => setConnected(false);

    eventSource.onmessage = (event) => {
      try {
        const incomingClaim: TriageClaim = JSON.parse(event.data);
        queryClient.setQueryData<TriageClaim[]>(['claims'], (old = []) => {
          if (old.some((c) => c.id === incomingClaim.id)) return old;
          return [incomingClaim, ...old];
        });
      } catch (err) {
        console.error('Failed to parse SSE payload:', err);
      }
    };

    return () => {
      eventSource.close();
      setConnected(false);
    };
  }, [url, queryClient]);

  return { connected };
}