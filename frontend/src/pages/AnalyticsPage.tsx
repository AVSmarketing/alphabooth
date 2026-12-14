import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, connectEventSocket } from "../api/client";
import { AtelierCrest } from "../components/LuxuryOrnaments";
import type { AnalyticsSummary, EventItem } from "../types";

export function AnalyticsPage() {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [selectedScope, setSelectedScope] = useState<string>("");
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [wsConnected, setWsConnected] = useState<boolean>(false);

  const loadAnalytics = useCallback(async (scopeOverride?: string) => {
    try {
      const scope = scopeOverride !== undefined ? scopeOverride : selectedScope;
      const [evts, data] = await Promise.all([
        api.listEvents(),
        api.getAnalyticsSummary(scope || undefined),
      ]);
      setEvents(evts);
      setSummary(data);
    } catch {
      // Keep previous data
    } finally {
      setLoading(false);
    }
  }, [selectedScope]);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  useEffect(() => {
    const disconnect = connectEventSocket(
      (msg) => {
        if (
          msg.type === "session_ready" ||
          msg.type === "print_job_updated" ||
          msg.type === "share_updated" ||
          msg.type === "event_updated"
        ) {
          void loadAnalytics();
        }
      },
      (connected) => setWsConnected(connected),
    );
    return disconnect;
  }, [loadAnalytics]);

  const kpis = summary?.kpis;
  const maxHourly = Math.max(
    1,
    ...(summary?.hourly_activity.map((h) => Math.max(h.sessions, h.prints)) ?? [1]),
  );
  const csvUrl = api.getAnalyticsCsvUrl(selectedScope || undefined);
  const eventTitle =
    summary?.scope === "all"
      ? "全部历史活动汇总 (All Events)"
      : summary?.event?.name ?? "当前活动";

  return (
    <div className="admin-root analytics-root">
      <header className="admin-header">
        <div className="analytics-title-row">
          <AtelierCrest label={summary?.event?.monogram ?? "AB"} />
          <div>
            <h1>AlphaBooth 商业活动数据战报</h1>
            <p className="muted-text">
              {eventTitle} · {wsConnected ? "实时数据联动中" : "离线统计模式"} · 100% 本地统计
            </p>
          </div>
        </div>
        <div className="admin-nav no-print">
          <select
            className="text-input analytics-scope-select"
            value={selectedScope}
            onChange={(e) => {
              const val = e.target.value;
              setSelectedScope(val);
              void loadAnalytics(val);
            }}
            aria-label="选择统计场次"
          >
            <option value="">当前激活活动</option>
            <option value="all">全部活动汇总 (All Events)</option>
            {events.map((evt) => (
              <option key={evt.id} value={evt.id}>
                {evt.name} ({evt.event_date})
              </option>
            ))}
          </select>
          <a href={csvUrl} download className="btn-primary">
            导出战报 CSV
          </a>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => window.print()}
          >
            打印 / 保存 PDF
          </button>
          <Link to="/slideshow" className="btn-secondary">
            大屏投影
          </Link>
          <Link to="/admin" className="btn-secondary">
            返回后台
          </Link>
        </div>
      </header>

      {loading && !summary ? (
        <div className="card">正在加载活动统计数据...</div>
      ) : (
        <>
          {/* 4 Luxury KPI Cards */}
          <section className="health-grid analytics-kpi-grid">
            <div className="card">
              <div className="card-label">总拍摄组数 (Total Sessions)</div>
              <div className="card-value text-gold">{kpis?.total_sessions ?? 0}</div>
              <div className="muted-text">
                含 Boomerang 动图：{kpis?.gif_sessions ?? 0} 组（{kpis?.gif_rate_pct ?? 0}%）
              </div>
              <div className="small-note">高峰时段：{kpis?.peak_hour ?? "--"}</div>
            </div>

            <div className="card">
              <div className="card-label">DNP 累计打印张数 (Printed Copies)</div>
              <div className="card-value text-ok">{kpis?.total_printed_copies ?? 0}</div>
              <div className="muted-text">
                打印任务 {kpis?.total_print_jobs ?? 0} 笔 · 成功率 {kpis?.print_success_rate_pct ?? 100}%
              </div>
              <div className="small-note">
                完成 {summary?.print_status.completed ?? 0} · 失败 {summary?.print_status.failed ?? 0} · 队列中{" "}
                {summary?.print_status.queued ?? 0}
              </div>
            </div>

            <div className="card">
              <div className="card-label">数字分享与留资 (Digital Shares)</div>
              <div className="card-value">{kpis?.share_total ?? 0}</div>
              <div className="muted-text">
                邮件 {kpis?.share_email_count ?? 0} · WhatsApp {kpis?.share_whatsapp_count ?? 0}
              </div>
              <div className="small-note">
                去重触达宾客联系方式：{kpis?.unique_recipients ?? 0} 位
              </div>
            </div>

            <div className="card">
              <div className="card-label">预估互动触达人次 (Est. Reach)</div>
              <div className="card-value text-gold">{kpis?.estimated_guests ?? 0}</div>
              <div className="muted-text">按每组合影平均 2.4 位宾客估算</div>
              <div className="small-note">
                报告生成时间：{summary?.generated_at.slice(0, 19).replace("T", " ")} UTC
              </div>
            </div>
          </section>

          {/* Hourly Chart + Template Breakdown */}
          <section className="admin-two-col">
            <div className="card">
              <h3>分时段拍摄与出片热力图（Hourly Traffic）</h3>
              <p className="muted-text">
                金色柱：拍摄组数 · 象牙柱：DNP 实际打印张数
              </p>
              {!summary || summary.hourly_activity.length === 0 ? (
                <div className="analytics-empty-box">
                  暂无拍摄记录，完成首组拍摄后将自动绘制分时段热力柱状图。
                </div>
              ) : (
                <div className="hourly-chart">
                  {summary.hourly_activity.map((row) => {
                    const sessPct = Math.max(6, Math.round((row.sessions / maxHourly) * 100));
                    const printPct = Math.max(
                      row.prints > 0 ? 6 : 0,
                      Math.round((row.prints / maxHourly) * 100),
                    );
                    return (
                      <div key={row.hour} className="hourly-col">
                        <div className="hourly-bars">
                          <div
                            className="hourly-bar hourly-bar-sessions"
                            style={{ height: `${sessPct}%` }}
                            title={`${row.hour} 拍摄 ${row.sessions} 组`}
                          >
                            <span className="hourly-val">{row.sessions}</span>
                          </div>
                          <div
                            className="hourly-bar hourly-bar-prints"
                            style={{ height: `${printPct}%` }}
                            title={`${row.hour} 打印 ${row.prints} 张`}
                          >
                            {row.prints > 0 && <span className="hourly-val">{row.prints}</span>}
                          </div>
                        </div>
                        <div className="hourly-label">{row.hour}</div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="card">
              <h3>热门打印规格分布（Template Popularity）</h3>
              <p className="muted-text">
                用于评估宾客偏好的 4×6 单张 / 宫格 / 2×6 双联相纸消耗比例
              </p>
              {!summary || summary.template_breakdown.length === 0 ? (
                <div className="analytics-empty-box">暂无模板使用数据。</div>
              ) : (
                <div className="breakdown-list">
                  {summary.template_breakdown.map((tpl) => (
                    <div key={tpl.template_id} className="breakdown-item">
                      <div className="breakdown-head">
                        <div>
                          <strong>{tpl.template_name}</strong>
                          <span className="small-note"> ({tpl.paper_size})</span>
                        </div>
                        <div className="breakdown-nums">
                          {tpl.count} 组 · <strong>{tpl.share_pct}%</strong>
                        </div>
                      </div>
                      <div className="breakdown-track">
                        <div
                          className="breakdown-fill"
                          style={{ width: `${Math.max(4, tpl.share_pct)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
