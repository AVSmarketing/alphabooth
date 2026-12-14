import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, resolveLanBaseUrl } from "../api/client";
import { BotanicalDivider } from "../components/LuxuryOrnaments";
import { QrCodeBox } from "../components/QrCodeBox";
import type {
  EventItem,
  FrameCollectionItem,
  FrameStyleItem,
  HealthResponse,
  PathCheckResponse,
  PhotoFilterId,
  PhotoFilterPreset,
  TemplateItem,
  TitleFontId,
  TitleFontPreset,
  TitleStyleId,
  TitleStylePreset,
  UiTheme,
} from "../types";

type WizardStep = 1 | 2 | 3 | 4;

function buildSuggestedAlbumPath(dateStr: string, eventName: string, baseDataDir: string): string {
  const safeDate = dateStr || new Date().toISOString().slice(0, 10);
  const safeName =
    eventName
      .trim()
      .replace(/[^a-zA-Z0-9\u4e00-\u9fa5]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .slice(0, 32) || "Wedding_Event";
  const cleanBase = baseDataDir.replace(/[\\/]+$/, "");
  const sep = cleanBase.includes("\\") ? "\\" : "/";
  return `${cleanBase}${sep}albums${sep}${safeDate}_${safeName}`;
}

export function SetupWizardPage() {
  const { eventId: routeEventId } = useParams<{ eventId?: string }>();
  const navigate = useNavigate();

  const [step, setStep] = useState<WizardStep>(1);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [collections, setCollections] = useState<FrameCollectionItem[]>([]);
  const [frameStyles, setFrameStyles] = useState<FrameStyleItem[]>([]);
  const [photoFilters, setPhotoFilters] = useState<PhotoFilterPreset[]>([]);
  const [titleStyles, setTitleStyles] = useState<TitleStylePreset[]>([]);
  const [titleFonts, setTitleFonts] = useState<TitleFontPreset[]>([]);
  const [activeCollection, setActiveCollection] = useState<string>("all");
  const [savedEventId, setSavedEventId] = useState<string | null>(routeEventId ?? null);

  // Form state
  const [eventName, setEventName] = useState("Julian & Eleanor Wedding Gala");
  const [eventDate, setEventDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [monogram, setMonogram] = useState("J&E");
  const [albumDir, setAlbumDir] = useState("");
  const [albumDirTouched, setAlbumDirTouched] = useState(false);
  const [templateId, setTemplateId] = useState("4x6_portrait_dual");
  const [frameStyleId, setFrameStyleId] = useState("vogue_obsidian_gold");
  const [titleStyle, setTitleStyle] = useState<TitleStyleId>("wedding_romantic");
  const [titleFont, setTitleFont] = useState<TitleFontId>("serif_luxury");
  const [titleScale, setTitleScale] = useState<number>(115);
  const [uiTheme, setUiTheme] = useState<UiTheme>("obsidian_gold");
  const [photoFilter, setPhotoFilter] = useState<PhotoFilterId>("natural");
  const [countdownSec, setCountdownSec] = useState(3);
  const [maxCopies, setMaxCopies] = useState(0);
  const [autoPrintCopies, setAutoPrintCopies] = useState(0);
  const [autoResetSec, setAutoResetSec] = useState(30);
  const [overlayUrl, setOverlayUrl] = useState<string | null>(null);
  const [overlayBust, setOverlayBust] = useState(0);

  // Debounced preview URL so typing doesn't spam Pillow renders
  const [previewUrl, setPreviewUrl] = useState<string>("");

  // Live path check & pre-flight check state
  const [pathCheck, setPathCheck] = useState<PathCheckResponse | null>(null);
  const [saving, setSaving] = useState(false);
  const [uploadingOverlay, setUploadingOverlay] = useState(false);
  const [testShotUrl, setTestShotUrl] = useState<string | null>(null);
  const [testShotBusy, setTestShotBusy] = useState(false);
  const [testPrintMsg, setTestPrintMsg] = useState<string | null>(null);
  const [testPrintBusy, setTestPrintBusy] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const loadBootstrap = useCallback(async () => {
    try {
      const [h, tpls, stylesRes, evts] = await Promise.all([
        api.getHealth(),
        api.listTemplates(),
        api.listFrameStyles(),
        api.listEvents(),
      ]);
      setHealth(h);
      setTemplates(tpls);
      setCollections(stylesRes.collections);
      setFrameStyles(stylesRes.styles);
      setPhotoFilters(stylesRes.filters ?? []);
      setTitleStyles(stylesRes.title_styles ?? []);
      setTitleFonts(stylesRes.title_fonts ?? []);

      if (routeEventId) {
        const found = evts.find((e) => e.id === routeEventId);
        if (found) {
          setSavedEventId(found.id);
          setEventName(found.name);
          setEventDate(found.event_date || new Date().toISOString().slice(0, 10));
          setMonogram(found.monogram || "A&B");
          setAlbumDir(found.album_dir || found.effective_album_dir || "");
          setAlbumDirTouched(true);
          setTemplateId(found.active_template_id);
          setFrameStyleId(found.frame_style_id || "vogue_obsidian_gold");
          setTitleStyle(found.title_style || "wedding_romantic");
          setTitleFont(found.title_font || "serif_luxury");
          setTitleScale(found.title_scale || 115);
          setUiTheme(found.ui_theme || "obsidian_gold");
          setPhotoFilter(found.photo_filter || "natural");
          setCountdownSec(found.countdown_seconds);
          setMaxCopies(found.max_copies);
          setAutoPrintCopies(found.auto_print_copies);
          setAutoResetSec(found.auto_reset_seconds);
          setOverlayUrl(found.overlay_url);
        }
      } else {
        setAlbumDir(
          buildSuggestedAlbumPath(
            new Date().toISOString().slice(0, 10),
            "Julian & Eleanor Wedding Gala",
            h.disk.data_dir,
          ),
        );
      }
    } catch {
      // Keep default form values
    }
  }, [routeEventId]);

  useEffect(() => {
    void loadBootstrap();
  }, [loadBootstrap]);

  // Auto-update suggested album path when creating new event until user manually edits path
  useEffect(() => {
    if (!routeEventId && !albumDirTouched && health?.disk.data_dir) {
      setAlbumDir(buildSuggestedAlbumPath(eventDate, eventName, health.disk.data_dir));
    }
  }, [eventDate, eventName, routeEventId, albumDirTouched, health?.disk.data_dir]);

  // Debounced album path writability & disk space check
  useEffect(() => {
    if (!albumDir.trim()) {
      setPathCheck(null);
      return;
    }
    const timer = window.setTimeout(() => {
      void api
        .checkAlbumPath(albumDir.trim())
        .then(setPathCheck)
        .catch(() => setPathCheck(null));
    }, 350);
    return () => window.clearTimeout(timer);
  }, [albumDir]);

  // Debounced real 300 DPI Pillow frame preview URL
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setPreviewUrl(
        api.getFramePreviewUrl({
          frame_style_id: frameStyleId,
          template_id: templateId,
          name: eventName,
          date: eventDate,
          monogram,
          photo_filter: photoFilter,
          title_style: titleStyle,
          title_font: titleFont,
          title_scale: titleScale,
          event_id: overlayUrl ? savedEventId : null,
          bust: overlayBust,
        }),
      );
    }, 180);
    return () => window.clearTimeout(timer);
  }, [
    frameStyleId,
    templateId,
    eventName,
    eventDate,
    monogram,
    photoFilter,
    titleStyle,
    titleFont,
    titleScale,
    overlayUrl,
    savedEventId,
    overlayBust,
  ]);

  const persistEvent = async (activateNow: boolean): Promise<EventItem | null> => {
    if (!eventName.trim()) {
      setToast("请先填写活动名称");
      return null;
    }
    setSaving(true);
    setToast(null);
    try {
      let saved: EventItem;
      if (savedEventId) {
        saved = await api.updateEvent(savedEventId, {
          name: eventName.trim(),
          event_date: eventDate,
          monogram: monogram.trim() || "A&B",
          album_dir: albumDir.trim() || null,
          active_template_id: templateId,
          frame_style_id: frameStyleId,
          title_style: titleStyle,
          title_font: titleFont,
          title_scale: titleScale,
          ui_theme: uiTheme,
          photo_filter: photoFilter,
          countdown_seconds: countdownSec,
          max_copies: maxCopies,
          auto_print_copies: autoPrintCopies,
          auto_reset_seconds: autoResetSec,
        });
        if (activateNow) {
          saved = await api.activateEvent(saved.id);
        }
      } else {
        saved = await api.createEvent({
          name: eventName.trim(),
          event_date: eventDate,
          monogram: monogram.trim() || "A&B",
          album_dir: albumDir.trim() || null,
          active_template_id: templateId,
          frame_style_id: frameStyleId,
          title_style: titleStyle,
          title_font: titleFont,
          title_scale: titleScale,
          ui_theme: uiTheme,
          photo_filter: photoFilter,
          countdown_seconds: countdownSec,
          max_copies: maxCopies,
          auto_print_copies: autoPrintCopies,
          auto_reset_seconds: autoResetSec,
          activate: activateNow,
        });
        setSavedEventId(saved.id);
      }
      setOverlayUrl(saved.overlay_url);
      return saved;
    } catch (err) {
      setToast(err instanceof Error ? err.message : "保存活动配置失败");
      return null;
    } finally {
      setSaving(false);
    }
  };

  const goToStep = async (nextStep: WizardStep) => {
    setToast(null);
    if (nextStep === 4) {
      const saved = await persistEvent(true);
      if (!saved) return;
    }
    setStep(nextStep);
  };

  const handleUploadOverlay = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setUploadingOverlay(true);
    try {
      let targetId = savedEventId;
      if (!targetId) {
        const created = await persistEvent(true);
        if (!created) return;
        targetId = created.id;
      }
      const updated = await api.uploadEventOverlay(targetId, file);
      setOverlayUrl(updated.overlay_url);
      setOverlayBust(Date.now());
      setToast("自定义 PNG 透明相框已上传并叠加到右侧实时预览！");
    } catch (err) {
      setToast(err instanceof Error ? err.message : "上传 PNG 失败");
    } finally {
      setUploadingOverlay(false);
    }
  };

  const handleDeleteOverlay = async () => {
    if (!savedEventId) return;
    try {
      await api.deleteEventOverlay(savedEventId);
      setOverlayUrl(null);
      setOverlayBust(Date.now());
      setToast("已移除自定义 PNG，恢复所选奢华内置相框");
    } catch (err) {
      setToast(err instanceof Error ? err.message : "移除失败");
    }
  };

  const handleTestShot = async () => {
    setTestShotBusy(true);
    try {
      const res = await api.hardwareTestShot();
      setTestShotUrl(res.image_url);
      setToast("相机试拍成功！");
    } catch (err) {
      setToast(err instanceof Error ? err.message : "试拍失败");
    } finally {
      setTestShotBusy(false);
    }
  };

  const handleTestPrint = async () => {
    setTestPrintBusy(true);
    setTestPrintMsg("正在下发 300 DPI 测试片...");
    try {
      await persistEvent(true);
      const res = await api.hardwareTestPrint();
      setTestPrintMsg(`测试片已成功发送至 DNP [${res.printer_profile}] 队列`);
      const h = await api.getHealth();
      setHealth(h);
    } catch (err) {
      setTestPrintMsg(err instanceof Error ? err.message : "试打失败");
    } finally {
      setTestPrintBusy(false);
    }
  };

  const handleLaunchKiosk = async () => {
    const saved = await persistEvent(true);
    if (saved) {
      navigate("/booth");
    }
  };

  const selectedTemplate = templates.find((t) => t.id === templateId) ?? templates[0] ?? null;
  const selectedStyle = frameStyles.find((s) => s.id === frameStyleId) ?? frameStyles[0] ?? null;
  const visibleStyles =
    activeCollection === "all"
      ? frameStyles
      : frameStyles.filter((s) => s.collection === activeCollection);
  const shareQrUrl = `${resolveLanBaseUrl(health)}/share`;

  return (
    <div className="wizard-root">
      {/* Top Progress Header */}
      <header className="wizard-topbar">
        <div className="wizard-brand">
          <span className="wizard-brand-mark">ALPHABOOTH PRO</span>
          <span className="wizard-brand-sep">|</span>
          <span className="wizard-brand-sub">EVENT SETUP WIZARD</span>
        </div>

        <nav className="wizard-steps" aria-label="Setup Steps">
          {(
            [
              { id: 1, num: "01", label: "活动与尺寸" },
              { id: 2, num: "02", label: `36款奢华相框` },
              { id: 3, num: "03", label: "拍摄策略" },
              { id: 4, num: "04", label: "联机自检" },
            ] as const
          ).map((item) => (
            <button
              key={item.id}
              type="button"
              className={`wizard-step-pill ${step === item.id ? "wizard-step-active" : ""} ${step > item.id ? "wizard-step-done" : ""}`}
              onClick={() => void goToStep(item.id)}
            >
              <span className="wizard-step-num">{item.num}</span>
              <span>{item.label}</span>
            </button>
          ))}
        </nav>
      </header>

      {toast && <div className="toast-banner wizard-toast">{toast}</div>}

      {/* Main 60 / 40 Split Body */}
      <main className="wizard-body">
        {/* LEFT 60%: Structured Form */}
        <section className="wizard-form-pane">
          {step === 1 && (
            <div className="wizard-step-content">
              <h1 className="wizard-heading">
                {routeEventId ? "编辑活动档案与打印尺寸" : "创建新活动（Event & Size）"}
              </h1>
              <p className="muted-text">
                设置新人姓名/活动标题、日期、徽章缩写、Album 独立存储目录以及 5 种 300 DPI 打印规格。
              </p>

              <div className="form-field">
                <label className="form-label" htmlFor="evt-name">
                  新人姓名 / 活动名称（实时印在相框上）
                </label>
                <input
                  id="evt-name"
                  type="text"
                  className="text-input"
                  value={eventName}
                  onChange={(e) => setEventName(e.target.value)}
                  placeholder="例如：Julian & Eleanor Wedding Gala"
                />
              </div>

              <div className="form-row-2">
                <div className="form-field">
                  <label className="form-label" htmlFor="evt-date">
                    活动日期（实时印在相框上）
                  </label>
                  <input
                    id="evt-date"
                    type="date"
                    className="text-input"
                    value={eventDate}
                    onChange={(e) => setEventDate(e.target.value)}
                  />
                </div>

                <div className="form-field">
                  <label className="form-label" htmlFor="evt-mono">
                    专属徽章缩写（Monogram）
                  </label>
                  <input
                    id="evt-mono"
                    type="text"
                    maxLength={8}
                    className="text-input"
                    value={monogram}
                    onChange={(e) => setMonogram(e.target.value.toUpperCase())}
                    placeholder="如 J&E"
                  />
                </div>
              </div>

              <div className="form-field">
                <div className="form-label-row">
                  <label className="form-label" htmlFor="evt-album">
                    Album 相册存储路径（Album Storage Path）
                  </label>
                  {pathCheck && (
                    <span
                      className={`pill ${pathCheck.writable && !pathCheck.low_disk_warning ? "pill-ok" : "pill-warn"}`}
                    >
                      {pathCheck.message}
                    </span>
                  )}
                </div>
                <div className="path-input-row">
                  <input
                    id="evt-album"
                    type="text"
                    className="text-input"
                    value={albumDir}
                    onChange={(e) => {
                      setAlbumDirTouched(true);
                      setAlbumDir(e.target.value);
                    }}
                    placeholder="D:\AlphaBooth_Albums\2026-12-20_Julian_Eleanor"
                  />
                  <button
                    type="button"
                    className="btn-secondary"
                    onClick={() => {
                      setAlbumDirTouched(false);
                      if (health?.disk.data_dir) {
                        setAlbumDir(
                          buildSuggestedAlbumPath(eventDate, eventName, health.disk.data_dir),
                        );
                      }
                    }}
                  >
                    自动生成路径
                  </button>
                </div>
              </div>

              <div className="form-field">
                <label className="form-label">
                  打印尺寸与排版（全 6 种 300 DPI 规格，含 4×6 竖版上下双图，均适配全部 36 款相框）
                </label>
                <div className="format-cards-grid">
                  {templates.map((tpl) => {
                    const active = tpl.id === templateId;
                    return (
                      <button
                        key={tpl.id}
                        type="button"
                        className={`format-card ${active ? "format-card-active" : ""}`}
                        onClick={() => setTemplateId(tpl.id)}
                      >
                        <div className="format-schematic">
                          {tpl.layout_type === "4x6_single" && (
                            <div className="schem-4x6-single">
                              <span />
                            </div>
                          )}
                          {tpl.layout_type === "4x6_portrait" && (
                            <div className="schem-4x6-portrait">
                              <span />
                            </div>
                          )}
                          {tpl.layout_type === "4x6_portrait_dual" && (
                            <div className="schem-4x6-portrait-dual">
                              <span />
                              <span />
                            </div>
                          )}
                          {tpl.layout_type === "4x6_grid3" && (
                            <div className="schem-4x6-grid3">
                              <span className="schem-hero" />
                              <div className="schem-stack">
                                <span />
                                <span />
                              </div>
                            </div>
                          )}
                          {tpl.layout_type === "4x6_grid4" && (
                            <div className="schem-4x6-grid4">
                              <span />
                              <span />
                              <span />
                              <span />
                            </div>
                          )}
                          {tpl.layout_type === "2x6_strip4" && (
                            <div className="schem-2x6-dual">
                              <div className="schem-strip">
                                <span />
                                <span />
                                <span />
                                <span />
                              </div>
                              <div className="schem-strip">
                                <span />
                                <span />
                                <span />
                                <span />
                              </div>
                            </div>
                          )}
                          {tpl.layout_type === "custom" && (
                            <div
                              className="schem-custom"
                              style={{
                                width: tpl.canvas_height > tpl.canvas_width ? 44 : 66,
                                height: tpl.canvas_height > tpl.canvas_width ? 62 : 44,
                              }}
                            >
                              {tpl.slots.map((s, idx) => (
                                <span
                                  key={idx}
                                  style={{
                                    left: `${(s.x / tpl.canvas_width) * 100}%`,
                                    top: `${(s.y / tpl.canvas_height) * 100}%`,
                                    width: `${(s.w / tpl.canvas_width) * 100}%`,
                                    height: `${(s.h / tpl.canvas_height) * 100}%`,
                                  }}
                                />
                              ))}
                            </div>
                          )}
                        </div>
                        <div className="format-card-title">{tpl.name}</div>
                        <div className="small-note">
                          {tpl.shot_count} 连拍 · {tpl.paper_size}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="wizard-step-content">
              <h1 className="wizard-heading">
                奢华婚礼相框画廊（{frameStyles.length} 款高定预设）
              </h1>
              <p className="muted-text">
                全部 36 款高定相框均配备独立花艺/几何/胶片/东方回纹架构，并支持 Wedding / Event / Party 多种标题排版、自定义字体与字号缩放。
              </p>

              {/* 6 Luxury Collection Filter Tabs */}
              <div className="frame-collection-tabs">
                <button
                  type="button"
                  className={`frame-col-tab ${activeCollection === "all" ? "frame-col-tab-active" : ""}`}
                  onClick={() => setActiveCollection("all")}
                >
                  全部 ({frameStyles.length})
                </button>
                {collections.map((col) => (
                  <button
                    key={col.id}
                    type="button"
                    className={`frame-col-tab ${activeCollection === col.id ? "frame-col-tab-active" : ""}`}
                    onClick={() => setActiveCollection(col.id)}
                  >
                    {col.label}
                  </button>
                ))}
              </div>

              {/* 36 Luxury Style Cards */}
              <div className="frame-style-grid">
                {visibleStyles.map((st) => {
                  const active = st.id === frameStyleId;
                  return (
                    <button
                      key={st.id}
                      type="button"
                      className={`frame-style-card ${active ? "frame-style-card-active" : ""}`}
                      onClick={() => setFrameStyleId(st.id)}
                    >
                      <div
                        className="frame-swatch"
                        style={{
                          backgroundColor: st.bg_color,
                          borderColor: st.accent_color,
                          color: st.accent_color,
                        }}
                      >
                        {st.bw_photos ? "B&W" : monogram.slice(0, 3) || "A&B"}
                      </div>
                      <div className="frame-style-info">
                        <div className="frame-style-name">{st.name}</div>
                        <div className="frame-style-tag">{st.tagline || st.name_en}</div>
                      </div>
                    </button>
                  );
                })}
              </div>

              {/* Expressive Title & Date Typography Studio (Wedding / Event / Party Feel) */}
              <div className="v1-box">
                <strong>活动名称与日期排版风格（Wedding Feel / Event Feel / Party Feel）</strong>
                <div className="title-style-grid">
                  {titleStyles.map((ts) => (
                    <button
                      key={ts.id}
                      type="button"
                      className={`title-style-card ${titleStyle === ts.id ? "title-style-card-active" : ""}`}
                      onClick={() => setTitleStyle(ts.id)}
                    >
                      <span className="title-cat-badge">{ts.category}</span>
                      <div className="title-style-name">{ts.name}</div>
                      <div className="title-style-desc">{ts.tagline}</div>
                    </button>
                  ))}
                </div>

                <div className="form-row-2" style={{ marginTop: 14 }}>
                  <div>
                    <strong style={{ fontSize: 13 }}>自定义字体风格（Font Family）</strong>
                    <div className="filter-pill-row" style={{ marginTop: 8 }}>
                      {titleFonts.map((tf) => (
                        <button
                          key={tf.id}
                          type="button"
                          className={`frame-col-tab ${titleFont === tf.id ? "frame-col-tab-active" : ""}`}
                          onClick={() => setTitleFont(tf.id)}
                          title={tf.tagline}
                        >
                          {tf.name}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div>
                    <strong style={{ fontSize: 13 }}>标题字号大小（Font Size Scale）</strong>
                    <div className="font-scale-row">
                      <span className="small-note">小</span>
                      <input
                        type="range"
                        min={70}
                        max={180}
                        step={5}
                        value={titleScale}
                        onChange={(e) => setTitleScale(Number(e.target.value))}
                        className="font-scale-slider"
                        aria-label="标题字号缩放比例"
                      />
                      <span className="small-note">超大</span>
                      <span className="font-scale-value">{titleScale}%</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Dual Kiosk Theme & 5 Offline Editorial Photo Filters */}
              <div className="form-row-2">
                <div className="v1-box" style={{ marginTop: 0 }}>
                  <strong>待机屏与 iPad 画廊主题</strong>
                  <div className="seg-group">
                    <button
                      type="button"
                      className={uiTheme === "obsidian_gold" ? "tab-active" : "tab-btn"}
                      onClick={() => setUiTheme("obsidian_gold")}
                    >
                      暗夜黑金晚宴风
                    </button>
                    <button
                      type="button"
                      className={uiTheme === "ivory_gold" ? "tab-active" : "tab-btn"}
                      onClick={() => setUiTheme("ivory_gold")}
                    >
                      象牙白金草坪风
                    </button>
                  </div>
                </div>

                <div className="v1-box" style={{ marginTop: 0 }}>
                  <strong>影棚离线滤镜（自动应用于 300 DPI 成片）</strong>
                  <div className="filter-pill-row">
                    {photoFilters.map((flt) => (
                      <button
                        key={flt.id}
                        type="button"
                        className={`frame-col-tab ${photoFilter === flt.id ? "frame-col-tab-active" : ""}`}
                        onClick={() => setPhotoFilter(flt.id)}
                        title={flt.tagline}
                      >
                        {flt.name}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {/* Optional Custom PNG Overlay Override */}
              <div className="v1-box">
                <div className="v1-box-header">
                  <div>
                    <strong>高级选项：上传客户自备 PNG 透明相框（覆盖内置样式）</strong>
                    <div className="small-note">
                      当前尺寸：{selectedTemplate?.canvas_width ?? 1800} ×{" "}
                      {selectedTemplate?.canvas_height ?? 1200} px（300 DPI PNG 透明底）
                    </div>
                  </div>
                  <div className="row-actions">
                    <label className="btn-secondary btn-sm file-input-btn">
                      {uploadingOverlay ? "上传中..." : "上传 PNG 覆盖"}
                      <input
                        type="file"
                        accept="image/png"
                        className="file-input-hidden"
                        disabled={uploadingOverlay}
                        onChange={(e) => void handleUploadOverlay(e)}
                      />
                    </label>
                    {overlayUrl && (
                      <button
                        type="button"
                        className="btn-secondary btn-sm"
                        onClick={() => void handleDeleteOverlay()}
                      >
                        恢复内置相框
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="wizard-step-content">
              <h1 className="wizard-heading">拍摄节奏与出片策略（Capture Rules）</h1>
              <p className="muted-text">
                针对婚礼高排队吞吐场景，可开启“拍完自动打印 1 份”并设置打印份数上限（默认不限制）。
              </p>

              <div className="rules-grid">
                <div className="v1-box">
                  <strong>每张连拍倒计时</strong>
                  <div className="seg-group">
                    {[3, 5].map((sec) => (
                      <button
                        key={sec}
                        type="button"
                        className={countdownSec === sec ? "tab-active" : "tab-btn"}
                        onClick={() => setCountdownSec(sec)}
                      >
                        {sec} 秒倒计时
                      </button>
                    ))}
                  </div>
                </div>

                <div className="v1-box">
                  <strong>拍完自动打印（婚礼高效模式）</strong>
                  <div className="seg-group seg-3">
                    {[
                      { val: 0, label: "手动选份" },
                      { val: 1, label: "自动印 1 份" },
                      { val: 2, label: "自动印 2 份" },
                    ].map((opt) => (
                      <button
                        key={opt.val}
                        type="button"
                        className={autoPrintCopies === opt.val ? "tab-active" : "tab-btn"}
                        onClick={() => setAutoPrintCopies(opt.val)}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="v1-box">
                  <strong>宾客单次最大打印份数（默认不限制）</strong>
                  <div className="seg-group seg-4">
                    {[
                      { val: 0, label: "不限制 (∞)" },
                      { val: 2, label: "最多 2 份" },
                      { val: 4, label: "最多 4 份" },
                      { val: 10, label: "最多 10 份" },
                    ].map((opt) => (
                      <button
                        key={opt.val}
                        type="button"
                        className={maxCopies === opt.val ? "tab-active" : "tab-btn"}
                        onClick={() => setMaxCopies(opt.val)}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="v1-box">
                  <strong>预览页无操作自动回首页</strong>
                  <div className="seg-group seg-3">
                    {[15, 30, 45].map((sec) => (
                      <button
                        key={sec}
                        type="button"
                        className={autoResetSec === sec ? "tab-active" : "tab-btn"}
                        onClick={() => setAutoResetSec(sec)}
                      >
                        {sec} 秒
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {step === 4 && (
            <div className="wizard-step-content">
              <h1 className="wizard-heading">起飞前联机自检（Pre-Flight Check）</h1>
              <p className="muted-text">
                正式迎宾前，快速完成相机试拍、DNP 试打、相册磁盘确认与 iPad 独立分享台扫码配对。
              </p>

              <div className="preflight-grid">
                <div className="v1-box">
                  <div className="v1-box-header">
                    <strong>1. 主相机自检 (Sony / Mock)</strong>
                    <button
                      type="button"
                      className="btn-secondary btn-sm"
                      disabled={testShotBusy}
                      onClick={() => void handleTestShot()}
                    >
                      {testShotBusy ? "拍摄中..." : "试拍一张"}
                    </button>
                  </div>
                  <div className="small-note">{health?.camera.model}</div>
                  {testShotUrl && (
                    <img src={testShotUrl} alt="Test Shot" className="preflight-test-img" />
                  )}
                </div>

                <div className="v1-box">
                  <div className="v1-box-header">
                    <strong>2. DNP DS-RX1HS 打印自检</strong>
                    <button
                      type="button"
                      className="btn-secondary btn-sm"
                      disabled={testPrintBusy}
                      onClick={() => void handleTestPrint()}
                    >
                      {testPrintBusy ? "下发中..." : "试打测试片"}
                    </button>
                  </div>
                  <div className="small-note">
                    队列：{selectedTemplate?.paper_size} · 剩余纸张：
                    {health?.printer.media_remaining ?? "--"} 张
                  </div>
                  {testPrintMsg && <div className="feedback-text">{testPrintMsg}</div>}
                </div>

                <div className="v1-box">
                  <strong>3. Album 相册目录核验</strong>
                  <div className="lan-url">{albumDir || "默认 data/sessions"}</div>
                  <div className="small-note">
                    {pathCheck ? pathCheck.message : "目录已就绪"}
                  </div>
                </div>

                <div className="v1-box preflight-qr-card">
                  <div>
                    <strong>4. iPad 独立分享台配对</strong>
                    <div className="lan-url">{shareQrUrl}</div>
                    <div className="small-note">iPad 连接现场 Wi-Fi 扫码即开 `/share`</div>
                  </div>
                  <QrCodeBox value={shareQrUrl} size={92} />
                </div>
              </div>
            </div>
          )}
        </section>

        {/* RIGHT 40%: Real-Time WYSIWYG Live Preview Panel */}
        <aside className="wizard-preview-pane">
          <div className="preview-pane-title">
            LIVE 300 DPI ENGINE PREVIEW &nbsp;•&nbsp; 所见即所得实时渲染
          </div>

          {/* Real Pillow-Rendered 300 DPI Frame Preview */}
          <div className="mini-print-stage">
            {previewUrl ? (
              <img
                src={previewUrl}
                alt="Live 300 DPI Luxury Frame Preview"
                className="real-frame-preview-img"
              />
            ) : (
              <div className="muted-text">正在渲染相框预览...</div>
            )}
          </div>
          <div className="small-note" style={{ textAlign: "center" }}>
            <strong>{selectedStyle?.name ?? "黑金时尚封面"}</strong> ·{" "}
            {selectedTemplate?.name}（{selectedTemplate?.canvas_width}×
            {selectedTemplate?.canvas_height} @ 300 DPI）
          </div>

          {/* Mini 16:9 Booth Idle Preview */}
          <div className="mini-booth-card" data-theme={uiTheme}>
            <div className="mini-booth-frame">
              <div className="mini-crest">{monogram || "A&B"}</div>
              <div className="mini-eyebrow">WELCOME TO THE CELEBRATION OF</div>
              <div className="mini-title">{eventName || "Your Wedding Event"}</div>
              <div className="mini-date">{eventDate}</div>
              <BotanicalDivider />
              <div className="mini-cta">点击屏幕开始拍摄</div>
            </div>
          </div>
          <div className="small-note" style={{ textAlign: "center" }}>
            触屏待机首页预览（16:9 Kiosk）
          </div>
        </aside>
      </main>

      {/* Bottom Action Bar */}
      <footer className="wizard-footer">
        <Link to="/launcher" className="btn-secondary">
          ← 返回活动大厅
        </Link>

        <div className="wizard-footer-actions">
          {step > 1 && (
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setStep((step - 1) as WizardStep)}
            >
              上一步
            </button>
          )}
          {step < 4 ? (
            <button
              type="button"
              className="btn-primary"
              disabled={saving}
              onClick={() => void goToStep((step + 1) as WizardStep)}
            >
              {saving ? "保存中..." : "下一步 →"}
            </button>
          ) : (
            <button
              type="button"
              className="btn-primary"
              disabled={saving}
              onClick={() => void handleLaunchKiosk()}
            >
              {saving ? "正在启动..." : "开启全屏现场拍摄模式 (LAUNCH BOOTH)"}
            </button>
          )}
        </div>

        <div className="small-note">
          相机：{health?.camera.connected ? "在线" : "离线"} · 打印机：
          {health?.printer.connected ? "在线" : "离线"}
        </div>
      </footer>
    </div>
  );
}
