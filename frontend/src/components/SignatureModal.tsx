import { useEffect, useRef, useState } from "react";

interface Stroke {
  color: string;
  width: number;
  points: Array<{ x: number; y: number }>;
}

interface SignatureModalProps {
  imageUrl: string;
  onCancel: () => void;
  onSave: (pngDataUrl: string) => Promise<void>;
}

const LUXURY_INKS = [
  { color: "#e7c882", label: "香槟金" },
  { color: "#ffffff", label: "珍珠白" },
  { color: "#f4a7b9", label: "玫瑰金" },
  { color: "#141210", label: "曜石黑" },
  { color: "#d9383a", label: "喜庆朱红" },
];

const PEN_WIDTHS = [
  { size: 4, label: "细" },
  { size: 8, label: "中" },
  { size: 14, label: "粗" },
];

export function SignatureModal({ imageUrl, onCancel, onSave }: SignatureModalProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);

  const [inkColor, setInkColor] = useState("#e7c882");
  const [penWidth, setPenWidth] = useState(8);
  const [strokes, setStrokes] = useState<Stroke[]>([]);
  const activeStrokeRef = useRef<Stroke | null>(null);
  const [canvasDims, setCanvasDims] = useState<{ w: number; h: number }>({ w: 900, h: 600 });
  const [saving, setSaving] = useState(false);

  const redrawAll = (list: Stroke[], current: Stroke | null) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.lineCap = "round";
    ctx.lineJoin = "round";

    const toDraw = current ? [...list, current] : list;
    for (const stroke of toDraw) {
      if (stroke.points.length === 0) continue;
      ctx.strokeStyle = stroke.color;
      ctx.lineWidth = stroke.width;
      ctx.beginPath();
      ctx.moveTo(stroke.points[0].x, stroke.points[0].y);
      for (let i = 1; i < stroke.points.length; i += 1) {
        ctx.lineTo(stroke.points[i].x, stroke.points[i].y);
      }
      if (stroke.points.length === 1) {
        ctx.lineTo(stroke.points[0].x + 0.5, stroke.points[0].y + 0.5);
      }
      ctx.stroke();
    }
  };

  useEffect(() => {
    redrawAll(strokes, activeStrokeRef.current);
  }, [strokes, canvasDims]);

  const handleImageLoad = () => {
    const img = imgRef.current;
    if (!img || !img.naturalWidth || !img.naturalHeight) return;
    // Use crisp 900px max dimension canvas (scaled up cleanly to 300 DPI on backend)
    const scale = Math.min(900 / img.naturalWidth, 900 / img.naturalHeight, 1);
    setCanvasDims({
      w: Math.max(1, Math.round(img.naturalWidth * scale)),
      h: Math.max(1, Math.round(img.naturalHeight * scale)),
    });
  };

  const getCanvasPoint = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return { x: 0, y: 0 };
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    return {
      x: (e.clientX - rect.left) * scaleX,
      y: (e.clientY - rect.top) * scaleY,
    };
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    const pt = getCanvasPoint(e);
    activeStrokeRef.current = { color: inkColor, width: penWidth, points: [pt] };
    redrawAll(strokes, activeStrokeRef.current);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!activeStrokeRef.current) return;
    activeStrokeRef.current.points.push(getCanvasPoint(e));
    redrawAll(strokes, activeStrokeRef.current);
  };

  const handlePointerUp = () => {
    if (!activeStrokeRef.current) return;
    const finished = activeStrokeRef.current;
    activeStrokeRef.current = null;
    setStrokes((prev) => [...prev, finished]);
  };

  const handleUndo = () => {
    setStrokes((prev) => prev.slice(0, -1));
  };

  const handleClear = () => {
    activeStrokeRef.current = null;
    setStrokes([]);
  };

  const handleConfirm = async () => {
    const canvas = canvasRef.current;
    if (!canvas || saving) return;
    setSaving(true);
    try {
      const dataUrl = canvas.toDataURL("image/png");
      await onSave(dataUrl);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onCancel}>
      <div className="modal-card modal-signature" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header-row">
          <div>
            <h3>手写签名与祝福涂鸦</h3>
            <div className="small-note">在相片上直接手写签名或祝福语，确认后无损烘焙至 300 DPI 打印成片</div>
          </div>
          <button type="button" className="btn-secondary" onClick={onCancel}>
            取消
          </button>
        </div>

        <div className="sig-stage">
          <div className="sig-canvas-wrap">
            <img
              ref={imgRef}
              src={imageUrl}
              alt="Composite Base"
              className="sig-base-img"
              onLoad={handleImageLoad}
            />
            <canvas
              ref={canvasRef}
              width={canvasDims.w}
              height={canvasDims.h}
              className="sig-draw-canvas"
              onPointerDown={handlePointerDown}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              onPointerCancel={handlePointerUp}
            />
          </div>
        </div>

        <div className="sig-toolbar">
          <div className="sig-tool-group">
            {LUXURY_INKS.map((ink) => (
              <button
                key={ink.color}
                type="button"
                title={ink.label}
                className={`ink-dot ${inkColor === ink.color ? "ink-dot-active" : ""}`}
                style={{ backgroundColor: ink.color }}
                onClick={() => setInkColor(ink.color)}
              />
            ))}
          </div>

          <div className="sig-tool-group">
            {PEN_WIDTHS.map((pw) => (
              <button
                key={pw.size}
                type="button"
                className={penWidth === pw.size ? "tab-active btn-sm" : "tab-btn btn-sm"}
                onClick={() => setPenWidth(pw.size)}
              >
                {pw.label}
              </button>
            ))}
          </div>

          <div className="sig-tool-group">
            <button
              type="button"
              className="btn-secondary btn-sm"
              disabled={strokes.length === 0}
              onClick={handleUndo}
            >
              撤销
            </button>
            <button
              type="button"
              className="btn-secondary btn-sm"
              disabled={strokes.length === 0}
              onClick={handleClear}
            >
              清空
            </button>
            <button
              type="button"
              className="btn-primary btn-sm"
              disabled={strokes.length === 0 || saving}
              onClick={() => void handleConfirm()}
            >
              {saving ? "保存中..." : "确认叠加到 300 DPI 成片"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
