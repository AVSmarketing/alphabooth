import type {
  EventItem,
  HealthResponse,
  PrintJobItem,
  SessionItem,
  ShareItem,
  TemplateItem,
  WsEventMessage,
} from "../types";

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}

export const api = {
  getHealth: () => requestJson<HealthResponse>("/api/health"),
  verifyPin: (pin: string) =>
    requestJson<{ valid: boolean }>("/api/admin/verify-pin", {
      method: "POST",
      body: JSON.stringify({ pin }),
    }),
  listTemplates: () => requestJson<TemplateItem[]>("/api/templates"),
  listEvents: () => requestJson<EventItem[]>("/api/events"),
  createEvent: (payload: {
    name: string;
    active_template_id: string;
    countdown_seconds: number;
    max_copies: number;
    activate: boolean;
  }) =>
    requestJson<EventItem>("/api/events", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateEvent: (
    eventId: string,
    payload: Partial<{
      name: string;
      active_template_id: string;
      countdown_seconds: number;
      max_copies: number;
    }>,
  ) =>
    requestJson<EventItem>(`/api/events/${eventId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  activateEvent: (eventId: string) =>
    requestJson<EventItem>(`/api/events/${eventId}/activate`, { method: "POST" }),

  startSession: (payload?: { event_id?: string; template_id?: string }) =>
    requestJson<SessionItem>("/api/sessions/start", {
      method: "POST",
      body: JSON.stringify(payload ?? {}),
    }),
  captureShot: (sessionId: string) =>
    requestJson<{
      session_id: string;
      shot_number: number;
      required_shots: number;
      raw_url: string;
    }>(`/api/sessions/${sessionId}/capture`, { method: "POST" }),
  finalizeSession: (sessionId: string) =>
    requestJson<SessionItem>(`/api/sessions/${sessionId}/finalize`, { method: "POST" }),
  listSessions: (limit = 60) => requestJson<SessionItem[]>(`/api/sessions?limit=${limit}`),

  createPrintJob: (sessionId: string, copies: number) =>
    requestJson<PrintJobItem>("/api/print-jobs", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, copies }),
    }),
  listPrintJobs: (limit = 50) => requestJson<PrintJobItem[]>(`/api/print-jobs?limit=${limit}`),
  retryPrintJob: (jobId: string) =>
    requestJson<PrintJobItem>(`/api/print-jobs/${jobId}/retry`, { method: "POST" }),
  cancelPrintJob: (jobId: string) =>
    requestJson<PrintJobItem>(`/api/print-jobs/${jobId}/cancel`, { method: "POST" }),

  createShare: (sessionId: string, channel: "email" | "whatsapp", recipient: string) =>
    requestJson<ShareItem>("/api/shares", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, channel, recipient }),
    }),
  listShares: (limit = 50) => requestJson<ShareItem[]>(`/api/shares?limit=${limit}`),
};

export function connectEventSocket(
  onMessage: (msg: WsEventMessage) => void,
  onStatusChange?: (connected: boolean) => void,
): () => void {
  let ws: WebSocket | null = null;
  let closed = false;
  let retryTimer: number | null = null;

  const connect = () => {
    if (closed) return;
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${proto}//${window.location.host}/ws/events`;
    ws = new WebSocket(url);

    ws.onopen = () => {
      onStatusChange?.(true);
    };

    ws.onmessage = (event) => {
      try {
        const parsed = JSON.parse(String(event.data)) as WsEventMessage;
        onMessage(parsed);
      } catch {
        // Ignore malformed messages
      }
    };

    ws.onclose = () => {
      onStatusChange?.(false);
      if (!closed) {
        retryTimer = window.setTimeout(connect, 2000);
      }
    };

    ws.onerror = () => {
      ws?.close();
    };
  };

  connect();

  return () => {
    closed = true;
    if (retryTimer !== null) {
      window.clearTimeout(retryTimer);
    }
    ws?.close();
  };
}

export function resolveLanBaseUrl(health: HealthResponse | null): string {
  const firstLan = health?.network.lan_urls[0];
  if (firstLan && !firstLan.includes("127.0.0.1")) {
    return firstLan;
  }
  return window.location.origin;
}
