import { useCallback, useEffect, useState } from "react";
import { api, connectEventSocket, resolveLanBaseUrl } from "../api/client";
import { QrCodeBox } from "../components/QrCodeBox";
import type { HealthResponse, SessionItem } from "../types";

export function SharePage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [wsConnected, setWsConnected] = useState(false);
  const [selected, setSelected] = useState<SessionItem | null>(null);

  // Reprint & offline share state inside modal
  const [reprintCopies, setReprintCopies] = useState(1);
  const [reprintFeedback, setReprintFeedback] = useState<string | null>(null);
  const [shareChannel, setShareChannel] = useState<"email" | "whatsapp">("email");
  const [recipient, setRecipient] = useState("");
  const [shareFeedback, setShareFeedback] = useState<string | null>(null);

  const loadInitial = useCallback(async () => {
    try {
      const [h, list] = await Promise.all([api.getHealth(), api.listSessions(80)]);
      setHealth(h);
      setSessions(list);
    } catch {
      // Keep existing UI state
    }
  }, []);

  useEffect(() => {
    void loadInitial();
    const disconnect = connectEventSocket((msg) => {
      if (msg.type === "session_ready") {
        const incoming = msg.payload as SessionItem;
        setSessions((prev) => {
          if (prev.some((s) => s.id === incoming.id)) return prev;
          return [incoming, ...prev];
        });
      } else if (msg.type === "event_updated") {
        void loadInitial();
      }
    }, setWsConnected);
    return disconnect;
  }, [loadInitial]);

  const openSession = (item: SessionItem) => {
    setSelected(item);
    setReprintCopies(1);
    setReprintFeedback(null);
    setShareFeedback(null);
    setRecipient("");
  };

  const handleReprint = async () => {
    if (!selected) return;
    setReprintFeedback("正在提交打印队列...");
    try {
      await api.createPrintJob(selected.id, reprintCopies);
      setReprintFeedback(`已提交补打 ${reprintCopies} 份至 DNP 打印队列`);
    } catch (err) {
      setReprintFeedback(err instanceof Error ? err.message : "提交补打失败");
    }
  };

  const handleOfflineShare = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected || !recipient.trim()) return;
    setShareFeedback("正在加入离线发送队列...");
    try {
      await api.createShare(selected.id, shareChannel, recipient.trim());
      setShareFeedback("已加入离线队列，联网后自动补发！");
      setRecipient("");
    } catch (err) {
      setShareFeedback(err instanceof Error ? err.message : "提交失败");
    }
  };

  const lanBase = resolveLanBaseUrl(health);

  return (
    <div className="share-root">
      <header className="share-header">
        <div>
          <h1>{health?.active_event.name ?? "AlphaBooth 独立分享台"}</h1>
          <p className="muted-text">点击任意照片即可扫码保存原图、一键补打或登记离线邮件发送</p>
        </div>
        <div className="share-status-group">
          <span className={`pill ${wsConnected ? "pill-ok" : "pill-warn"}`}>
            {wsConnected ? "实时相册同步中" : "正在重连局域网..."}
          </span>
          <span className="pill">共 {sessions.length} 组照片</span>
        </div>
      </header>

      {sessions.length === 0 ? (
        <div className="empty-gallery">
          <h2>等待宾客拍摄第一组照片...</h2>
          <p className="muted-text">主拍摄台完成拍摄后，成片将通过局域网秒级同步至此相册墙</p>
        </div>
      ) : (
        <main className="gallery-grid">
          {sessions.map((item) => (
            <button
              key={item.id}
              type="button"
              className="gallery-card"
              onClick={() => openSession(item)}
            >
              {item.thumb_url && (
                <img
                  src={item.thumb_url}
                  alt={item.id}
                  loading="lazy"
                  className="gallery-thumb"
                />
              )}
              <div className="gallery-card-meta">
                <span>{item.template_name || item.template_id}</span>
                <span>{new Date(item.created_at).toLocaleTimeString()}</span>
              </div>
            </button>
          ))}
        </main>
      )}

      {selected && (
        <div className="modal-backdrop" onClick={() => setSelected(null)}>
          <div className="modal-card modal-share" onClick={(e) => e.stopPropagation()}>
            <div className="share-modal-left">
              {selected.image_url && (
                <img
                  src={selected.image_url}
                  alt={selected.id}
                  className="share-modal-img"
                />
              )}
            </div>

            <div className="share-modal-right">
              <div className="modal-header-row">
                <h3>照片分享与补打</h3>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => setSelected(null)}
                >
                  关闭
                </button>
              </div>

              <QrCodeBox
                value={`${lanBase}${selected.download_url}`}
                size={164}
                caption="宾客手机扫码下载 300 DPI 原图"
              />

              <div className="share-panel-box">
                <h4>一键补打 (DNP DS-RX1HS)</h4>
                <div className="reprint-row">
                  <div className="copy-controls">
                    <button
                      type="button"
                      className="btn-secondary btn-icon"
                      onClick={() => setReprintCopies((c) => Math.max(1, c - 1))}
                    >
                      −
                    </button>
                    <span className="copy-value">{reprintCopies} 份</span>
                    <button
                      type="button"
                      className="btn-secondary btn-icon"
                      onClick={() => setReprintCopies((c) => Math.min(4, c + 1))}
                    >
                      +
                    </button>
                  </div>
                  <button
                    type="button"
                    className="btn-primary"
                    onClick={() => void handleReprint()}
                  >
                    提交补打
                  </button>
                </div>
                {reprintFeedback && <div className="feedback-text">{reprintFeedback}</div>}
              </div>

              <div className="share-panel-box">
                <h4>离线邮件 / WhatsApp 队列</h4>
                <form onSubmit={(e) => void handleOfflineShare(e)} className="share-form">
                  <div className="channel-tabs">
                    <button
                      type="button"
                      className={shareChannel === "email" ? "tab-active" : "tab-btn"}
                      onClick={() => setShareChannel("email")}
                    >
                      邮箱 Email
                    </button>
                    <button
                      type="button"
                      className={shareChannel === "whatsapp" ? "tab-active" : "tab-btn"}
                      onClick={() => setShareChannel("whatsapp")}
                    >
                      WhatsApp
                    </button>
                  </div>
                  <input
                    type={shareChannel === "email" ? "email" : "tel"}
                    className="text-input"
                    value={recipient}
                    onChange={(e) => setRecipient(e.target.value)}
                    placeholder={
                      shareChannel === "email"
                        ? "输入宾客邮箱 (如 guest@example.com)"
                        : "输入 WhatsApp 号码 (如 +60123456789)"
                    }
                    required
                  />
                  <button type="submit" className="btn-secondary">
                    加入离线发送队列
                  </button>
                </form>
                {shareFeedback && <div className="feedback-text">{shareFeedback}</div>}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
