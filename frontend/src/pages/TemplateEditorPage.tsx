import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { HealthResponse, TemplateItem, TemplateSlot } from "../types";

interface DragState {
  index: number;
  mode: "move" | "resize";
  startClientX: number;
  startClientY: number;
  origSlot: TemplateSlot;
}

const SNAP = 10;

function snap(v: number): number {
  return Math.round(v / SNAP) * SNAP;
}

export function TemplateEditorPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [tplName, setTplName] = useState("自定义奢华双图版");
  const [orientation, setOrientation] = useState<"portrait" | "landscape">("portrait");
  const [slots, setSlots] = useState<TemplateSlot[]>([
    { x: 90, y: 90, w: 1020, h: 670, shot_index: 0 },
    { x: 90, y: 790, w: 1020, h: 670, shot_index: 1 },
  ]);
  const [selectedIdx, setSelectedIdx] = useState<number>(0);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const stageRef = useRef<HTMLDivElement | null>(null);
  const dragRef = useRef<DragState | null>(null);

  const canvasW = orientation === "portrait" ? 1200 : 1800;
  const canvasH = orientation === "portrait" ? 1800 : 1200;

  const refresh = useCallback(async () => {
    try {
      const [h, tpls] = await Promise.all([api.getHealth(), api.listTemplates()]);
      setHealth(h);
      setTemplates(tpls);
    } catch {
      // Keep last state
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const handleSwitchOrientation = (next: "portrait" | "landscape") => {
    setOrientation(next);
    setSelectedIdx(0);
    if (next === "portrait") {
      setSlots([
        { x: 90, y: 90, w: 1020, h: 670, shot_index: 0 },
        { x: 90, y: 790, w: 1020, h: 670, shot_index: 1 },
      ]);
    } else {
      setSlots([
        { x: 90, y: 90, w: 790, h: 900, shot_index: 0 },
        { x: 920, y: 90, w: 790, h: 900, shot_index: 1 },
      ]);
    }
  };

  const applyStarterPreset = (preset: "portrait_duo" | "portrait_trio" | "landscape_duo" | "landscape_hero3") => {
    setSelectedIdx(0);
    if (preset === "portrait_duo") {
      setOrientation("portrait");
      setSlots([
        { x: 90, y: 90, w: 1020, h: 670, shot_index: 0 },
        { x: 90, y: 790, w: 1020, h: 670, shot_index: 1 },
      ]);
    } else if (preset === "portrait_trio") {
      setOrientation("portrait");
      setSlots([
        { x: 90, y: 80, w: 1020, h: 680, shot_index: 0 },
        { x: 90, y: 790, w: 495, h: 670, shot_index: 1 },
        { x: 615, y: 790, w: 495, h: 670, shot_index: 2 },
      ]);
    } else if (preset === "landscape_duo") {
      setOrientation("landscape");
      setSlots([
        { x: 90, y: 90, w: 790, h: 900, shot_index: 0 },
        { x: 920, y: 90, w: 790, h: 900, shot_index: 1 },
      ]);
    } else {
      setOrientation("landscape");
      setSlots([
        { x: 90, y: 90, w: 940, h: 900, shot_index: 0 },
        { x: 1060, y: 90, w: 650, h: 435, shot_index: 1 },
        { x: 1060, y: 555, w: 650, h: 435, shot_index: 2 },
      ]);
    }
  };

  const startDrag = (
    e: React.PointerEvent<HTMLDivElement>,
    index: number,
    mode: "move" | "resize",
  ) => {
    e.stopPropagation();
    setSelectedIdx(index);
    e.currentTarget.setPointerCapture(e.pointerId);
    dragRef.current = {
      index,
      mode,
      startClientX: e.clientX,
      startClientY: e.clientY,
      origSlot: { ...slots[index] },
    };
  };

  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    const stage = stageRef.current;
    if (!drag || !stage) return;
    const rect = stage.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;

    const dx = ((e.clientX - drag.startClientX) / rect.width) * canvasW;
    const dy = ((e.clientY - drag.startClientY) / rect.height) * canvasH;

    setSlots((prev) =>
      prev.map((slot, i) => {
        if (i !== drag.index) return slot;
        if (drag.mode === "move") {
          const nx = Math.max(20, Math.min(canvasW - slot.w - 20, snap(drag.origSlot.x + dx)));
          const ny = Math.max(20, Math.min(canvasH - slot.h - 20, snap(drag.origSlot.y + dy)));
          return { ...slot, x: nx, y: ny };
        }
        const nw = Math.max(160, Math.min(canvasW - slot.x - 20, snap(drag.origSlot.w + dx)));
        const nh = Math.max(160, Math.min(canvasH - slot.y - 20, snap(drag.origSlot.h + dy)));
        return { ...slot, w: nw, h: nh };
      }),
    );
  };

  const endDrag = () => {
    dragRef.current = null;
  };

  const addSlot = () => {
    if (slots.length >= 8) {
      setToast("单张 4×6 最多支持 8 个照片槽位");
      return;
    }
    const nextShot = slots.length;
    const newSlot: TemplateSlot = {
      x: Math.min(canvasW - 460, 120 + slots.length * 40),
      y: Math.min(canvasH - 460, 120 + slots.length * 40),
      w: 440,
      h: 440,
      shot_index: nextShot,
    };
    setSlots((prev) => [...prev, newSlot]);
    setSelectedIdx(slots.length);
  };

  const removeSelected = () => {
    if (slots.length <= 1) {
      setToast("至少需要保留 1 个照片槽位");
      return;
    }
    setSlots((prev) => prev.filter((_, i) => i !== selectedIdx));
    setSelectedIdx(0);
  };

  const updateSelectedField = (field: keyof TemplateSlot, value: number) => {
    if (!Number.isFinite(value)) return;
    setSlots((prev) =>
      prev.map((slot, i) => {
        if (i !== selectedIdx) return slot;
        if (field === "shot_index") {
          return { ...slot, shot_index: Math.max(0, Math.min(11, Math.round(value))) };
        }
        if (field === "x") return { ...slot, x: Math.max(0, Math.min(canvasW - 100, Math.round(value))) };
        if (field === "y") return { ...slot, y: Math.max(0, Math.min(canvasH - 100, Math.round(value))) };
        if (field === "w") return { ...slot, w: Math.max(100, Math.min(canvasW, Math.round(value))) };
        return { ...slot, h: Math.max(100, Math.min(canvasH, Math.round(value))) };
      }),
    );
  };

  const handleSaveTemplate = async () => {
    if (!tplName.trim()) {
      setToast("请输入自定义模板名称");
      return;
    }
    setSaving(true);
    setToast(null);
    try {
      const created = await api.createTemplate({
        name: tplName.trim(),
        paper_size: "4x6",
        canvas_width: canvasW,
        canvas_height: canvasH,
        slots,
      });
      setToast(`自定义 300 DPI 模板「${created.name}」已保存！可在右侧设为当前活动模板`);
      await refresh();
    } catch (err) {
      setToast(err instanceof Error ? err.message : "保存模板失败");
    } finally {
      setSaving(false);
    }
  };

  const handleActivateTemplate = async (templateId: string) => {
    if (!health) return;
    try {
      await api.updateEvent(health.active_event.id, { active_template_id: templateId });
      setToast(`已将当前活动切换为模板 ${templateId}`);
      await refresh();
    } catch (err) {
      setToast(err instanceof Error ? err.message : "切换失败");
    }
  };

  const handleDeleteTemplate = async (templateId: string) => {
    try {
      await api.deleteTemplate(templateId);
      setToast("已删除自定义模板");
      await refresh();
    } catch (err) {
      setToast(err instanceof Error ? err.message : "删除失败");
    }
  };

  const selectedSlot = slots[selectedIdx] ?? slots[0];
  const customTemplates = templates.filter((t) => !t.is_builtin);

  return (
    <div className="admin-root">
      <header className="admin-header">
        <div>
          <h1>AlphaBooth 可视化拖拽模板编辑器</h1>
          <p className="muted-text">
            300 DPI 精准画布 · 拖拽移动照片槽位、拉动右下角缩放尺寸，自动适配全部 36 款奢华相框与文字排版
          </p>
        </div>
        <div className="admin-nav">
          <Link to="/setup" className="btn-secondary">
            4 步筹备向导 (/setup)
          </Link>
          <Link to="/admin" className="btn-secondary">
            操作员后台 (/admin)
          </Link>
          <Link to="/launcher" className="btn-secondary">
            活动大厅 (/launcher)
          </Link>
        </div>
      </header>

      {toast && <div className="toast-banner">{toast}</div>}

      <section className="editor-layout">
        {/* Left: Interactive Drag & Resize Canvas */}
        <div className="card editor-canvas-card">
          <div className="editor-toolbar">
            <div className="seg-group" style={{ marginTop: 0 }}>
              <button
                type="button"
                className={orientation === "portrait" ? "tab-active" : "tab-btn"}
                onClick={() => handleSwitchOrientation("portrait")}
              >
                4×6 竖版 (1200×1800)
              </button>
              <button
                type="button"
                className={orientation === "landscape" ? "tab-active" : "tab-btn"}
                onClick={() => handleSwitchOrientation("landscape")}
              >
                4×6 横版 (1800×1200)
              </button>
            </div>

            <div className="row-actions">
              <button type="button" className="btn-secondary btn-sm" onClick={addSlot}>
                + 添加照片槽位
              </button>
              <button type="button" className="btn-secondary btn-sm" onClick={removeSelected}>
                删除选中槽位
              </button>
            </div>
          </div>

          <div className="filter-pill-row" style={{ marginBottom: 14 }}>
            <span className="small-note" style={{ alignSelf: "center" }}>快速骨架：</span>
            <button type="button" className="frame-col-tab" onClick={() => applyStarterPreset("portrait_duo")}>
              竖版上下双图
            </button>
            <button type="button" className="frame-col-tab" onClick={() => applyStarterPreset("portrait_trio")}>
              竖版一大两小
            </button>
            <button type="button" className="frame-col-tab" onClick={() => applyStarterPreset("landscape_duo")}>
              横版左右双图
            </button>
            <button type="button" className="frame-col-tab" onClick={() => applyStarterPreset("landscape_hero3")}>
              横版杂志三宫格
            </button>
          </div>

          <div className="editor-stage-wrap">
            <div
              ref={stageRef}
              className={`editor-stage ${orientation === "portrait" ? "editor-stage-portrait" : "editor-stage-landscape"}`}
              onPointerMove={onPointerMove}
              onPointerUp={endDrag}
              onPointerCancel={endDrag}
            >
              {/* Safe footer hint zone */}
              <div className="editor-footer-zone">
                <span>活动名称 &amp; 日期排版区（自动居中 / 对齐）</span>
              </div>

              {slots.map((slot, idx) => {
                const isSel = idx === selectedIdx;
                return (
                  <div
                    key={idx}
                    className={`editor-slot ${isSel ? "editor-slot-active" : ""}`}
                    style={{
                      left: `${(slot.x / canvasW) * 100}%`,
                      top: `${(slot.y / canvasH) * 100}%`,
                      width: `${(slot.w / canvasW) * 100}%`,
                      height: `${(slot.h / canvasH) * 100}%`,
                    }}
                    onPointerDown={(e) => startDrag(e, idx, "move")}
                  >
                    <div className="editor-slot-badge">
                      槽位 #{idx + 1} · 第 {slot.shot_index + 1} 拍
                    </div>
                    <div className="editor-slot-dims">
                      {slot.w} × {slot.h} px
                    </div>
                    <div
                      className="editor-resize-handle"
                      onPointerDown={(e) => startDrag(e, idx, "resize")}
                      title="拖拽缩放尺寸"
                    />
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Right: Slot Inspector, Save Form & Custom Template Library */}
        <div className="editor-side-col">
          <div className="card">
            <h3>保存为 300 DPI 自定义模板</h3>
            <div className="form-field">
              <label className="form-label" htmlFor="custom-tpl-name">
                模板名称
              </label>
              <input
                id="custom-tpl-name"
                type="text"
                className="text-input"
                value={tplName}
                onChange={(e) => setTplName(e.target.value)}
                placeholder="例如：VIP 竖版上下双图定制"
              />
            </div>
            <div className="small-note" style={{ marginBottom: 12 }}>
              画布：{canvasW}×{canvasH} @ 300 DPI · 共 {slots.length} 个照片槽位 · 需连拍{" "}
              {new Set(slots.map((s) => s.shot_index)).size} 张
            </div>
            <button
              type="button"
              className="btn-primary"
              style={{ width: "100%" }}
              disabled={saving}
              onClick={() => void handleSaveTemplate()}
            >
              {saving ? "保存中..." : "保存到本地模板库"}
            </button>
          </div>

          {selectedSlot && (
            <div className="card">
              <h3>当前选中：槽位 #{selectedIdx + 1} 坐标微调 (300 DPI px)</h3>
              <div className="editor-coord-grid">
                <label className="form-field">
                  <span className="small-note">X 坐标</span>
                  <input
                    type="number"
                    step={10}
                    className="text-input"
                    value={selectedSlot.x}
                    onChange={(e) => updateSelectedField("x", Number(e.target.value))}
                  />
                </label>
                <label className="form-field">
                  <span className="small-note">Y 坐标</span>
                  <input
                    type="number"
                    step={10}
                    className="text-input"
                    value={selectedSlot.y}
                    onChange={(e) => updateSelectedField("y", Number(e.target.value))}
                  />
                </label>
                <label className="form-field">
                  <span className="small-note">宽度 W</span>
                  <input
                    type="number"
                    step={10}
                    className="text-input"
                    value={selectedSlot.w}
                    onChange={(e) => updateSelectedField("w", Number(e.target.value))}
                  />
                </label>
                <label className="form-field">
                  <span className="small-note">高度 H</span>
                  <input
                    type="number"
                    step={10}
                    className="text-input"
                    value={selectedSlot.h}
                    onChange={(e) => updateSelectedField("h", Number(e.target.value))}
                  />
                </label>
              </div>
              <label className="form-field" style={{ marginTop: 8 }}>
                <span className="small-note">绑定第几张连拍（从 0 开始，相同编号会复用同一张照片）</span>
                <input
                  type="number"
                  min={0}
                  max={11}
                  className="text-input"
                  value={selectedSlot.shot_index}
                  onChange={(e) => updateSelectedField("shot_index", Number(e.target.value))}
                />
              </label>
            </div>
          )}

          <div className="card">
            <h3>已保存的自定义模板（{customTemplates.length}）</h3>
            {customTemplates.length === 0 ? (
              <p className="muted-text">暂无自定义模板，拖动左侧画布后点击上方按钮即可保存。</p>
            ) : (
              <div className="event-list">
                {customTemplates.map((tpl) => {
                  const isActive = health?.active_template.id === tpl.id;
                  return (
                    <div key={tpl.id} className="event-row">
                      <div>
                        <strong>{tpl.name}</strong>
                        <div className="small-note">
                          {tpl.canvas_width}×{tpl.canvas_height} · {tpl.shot_count} 连拍
                        </div>
                      </div>
                      <div className="row-actions">
                        {isActive ? (
                          <span className="pill pill-ok">当前使用中</span>
                        ) : (
                          <button
                            type="button"
                            className="btn-primary btn-sm"
                            onClick={() => void handleActivateTemplate(tpl.id)}
                          >
                            启用
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn-secondary btn-sm"
                          onClick={() => void handleDeleteTemplate(tpl.id)}
                        >
                          删除
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
