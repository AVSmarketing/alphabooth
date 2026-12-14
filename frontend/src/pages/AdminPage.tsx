import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, connectEventSocket } from "../api/client";
import { QrCodeBox } from "../components/QrCodeBox";
import type {
  EventItem,
  HealthResponse,
  PrintJobItem,
  ShareItem,
  TemplateItem,
} from "../types";

export function AdminPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [events, setEvents] = useState<EventItem[]>([]);
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [printJobs, setPrintJobs] = useState<PrintJobItem[]>([]);
  const [shares, setShares] = useState<ShareItem[]>([]);
  const [wsConnected, setWsConnected] = useState(false);

  // Event creation & V1 commercial controls
  const [newEventName, setNewEventName] = useState("");
  const [newEventTpl, setNewEventTpl] = useState("4x6_grid3");
  const [overlayUploading, setOverlayUploading] = useState(false);
  const [overlayCacheBust, setOverlayCacheBust] = useState(0);
  const [bgmUploading, setBgmUploading] = useState(false);
  const [bgmCacheBust, setBgmCacheBust] = useState(0);
  const [includeRawExport, setIncludeRawExport] = useState(true);
  const [flushingShares, setFlushingShares] = useState(false);
  const [statusToast, setStatusToast] = useState<string | null>(null);

  const refreshAll = useCallback(async () => {
    try {
      const [h, evts, tpls, jobs, shareList] = await Promise.all([
        api.getHealth(),
        api.listEvents(),
        api.listTemplates(),
        api.listPrintJobs(40),
        api.listShares(30),
      ]);
      setHealth(h);
      setEvents(evts);
      setTemplates(tpls);
      setPrintJobs(jobs);
      setShares(shareList);
    } catch {
      // Keep last state
    }
  }, []);

  useEffect(() => {
    void refreshAll();
    const disconnect = connectEventSocket((msg) => {
      if (msg.type === "print_job_updated") {
        const updated = msg.payload as PrintJobItem;
        setPrintJobs((prev) => {
          const exists = prev.some((j) => j.id === updated.id);
          if (!exists) return [updated, ...prev];
          return prev.map((j) => (j.id === updated.id ? updated : j));
        });
        void api.getHealth().then(setHealth).catch(() => undefined);
      } else if (msg.type === "share_updated") {
        const updated = msg.payload as ShareItem;
        setShares((prev) => {
          const exists = prev.some((s) => s.id === updated.id);
          if (!exists) return [updated, ...prev];
          return prev.map((s) => (s.id === updated.id ? updated : s));
        });
        void api.getHealth().then(setHealth).catch(() => undefined);
      } else if (msg.type === "session_ready" || msg.type === "event_updated") {
        void refreshAll();
      }
    }, setWsConnected);
    return disconnect;
  }, [refreshAll]);

  const handleSwitchTemplate = async (templateId: string) => {
    if (!health) return;
    try {
      await api.updateEvent(health.active_event.id, { active_template_id: templateId });
      setStatusToast(`已切换当前模板为 ${templateId}`);
      await refreshAll();
    } catch (err) {
      setStatusToast(err instanceof Error ? err.message : "切换模板失败");
    }
  };

  const handleActivateEvent = async (eventId: string) => {
    try {
      await api.activateEvent(eventId);
      setStatusToast("已切换当前现场活动");
      await refreshAll();
    } catch (err) {
      setStatusToast(err instanceof Error ? err.message : "切换活动失败");
    }
  };

  const handleCreateEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newEventName.trim()) return;
    try {
      await api.createEvent({
        name: newEventName.trim(),
        active_template_id: newEventTpl,
        countdown_seconds: 3,
        max_copies: 4,
        activate: true,
      });
      setNewEventName("");
      setStatusToast("新活动已创建并激活");
      await refreshAll();
    } catch (err) {
      setStatusToast(err instanceof Error ? err.message : "创建活动失败");
    }
  };

  const handleOverlayUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || !health) return;
    setOverlayUploading(true);
    try {
      await api.uploadEventOverlay(health.active_event.id, file);
      setOverlayCacheBust(Date.now());
      setStatusToast("自定义 PNG 透明相框已上传并生效！");
      await refreshAll();
    } catch (err) {
      setStatusToast(err instanceof Error ? err.message : "上传 PNG 相框失败");
    } finally {
      setOverlayUploading(false);
    }
  };

  const handleDeleteOverlay = async () => {
    if (!health) return;
    try {
      await api.deleteEventOverlay(health.active_event.id);
      setStatusToast("已移除自定义相框，恢复默认模板样式");
      await refreshAll();
    } catch (err) {
      setStatusToast(err instanceof Error ? err.message : "移除相框失败");
    }
  };

  const handleBgmUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || !health) return;
    setBgmUploading(true);
    try {
      await api.uploadEventBgm(health.active_event.id, file);
      setBgmCacheBust(Date.now());
      setStatusToast("大屏投影背景音乐已上传并生效！");
      await refreshAll();
    } catch (err) {
      setStatusToast(err instanceof Error ? err.message : "上传背景音乐失败");
    } finally {
      setBgmUploading(false);
    }
  };

  const handleDeleteBgm = async () => {
    if (!health) return;
    try {
      await api.deleteEventBgm(health.active_event.id);
      setStatusToast("已移除自定义音乐，大屏将使用内置离线婚礼钢琴曲");
      await refreshAll();
    } catch (err) {
      setStatusToast(err instanceof Error ? err.message : "移除背景音乐失败");
    }
  };

  const handleFlushShares = async () => {
    setFlushingShares(true);
    try {
      const res = await api.flushShares();
      setStatusToast(res.message);
      await refreshAll();
    } catch (err) {
      setStatusToast(err instanceof Error ? err.message : "补发分享队列失败");
    } finally {
      setFlushingShares(false);
    }
  };

  const handleRetryShare = async (shareId: string) => {
    try {
      await api.retryShare(shareId);
      setStatusToast(`分享任务 ${shareId} 已重新排队`);
      await refreshAll();
    } catch (err) {
      setStatusToast(err instanceof Error ? err.message : "重试分享失败");
    }
  };

  const handleRetryJob = async (jobId: string) => {
    try {
      await api.retryPrintJob(jobId);
      setStatusToast(`任务 ${jobId} 已重新排队`);
    } catch (err) {
      setStatusToast(err instanceof Error ? err.message : "重试失败");
    }
  };

  const handleCancelJob = async (jobId: string) => {
    try {
      await api.cancelPrintJob(jobId);
      setStatusToast(`任务 ${jobId} 已取消`);
    } catch (err) {
      setStatusToast(err instanceof Error ? err.message : "取消失败");
    }
  };

  const primaryShareUrl = health?.network.share_urls[0] ?? `${window.location.origin}/share`;
  const activeEvent = health?.active_event ?? null;
  const exportZipUrl = activeEvent
    ? api.getEventExportUrl(activeEvent.id, includeRawExport)
    : "#";

  return (
    <div className="admin-root">
      <header className="admin-header">
        <div>
          <h1>AlphaBooth 操作员控制台</h1>
          <p className="muted-text">
            100% 离线模式 · SQLite {health?.sqlite_journal_mode.toUpperCase() ?? "WAL"} ·{" "}
            {wsConnected ? "WebSocket 已连接" : "重连中..."}
          </p>
        </div>
        <div className="admin-nav">
          <Link to="/launcher" className="btn-secondary">
            活动大厅 (/launcher)
          </Link>
          <Link to="/setup" className="btn-secondary">
            + 新建活动向导
          </Link>
          <Link to="/booth" className="btn-secondary">
            拍摄端 (/booth)
          </Link>
          <Link to="/share" className="btn-secondary">
            分享台 (/share)
          </Link>
          <Link to="/slideshow" className="btn-secondary">
            大屏投影 (/slideshow)
          </Link>
          <Link to="/analytics" className="btn-secondary">
            数据战报 (/analytics)
          </Link>
          <Link to="/editor" className="btn-secondary">
            模板编辑器 (/editor)
          </Link>
          <button type="button" className="btn-primary" onClick={() => void refreshAll()}>
            刷新状态
          </button>
        </div>
      </header>

      {health?.disk.low_disk_warning && (
        <div className="disk-danger-banner">
          警告：本地磁盘可用空间仅剩 {health.disk.free_gb} GB（低于{" "}
          {health.disk.warning_threshold_gb} GB 安全红线），请立即清理或归档历史场次！
        </div>
      )}

      {statusToast && <div className="toast-banner">{statusToast}</div>}

      {/* Health cards */}
      <section className="health-grid">
        <div className="card">
          <div className="card-label">主相机 (CameraProvider)</div>
          <div className={`card-value ${health?.camera.connected ? "text-ok" : "text-danger"}`}>
            {health?.camera.connected ? "已连接" : "未连接"}
          </div>
          <div className="muted-text">{health?.camera.model ?? "--"}</div>
          <div className="small-note">{health?.camera.message}</div>
        </div>

        <div className="card">
          <div className="card-label">热升华打印机 (DNP DS-RX1HS)</div>
          <div className={`card-value ${health?.printer.connected ? "text-ok" : "text-danger"}`}>
            {health?.printer.connected ? health.printer.state.toUpperCase() : "离线"}
          </div>
          <div className="muted-text">
            剩余纸张：{health?.printer.media_remaining ?? "未知"} 张
          </div>
          <div className="small-note">{health?.printer.model}</div>
        </div>

        <div className="card">
          <div className="card-label">SSD 磁盘空间</div>
          <div
            className={`card-value ${health?.disk.low_disk_warning ? "text-danger" : "text-ok"}`}
          >
            {health?.disk.free_gb ?? "--"} GB 可用
          </div>
          <div className="muted-text">
            预警阈值：{health?.disk.warning_threshold_gb ?? 20} GB
          </div>
          <div className="small-note">
            已拍 {health?.stats.ready_sessions ?? 0} 组 · 离线分享待发{" "}
            {health?.stats.pending_shares ?? 0} 条
          </div>
        </div>

        <div className="card lan-card">
          <div>
            <div className="card-label">iPad 分享台局域网地址</div>
            <div className="lan-url">{primaryShareUrl}</div>
            <div className="small-note">
              全部局域网 IP：{health?.network.lan_ips.join(", ") ?? "--"}
            </div>
          </div>
          <QrCodeBox value={primaryShareUrl} size={96} />
        </div>
      </section>

      {/* Event, template, PNG overlay & archive export */}
      <section className="admin-two-col">
        <div className="card">
          <h3>当前活动与 300 DPI 模板切换</h3>
          <p className="muted-text">
            当前激活活动：<strong>{activeEvent?.name}</strong>
          </p>

          <div className="template-grid">
            {templates.map((tpl) => {
              const active = health?.active_template.id === tpl.id;
              return (
                <button
                  key={tpl.id}
                  type="button"
                  className={`template-card ${active ? "template-card-active" : ""}`}
                  onClick={() => void handleSwitchTemplate(tpl.id)}
                >
                  <div className="template-title">{tpl.name}</div>
                  <div className="small-note">
                    {tpl.canvas_width}×{tpl.canvas_height} @ {tpl.dpi} DPI
                  </div>
                  <div className="small-note">
                    {tpl.shot_count} 连拍 · 队列：{tpl.paper_size}
                  </div>
                </button>
              );
            })}
          </div>

          {/* Custom PNG Transparent Overlay */}
          <div className="v1-box">
            <div className="v1-box-header">
              <div>
                <strong>自定义 PNG 透明相框（Overlay）</strong>
                <div className="small-note">
                  支持 1800×1200 (4×6) 或 1200×1800 (2×6) 透明 PNG，合成时自动叠加于成片顶层
                </div>
              </div>
              <div className="row-actions">
                <label className="btn-primary btn-sm file-input-btn">
                  {overlayUploading ? "上传中..." : "上传 PNG 相框"}
                  <input
                    type="file"
                    accept="image/png"
                    className="file-input-hidden"
                    disabled={overlayUploading}
                    onChange={(e) => void handleOverlayUpload(e)}
                  />
                </label>
                {activeEvent?.overlay_url && (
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

            {activeEvent?.overlay_url ? (
              <div className="overlay-preview-wrap">
                <img
                  src={`${activeEvent.overlay_url}?t=${overlayCacheBust}`}
                  alt="Custom Event Overlay"
                  className="overlay-preview-img"
                />
              </div>
            ) : (
              <div className="small-note">当前未上传自定义相框，使用模板默认页脚样式。</div>
            )}
          </div>

          {/* Big-Screen Slideshow & Background Music (BGM) */}
          <div className="v1-box">
            <div className="v1-box-header">
              <div>
                <strong>大屏实时投影背景音乐（BGM）</strong>
                <div className="small-note">
                  支持 MP3 / WAV / M4A / OGG（最大 30MB），在 /slideshow 投影大屏循环播放
                </div>
              </div>
              <div className="row-actions">
                <Link to="/slideshow" className="btn-secondary btn-sm">
                  打开大屏投影
                </Link>
                <label className="btn-primary btn-sm file-input-btn">
                  {bgmUploading ? "上传中..." : "上传背景音乐"}
                  <input
                    type="file"
                    accept=".mp3,.wav,.m4a,.ogg,audio/*"
                    className="file-input-hidden"
                    disabled={bgmUploading}
                    onChange={(e) => void handleBgmUpload(e)}
                  />
                </label>
                {activeEvent?.bgm_url && (
                  <button
                    type="button"
                    className="btn-secondary btn-sm"
                    onClick={() => void handleDeleteBgm()}
                  >
                    移除音乐
                  </button>
                )}
              </div>
            </div>

            {activeEvent?.bgm_url ? (
              <audio
                controls
                className="bgm-audio-preview"
                src={`${activeEvent.bgm_url}?t=${bgmCacheBust}`}
              />
            ) : (
              <div className="small-note">
                当前未上传自定义音乐，大屏投影将自动播放内置 100% 离线婚礼钢琴背景乐。
              </div>
            )}
          </div>

          {/* One-click ZIP archive export */}
          <div className="v1-box">
            <div className="v1-box-header">
              <div>
                <strong>活动照片一键打包归档（ZIP）</strong>
                <div className="small-note">
                  包含全部 300 DPI 成片、可选相机原图以及宾客分享名单 `shares.csv`
                </div>
              </div>
              <div className="row-actions">
                <label className="checkbox-label">
                  <input
                    type="checkbox"
                    checked={includeRawExport}
                    onChange={(e) => setIncludeRawExport(e.target.checked)}
                  />
                  包含原图
                </label>
                <a href={exportZipUrl} className="btn-primary btn-sm" download>
                  下载 ZIP 归档
                </a>
              </div>
            </div>
          </div>

          <h4 className="section-subhead">切换或新建活动</h4>
          <div className="event-list">
            {events.map((evt) => (
              <div key={evt.id} className="event-row">
                <div>
                  <strong>{evt.name}</strong>
                  <span className="small-note">
                    {" "}
                    ({evt.active_template_id}
                    {evt.overlay_url ? " · 已配置相框" : ""})
                  </span>
                </div>
                {evt.is_active ? (
                  <span className="pill pill-ok">当前使用中</span>
                ) : (
                  <button
                    type="button"
                    className="btn-secondary btn-sm"
                    onClick={() => void handleActivateEvent(evt.id)}
                  >
                    切换激活
                  </button>
                )}
              </div>
            ))}
          </div>

          <form className="inline-form" onSubmit={(e) => void handleCreateEvent(e)}>
            <input
              type="text"
              className="text-input"
              placeholder="新建活动名称（如：Jason & Amy 婚礼晚宴）"
              value={newEventName}
              onChange={(e) => setNewEventName(e.target.value)}
            />
            <select
              className="text-input select-tpl"
              value={newEventTpl}
              onChange={(e) => setNewEventTpl(e.target.value)}
            >
              {templates.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
            <button type="submit" className="btn-primary">
              新建并激活
            </button>
          </form>
        </div>

        {/* Print Queue & Offline Share Queue Monitor */}
        <div className="card">
          <h3>持久化打印队列监控 (SQLite)</h3>
          {printJobs.length === 0 ? (
            <p className="muted-text">暂无打印任务</p>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>任务 ID</th>
                    <th>规格</th>
                    <th>份数</th>
                    <th>状态</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {printJobs.map((job) => (
                    <tr key={job.id}>
                      <td>
                        <div>{job.id}</div>
                        <div className="small-note">{job.session_id}</div>
                      </td>
                      <td>{job.printer_profile}</td>
                      <td>{job.copies}</td>
                      <td>
                        <span className={`pill status-${job.status}`}>{job.status}</span>
                        {job.error_message && (
                          <div className="small-note text-danger">{job.error_message}</div>
                        )}
                      </td>
                      <td>
                        <div className="row-actions">
                          {(job.status === "failed" || job.status === "cancelled") && (
                            <button
                              type="button"
                              className="btn-primary btn-sm"
                              onClick={() => void handleRetryJob(job.id)}
                            >
                              重试
                            </button>
                          )}
                          {job.status === "queued" && (
                            <button
                              type="button"
                              className="btn-secondary btn-sm"
                              onClick={() => void handleCancelJob(job.id)}
                            >
                              取消
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="v1-box-header" style={{ marginTop: 22 }}>
            <h4 className="section-subhead" style={{ margin: 0 }}>
              离线分享队列（共 {shares.length} 条 · SMTP{" "}
              {health?.smtp_configured ? "已配置" : "纯离线暂存"}）
            </h4>
            <button
              type="button"
              className="btn-secondary btn-sm"
              disabled={flushingShares}
              onClick={() => void handleFlushShares()}
            >
              {flushingShares ? "补发中..." : "立即补发邮件队列"}
            </button>
          </div>

          {shares.length === 0 ? (
            <p className="muted-text">暂无待发送记录</p>
          ) : (
            <div className="share-queue-list" style={{ marginTop: 10 }}>
              {shares.slice(0, 12).map((s) => (
                <div key={s.id} className="event-row">
                  <div>
                    <span>
                      [{s.channel}] {s.recipient}
                    </span>
                    {s.error_message && (
                      <div className="small-note text-danger">{s.error_message}</div>
                    )}
                  </div>
                  <div className="row-actions">
                    <span className={`pill status-${s.status === "sent" ? "completed" : s.status}`}>
                      {s.status}
                    </span>
                    {s.status === "failed" && (
                      <button
                        type="button"
                        className="btn-primary btn-sm"
                        onClick={() => void handleRetryShare(s.id)}
                      >
                        重试
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
