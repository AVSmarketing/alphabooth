import { useCallback, useEffect, useState } from "react";
import { api, connectEventSocket, resolveLanBaseUrl } from "../api/client";
import { QrCodeBox } from "../components/QrCodeBox";
import { SignatureModal } from "../components/SignatureModal";
import type { HealthResponse, SessionItem } from "../types";

type GalleryFilter = "all" | "4x6" | "2x6_cut";

export function SharePage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [wsConnected, setWsConnected] = useState(false);
  const [filter, setFilter] = useState<GalleryFilter>("all");
  const [selected, setSelected] = useState<SessionItem | null>(null);
  const [modalTab, setModalTab] = useState<"photo" | "gif">("photo");
  const [sigModalOpen, setSigModalOpen] = useState(false);
  const [imgBust, setImgBust] = useState(0);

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
      } else if (msg.type === "session_updated") {
        setImgBust(Date.now());
      } else if (msg.type === "event_updated") {
        void loadInitial();
      }
    }, setWsConnected);
    return disconnect;
  }, [loadInitial]);

  const openSession = (item: SessionItem) => {
    setSelected(item);
    setModalTab("photo");
    setReprintCopies(1);
    setReprintFeedback(null);
    setShareFeedback(null);
    setRecipient("");
  };

  const handleReprint = async () => {
    if (!selected) return;
    setReprintFeedback("正在提交 DNP 打印队列...");
    try {
      await api.createPrintJob(selected.id, reprintCopies);
      setReprintFeedback(`已提交补打 ${reprintCopies} 份至 DNP 热升华队列`);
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

  const filteredSessions = sessions.filter((s) => {
    if (filter === "all") return true;
    return s.paper_size === filter;
  });

  const lanBase = resolveLanBaseUrl(health);
  const uiTheme = health?.active_event.ui_theme ?? "obsidian_gold";

  return (
    <div className="share-root" data-theme={uiTheme}>
      <div className="share-container">
        <header className="share-header">
          <div className="share-header-left">
            共 {sessions.length} 组典藏相片
          </div>

          <div className="share-header-center">
            <h1>{health?.active_event.name ?? "Wedding Gala Gallery"}</h1>
            <div className="share-header-sub">ALPHABOOTH &nbsp;•&nbsp; GUEST SHARING ATELIER</div>
          </div>

          <div className="share-status-group">
            <span className={`pill ${wsConnected ? "pill-ok" : "pill-warn"}`}>
              <span className={`status-dot ${wsConnected ? "status-dot-ok" : "status-dot-off"}`} />
              {wsConnected ? "实时相册同步中" : "正在重连局域网..."}
            </span>
          </div>
        </header>

        <div className="share-filter-bar">
          <div className="filter-tabs">
            <button
              type="button"
              className={`filter-tab ${filter === "all" ? "filter-tab-active" : ""}`}
              onClick={() => setFilter("all")}
            >
              全部成片 ({sessions.length})
            </button>
            <button
              type="button"
              className={`filter-tab ${filter === "4x6" ? "filter-tab-active" : ""}`}
              onClick={() => setFilter("4x6")}
            >
              4×6 经典相片
            </button>
            <button
              type="button"
              className={`filter-tab ${filter === "2x6_cut" ? "filter-tab-active" : ""}`}
              onClick={() => setFilter("2x6_cut")}
            >
              2×6 四连拍纸条
            </button>
          </div>
          <div className="small-note">点击任意相片即可扫码下载原图与 Boomerang 动图、一键补打或离线邮寄</div>
        </div>

        {filteredSessions.length === 0 ? (
          <div className="empty-gallery">
            <h2>等待宾客拍摄第一组典藏相片</h2>
            <p className="muted-text">
              主拍摄台完成拍摄后，300 DPI 成片与 Boomerang 动图将通过局域网秒级同步至此画廊
            </p>
          </div>
        ) : (
          <main className="gallery-grid">
            {filteredSessions.map((item) => (
              <button
                key={item.id}
                type="button"
                className="gallery-card"
                onClick={() => openSession(item)}
              >
                <div className="gallery-print-frame">
                  {item.gif_url && <span className="gif-corner-badge">GIF</span>}
                  {item.thumb_url && (
                    <img
                      src={imgBust ? `${item.thumb_url}?v=${imgBust}` : item.thumb_url}
                      alt={item.id}
                      loading="lazy"
                      className="gallery-thumb"
                    />
                  )}
                </div>
                <div className="gallery-card-meta">
                  <span>{item.template_name || item.template_id}</span>
                  <span>·</span>
                  <span>{new Date(item.created_at).toLocaleTimeString()}</span>
                </div>
              </button>
            ))}
          </main>
        )}
      </div>

      {selected && (
        <div className="modal-backdrop" onClick={() => setSelected(null)}>
          <div className="modal-card modal-share" onClick={(e) => e.stopPropagation()}>
            <div className="share-modal-left">
              {selected.gif_url && (
                <div className="preview-media-tabs" style={{ marginBottom: 12 }}>
                  <button
                    type="button"
                    className={modalTab === "photo" ? "tab-active" : "tab-btn"}
                    onClick={() => setModalTab("photo")}
                  >
                    300 DPI 相片
                  </button>
                  <button
                    type="button"
                    className={modalTab === "gif" ? "tab-active" : "tab-btn"}
                    onClick={() => setModalTab("gif")}
                  >
                    Boomerang 动图
                  </button>
                </div>
              )}
              {modalTab === "gif" && selected.gif_url ? (
                <img
                  src={selected.gif_url}
                  alt={selected.id}
                  className="share-modal-img"
                />
              ) : (
                selected.image_url && (
                  <img
                    src={imgBust ? `${selected.image_url}?v=${imgBust}` : selected.image_url}
                    alt={selected.id}
                    className="share-modal-img"
                  />
                )
              )}
            </div>

            <div className="share-modal-right">
              <div className="modal-header-row">
                <h3>照片分享与补打</h3>
                <div className="row-actions">
                  {selected.image_url && (
                    <button
                      type="button"
                      className="btn-secondary btn-sm"
                      onClick={() => setSigModalOpen(true)}
                    >
                      手写签名
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn-secondary btn-sm"
                    onClick={() => setSelected(null)}
                  >
                    关闭
                  </button>
                </div>
              </div>

              <div className="preview-qr-row">
                <QrCodeBox value={`${lanBase}${selected.download_url}`} size={136} />
                <div className="preview-qr-copy">
                  <h4>扫码保存原图</h4>
                  <p>局域网直连 300 DPI 高清相片</p>
                </div>
              </div>

              <div className="share-panel-box">
                <h4>一键补打 · DNP DS-RX1HS</h4>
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
                      onClick={() => setReprintCopies((c) => Math.min(999, c + 1))}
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

      {sigModalOpen && selected?.image_url && (
        <SignatureModal
          imageUrl={imgBust ? `${selected.image_url}?v=${imgBust}` : selected.image_url}
          onCancel={() => setSigModalOpen(false)}
          onSave={async (pngDataUrl) => {
            await api.applySessionSignature(selected.id, pngDataUrl);
            setImgBust(Date.now());
            setModalTab("photo");
            setSigModalOpen(false);
          }}
        />
      )}
    </div>
  );
}
