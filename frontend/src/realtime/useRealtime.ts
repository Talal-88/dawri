import { useEffect, useRef, useState } from 'react';

import { type ConnectionState, type RealtimeMessage, RealtimeSocket, websocketUrl } from './socket';

/**
 * Keep a WebSocket open while the component is mounted. Pass `null` as the path to stay
 * disconnected (for example before the ticket token is known).
 */
export function useRealtime(
  path: string | null,
  onMessage: (message: RealtimeMessage) => void,
): ConnectionState {
  const [state, setState] = useState<ConnectionState>('closed');
  const handler = useRef(onMessage);

  useEffect(() => {
    handler.current = onMessage;
  }, [onMessage]);

  useEffect(() => {
    if (path === null) return undefined;
    const socket = new RealtimeSocket(websocketUrl(path), {
      onMessage: (message) => handler.current(message),
      onStateChange: setState,
    });
    socket.start();
    return () => socket.stop();
  }, [path]);

  return state;
}
