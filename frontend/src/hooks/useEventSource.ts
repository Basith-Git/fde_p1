import { useEffect, useRef, useState } from 'react';
import type { TriageClaim } from '../types/claim';

interface UseEventSourceResult {
  isConnected: boolean;
}

export function useEventSource(
  url: string,
  onClaim: (claim: TriageClaim) => void
): UseEventSourceResult {
  const [isConnected, setIsConnected] = useState(false);
  const onClaimRef = useRef(onClaim);

  useEffect(() => {
    onClaimRef.current = onClaim;
  }, [onClaim]);

  useEffect(() => {
    const source = new EventSource(url);

    source.onopen = () => {
      setIsConnected(true);
    };

    source.onmessage = (event: MessageEvent<string>) => {
      try {
        const parsed = JSON.parse(event.data) as TriageClaim;
        if (parsed && typeof parsed.claim_id === 'string') {
          onClaimRef.current(parsed);
        }
      } catch {
        // Ignore malformed payloads or non-JSON keepalive frames
      }
    };

    source.onerror = () => {
      setIsConnected(false);
    };

    return () => {
      source.close();
      setIsConnected(false);
    };
  }, [url]);

  return { isConnected };
}