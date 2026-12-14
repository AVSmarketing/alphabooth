import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, resolveLanBaseUrl } from "../api/client";
import { BotanicalDivider } from "../components/LuxuryOrnaments";
import { QrCodeBox } from "../components/QrCodeBox";
import type { EventItem, HealthResponse, PathCheckResponse, TemplateItem } from "../types";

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
  const [savedEventId, setSavedEventId] = useState<string | null>(routeEventId ?? null);

  // Form state
  const [eventName, setEventName] = useState("Julian & Eleanor Wedding Gala");
  const [eventDate, setEventDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [monogram, setMonogram] = useState("J&E");
  const [albumDir, setAlbumDir] = useState("");
  const [albumDirTouched, setAlbumDirTouched] = useState(false);
  const [templateId, setTemplateId] = useState("2x6_strip4");
  const [countdownSec, setCountdownSec] = useState(3);
  const [maxCopies, setMaxCopies] = useState(4);
  const [autoPrintCopies, setAutoPrintCopies] = useState(0);
  const [autoResetSec, setAutoResetSec] = useState(30);
  const [overlayUrl, setOverlayUrl] = useState<string | null>(null);
  const [overlayBust, setOverlayBust] = useState(0);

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
      const [h, tpls, evts] = await Promise.all([
        api.getHealth(),
        api.listTemplates(),
        api.listEvents(),
      ]);
      setHealth(h);
      setTemplates(tpls);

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
    if (nextStep > step && !savedEventId) {
      const created = await persistEvent(true);
      if (!created) return;
    } else if (savedEventId) {
      await persistEvent(nextStep === 4);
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
      setToast("自定义 PNG 透明相框已上传并叠加到右侧预览！");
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
      setToast("已移除自定义 PNG 相框");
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
              { id: 1, num: "01", label: "活动与相册" },
              { id: 2, num: "02", label: "打印与相框" },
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
                {routeEventId ? "编辑活动档案与存储" : "创建新活动（Event & Album）"}
              </h1>
              <p className="muted-text">
                设置活动主标题、日期、专属徽章缩写以及独立 Album 照片落盘目录，系统自动隔离每场活动原图与成片。
              </p>

              <div className="form-field">
                <label className="form-label" htmlFor="evt-name">
                  活动名称（Event Name）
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
                    活动日期（Event Date）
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
                <label className="form-label">打印格式与排版（Print Format &amp; Layout）</label>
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
                          {tpl.layout_type === "4x6_grid3" && (
                            <div className="schem-4x6-grid3">
                              <span className="schem-hero" />
                              <div className="schem-stack">
                                <span />
                                <span />
                              </div>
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
                        </div>
                        <div className="format-card-title">{tpl.name}</div>
                        <div className="small-note">
                          {tpl.shot_count} 连拍 · DNP {tpl.paper_size}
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
              <h1 className="wizard-heading">打印相框与视觉装裱（Print &amp; Frame）</h1>
              <p className="muted-text">
                上传设计师制作的 300 DPI 透明 PNG 婚礼/品牌相框（Overlay），右侧将实时预览叠加效果。
              </p>

              <div className="v1-box">
                <div className="v1-box-header">
                  <div>
                    <strong>自定义 PNG 透明前景相框</strong>
                    <div className="small-note">
                      当前规格建议分辨率：{selectedTemplate?.canvas_width ?? 1800} ×{" "}
                      {selectedTemplate?.canvas_height ?? 1200} px（300 DPI PNG 透明底）
                    </div>
                  </div>
                  <div className="row-actions">
                    <label className="btn-primary btn-sm file-input-btn">
                      {uploadingOverlay ? "上传中..." : "选择 PNG 相框"}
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
                        移除相框
                      </button>
                    )}
                  </div>
                </div>

                {overlayUrl ? (
                  <div className="overlay-preview-wrap">
                    <img
                      src={`${overlayUrl}?t=${overlayBust}`}
                      alt="Event Overlay"
                      className="overlay-preview-img"
                    />
                  </div>
                ) : (
                  <div className="small-note">
                    尚未上传自定义相框。若不上传，系统将自动使用奢华婚礼极简留白与活动页脚。
                  </div>
                )}
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="wizard-step-content">
              <h1 className="wizard-heading">拍摄节奏与出片策略（Capture Rules）</h1>
              <p className="muted-text">
                针对婚礼高排队吞吐场景，可开启“拍完自动打印 1 份”并缩短预览页自动回首页时间。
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
                  <strong>宾客单次最大打印份数</strong>
                  <div className="seg-group seg-4">
                    {[1, 2, 3, 4].map((c) => (
                      <button
                        key={c}
                        type="button"
                        className={maxCopies === c ? "tab-active" : "tab-btn"}
                        onClick={() => setMaxCopies(c)}
                      >
                        {c} 份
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
            LIVE PREVIEW &nbsp;•&nbsp; 待机屏与 300 DPI 打印排版实时预览
          </div>

          {/* Mini 16:9 Booth Idle Preview */}
          <div className="mini-booth-card">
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

          {/* Mini 300 DPI Print Layout Preview */}
          <div className="mini-print-stage">
            <div
              className={`mini-print-paper ${templateId === "2x6_strip4" ? "paper-portrait" : "paper-landscape"}`}
            >
              {templateId === "4x6_single" && <div className="mp-slot-single" />}
              {templateId === "4x6_grid3" && (
                <div className="mp-grid3">
                  <div className="mp-slot" />
                  <div className="mp-grid3-col">
                    <div className="mp-slot" />
                    <div className="mp-slot" />
                  </div>
                </div>
              )}
              {templateId === "2x6_strip4" && (
                <div className="mp-strip-dual">
                  <div className="mp-strip-col">
                    <div className="mp-slot" />
                    <div className="mp-slot" />
                    <div className="mp-slot" />
                    <div className="mp-slot" />
                    <div className="mp-strip-foot">{monogram || "A&B"}</div>
                  </div>
                  <div className="mp-strip-col">
                    <div className="mp-slot" />
                    <div className="mp-slot" />
                    <div className="mp-slot" />
                    <div className="mp-slot" />
                    <div className="mp-strip-foot">{monogram || "A&B"}</div>
                  </div>
                </div>
              )}
              {overlayUrl && (
                <img
                  src={`${overlayUrl}?t=${overlayBust}`}
                  alt="Overlay Preview"
                  className="mini-print-overlay"
                />
              )}
              {!overlayUrl && templateId !== "2x6_strip4" && (
                <div className="mp-footer">
                  <span>{eventName.slice(0, 26)}</span>
                  <span>{eventDate}</span>
                </div>
              )}
            </div>
          </div>
          <div className="small-note" style={{ textAlign: "center" }}>
            {selectedTemplate?.name} · {selectedTemplate?.canvas_width}×
            {selectedTemplate?.canvas_height} @ 300 DPI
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
