import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, connectEventSocket, resolveLanBaseUrl } from "../api/client";
import { AtelierCrest, BotanicalDivider } from "../components/LuxuryOrnaments";
import { QrCodeBox } from "../components/QrCodeBox";
import type { HealthResponse, SessionItem, WsEventMessage } from "../types";
import { AmbientWeddingSynth } from "../utils/ambientMusic";

export function SlideshowPage() {
  const navigate = useNavigate();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [isPlaying, setIsPlaying] = useState(true);
  const [intervalSec, setIntervalSec] = useState<number>(6);
  const [mediaMode, setMediaMode] = useState<"photo" | "gif">("photo");
  const [wsConnected, setWsConnected] = useState(false);
  const [imageVersion, setImageVersion] = useState<number>(Date.now());
  const [justCapturedToast, setJustCapturedToast] = useState<boolean>(false);

  // Audio state
  const [musicEnabled, setMusicEnabled] = useState<boolean>(false);
  const [volume, setVolume] = useState<number>(0.55);
  const [showStartPrompt, setShowStartPrompt] = useState<boolean>(true);
  const [isFullscreen, setIsFullscreen] = useState<boolean>(false);
  const [controlsVisible, setControlsVisible] = useState<boolean>(true);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const synthRef = useRef<AmbientWeddingSynth | null>(null);
  const hideTimerRef = useRef<number | null>(null);
  const toastTimerRef = useRef<number | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [h, list] = await Promise.all([api.getHealth(), api.listSessions(120)]);
      setHealth(h);
      if (h.active_event.slideshow_interval_seconds) {
        setIntervalSec(h.active_event.slideshow_interval_seconds);
      }
      setSessions(list);
    } catch {
      // Retry on next WS event or manual reload
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Realtime WebSocket subscription
  useEffect(() => {
    const disconnect = connectEventSocket(
      (msg: WsEventMessage) => {
        if (msg.type === "session_ready") {
          const incoming = msg.payload as unknown as SessionItem;
          setSessions((prev) => [incoming, ...prev.filter((s) => s.id !== incoming.id)]);
          setCurrentIndex(0);
          setImageVersion(Date.now());
          setJustCapturedToast(true);
          if (toastTimerRef.current !== null) {
            window.clearTimeout(toastTimerRef.current);
          }
          toastTimerRef.current = window.setTimeout(() => {
            setJustCapturedToast(false);
          }, 5200);
        } else if (msg.type === "session_updated") {
          const updated = msg.payload as unknown as SessionItem;
          setSessions((prev) =>
            prev.map((s) => (s.id === updated.id ? { ...s, ...updated } : s)),
          );
          setImageVersion(Date.now());
        } else if (msg.type === "event_updated") {
          void loadData();
        }
      },
      (connected) => setWsConnected(connected),
    );
    return () => {
      disconnect();
      if (toastTimerRef.current !== null) {
        window.clearTimeout(toastTimerRef.current);
      }
    };
  }, [loadData]);

  // Auto-advance slideshow timer
  useEffect(() => {
    if (!isPlaying || sessions.length <= 1) return;
    const timer = window.setInterval(() => {
      setCurrentIndex((prev) => (prev + 1) % sessions.length);
    }, Math.max(3, intervalSec) * 1000);
    return () => window.clearInterval(timer);
  }, [isPlaying, intervalSec, sessions.length]);

  // Clamp index when list shrinks
  useEffect(() => {
    if (sessions.length > 0 && currentIndex >= sessions.length) {
      setCurrentIndex(0);
    }
  }, [sessions.length, currentIndex]);

  // Keyboard shortcuts (Space = pause/play, Left/Right = prev/next, F = fullscreen, M = mute)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.code === "Space") {
        e.preventDefault();
        setIsPlaying((p) => !p);
      } else if (e.code === "ArrowRight" && sessions.length > 0) {
        setCurrentIndex((prev) => (prev + 1) % sessions.length);
      } else if (e.code === "ArrowLeft" && sessions.length > 0) {
        setCurrentIndex((prev) => (prev - 1 + sessions.length) % sessions.length);
      } else if (e.key === "f" || e.key === "F") {
        void toggleFullscreen();
      } else if (e.key === "m" || e.key === "M") {
        setMusicEnabled((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [sessions.length]);

  // Track fullscreen changes
  useEffect(() => {
    const onFsChange = () => {
      setIsFullscreen(Boolean(document.fullscreenElement));
    };
    document.addEventListener("fullscreenchange", onFsChange);
    return () => document.removeEventListener("fullscreenchange", onFsChange);
  }, []);

  // Auto-hide HUD controls after 3s of mouse idle
  const bumpControls = useCallback(() => {
    setControlsVisible(true);
    if (hideTimerRef.current !== null) {
      window.clearTimeout(hideTimerRef.current);
    }
    hideTimerRef.current = window.setTimeout(() => {
      setControlsVisible(false);
    }, 3200);
  }, []);

  useEffect(() => {
    bumpControls();
    return () => {
      if (hideTimerRef.current !== null) {
        window.clearTimeout(hideTimerRef.current);
      }
    };
  }, [bumpControls]);

  const bgmUrl = health?.active_event.bgm_url ?? null;

  // Manage Custom <audio> vs Offline AmbientWeddingSynth
  useEffect(() => {
    if (!synthRef.current) {
      synthRef.current = new AmbientWeddingSynth();
    }
    const synth = synthRef.current;
    const audioEl = audioRef.current;

    synth.setVolume(volume);
    if (audioEl) {
      audioEl.volume = volume;
    }

    if (!musicEnabled) {
      synth.stop();
      if (audioEl) {
        audioEl.pause();
      }
      return;
    }

    if (bgmUrl && audioEl) {
      synth.stop();
      audioEl.play().catch(() => {
        // Fallback silently if autoplay is blocked until user gesture
      });
    } else {
      if (audioEl) {
        audioEl.pause();
      }
      synth.start();
    }
  }, [musicEnabled, bgmUrl, volume]);

  useEffect(() => {
    return () => {
      synthRef.current?.destroy();
    };
  }, []);

  const toggleFullscreen = async () => {
    try {
      if (!document.fullscreenElement) {
        await document.documentElement.requestFullscreen();
      } else {
        await document.exitFullscreen();
      }
    } catch {
      // Ignore fullscreen rejection on unsupported browsers
    }
  };

  const handleLaunchCinema = async () => {
    setShowStartPrompt(false);
    setMusicEnabled(true);
    if (!document.fullscreenElement) {
      try {
        await document.documentElement.requestFullscreen();
      } catch {
        // Fullscreen optional if blocked
      }
    }
  };

  const uiTheme = health?.active_event.ui_theme ?? "obsidian_gold";
  const eventName = health?.active_event.name ?? "AlphaBooth Live Projection";
  const eventDate = health?.active_event.event_date ?? "";
  const monogram = health?.active_event.monogram ?? "A&B";
  const lanBase = useMemo(() => resolveLanBaseUrl(health), [health]);
  const shareWallUrl = `${lanBase}/share`;

  const currentSession = sessions[currentIndex] ?? null;
  const activeMediaUrl = useMemo(() => {
    if (!currentSession) return null;
    if (mediaMode === "gif" && currentSession.gif_url) {
      return `${currentSession.gif_url}?v=${imageVersion}`;
    }
    if (currentSession.image_url) {
      return `${currentSession.image_url}?v=${imageVersion}`;
    }
    return null;
  }, [currentSession, mediaMode, imageVersion]);

  return (
    <div
      className="slideshow-root"
      data-theme={uiTheme}
      onMouseMove={bumpControls}
      onClick={bumpControls}
    >
      {/* Hidden custom BGM audio element */}
      {bgmUrl && <audio ref={audioRef} src={bgmUrl} loop preload="auto" />}

      {/* Ambient blurred photo backdrop */}
      {activeMediaUrl && (
        <div
          className="slideshow-backdrop"
          style={{ backgroundImage: `url(${activeMediaUrl})` }}
          aria-hidden="true"
        />
      )}
      <div className="slideshow-vignette" aria-hidden="true" />

      {/* Just Captured Gold Toast */}
      {justCapturedToast && (
        <div className="slideshow-toast">
          <span className="slideshow-toast-dot" />
          JUST CAPTURED · 刚刚拍摄
        </div>
      )}

      {/* Main Stage */}
      <main className="slideshow-stage">
        {currentSession && activeMediaUrl ? (
          <div
            key={`${currentSession.id}-${mediaMode}`}
            className="slideshow-frame-wrapper"
          >
            <img
              src={activeMediaUrl}
              alt={eventName}
              className={`slideshow-photo ${isPlaying ? "ken-burns" : ""}`}
            />
          </div>
        ) : (
          <div className="slideshow-empty">
            <AtelierCrest label={monogram} />
            <p className="luxury-kicker">LIVE PROJECTION GALLERY · 大屏实时投影</p>
            <h1 className="slideshow-empty-title">{eventName}</h1>
            {eventDate && <p className="slideshow-empty-date">{eventDate}</p>}
            <BotanicalDivider />
            <p className="slideshow-empty-hint">
              宾客在拍摄机完成合影后，作品将自动飞入大屏幕并伴随背景音乐循环放映
            </p>
          </div>
        )}
      </main>

      {/* Bottom-Left Event Watermark */}
      <div className="slideshow-brand">
        <div className="slideshow-brand-crest">
          <AtelierCrest label={monogram} />
        </div>
        <div className="slideshow-brand-text">
          <div className="slideshow-brand-title">{eventName}</div>
          <div className="slideshow-brand-sub">
            <span className={`slideshow-live-dot ${wsConnected ? "online" : ""}`} />
            {eventDate ? `${eventDate} · ` : ""}
            {wsConnected ? "LIVE SYNC" : "OFFLINE"}
          </div>
        </div>
      </div>

      {/* Bottom-Right QR Code & Slide Counter */}
      <div className="slideshow-qr-corner">
        <div className="slideshow-qr-box">
          <QrCodeBox value={shareWallUrl} size={74} />
        </div>
        <div className="slideshow-qr-meta">
          <span className="slideshow-qr-title">扫码实时取图</span>
          <span className="slideshow-qr-counter">
            {sessions.length > 0
              ? `${String(currentIndex + 1).padStart(2, "0")} / ${String(sessions.length).padStart(2, "0")}`
              : "00 / 00"}
          </span>
        </div>
      </div>

      {/* One-Click Cinema + BGM Start Prompt (satisfies browser autoplay policy) */}
      {showStartPrompt && (
        <div className="slideshow-start-banner">
          <button className="btn-gold slideshow-start-btn" onClick={handleLaunchCinema}>
            ▶ 开启全屏大屏投影 &amp; 背景音乐
          </button>
          <button
            className="btn-ghost slideshow-dismiss-btn"
            onClick={() => setShowStartPrompt(false)}
          >
            仅静音预览
          </button>
        </div>
      )}

      {/* Auto-Hiding Floating Cinema Control Bar */}
      <div className={`slideshow-hud ${controlsVisible ? "visible" : "hidden"}`}>
        <button
          className="hud-btn"
          onClick={() =>
            sessions.length > 0 &&
            setCurrentIndex((prev) => (prev - 1 + sessions.length) % sessions.length)
          }
          title="上一张 (←)"
        >
          ◀
        </button>
        <button
          className="hud-btn hud-btn-primary"
          onClick={() => setIsPlaying((p) => !p)}
          title="播放/暂停 (Space)"
        >
          {isPlaying ? "❚❚ 暂停" : "▶ 播放"}
        </button>
        <button
          className="hud-btn"
          onClick={() =>
            sessions.length > 0 && setCurrentIndex((prev) => (prev + 1) % sessions.length)
          }
          title="下一张 (→)"
        >
          ▶
        </button>

        <span className="hud-sep" />

        <div className="hud-group" title="轮播切换速度">
          {[4, 6, 10].map((sec) => (
            <button
              key={sec}
              className={`hud-pill ${intervalSec === sec ? "active" : ""}`}
              onClick={() => setIntervalSec(sec)}
            >
              {sec}s
            </button>
          ))}
        </div>

        <span className="hud-sep" />

        <div className="hud-group">
          <button
            className={`hud-pill ${mediaMode === "photo" ? "active" : ""}`}
            onClick={() => setMediaMode("photo")}
          >
            照片
          </button>
          <button
            className={`hud-pill ${mediaMode === "gif" ? "active" : ""}`}
            onClick={() => setMediaMode("gif")}
          >
            动图 GIF
          </button>
        </div>

        <span className="hud-sep" />

        <button
          className={`hud-btn ${musicEnabled ? "active" : ""}`}
          onClick={() => {
            setShowStartPrompt(false);
            setMusicEnabled((m) => !m);
          }}
          title={bgmUrl ? "自定义背景音乐" : "内置离线婚礼钢琴曲"}
        >
          {musicEnabled ? "♪ 音乐开" : "♪ 静音"}
        </button>
        <input
          type="range"
          min={0}
          max={1}
          step={0.05}
          value={volume}
          onChange={(e) => setVolume(Number(e.target.value))}
          className="hud-volume"
          aria-label="背景音乐音量"
        />
        <span className="hud-track-label">
          {bgmUrl ? "自定义 BGM" : "内置婚礼钢琴"}
        </span>

        <span className="hud-sep" />

        <button className="hud-btn" onClick={toggleFullscreen} title="全屏 (F)">
          {isFullscreen ? "退出全屏" : "⛶ 全屏"}
        </button>
        <button className="hud-btn" onClick={() => navigate("/admin")} title="返回操作员后台">
          后台
        </button>
      </div>
    </div>
  );
}
