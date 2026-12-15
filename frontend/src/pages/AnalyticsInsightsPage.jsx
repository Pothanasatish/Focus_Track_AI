import React, { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Download, RotateCw, Sparkles } from "lucide-react";
import { api } from "../services/api";
import { WeeklyComparisonChart } from "../components/Charts";
import { AIReportDashboard } from "../components/AIReportDashboard";

export function AnalyticsInsightsPage({ mode = "analytics", onNotify }) {
  const { t, i18n } = useTranslation();
  const [targetDate, setTargetDate] = useState(new Date().toISOString().slice(0, 10));
  const [dna, setDna] = useState(null);
  const [report, setReport] = useState(null);
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [aiLoading, setAiLoading] = useState(false);
  const [translating, setTranslating] = useState(false);
  const [translatedCache, setTranslatedCache] = useState({});

  const currentLang = (i18n.resolvedLanguage || i18n.language || "en").split("-")[0];

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [d, r, ov] = await Promise.all([
        api.focusDna(targetDate, false),
        api.dailyReport(targetDate),
        api.overview(targetDate, "month"),
      ]);
      setDna(d);
      setReport(r);
      setOverview(ov);
    } catch (err) {
      onNotify?.(err.message || "Failed to load analytics.", "error");
    } finally {
      setLoading(false);
    }
  }, [targetDate, onNotify]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const structuredReport = dna?.ai_report?.structured_report;
  const reportLang = (dna?.ai_report?.language || "en").split("-")[0];
  const generatedAt = dna?.ai_report?.generated_at || "";
  const cacheKey = `${targetDate}:${currentLang}:${generatedAt}`;

  useEffect(() => {
    if (!dna?.ai_report?.success || !structuredReport || currentLang === reportLang) {
      setTranslating(false);
      return;
    }
    if (translatedCache[cacheKey]) {
      return;
    }
    let cancelled = false;
    setTranslating(true);
    api
      .translateReport(structuredReport, currentLang, reportLang)
      .then((res) => {
        if (cancelled) return;
        if (res?.translated_structured_report) {
          setTranslatedCache((prev) => ({
            ...prev,
            [cacheKey]: res.translated_structured_report,
          }));
        }
      })
      .catch(() => {
        // Fallback gracefully to English structured_report
      })
      .finally(() => {
        if (!cancelled) setTranslating(false);
      });
    return () => {
      cancelled = true;
    };
  }, [dna?.ai_report?.success, structuredReport, currentLang, reportLang, cacheKey, translatedCache]);

  const handleGenerateAI = async () => {
    setAiLoading(true);
    try {
      const res = await api.focusDna(targetDate, true, currentLang);
      setDna(res);
      if (res.ai_report && !res.ai_report.success) {
        onNotify?.(res.ai_report.error_message || "AI report unavailable.", "error");
      } else {
        onNotify?.(t("ai.insightsGenerated"));
      }
    } catch (err) {
      onNotify?.(err.message || "AI request failed.", "error");
    } finally {
      setAiLoading(false);
    }
  };

  const handleExport = () => {
    const bundle = JSON.stringify({ date: targetDate, focus_dna: dna, daily_report: report, overview }, null, 2);
    const blob = new Blob([bundle], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `focustrack_report_${targetDate}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const summary = overview?.summary || {};
  const topApps = overview?.top_applications || [];
  const topDomains = overview?.top_domains || [];
  const browserCats = overview?.browser_categories || {};
  const maxAppMin = Math.max(1, ...topApps.map((a) => a.minutes || 0));
  const maxDomMin = Math.max(1, ...topDomains.map((d) => d.minutes || 0));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div>
          <h2 style={{ margin: 0 }}>
            {mode === "ai" ? t("analytics.titleAI") : t("analytics.titleAnalytics")}
          </h2>
          <span className="muted" style={{ fontSize: "0.86rem" }}>
            {mode === "ai"
              ? t("analytics.subtitleAI")
              : t("analytics.subtitleAnalytics")}
          </span>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <input type="date" className="input" style={{ width: 155 }} value={targetDate} onChange={(e) => setTargetDate(e.target.value)} />
          <button type="button" className="btn" onClick={handleExport}>
            <Download size={15} /> {t("analytics.exportReport")}
          </button>
        </div>
      </div>

      {loading ? (
        <div className="skeleton" />
      ) : mode === "analytics" ? (
        <>
          {/* Analytics Mode: Scores, Monthly/Weekly Trends, App Usage, Browser Categories, Distractions */}
          <div className="grid-4">
            <div className="card">
              <div className="muted" style={{ fontSize: "0.8rem" }}>{t("analytics.unifiedScore")}</div>
              <div style={{ fontSize: "1.5rem", fontWeight: 700, color: "var(--primary)", marginTop: 4 }}>
                {summary.unified_focus_score != null ? `${summary.unified_focus_score} / 100` : t("common.insufficient")}
              </div>
            </div>
            <div className="card">
              <div className="muted" style={{ fontSize: "0.8rem" }}>{t("analytics.desktopScore")}</div>
              <div style={{ fontSize: "1.5rem", fontWeight: 700, color: "var(--secondary)", marginTop: 4 }}>
                {summary.desktop_focus_score != null ? `${summary.desktop_focus_score} / 100` : "—"}
              </div>
            </div>
            <div className="card">
              <div className="muted" style={{ fontSize: "0.8rem" }}>{t("analytics.browserScore")}</div>
              <div style={{ fontSize: "1.5rem", fontWeight: 700, color: "var(--accent)", marginTop: 4 }}>
                {summary.browser_focus_score != null ? `${summary.browser_focus_score} / 100` : "—"}
              </div>
            </div>
            <div className="card">
              <div className="muted" style={{ fontSize: "0.8rem" }}>{t("analytics.sessions30d")}</div>
              <div style={{ fontSize: "1.5rem", fontWeight: 700, marginTop: 4 }}>
                {overview?.focus_sessions_count || 0}
              </div>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <h3 style={{ marginTop: 0 }}>{t("analytics.appUsage30d")}</h3>
              {topApps.length === 0 ? (
                <span className="muted" style={{ fontSize: "0.86rem" }}>{t("analytics.noDesktopApps")}</span>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {topApps.slice(0, 7).map((app) => (
                    <div key={app.executable_name}>
                      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.84rem", marginBottom: 4 }}>
                        <span>{app.app_name} <span className="muted">({app.category})</span></span>
                        <strong>{app.minutes}m</strong>
                      </div>
                      <div style={{ height: 7, background: "var(--border)", borderRadius: 99 }}>
                        <div style={{ width: `${Math.min(100, (app.minutes / maxAppMin) * 100)}%`, height: "100%", background: "var(--primary)", borderRadius: 99 }} />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="card">
              <h3 style={{ marginTop: 0 }}>{t("analytics.browserDomainAnalysis")}</h3>
              {topDomains.length === 0 ? (
                <span className="muted" style={{ fontSize: "0.86rem" }}>{t("analytics.noBrowserSynced")}</span>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {topDomains.slice(0, 7).map((d) => (
                    <div key={d.domain}>
                      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.84rem", marginBottom: 4 }}>
                        <span>{d.domain} <span className="muted">({d.category})</span></span>
                        <strong>{d.minutes}m</strong>
                      </div>
                      <div style={{ height: 7, background: "var(--border)", borderRadius: 99 }}>
                        <div style={{ width: `${Math.min(100, (d.minutes / maxDomMin) * 100)}%`, height: "100%", background: "var(--secondary)", borderRadius: 99 }} />
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {Object.keys(browserCats).length > 0 && (
                <div style={{ marginTop: 14, display: "flex", flexWrap: "wrap", gap: 6 }}>
                  {Object.entries(browserCats).map(([cat, secs]) => (
                    <span key={cat} className="badge">{cat}: {(secs / 60).toFixed(1)}m</span>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <h3 style={{ marginTop: 0 }}>{t("analytics.weeklyTrend")}</h3>
              <WeeklyComparisonChart data={overview?.weekly_trend || []} />
            </div>
            <div className="card">
              <h3 style={{ marginTop: 0 }}>{t("analytics.distractionPatterns")}</h3>
              {(overview?.distraction_indicators || []).length === 0 ? (
                <span className="muted" style={{ fontSize: "0.86rem" }}>{t("analytics.noDistractions")}</span>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {overview.distraction_indicators.map((ind, idx) => (
                    <div key={idx} className={`badge ${ind.severity === "high" ? "badge-err" : "badge-warn"}`} style={{ borderRadius: 10, padding: "9px 12px" }}>
                      <strong>{ind.title}:</strong> {ind.description}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </>
      ) : (
        <>
          {/* AI Insights Mode: Focus DNA + Daily Productivity Report + Groq AI Coach */}
          <div className="grid-2">
            <div className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <h3 style={{ margin: 0 }}>{t("ai.focusDnaTitle")}</h3>
                <span className="badge badge-ok">{dna?.archetype}</span>
              </div>
              <p className="muted" style={{ fontSize: "0.84rem" }}>
                {t("ai.peakFocusHour")}: <strong>{dna?.peak_focus_hour}</strong>
              </p>
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                {Object.entries(dna?.dimensions || {}).map(([k, val]) => (
                  <div key={k}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.82rem", marginBottom: 4 }}>
                      <span style={{ textTransform: "capitalize" }}>{k.replace(/_/g, " ")}</span>
                      <strong>{val}%</strong>
                    </div>
                    <div style={{ height: 7, background: "var(--border)", borderRadius: 99 }}>
                      <div style={{ width: `${Math.min(100, val)}%`, height: "100%", background: "var(--secondary)", borderRadius: 99 }} />
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="card">
              <h3 style={{ marginTop: 0 }}>{t("ai.dailyReportTitle", { date: report?.date || targetDate })}</h3>
              <div className="grid-2" style={{ gap: 12 }}>
                <div>
                  <span className="muted" style={{ fontSize: "0.78rem" }}>{t("ai.tasksCompleted")}</span>
                  <div style={{ fontSize: "1.35rem", fontWeight: 700, color: "var(--primary)" }}>
                    {report?.tasks?.completed} / {report?.tasks?.total} ({report?.tasks?.completion_rate_pct}%)
                  </div>
                </div>
                <div>
                  <span className="muted" style={{ fontSize: "0.78rem" }}>{t("ai.dailyTargetProgress")}</span>
                  <div style={{ fontSize: "1.35rem", fontWeight: 700, color: "var(--secondary)" }}>
                    {report?.activity?.daily_target_progress_pct}%
                  </div>
                </div>
                <div>
                  <span className="muted" style={{ fontSize: "0.78rem" }}>{t("ai.productiveMinutes")}</span>
                  <div style={{ fontSize: "1.15rem", fontWeight: 600 }}>
                    {report?.activity?.productive_minutes}m (+{report?.focus_sessions?.manual_focus_minutes}m)
                  </div>
                </div>
                <div>
                  <span className="muted" style={{ fontSize: "0.78rem" }}>{t("ai.idleMinutes")}</span>
                  <div style={{ fontSize: "1.15rem", fontWeight: 600 }}>
                    {report?.activity?.idle_minutes}m
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
              <div>
                <h3 style={{ margin: 0 }}>{t("ai.coachTitle")}</h3>
                <span className="muted" style={{ fontSize: "0.82rem" }}>
                  {dna?.ai_status?.message} • {t("ai.consentLabel")}:{" "}
                  {dna?.ai_status?.user_consent ? t("ai.enabled") : t("ai.disabledHint")}
                </span>
              </div>
              <button type="button" className="btn btn-primary" disabled={aiLoading} onClick={handleGenerateAI}>
                <Sparkles size={15} /> {aiLoading ? t("ai.analyzing") : t("ai.generateBtn")}
              </button>
            </div>

            {aiLoading && (
              <div style={{ marginTop: 16, display: "flex", flexDirection: "column", gap: 12 }}>
                <div className="muted" style={{ fontSize: "0.88rem" }}>
                  {t("ai.analyzing")}
                </div>
                <div className="grid-3">
                  <div className="skeleton" />
                  <div className="skeleton" />
                  <div className="skeleton" />
                </div>
              </div>
            )}

            {!aiLoading && !dna?.ai_report && (
              <div
                style={{
                  marginTop: 16,
                  padding: "16px",
                  background: "var(--bg)",
                  border: "1px dashed var(--border)",
                  borderRadius: 10,
                  fontSize: "0.88rem",
                }}
              >
                {(report?.activity?.observed_active_minutes || 0) === 0 ? (
                  <span className="muted">
                    {t("ai.emptyNoData", { date: targetDate })}
                  </span>
                ) : (
                  <span className="muted">
                    {t("ai.emptyPrompt", { date: targetDate })}
                  </span>
                )}
              </div>
            )}

            {!aiLoading && dna?.ai_report && !dna.ai_report.success && (
              <div
                style={{
                  marginTop: 16,
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: 10,
                  padding: "12px 14px",
                  borderRadius: 10,
                  background: "rgba(251, 191, 36, 0.1)",
                  border: "1px solid rgba(251, 191, 36, 0.35)",
                }}
              >
                <span style={{ fontSize: "0.88rem", color: "var(--warning)" }}>
                  {dna.ai_report.error_message || t("ai.notEnoughData")}
                </span>
                <button type="button" className="btn" onClick={handleGenerateAI}>
                  <RotateCw size={14} /> {t("common.retry")}
                </button>
              </div>
            )}
          </div>

          {!aiLoading && translating && (
            <div className="card muted" style={{ fontSize: "0.86rem" }}>
              {t("ai.translating")}
            </div>
          )}

          {!aiLoading && dna?.ai_report?.success && (
            <AIReportDashboard
              aiReport={dna.ai_report}
              translatedStructured={currentLang === reportLang ? null : translatedCache[cacheKey]}
              fallbackDate={targetDate}
            />
          )}
        </>
      )}
    </div>
  );
}
