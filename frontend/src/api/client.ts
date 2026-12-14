import type {
  AnalyticsSummary,
  EventItem,
  FrameStylesResponse,
  HealthResponse,
  PathCheckResponse,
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
  checkAlbumPath: (path: string) =>
    requestJson<PathCheckResponse>("/api/system/check-path", {
      method: "POST",
      body: JSON.stringify({ path }),
    }),
  hardwareTestShot: () =>
    requestJson<{ ok: boolean; image_url: string }>("/api/hardware/test-shot", {
      method: "POST",
    }),
  hardwareTestPrint: () =>
    requestJson<{ ok: boolean; printer_profile: string }>("/api/hardware/test-print", {
      method: "POST",
    }),
  listTemplates: () => requestJson<TemplateItem[]>("/api/templates"),
  createTemplate: (payload: {
    name: string;
    paper_size: "4x6" | "2x6_cut";
    canvas_width: number;
    canvas_height: number;
    slots: { x: number; y: number; w: number; h: number; shot_index: number }[];
    accent_color?: string;
    footer_text?: string;
  }) =>
    requestJson<TemplateItem>("/api/templates", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteTemplate: (templateId: string) =>
    requestJson<{ deleted: boolean; id: string }>(`/api/templates/${templateId}`, {
      method: "DELETE",
    }),
  listFrameStyles: () => requestJson<FrameStylesResponse>("/api/frame-styles"),
  getFramePreviewUrl: (params: {
    frame_style_id: string;
    template_id: string;
    name: string;
    date: string;
    monogram: string;
    photo_filter?: string;
    title_style?: string;
    title_font?: string;
    title_scale?: number;
    event_id?: string | null;
    bust?: number;
  }) => {
    const qs = new URLSearchParams({
      frame_style_id: params.frame_style_id,
      template_id: params.template_id,
      name: params.name || "Julian & Eleanor",
      date: params.date || "2026-12-20",
      monogram: params.monogram || "J&E",
      photo_filter: params.photo_filter || "natural",
      title_style: params.title_style || "wedding_romantic",
      title_font: params.title_font || "serif_luxury",
      title_scale: String(params.title_scale ?? 115),
    });
    if (params.event_id) qs.set("event_id", params.event_id);
    if (params.bust) qs.set("t", String(params.bust));
    return `/api/frames/preview?${qs.toString()}`;
  },
  listEvents: () => requestJson<EventItem[]>("/api/events"),
  createEvent: (payload: {
    name: string;
    event_date?: string;
    monogram?: string;
    album_dir?: string | null;
    active_template_id: string;
    frame_style_id?: string;
    title_style?: string;
    title_font?: string;
    title_scale?: number;
    ui_theme?: "obsidian_gold" | "ivory_gold";
    photo_filter?: string;
    countdown_seconds: number;
    max_copies: number;
    auto_print_copies?: number;
    auto_reset_seconds?: number;
    slideshow_interval_seconds?: number;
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
      event_date: string;
      monogram: string;
      album_dir: string | null;
      active_template_id: string;
      frame_style_id: string;
      title_style: string;
      title_font: string;
      title_scale: number;
      ui_theme: "obsidian_gold" | "ivory_gold";
      photo_filter: string;
      countdown_seconds: number;
      max_copies: number;
      auto_print_copies: number;
      auto_reset_seconds: number;
      slideshow_interval_seconds: number;
    }>,
  ) =>
    requestJson<EventItem>(`/api/events/${eventId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  activateEvent: (eventId: string) =>
    requestJson<EventItem>(`/api/events/${eventId}/activate`, { method: "POST" }),
  uploadEventOverlay: async (eventId: string, file: File): Promise<EventItem> => {
    const formData = new FormData();
    formData.append("file", file);
    const res = await fetch(`/api/events/${eventId}/overlay`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(text || `HTTP ${res.status}`);
    }
    return (await res.json()) as EventItem;
  },
  deleteEventOverlay: (eventId: string) =>
    requestJson<EventItem>(`/api/events/${eventId}/overlay`, { method: "DELETE" }),
  uploadEventBgm: async (eventId: string, file: File): Promise<EventItem> => {
    const formData = new FormData();
    formData.append("file", file);
    const res = await fetch(`/api/events/${eventId}/bgm`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(text || `HTTP ${res.status}`);
    }
    return (await res.json()) as EventItem;
  },
  deleteEventBgm: (eventId: string) =>
    requestJson<EventItem>(`/api/events/${eventId}/bgm`, { method: "DELETE" }),
  getEventExportUrl: (eventId: string, includeRaw: boolean) =>
    `/api/events/${eventId}/export.zip?include_raw=${includeRaw ? "true" : "false"}`,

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
  applySessionSignature: (sessionId: string, pngDataUrl: string) =>
    requestJson<SessionItem>(`/api/sessions/${sessionId}/signature`, {
      method: "POST",
      body: JSON.stringify({ png_data_url: pngDataUrl }),
    }),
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
  flushShares: () =>
    requestJson<{
      smtp_configured: boolean;
      processed: number;
      sent: number;
      failed: number;
      message: string;
    }>("/api/shares/flush", { method: "POST" }),
  retryShare: (shareId: string) =>
    requestJson<ShareItem>(`/api/shares/${shareId}/retry`, { method: "POST" }),

  getAnalyticsSummary: (eventId?: string) => {
    const qs = eventId ? `?event_id=${encodeURIComponent(eventId)}` : "";
    return requestJson<AnalyticsSummary>(`/api/analytics/summary${qs}`);
  },
  getAnalyticsCsvUrl: (eventId?: string) => {
    const qs = eventId ? `?event_id=${encodeURIComponent(eventId)}` : "";
    return `/api/analytics/report.csv${qs}`;
  },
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
