import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { AtelierCrest } from "../components/LuxuryOrnaments";
import type { EventItem, HealthResponse } from "../types";

export function LauncherPage() {
  const navigate = useNavigate();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [events, setEvents] = useState<EventItem[]>([]);
  const [busyEventId, setBusyEventId] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [h, evts] = await Promise.all([api.getHealth(), api.listEvents()]);
      setHealth(h);
      setEvents(evts);
    } catch {
      // Keep last known state
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleLaunchBooth = async (eventId: string) => {
    setBusyEventId(eventId);
    try {
      await api.activateEvent(eventId);
      navigate("/booth");
    } finally {
      setBusyEventId(null);
    }
  };

  return (
    <div className="launcher-root">
      <div className="launcher-container">
        <header className="launcher-header">
          <div>
            <div className="booth-eyebrow">ALPHABOOTH PRO &nbsp;•&nbsp; EVENT LAUNCHER</div>
            <h1>活动大厅与筹备中心</h1>
            <p className="muted-text">
              选择一场婚礼或商业活动继续运行，或通过 4 步向导快速建立新场次与独立相册路径
            </p>
          </div>
          <div className="admin-nav">
            <Link to="/admin" className="btn-secondary">
              操作员监控台 (/admin)
            </Link>
            <Link to="/share" className="btn-secondary">
              iPad 分享台 (/share)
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
            <Link to="/setup" className="btn-primary">
              + 新建活动（New Event）
            </Link>
          </div>
        </header>

        {/* Compact hardware readiness strip */}
        <section className="launcher-status-bar">
          <span>
            <span
              className={`status-dot ${health?.camera.connected ? "status-dot-ok" : "status-dot-off"}`}
            />
            相机：{health?.camera.model ?? "检测中..."}
          </span>
          <span>
            <span
              className={`status-dot ${health?.printer.connected ? "status-dot-ok" : "status-dot-off"}`}
            />
            打印机：DNP DS-RX1HS（余纸 {health?.printer.media_remaining ?? "--"} 张）
          </span>
          <span>
            <span
              className={`status-dot ${health?.disk.low_disk_warning ? "status-dot-off" : "status-dot-ok"}`}
            />
            本地磁盘：{health?.disk.free_gb ?? "--"} GB 可用
          </span>
        </section>

        {/* Event Cards Grid */}
        <section className="launcher-grid">
          <Link to="/setup" className="launcher-card launcher-card-new">
            <div className="launcher-plus">+</div>
            <h3>创建新活动</h3>
            <p className="muted-text">
              设置活动名称、日期、Album 独立存储路径、打印规格与自定义 PNG 相框
            </p>
          </Link>

          {events.map((evt) => (
            <div
              key={evt.id}
              className={`launcher-card ${evt.is_active ? "launcher-card-active" : ""}`}
            >
              <div className="launcher-card-top">
                <AtelierCrest label={evt.monogram || "A&B"} />
                <div className="launcher-card-badges">
                  {evt.is_active && <span className="pill pill-ok">当前激活</span>}
                  <span className="pill">{evt.active_template_id}</span>
                </div>
              </div>

              <h3 className="launcher-event-title">{evt.name}</h3>
              <div className="launcher-meta-row">
                <span>日期：{evt.event_date || "未指定"}</span>
                <span>·</span>
                <span>已拍 {evt.session_count ?? 0} 组</span>
              </div>
              <div className="launcher-album-path" title={evt.effective_album_dir || ""}>
                相册目录：{evt.effective_album_dir || "默认 data/sessions"}
              </div>
              <div className="small-note">
                倒计时 {evt.countdown_seconds}s ·{" "}
                {evt.auto_print_copies > 0
                  ? `拍完自动印 ${evt.auto_print_copies} 份`
                  : "宾客手动选份打印"}
                {evt.overlay_url ? " · 已配置自定义相框" : ""}
              </div>

              <div className="launcher-card-actions">
                <button
                  type="button"
                  className="btn-primary btn-sm"
                  disabled={busyEventId === evt.id}
                  onClick={() => void handleLaunchBooth(evt.id)}
                >
                  {busyEventId === evt.id ? "启动中..." : "进入拍摄端"}
                </button>
                <Link to={`/setup/${evt.id}`} className="btn-secondary btn-sm">
                  向导编辑
                </Link>
                <a
                  href={api.getEventExportUrl(evt.id, true)}
                  className="btn-secondary btn-sm"
                  download
                >
                  导出 ZIP
                </a>
              </div>
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}
