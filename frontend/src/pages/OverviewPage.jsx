import React, { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { ChevronLeft, ChevronRight, Play, Square } from "lucide-react";
import { api } from "../services/api";
import { useFocusTimer } from "../context/FocusTimerContext";
import { DonutChart, HourlyTimelineChart, WeeklyComparisonChart } from "../components/Charts";

function fmtHm(secs = 0) {
  const mins = Math.round(secs / 60);
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

export function OverviewPage({ user, onNavigate, onNotify }) {
  const { t } = useTranslation();
  const [targetDate, setTargetDate] = useState(new Date().toISOString().slice(0, 10));
  const [rangeType, setRangeType] = useState("day");
  const [overview, setOverview] = useState(null);
  const [monitor, setMonitor] = useState(null);
  const [breakInfo, setBreakInfo] = useState(null);
  const [achInfo, setAchInfo] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const timer = useFocusTimer();

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [ov, mon, br, ach] = await Promise.all([
        api.overview(targetDate, rangeType),
        api.monitorStatus(),
        api.breaks(targetDate).catch(() => null),
        api.achievements(targetDate).catch(() => null),
      ]);
      setOverview(ov);
      setMonitor(mon);
      setBreakInfo(br);
      setAchInfo(ach);
    } catch (err) {
      setError(err.message || "Failed to load overview analytics.");
    } finally {
      setLoading(false);
    }
  }, [targetDate, rangeType]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const shiftDate = (delta) => {
    const d = new Date(`${targetDate}T00:00:00`);
    d.setDate(d.getDate() + delta);
    setTargetDate(d.toISOString().slice(0, 10));
  };

  const handleMonitorAction = async (action) => {
    try {
      await api.controlMonitor(action);
      const mon = await api.monitorStatus();
      setMonitor(mon);
      onNotify?.(`Desktop monitor ${action}ed.`);
    } catch (err) {
      onNotify?.(err.message || "Monitor control failed.", "error");
    }
  };

  const summary = overview?.summary || {};
  const desktopStatus = monitor?.desktop?.status || "stopped";
  const greeting = (() => {
    const h = new Date().getHours();
    if (h < 12) return t("overview.goodMorning");
    if (h < 18) return t("overview.goodAfternoon");
    return t("overview.goodEvening");
  })();

  const fmtTimer = (secs) => {
    const m = Math.floor(secs / 60);
    const s = secs % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      {/* Top Greeting & Focus Control Strip */}
      <div
        className="card"
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 16,
        }}
      >
        <div>
          <h1 style={{ margin: 0, fontSize: "1.45rem" }}>
            {greeting}, {user?.full_name?.split(" ")[0] || "Focus Builder"}
          </h1>
          <p className="muted" style={{ margin: "4px 0 0 0", fontSize: "0.88rem" }}>
            {t("overview.commandCenter")} • {targetDate}
          </p>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <div className="badge badge-ok" style={{ fontSize: "0.86rem", padding: "7px 12px" }}>
            ⏱ {fmtTimer(timer.secondsLeft)}
          </div>
          {timer.status === "idle" ? (
            <button type="button" className="btn btn-primary" onClick={() => timer.start()}>
              <Play size={15} /> {t("overview.startFocus")}
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-danger"
              onClick={async () => {
                await timer.endSession();
                loadData();
              }}
            >
              <Square size={15} /> {t("overview.endFocus")}
            </button>
          )}
          <button
            type="button"
            className={`btn ${desktopStatus === "running" ? "btn-danger" : ""}`}
            onClick={() =>
              handleMonitorAction(desktopStatus === "running" ? "stop" : "start")
            }
          >
            {desktopStatus === "running" ? t("overview.stopDesktopMonitor") : t("overview.startDesktopMonitor")}
          </button>
        </div>
      </div>

      {/* Date & Range Filter Bar */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div style={{ display: "flex", gap: 6 }}>
          {["day", "week", "month", "year"].map((r) => (
            <button
              key={r}
              type="button"
              className={`btn ${rangeType === r ? "btn-primary" : ""}`}
              style={{ padding: "6px 14px", textTransform: "capitalize" }}
              onClick={() => setRangeType(r)}
            >
              {t(`overview.${r}`)}
            </button>
          ))}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <button type="button" className="btn" onClick={() => shiftDate(-1)} aria-label="Previous date">
            <ChevronLeft size={16} />
          </button>
          <input
            type="date"
            className="input"
            style={{ width: 155, padding: "7px 10px" }}
            value={targetDate}
            onChange={(e) => setTargetDate(e.target.value)}
          />
          <button type="button" className="btn" onClick={() => shiftDate(1)} aria-label="Next date">
            <ChevronRight size={16} />
          </button>
        </div>
      </div>

      {error && (
        <div className="card" style={{ borderColor: "var(--danger)", color: "var(--danger)" }}>
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="skeleton" />
          ))}
        </div>
      ) : (
        <>
          {/* Main Stat Cards */}
          <div className="grid-4">
            <StatCard
              label={t("overview.totalWorkHours")}
              value={fmtHm(summary.total_work_seconds || 0)}
              sub={t("overview.ofTarget", {
                pct: summary.daily_target_pct || 0,
                target: summary.daily_target_minutes || 240,
              })}
              accent="var(--primary)"
            />
            <StatCard
              label={t("overview.focusScore")}
              value={
                summary.insufficient_data || summary.unified_focus_score == null
                  ? t("common.insufficient")
                  : `${summary.unified_focus_score}%`
              }
              sub={
                summary.insufficient_data
                  ? t("overview.needActivity")
                  : t("overview.activityEstimate")
              }
              accent="var(--secondary)"
            />
            <StatCard
              label={t("overview.productiveTime")}
              value={fmtHm(summary.productive_seconds || 0)}
              sub={t("overview.desktopWebSub", {
                desktop: fmtHm(summary.desktop_active_seconds || 0),
                web: fmtHm(summary.browser_active_seconds || 0),
              })}
              accent="var(--primary)"
            />
            <StatCard
              label={t("overview.distractionTime")}
              value={fmtHm(summary.distracting_seconds || 0)}
              sub={t("overview.switchesSub", {
                app: summary.desktop_switches || 0,
                tab: summary.browser_tab_switches || 0,
              })}
              accent="var(--danger)"
            />
          </div>

          {/* Daily Summary Donut + Hourly Timeline */}
          <div className="grid-2">
            <div className="card">
              <h3 style={{ marginTop: 0, fontSize: "1rem" }}>{t("overview.dailySummary")}</h3>
              <DonutChart
                focusMins={(summary.productive_seconds || 0) / 60}
                commMins={(summary.communication_seconds || 0) / 60}
                breakMins={(summary.break_seconds || 0) / 60}
                centerLabel={fmtHm(summary.observed_active_seconds || 0)}
              />
            </div>

            <div className="card">
              <h3 style={{ marginTop: 0, fontSize: "1rem" }}>{t("overview.activityTimeline24h")}</h3>
              <HourlyTimelineChart data={overview?.hourly_timeline || []} />
            </div>
          </div>

          {/* Weekly Comparison + App/Browser Summary */}
          <div className="grid-3">
            <div className="card">
              <h3 style={{ marginTop: 0, fontSize: "1rem" }}>{t("overview.sevenDayComparison")}</h3>
              <WeeklyComparisonChart data={overview?.weekly_trend || []} />
            </div>

            <div className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <h3 style={{ margin: 0, fontSize: "1rem" }}>{t("overview.topDesktopApps")}</h3>
                <button type="button" className="btn" style={{ padding: "4px 10px", fontSize: "0.78rem" }} onClick={() => onNavigate("analytics")}>
                  {t("overview.details")}
                </button>
              </div>
              <div style={{ marginTop: 12, display: "flex", flexDirection: "column", gap: 8 }}>
                {(overview?.top_applications || []).length === 0 ? (
                  <span className="muted" style={{ fontSize: "0.86rem" }}>
                    {t("overview.noDesktopSessions")}
                  </span>
                ) : (
                  overview.top_applications.slice(0, 5).map((app) => (
                    <div key={app.executable_name} style={{ display: "flex", justifyContent: "space-between", fontSize: "0.86rem" }}>
                      <span>{app.app_name}</span>
                      <span className="muted">{app.minutes}m</span>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <h3 style={{ margin: 0, fontSize: "1rem" }}>{t("overview.topBrowserDomains")}</h3>
                <button type="button" className="btn" style={{ padding: "4px 10px", fontSize: "0.78rem" }} onClick={() => onNavigate("planner")}>
                  {t("overview.studyTasks")}
                </button>
              </div>
              <div style={{ marginTop: 12, display: "flex", flexDirection: "column", gap: 8 }}>
                {(overview?.top_domains || []).length === 0 ? (
                  <span className="muted" style={{ fontSize: "0.86rem" }}>
                    {t("overview.noBrowserSessions")}
                  </span>
                ) : (
                  overview.top_domains.slice(0, 5).map((d) => (
                    <div key={d.domain} style={{ display: "flex", justifyContent: "space-between", fontSize: "0.86rem" }}>
                      <span>{d.domain}</span>
                      <span className="muted">{d.minutes}m ({d.category})</span>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* Smart Break Card & Achievement Overview Card */}
          <div className="grid-2">
            <div className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <h3 style={{ margin: 0, fontSize: "1rem" }}>{t("overview.smartBreakTitle")}</h3>
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ padding: "5px 12px", fontSize: "0.8rem" }}
                  onClick={() => {
                    const rec = breakInfo?.recommendation;
                    timer.start(rec?.recommended_mode || "short_break", rec?.recommended_minutes || 5);
                    onNavigate("focus");
                  }}
                >
                  {t("overview.startBreakBtn", { mins: breakInfo?.recommendation?.recommended_minutes || 5 })}
                </button>
              </div>
              <div className="grid-3" style={{ gap: 10, marginTop: 14 }}>
                <div>
                  <span className="muted" style={{ fontSize: "0.76rem" }}>{t("overview.recommendedBreak")}</span>
                  <div style={{ fontWeight: 700, color: "var(--secondary)" }}>
                    {breakInfo?.recommendation?.recommended_minutes || 5}m ({(breakInfo?.recommendation?.recommended_mode || "short_break").replace("_", " ")})
                  </div>
                </div>
                <div>
                  <span className="muted" style={{ fontSize: "0.76rem" }}>{t("overview.breaksToday")}</span>
                  <div style={{ fontWeight: 700 }}>{breakInfo?.today?.total_breaks || 0}</div>
                </div>
                <div>
                  <span className="muted" style={{ fontSize: "0.76rem" }}>{t("overview.focusBreakToday")}</span>
                  <div style={{ fontWeight: 700 }}>
                    {breakInfo?.today?.focus_minutes || 0}m / {breakInfo?.today?.break_minutes || 0}m
                  </div>
                </div>
              </div>
              <div className="muted" style={{ fontSize: "0.8rem", marginTop: 10 }}>
                {t("overview.lastFocusSession")}:{" "}
                {breakInfo?.last_focus_session
                  ? `${Math.round(breakInfo.last_focus_session.actual_seconds / 60)}m (${breakInfo.last_focus_session.session_date})`
                  : t("overview.noFocusYet")}
              </div>
            </div>

            <div className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <h3 style={{ margin: 0, fontSize: "1rem" }}>{t("overview.streaksTitle")}</h3>
                <button
                  type="button"
                  className="btn"
                  style={{ padding: "5px 12px", fontSize: "0.8rem" }}
                  onClick={() => onNavigate("achievements")}
                >
                  {t("overview.viewAllBadges")}
                </button>
              </div>
              <div className="grid-3" style={{ gap: 10, marginTop: 14 }}>
                <div>
                  <span className="muted" style={{ fontSize: "0.76rem" }}>{t("overview.currentStreak")}</span>
                  <div style={{ fontWeight: 700, color: "var(--primary)" }}>
                    {achInfo?.streaks?.current_streak || 0} {t("common.days")}
                  </div>
                </div>
                <div>
                  <span className="muted" style={{ fontSize: "0.76rem" }}>{t("overview.longestStreak")}</span>
                  <div style={{ fontWeight: 700 }}>{achInfo?.streaks?.longest_streak || 0} {t("common.days")}</div>
                </div>
                <div>
                  <span className="muted" style={{ fontSize: "0.76rem" }}>{t("overview.unlockedBadges")}</span>
                  <div style={{ fontWeight: 700, color: "var(--accent)" }}>
                    {achInfo?.summary?.unlocked_count || 0} / {achInfo?.summary?.total_badges || 8}
                  </div>
                </div>
              </div>
              {achInfo?.summary?.next_achievement && (
                <div style={{ marginTop: 10 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.78rem" }}>
                    <span className="muted">{t("overview.nextLabel")}: {achInfo.summary.next_achievement.title}</span>
                    <span>{achInfo.summary.next_achievement.progress_pct}%</span>
                  </div>
                  <div style={{ height: 6, background: "var(--border)", borderRadius: 99, marginTop: 4 }}>
                    <div
                      style={{
                        width: `${achInfo.summary.next_achievement.progress_pct}%`,
                        height: "100%",
                        background: "var(--primary)",
                        borderRadius: 99,
                      }}
                    />
                  </div>
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function StatCard({ label, value, sub, accent }) {
  return (
    <div className="card">
      <div className="muted" style={{ fontSize: "0.8rem", fontWeight: 500 }}>{label}</div>
      <div style={{ fontSize: "1.6rem", fontWeight: 700, margin: "6px 0", color: accent }}>
        {value}
      </div>
      <div className="muted" style={{ fontSize: "0.78rem" }}>{sub}</div>
    </div>
  );
}
