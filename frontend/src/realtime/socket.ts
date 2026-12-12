// WebSocket client that survives flaky mobile networks.
//
// - Reconnects with exponential backoff and jitter (1s, 2s, 4s ... up to 30s).
// - Answers the server's heartbeat ping with a pong.
// - After every reconnect asks the server for a full snapshot ("resync"), because events sent
//   while the socket was down are lost.

export interface RealtimeMessage<T = unknown> {
  type: string;
  data: T;
}

export type ConnectionState = 'connecting' | 'open' | 'reconnecting' | 'closed';

export interface RealtimeOptions {
  onMessage: (message: RealtimeMessage) => void;
  onStateChange?: (state: ConnectionState) => void;
  /** Close codes after which reconnecting cannot help (bad token, unknown ticket). */
  fatalCodes?: number[];
  /** Override for tests. */
  createSocket?: (url: string) => WebSocket;
  random?: () => number;
}

const BASE_DELAY_MS = 1000;
const MAX_DELAY_MS = 30_000;
const DEFAULT_FATAL_CODES = [4401, 4403, 4404];

export function backoffDelay(attempt: number, random: () => number = Math.random): number {
  const exponential = Math.min(MAX_DELAY_MS, BASE_DELAY_MS * 2 ** attempt);
  // Full jitter between 50% and 100% so many clients do not reconnect at the same moment.
  return Math.round(exponential * (0.5 + random() * 0.5));
}

export function websocketUrl(path: string, location: Location = window.location): string {
  const base = import.meta.env.VITE_WS_BASE as string | undefined;
  if (base) return `${base}${path}`;
  const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocol}//${location.host}${path}`;
}

export class RealtimeSocket {
  private socket: WebSocket | null = null;
  private attempt = 0;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private stopped = false;
  private hasConnected = false;
  private readonly options: RealtimeOptions;
  private readonly url: string;

  constructor(url: string, options: RealtimeOptions) {
    this.url = url;
    this.options = options;
  }

  start(): void {
    this.stopped = false;
    this.connect();
  }

  stop(): void {
    this.stopped = true;
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
    this.socket?.close(1000);
    this.socket = null;
    this.options.onStateChange?.('closed');
  }

  /** Ask the server for a full snapshot. */
  resync(): void {
    this.send({ type: 'resync' });
  }

  private send(message: object): void {
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify(message));
    }
  }

  private connect(): void {
    this.options.onStateChange?.(this.hasConnected ? 'reconnecting' : 'connecting');
    const create = this.options.createSocket ?? ((url: string) => new WebSocket(url));
    const socket = create(this.url);
    this.socket = socket;

    socket.onopen = () => {
      const isReconnect = this.hasConnected;
      this.attempt = 0;
      this.hasConnected = true;
      this.options.onStateChange?.('open');
      // The server sends a snapshot on connect, but ask again after a reconnect in case the
      // first message raced with the network change.
      if (isReconnect) this.resync();
    };

    socket.onmessage = (event: MessageEvent<string>) => {
      let message: RealtimeMessage;
      try {
        message = JSON.parse(event.data) as RealtimeMessage;
      } catch {
        return;
      }
      if (message.type === 'ping') {
        this.send({ type: 'pong' });
        return;
      }
      this.options.onMessage(message);
    };

    socket.onclose = (event: CloseEvent) => {
      if (this.socket !== socket) return;
      this.socket = null;
      const fatal = (this.options.fatalCodes ?? DEFAULT_FATAL_CODES).includes(event.code);
      if (this.stopped || fatal) {
        this.options.onStateChange?.('closed');
        return;
      }
      this.scheduleReconnect();
    };
  }

  private scheduleReconnect(): void {
    const delay = backoffDelay(this.attempt, this.options.random);
    this.attempt += 1;
    this.options.onStateChange?.('reconnecting');
    this.timer = setTimeout(() => {
      this.timer = null;
      if (!this.stopped) this.connect();
    }, delay);
  }
}
