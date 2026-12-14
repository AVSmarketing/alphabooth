export interface TemplateSlot {
  x: number;
  y: number;
  w: number;
  h: number;
  shot_index: number;
}

export interface TemplateItem {
  id: string;
  name: string;
  layout_type: string;
  paper_size: "4x6" | "2x6_cut" | string;
  shot_count: number;
  canvas_width: number;
  canvas_height: number;
  dpi: number;
  slots: TemplateSlot[];
  accent_color: string;
  footer_text: string;
  is_builtin: boolean;
  created_at: string;
}

export interface FrameCollectionItem {
  id: string;
  label: string;
}

export interface FrameStyleItem {
  id: string;
  name: string;
  name_en: string;
  collection: string;
  collection_label: string;
  bg_color: string;
  accent_color: string;
  text_color: string;
  muted_color: string;
  ornament_style: string;
  bw_photos: boolean;
  tagline: string;
}

export type UiTheme = "obsidian_gold" | "ivory_gold";
export type PhotoFilterId =
  | "natural"
  | "vogue_bw"
  | "warm_candle"
  | "soft_bright"
  | "vintage_film";

export type TitleStyleId =
  | "wedding_romantic"
  | "wedding_editorial"
  | "event_corporate"
  | "event_gala"
  | "party_celebration"
  | "party_retro";

export type TitleFontId =
  | "serif_luxury"
  | "script_wedding"
  | "sans_modern"
  | "display_bold"
  | "editorial_cjk";

export interface PhotoFilterPreset {
  id: PhotoFilterId;
  name: string;
  tagline: string;
}

export interface TitleStylePreset {
  id: TitleStyleId;
  name: string;
  category: string;
  tagline: string;
}

export interface TitleFontPreset {
  id: TitleFontId;
  name: string;
  tagline: string;
}

export interface FrameStylesResponse {
  total: number;
  collections: FrameCollectionItem[];
  styles: FrameStyleItem[];
  filters: PhotoFilterPreset[];
  title_styles?: TitleStylePreset[];
  title_fonts?: TitleFontPreset[];
}

export interface EventItem {
  id: string;
  name: string;
  slug: string;
  event_date: string;
  monogram: string;
  album_dir: string | null;
  effective_album_dir?: string;
  active_template_id: string;
  frame_style_id: string;
  title_style: TitleStyleId;
  title_font: TitleFontId;
  title_scale: number;
  ui_theme: UiTheme;
  photo_filter: PhotoFilterId;
  is_active: boolean;
  countdown_seconds: number;
  max_copies: number;
  auto_print_copies: number;
  auto_reset_seconds: number;
  slideshow_interval_seconds: number;
  overlay_url: string | null;
  bgm_url: string | null;
  bgm_filename: string | null;
  session_count?: number;
  created_at: string;
}

export interface PathCheckResponse {
  path: string;
  exists: boolean;
  writable: boolean;
  free_gb: number;
  low_disk_warning: boolean;
  message: string;
}

export interface SessionItem {
  id: string;
  event_id: string;
  template_id: string;
  template_name?: string;
  paper_size?: string;
  status: "capturing" | "compositing" | "ready" | "failed";
  raw_count: number;
  image_url: string | null;
  thumb_url: string | null;
  gif_url: string | null;
  download_url: string;
  created_at: string;
  template?: TemplateItem;
  auto_print_job?: PrintJobItem | null;
}

export interface PrintJobItem {
  id: string;
  session_id: string;
  printer_profile: string;
  copies: number;
  status: "queued" | "printing" | "completed" | "failed" | "cancelled";
  error_message: string | null;
  attempts: number;
  created_at: string;
  updated_at: string;
}

export interface ShareItem {
  id: string;
  session_id: string;
  channel: "email" | "whatsapp";
  recipient: string;
  status: "pending" | "sent" | "failed";
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface HealthResponse {
  status: "ok" | "warning";
  offline_mode: boolean;
  smtp_configured: boolean;
  sqlite_journal_mode: string;
  camera: {
    provider: string;
    connected: boolean;
    model: string;
    liveview_active: boolean;
    message: string;
  };
  printer: {
    provider: string;
    connected: boolean;
    model: string;
    state: string;
    media_remaining: number | null;
    supported_profiles: string[];
    message: string;
  };
  disk: {
    data_dir: string;
    free_gb: number;
    warning_threshold_gb: number;
    low_disk_warning: boolean;
  };
  network: {
    lan_ips: string[];
    lan_urls: string[];
    share_urls: string[];
    booth_url: string;
  };
  stats: {
    ready_sessions: number;
    active_print_jobs: number;
    pending_shares: number;
  };
  active_event: EventItem;
  active_template: TemplateItem;
}

export interface WsEventMessage {
  type:
    | "connected"
    | "pong"
    | "session_ready"
    | "session_updated"
    | "print_job_updated"
    | "event_updated"
    | "share_updated";
  payload: unknown;
}

export interface AnalyticsTemplateRow {
  template_id: string;
  template_name: string;
  paper_size: string;
  count: number;
  share_pct: number;
}

export interface AnalyticsHourlyRow {
  hour: string;
  sessions: number;
  prints: number;
}

export interface AnalyticsSummary {
  scope: "event" | "all";
  event: EventItem | null;
  generated_at: string;
  kpis: {
    total_sessions: number;
    gif_sessions: number;
    gif_rate_pct: number;
    total_print_jobs: number;
    total_printed_copies: number;
    print_success_rate_pct: number;
    share_total: number;
    share_email_count: number;
    share_whatsapp_count: number;
    share_sent_count: number;
    unique_recipients: number;
    estimated_guests: number;
    peak_hour: string;
  };
  print_status: {
    completed: number;
    failed: number;
    cancelled: number;
    queued: number;
  };
  template_breakdown: AnalyticsTemplateRow[];
  hourly_activity: AnalyticsHourlyRow[];
}

