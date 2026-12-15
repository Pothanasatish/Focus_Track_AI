import React, { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Award, ChevronLeft, ChevronRight, Flame, Lock, Trophy } from "lucide-react";
import { api } from "../services/api";

const HEATMAP_COLORS = [
  "rgba(255,255,255,0.05)",
  "rgba(128, 235, 211, 0.22)",
  "rgba(128, 235, 211, 0.45)",
  "rgba(120, 216, 242, 0.72)",
  "#80EBD3",
];

export function AchievementsPage({ onNotify }) {
  const { t } = useTranslation();
  const [month, setMonth] = useState(new Date().toISOString().slice(0, 7));
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [selectedBadge, setSelectedBadge] = useState(null);
  const [selectedDay, setSelectedDay] = useState(null);

  const loadAchievements = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.achievements(undefined, month);
      setData(res);
      if (res?.summary?.newly_unlocked?.length > 0) {
        onNotify?.(`Unlocked ${res.summary.newly_unlocked.length} new achievement badge(s)!`);
      }
    } catch (err) {
      onNotify?.(err.message || "Failed to load achievements.", "error");
    } finally {
      setLoading(false);
    }
  }, [month, onNotify]);

  useEffect(() => {
    loadAchievements();
  }, [loadAchievements]);

  const shiftMonth = (delta) => {
    const [y, m] = month.split("-").map(Number);
    const d = new Date(y, m - 1 + delta, 1);
    setMonth(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`);
  };

  if (loading) {
    return (
      <div className="grid-4">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="skeleton" />
        ))}
      </div>
    );
  }

  const streaks = data?.streaks || {};
  const records = data?.personal_records || {};
  const summary = data?.summary || {};
  const nextAch = summary.next_achievement;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      {/* Top Streak & Achievement KPIs */}
      <div className="grid-4">
        <div className="card">
          <div className="muted" style={{ fontSize: "0.8rem" }}>{t("achievements.currentStreak")}</div>
          <div style={{ fontSize: "1.65rem", fontWeight: 700, color: "var(--primary)", display: "flex", alignItems: "center", gap: 8, marginTop: 4 }}>
            <Flame size={22} /> {streaks.current_streak || 0} {t("common.days")}
          </div>
          <div className="muted" style={{ fontSize: "0.78rem" }}>{t("achievements.goalPerDay", { mins: data?.daily_target_minutes || 240 })}</div>
        </div>
        <div className="card">
          <div className="muted" style={{ fontSize: "0.8rem" }}>{t("achievements.longestStreak")}</div>
          <div style={{ fontSize: "1.65rem", fontWeight: 700, color: "var(--secondary)", marginTop: 4 }}>
            {streaks.longest_streak || 0} {t("common.days")}
          </div>
          <div className="muted" style={{ fontSize: "0.78rem" }}>{t("achievements.totalGoalDays", { count: streaks.qualifying_days_total || 0 })}</div>
        </div>
        <div className="card">
          <div className="muted" style={{ fontSize: "0.8rem" }}>{t("achievements.unlockedBadges")}</div>
          <div style={{ fontSize: "1.65rem", fontWeight: 700, color: "var(--accent)", display: "flex", alignItems: "center", gap: 8, marginTop: 4 }}>
            <Trophy size={20} /> {summary.unlocked_count || 0} / {summary.total_badges || 8}
          </div>
          <div className="muted" style={{ fontSize: "0.78rem" }}>{t("achievements.clickBadgeHint")}</div>
        </div>
        <div className="card">
          <div className="muted" style={{ fontSize: "0.8rem" }}>{t("achievements.nextAchievement")}</div>
          {nextAch ? (
            <>
              <div style={{ fontSize: "0.95rem", fontWeight: 600, marginTop: 6 }}>{nextAch.title}</div>
              <div style={{ height: 7, background: "var(--border)", borderRadius: 99, margin: "8px 0 4px" }}>
                <div style={{ width: `${nextAch.progress_pct}%`, height: "100%", background: "var(--primary)", borderRadius: 99 }} />
              </div>
              <div className="muted" style={{ fontSize: "0.76rem" }}>
                {nextAch.current} / {nextAch.target} {nextAch.unit} ({nextAch.progress_pct}%)
              </div>
            </>
          ) : (
            <div style={{ fontSize: "1rem", fontWeight: 700, color: "var(--primary)", marginTop: 8 }}>
              {t("achievements.allUnlocked")}
            </div>
          )}
        </div>
      </div>

      {/* Personal Records & Monthly Calendar Heatmap */}
      <div className="grid-2" style={{ alignItems: "start" }}>
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
            <div>
              <h3 style={{ margin: 0 }}>{t("achievements.calendarTitle", { month })}</h3>
              <span className="muted" style={{ fontSize: "0.8rem" }}>
                {t("achievements.calendarHint")}
              </span>
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              <button type="button" className="btn" onClick={() => shiftMonth(-1)} aria-label="Previous month">
                <ChevronLeft size={15} />
              </button>
              <button type="button" className="btn" onClick={() => shiftMonth(1)} aria-label="Next month">
                <ChevronRight size={15} />
              </button>
            </div>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(7, minmax(0, 1fr))", gap: 6 }}>
            {(data?.calendar_heatmap || []).map((cell) => (
              <button
                key={cell.date}
                type="button"
                onClick={() => setSelectedDay(cell)}
                title={`${cell.date}: ${cell.focus_minutes}m`}
                style={{
                  aspectRatio: "1 / 1",
                  borderRadius: 8,
                  border: selectedDay?.date === cell.date ? "2px solid var(--text)" : "1px solid var(--border)",
                  background: HEATMAP_COLORS[cell.intensity] || HEATMAP_COLORS[0],
                  color: cell.intensity >= 3 ? "#0D1117" : "var(--text)",
                  fontSize: "0.76rem",
                  fontWeight: 600,
                }}
              >
                {cell.day}
              </button>
            ))}
          </div>

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 12, fontSize: "0.76rem" }}>
            <span className="muted">
              {selectedDay
                ? `${selectedDay.date}: ${selectedDay.focus_minutes}m${selectedDay.goal_met ? ` (${t("achievements.goalMetTag")})` : ""}`
                : t("achievements.selectDay")}
            </span>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
              <span className="muted">{t("achievements.less")}</span>
              {HEATMAP_COLORS.map((c, idx) => (
                <span key={idx} style={{ width: 12, height: 12, borderRadius: 3, background: c, border: "1px solid var(--border)" }} />
              ))}
              <span className="muted">{t("achievements.more")}</span>
            </span>
          </div>
        </div>

        <div className="card">
          <h3 style={{ marginTop: 0 }}>{t("achievements.personalRecords")}</h3>
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <RecordRow label={t("achievements.longestSession")} value={`${records.longest_focus_session_minutes || 0} ${t("common.min")}`} />
            <RecordRow label={t("achievements.highestDaily")} value={`${records.highest_daily_focus_minutes || 0} ${t("common.min")}`} />
            <RecordRow label={t("achievements.longestStreakRecord")} value={`${records.longest_streak_days || 0} ${t("common.days")}`} />
            <RecordRow label={t("achievements.totalCompletedSessions")} value={`${records.total_completed_focus_sessions || 0}`} />
            <RecordRow label={t("achievements.totalFocusHours")} value={`${records.total_focus_hours || 0} ${t("common.hrs")}`} />
          </div>
        </div>
      </div>

      {/* Achievement Badges Grid */}
      <div className="card">
        <h3 style={{ marginTop: 0 }}>{t("achievements.badgesTitle")}</h3>
        <div className="grid-4">
          {(data?.badges || []).map((b) => (
            <button
              key={b.badge_key}
              type="button"
              onClick={() => setSelectedBadge(b)}
              className="card"
              style={{
                textAlign: "left",
                background: "var(--bg)",
                borderColor: b.unlocked ? "var(--primary)" : "var(--border)",
                opacity: b.unlocked ? 1 : 0.62,
                padding: 16,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                {b.unlocked ? <Award size={20} color="var(--primary)" /> : <Lock size={18} color="var(--muted)" />}
                <span className={`badge ${b.unlocked ? "badge-ok" : ""}`}>
                  {b.unlocked ? t("achievements.unlocked") : t("achievements.locked")}
                </span>
              </div>
              <div style={{ fontWeight: 600, fontSize: "0.92rem", color: "var(--text)" }}>{b.title}</div>
              <div className="muted" style={{ fontSize: "0.78rem", marginTop: 4 }}>{b.description}</div>
              {b.unlocked_at && (
                <div style={{ fontSize: "0.72rem", color: "var(--secondary)", marginTop: 8 }}>
                  {t("achievements.unlocked")}: {b.unlocked_at.slice(0, 10)}
                </div>
              )}
            </button>
          ))}
        </div>
      </div>

      {/* Achievement Detail Modal */}
      {selectedBadge && (
        <div className="modal-backdrop" role="dialog" aria-modal="true">
          <div className="modal-panel">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span className={`badge ${selectedBadge.unlocked ? "badge-ok" : ""}`}>
                {selectedBadge.category} • {selectedBadge.unlocked ? t("achievements.unlocked") : t("achievements.locked")}
              </span>
            </div>
            <h3 style={{ marginBottom: 8 }}>{selectedBadge.title}</h3>
            <p className="muted" style={{ fontSize: "0.9rem" }}>{selectedBadge.description}</p>
            {selectedBadge.unlocked_at && (
              <p style={{ fontSize: "0.84rem", color: "var(--primary)" }}>
                {t("achievements.earnedOn", { date: selectedBadge.unlocked_at.slice(0, 10) })}
              </p>
            )}
            <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 18 }}>
              <button type="button" className="btn btn-primary" onClick={() => setSelectedBadge(null)}>
                {t("common.close")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function RecordRow({ label, value }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", paddingBottom: 10, borderBottom: "1px solid var(--border)", fontSize: "0.9rem" }}>
      <span className="muted">{label}</span>
      <strong>{value}</strong>
    </div>
  );
}
