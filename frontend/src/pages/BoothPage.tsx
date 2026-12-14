import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, connectEventSocket, resolveLanBaseUrl } from "../api/client";
import { AtelierCrest, BotanicalDivider } from "../components/LuxuryOrnaments";
import { QrCodeBox } from "../components/QrCodeBox";
import { SignatureModal } from "../components/SignatureModal";
import type { HealthResponse, PrintJobItem, SessionItem } from "../types";

type BoothStage = "idle" | "capturing" | "compositing" | "preview";

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

export function BoothPage() {
  const navigate = useNavigate();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [stage, setStage] = useState<BoothStage>("idle");
  const [countdown, setCountdown] = useState<number | null>(null);
  const [shotProgress, setShotProgress] = useState<{ current: number; total: number }>({
    current: 0,
    total: 1,
  });
  const [flashActive, setFlashActive] = useState(false);
  const [session, setSession] = useState<SessionItem | null>(null);
  const [previewTab, setPreviewTab] = useState<"photo" | "gif">("photo");
  const [captureMode, setCaptureMode] = useState<"photo" | "boomerang">("photo");
  const [sigModalOpen, setSigModalOpen] = useState(false);
  const [imgVersion, setImgVersion] = useState(0);
  const [copies, setCopies] = useState(1);
  const [printJob, setPrintJob] = useState<PrintJobItem | null>(null);
  const [printingBusy, setPrintingBusy] = useState(false);
  const [autoResetSec, setAutoResetSec] = useState(30);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Hidden top-left 5-tap admin PIN entry
  const tapTimestampsRef = useRef<number[]>([]);
  const [pinModalOpen, setPinModalOpen] = useState(false);
  const [pinInput, setPinInput] = useState("");
  const [pinError, setPinError] = useState<string | null>(null);

  const loadHealth = useCallback(async () => {
    try {
      const data = await api.getHealth();
      setHealth(data);
    } catch {
      // Keep last known health in offline resilience mode
    }
  }, []);

  useEffect(() => {
    void loadHealth();
    const disconnect = connectEventSocket((msg) => {
      if (msg.type === "event_updated") {
        void loadHealth();
      } else if (msg.type === "print_job_updated") {
        const updated = msg.payload as PrintJobItem;
        setPrintJob((prev) => (prev && prev.id === updated.id ? updated : prev));
      }
    });
    return disconnect;
  }, [loadHealth]);

  const defaultAutoReset = health?.active_event.auto_reset_seconds ?? 30;

  const resetToIdle = useCallback(() => {
    setStage("idle");
    setSession(null);
    setPrintJob(null);
    setPreviewTab("photo");
    setCaptureMode("photo");
    setCopies(1);
    setCountdown(null);
    setErrorMsg(null);
    setAutoResetSec(defaultAutoReset);
  }, [defaultAutoReset]);

  // Auto-return timer on preview stage (paused while guest is signing)
  useEffect(() => {
    if (stage !== "preview" || sigModalOpen) return;
    setAutoResetSec(defaultAutoReset);
    const timer = window.setInterval(() => {
      setAutoResetSec((prev) => {
        if (prev <= 1) {
          window.clearInterval(timer);
          resetToIdle();
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(timer);
  }, [stage, sigModalOpen, defaultAutoReset, resetToIdle]);

  const handleSecretCornerTap = () => {
    const now = Date.now();
    const recent = tapTimestampsRef.current.filter((ts) => now - ts < 3000);
    recent.push(now);
    tapTimestampsRef.current = recent;
    if (recent.length >= 5) {
      tapTimestampsRef.current = [];
      setPinInput("");
      setPinError(null);
      setPinModalOpen(true);
    }
  };

  const handlePinSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setPinError(null);
    try {
      const res = await api.verifyPin(pinInput);
      if (res.valid) {
        setPinModalOpen(false);
        navigate("/admin");
      } else {
        setPinError("PIN 码错误，请重试");
        setPinInput("");
      }
    } catch {
      setPinError("无法连接本地服务");
    }
  };

  const handleStartCapture = async (mode: "photo" | "boomerang" = "photo") => {
    if (stage !== "idle") return;
    setErrorMsg(null);
    setCaptureMode(mode);
    setStage("capturing");

    try {
      const started = await api.startSession();
      const totalShots =
        mode === "boomerang"
          ? 4
          : (started.template?.shot_count ?? health?.active_template.shot_count ?? 1);
      const countdownSec = health?.active_event.countdown_seconds ?? 3;
      setShotProgress({ current: 0, total: totalShots });

      if (mode === "boomerang") {
        // Single 3-2-1 countdown followed by rapid 4-frame motion burst
        for (let c = countdownSec; c >= 1; c -= 1) {
          setCountdown(c);
          await sleep(800);
        }
        setCountdown(null);
        for (let i = 1; i <= totalShots; i += 1) {
          setShotProgress({ current: i, total: totalShots });
          setFlashActive(true);
          await api.captureShot(started.id);
          await sleep(160);
          setFlashActive(false);
          if (i < totalShots) {
            await sleep(220);
          }
        }
      } else {
        for (let i = 1; i <= totalShots; i += 1) {
          setShotProgress({ current: i, total: totalShots });
          for (let c = countdownSec; c >= 1; c -= 1) {
            setCountdown(c);
            await sleep(850);
          }
          setCountdown(null);
          setFlashActive(true);
          await api.captureShot(started.id);
          await sleep(220);
          setFlashActive(false);
          if (i < totalShots) {
            await sleep(500);
          }
        }
      }

      setStage("compositing");
      const finalized = await api.finalizeSession(started.id);
      setSession(finalized);
      setPreviewTab(mode === "boomerang" && finalized.gif_url ? "gif" : "photo");
      setCopies(1);
      setPrintJob(finalized.auto_print_job ?? null);
      setStage("preview");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "拍摄过程出错，请重试");
      setStage("idle");
    }
  };

  const handlePrint = async () => {
    if (!session || printingBusy) return;
    setPrintingBusy(true);
    setErrorMsg(null);
    setAutoResetSec(defaultAutoReset);
    try {
      const job = await api.createPrintJob(session.id, copies);
      setPrintJob(job);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "提交打印失败");
    } finally {
      setPrintingBusy(false);
    }
  };

  const maxCopies = health?.active_event.max_copies ?? 4;
  const monogram = health?.active_event.monogram || "A&B";
  const lanBase = resolveLanBaseUrl(health);
  const downloadQrUrl = session ? `${lanBase}${session.download_url}` : "";

  const uiTheme = health?.active_event.ui_theme ?? "obsidian_gold";

  return (
    <div className="booth-root" data-theme={uiTheme}>
      {/* Hidden top-left 5-tap admin trigger */}
      <button
        type="button"
        aria-label="Admin Hidden Trigger"
        className="secret-corner-btn"
        onClick={handleSecretCornerTap}
      />

      {flashActive && <div className="shutter-flash" />}

      {stage === "idle" && (
        <div className="booth-idle" onClick={() => void handleStartCapture("photo")}>
          <div className="booth-frame-outer" />
          <div className="booth-frame-inner" />

          <AtelierCrest label={monogram} />
          <div className="booth-eyebrow">ALPHABOOTH &nbsp;•&nbsp; ATELIER EDITION</div>

          <h1 className="booth-title">{health?.active_event.name ?? "Wedding Gala & Celebration"}</h1>
          {health?.active_event.event_date && (
            <div className="booth-date-line">{health.active_event.event_date}</div>
          )}

          <BotanicalDivider />

          <div className="booth-template-pill">
            {health?.active_template.name ?? "4×6 时尚三宫格"} &nbsp;•&nbsp;{" "}
            {health?.active_template.shot_count ?? 3} 连拍 &nbsp;•&nbsp; 300 DPI + BOOMERANG GIF
          </div>

          <div className="booth-cta-group">
            <button
              type="button"
              className="btn-primary btn-giant"
              onClick={(e) => {
                e.stopPropagation();
                void handleStartCapture("photo");
              }}
            >
              点击屏幕开始拍摄
            </button>
            <button
              type="button"
              className="btn-secondary btn-boomerang"
              onClick={(e) => {
                e.stopPropagation();
                void handleStartCapture("boomerang");
              }}
            >
              录制 Boomerang 极速动图 (4连拍)
            </button>
          </div>

          {errorMsg && <div className="alert-error">{errorMsg}</div>}

          <div className="booth-footer-strip">
            <span>
              <span
                className={`status-dot ${health?.camera.connected ? "status-dot-ok" : "status-dot-off"}`}
              />
              相机 {health?.camera.connected ? "已就绪" : "未连接"}
            </span>
            <span>|</span>
            <span>
              <span
                className={`status-dot ${health?.printer.connected ? "status-dot-ok" : "status-dot-off"}`}
              />
              DNP 打印机{" "}
              {health?.printer.connected
                ? `已就绪 · 余纸 ${health.printer.media_remaining ?? "--"}`
                : "未连接"}
            </span>
          </div>
        </div>
      )}

      {stage === "capturing" && (
        <div className="booth-liveview-stage">
          <div className="liveview-topbar">
            <span>
              {captureMode === "boomerang" ? "BOOMERANG 极速动图 · " : ""}第{" "}
              {shotProgress.current} / {shotProgress.total} 张
            </span>
            <span>
              {captureMode === "boomerang" ? "保持动态动作 · 连续抓拍中" : "请看镜头 · 展露最美笑容"}
            </span>
          </div>

          <div className="liveview-frame-wrap">
            <img
              src="/api/camera/liveview"
              alt="Camera LiveView"
              className="liveview-mirrored"
            />
            {countdown !== null && <div className="countdown-overlay">{countdown}</div>}
          </div>
        </div>
      )}

      {stage === "compositing" && (
        <div className="booth-center-status">
          <div className="spinner" />
          <h2>正在精修合成 300 DPI 相片与 Boomerang 动图...</h2>
          <p className="muted-text">请稍候片刻</p>
        </div>
      )}

      {stage === "preview" && session && (
        <div className="booth-preview">
          <div className="preview-left preview-left-col">
            {session.gif_url && (
              <div className="preview-media-tabs">
                <button
                  type="button"
                  className={previewTab === "photo" ? "tab-active" : "tab-btn"}
                  onClick={() => {
                    setPreviewTab("photo");
                    setAutoResetSec(defaultAutoReset);
                  }}
                >
                  300 DPI 典藏相片
                </button>
                <button
                  type="button"
                  className={previewTab === "gif" ? "tab-active" : "tab-btn"}
                  onClick={() => {
                    setPreviewTab("gif");
                    setAutoResetSec(defaultAutoReset);
                  }}
                >
                  Boomerang 动图 (GIF)
                </button>
              </div>
            )}
            {previewTab === "gif" && session.gif_url ? (
              <img
                src={session.gif_url}
                alt="Boomerang GIF Preview"
                className="preview-composite-img"
              />
            ) : (
              session.image_url && (
                <img
                  src={imgVersion ? `${session.image_url}?v=${imgVersion}` : session.image_url}
                  alt="300 DPI Composite Preview"
                  className="preview-composite-img"
                />
              )
            )}
          </div>

          <div className="preview-right">
            <div className="preview-heading-block">
              <AtelierCrest label={monogram} />
              <h2>拍摄完成</h2>
              <div className="preview-sub-eyebrow">PREVIEW &amp; PRINT STATION</div>
            </div>

            <div className="copy-selector">
              <div className="copy-controls">
                <button
                  type="button"
                  className="btn-secondary btn-icon"
                  onClick={() => {
                    setCopies((c) => Math.max(1, c - 1));
                    setAutoResetSec(defaultAutoReset);
                  }}
                >
                  −
                </button>
                <span className="copy-value">{copies} 份</span>
                <button
                  type="button"
                  className="btn-secondary btn-icon"
                  onClick={() => {
                    setCopies((c) => (maxCopies > 0 ? Math.min(maxCopies, c + 1) : Math.min(999, c + 1)));
                    setAutoResetSec(defaultAutoReset);
                  }}
                >
                  +
                </button>
              </div>
              <div className="small-note">宾客专属热升华纪念相片</div>
            </div>

            <div className="form-row-2">
              <button
                type="button"
                className="btn-secondary btn-large"
                onClick={() => {
                  setPreviewTab("photo");
                  setSigModalOpen(true);
                }}
              >
                手写签名 / 祝福
              </button>
              <button
                type="button"
                className="btn-primary btn-large"
                disabled={printingBusy}
                onClick={() => void handlePrint()}
              >
                {printingBusy ? "提交中..." : `立即打印 (${copies} 份)`}
              </button>
            </div>

            {printJob && (
              <div className={`print-status-pill status-${printJob.status}`}>
                {printJob.status === "queued" && "已加入队列，等待打印..."}
                {printJob.status === "printing" && "DNP 热升华正在极速出片..."}
                {printJob.status === "completed" && "打印完成，请在出纸口领取您的典藏相片"}
                {printJob.status === "failed" &&
                  `打印异常：${printJob.error_message ?? "请联系现场工作人员"}`}
                {printJob.status === "cancelled" && "打印任务已取消"}
              </div>
            )}

            <div className="preview-qr-row">
              <QrCodeBox value={downloadQrUrl} size={126} />
              <div className="preview-qr-copy">
                <h4>扫码保存原图</h4>
                <p>局域网直连 · 300 DPI 高清原片</p>
                <p style={{ marginTop: 4 }}>零流量秒级保存至手机相册</p>
              </div>
            </div>

            {errorMsg && <div className="alert-error">{errorMsg}</div>}

            <button type="button" className="btn-secondary btn-large" onClick={resetToIdle}>
              完成并返回首页 ({autoResetSec}s)
            </button>

            <div className="preview-archival-note">
              ATELIER EDITORIAL PRINT · 300 DPI ARCHIVAL PAPER
            </div>
          </div>
        </div>
      )}

      {sigModalOpen && session?.image_url && (
        <SignatureModal
          imageUrl={imgVersion ? `${session.image_url}?v=${imgVersion}` : session.image_url}
          onCancel={() => setSigModalOpen(false)}
          onSave={async (pngDataUrl) => {
            await api.applySessionSignature(session.id, pngDataUrl);
            setImgVersion(Date.now());
            setPreviewTab("photo");
            setSigModalOpen(false);
          }}
        />
      )}

      {pinModalOpen && (
        <div className="modal-backdrop" onClick={() => setPinModalOpen(false)}>
          <div className="modal-card modal-pin" onClick={(e) => e.stopPropagation()}>
            <AtelierCrest label="PIN" />
            <h3>操作员后台验证</h3>
            <p className="muted-text">请输入管理员 PIN 码（默认 1234）</p>
            <form onSubmit={(e) => void handlePinSubmit(e)}>
              <input
                type="password"
                inputMode="numeric"
                className="text-input pin-input"
                value={pinInput}
                onChange={(e) => setPinInput(e.target.value)}
                placeholder="••••"
                autoFocus
              />
              {pinError && <div className="alert-error">{pinError}</div>}
              <div className="modal-actions">
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => setPinModalOpen(false)}
                >
                  取消
                </button>
                <button type="submit" className="btn-primary">
                  进入后台
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
