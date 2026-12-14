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

  // New event creation form
  const [newEventName, setNewEventName] = useState("");
  const [newEventTpl, setNewEventTpl] = useState("4x6_grid3");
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
          <Link to="/booth" className="btn-secondary">
            返回拍摄端 (/booth)
          </Link>
          <Link to="/share" className="btn-secondary">
            打开分享台 (/share)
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

      {/* Event & template configuration */}
      <section className="admin-two-col">
        <div className="card">
          <h3>当前活动与 300 DPI 模板切换</h3>
          <p className="muted-text">
            当前激活活动：<strong>{health?.active_event.name}</strong>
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

          <h4 className="section-subhead">切换或新建活动</h4>
          <div className="event-list">
            {events.map((evt) => (
              <div key={evt.id} className="event-row">
                <div>
                  <strong>{evt.name}</strong>
                  <span className="small-note"> ({evt.active_template_id})</span>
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

        {/* Print Queue Monitor */}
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

          <h4 className="section-subhead">离线分享队列（待联网补发：{shares.length}）</h4>
          {shares.length === 0 ? (
            <p className="muted-text">暂无待发送记录</p>
          ) : (
            <div className="share-queue-list">
              {shares.slice(0, 8).map((s) => (
                <div key={s.id} className="event-row">
                  <span>
                    [{s.channel}] {s.recipient}
                  </span>
                  <span className="pill">{s.status}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
