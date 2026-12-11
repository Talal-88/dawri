import { useEffect, useState } from 'react';
import { getHealth } from '../api/health';

export type BackendStatus =
  { state: 'loading' } | { state: 'online'; version: string } | { state: 'offline' };

export function useBackendStatus(): BackendStatus {
  const [status, setStatus] = useState<BackendStatus>({ state: 'loading' });

  useEffect(() => {
    const controller = new AbortController();
    getHealth(controller.signal)
      .then((health) => setStatus({ state: 'online', version: health.version }))
      .catch((error: unknown) => {
        if (!(error instanceof DOMException && error.name === 'AbortError')) {
          setStatus({ state: 'offline' });
        }
      });
    return () => controller.abort();
  }, []);

  return status;
}
