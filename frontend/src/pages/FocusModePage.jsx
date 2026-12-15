import React, { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Coffee, Pause, Play, RotateCcw, Square } from "lucide-react";
import { api } from "../services/api";
import { MODE_DEFAULTS, useFocusTimer } from "../context/FocusTimerContext";

export function FocusModePage({ onNotify }) {
  const { t } = useTranslation();
  const timer = useFocusTimer();
  const [tasks, setTasks] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [breakInfo, setBreakInfo] = useState(null);
  const [dismissedBreak, setDismissedBreak] = useState(false);
  const [postponedUntil, setPostponedUntil] = useState(0);

  const [focusInt, setFocusInt] = useState(25);
  const [shortBreakInt, setShortBreakInt] = useState(5);
  const [longBreakInt, setLongBreakInt] = useState(15);

  const loadHistory = useCallback(async () => {
    try {
      const [t, s, br] = await Promise.all([
        api.listTasks(),
        api.listFocusSessions(),
        api.breaks(),
      ]);
      setTasks(t || []);
      setSessions(s || []);
      setBreakInfo(br || null);
      if (br?.preferences) {
        setFocusInt(br.preferences.focus_interval_minutes || 25);
        setShortBreakInt(br.preferences.short_break_minutes || 5);
        setLongBreakInt(br.preferences.long_break_minutes || 15);
      }
    } catch {
      // Handled gracefully
    }
  }, []);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const handleSaveBreakPrefs = async (e) => {
    e.preventDefault();
    try {
      await api.patchMe({
        focus_interval_minutes: Number(focusInt),
        short_break_minutes: Number(shortBreakInt),
        long_break_minutes: Number(longBreakInt),
      });
      if (timer.status === "idle") {
        const nextMins =
          timer.mode === "focus"
            ? Number(focusInt)
            : timer.mode === "short_break"
              ? Number(shortBreakInt)
              : Number(longBreakInt);
        timer.setCustomDuration(nextMins);
      }
      onNotify?.(t("focus.prefsSaved"));
      loadHistory();
    } catch (err) {
      onNotify?.(err.message || "Failed to save break intervals.", "error");
    }
  };

  const totalSecs = timer.plannedMinutes * 60;
  const progress = totalSecs > 0 ? (totalSecs - timer.secondsLeft) / totalSecs : 0;
  const r = 108;
  const circ = 2 * Math.PI * r;
  const dashOffset = circ * (1 - Math.min(1, Math.max(0, progress)));

  const mins = Math.floor(timer.secondsLeft / 60);
  const secs = timer.secondsLeft % 60;
  const clockStr = `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;

  const rec = breakInfo?.recommendation;
  const showSmartSuggestion =
    rec?.should_recommend &&
    !dismissedBreak &&
    Date.now() >= postponedUntil &&
    timer.status === "idle";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      {/* Smart Break Recommendation Banner */}
      {showSmartSuggestion && (
        <div
          className="card"
          style={{
            borderColor: "var(--primary)",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 12,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <Coffee size={22} color="var(--primary)" />
            <div>
              <strong style={{ color: "var(--primary)" }}>{t("focus.smartBreakRec")}</strong>
              <div className="muted" style={{ fontSize: "0.86rem", marginTop: 2 }}>
                {rec.reason}
              </div>
              {rec.unfinished_task && (
                <div style={{ fontSize: "0.8rem", color: "var(--secondary)", marginTop: 4 }}>
                  {t("focus.resumeAfterBreak")} <strong>{rec.unfinished_task.title}</strong>
                </div>
              )}
            </div>
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => {
                setDismissedBreak(true);
                timer.start(rec.recommended_mode, rec.recommended_minutes);
              }}
            >
              {t("overview.startBreakBtn", { mins: rec.recommended_minutes })}
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => {
                setPostponedUntil(Date.now() + 10 * 60 * 1000);
                onNotify?.(t("focus.postponedToast"));
              }}
            >
              {t("focus.postpone10m")}
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => setDismissedBreak(true)}
            >
              {t("focus.dismiss")}
            </button>
          </div>
        </div>
      )}

      <div className="grid-2" style={{ alignItems: "start" }}>
        {/* Circular Countdown Timer */}
        <div className="card" style={{ display: "flex", flexDirection: "column", alignItems: "center", padding: 28 }}>
          <div style={{ display: "flex", gap: 8, marginBottom: 20, flexWrap: "wrap" }}>
            {[
              { id: "focus", label: `${t("focus.focusLabel")} (${focusInt}m)`, mins: focusInt },
              { id: "short_break", label: `${t("focus.shortBreakLabel")} (${shortBreakInt}m)`, mins: shortBreakInt },
              { id: "long_break", label: `${t("focus.longBreakLabel")} (${longBreakInt}m)`, mins: longBreakInt },
            ].map((m) => (
              <button
                key={m.id}
                type="button"
                className={`btn ${timer.mode === m.id ? "btn-primary" : ""}`}
                disabled={timer.status !== "idle"}
                onClick={() => timer.selectMode(m.id, m.mins ?? MODE_DEFAULTS[m.id])}
              >
                {m.label}
              </button>
            ))}
          </div>

          <div style={{ position: "relative", width: 250, height: 250, margin: "8px 0 20px" }}>
            <svg width="250" height="250" viewBox="0 0 250 250">
              <circle cx="125" cy="125" r={r} fill="none" stroke="var(--border)" strokeWidth="12" />
              <circle
                cx="125"
                cy="125"
                r={r}
                fill="none"
                stroke={timer.mode === "focus" ? "var(--primary)" : "var(--secondary)"}
                strokeWidth="12"
                strokeDasharray={circ}
                strokeDashoffset={dashOffset}
                strokeLinecap="round"
                transform="rotate(-90 125 125)"
                style={{ transition: "stroke-dashoffset 0.4s linear" }}
              />
            </svg>
            <div
              style={{
                position: "absolute",
                inset: 0,
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <div style={{ fontSize: "2.6rem", fontWeight: 700, letterSpacing: "-0.02em" }}>
                {clockStr}
              </div>
              <div className="muted" style={{ fontSize: "0.84rem", textTransform: "capitalize" }}>
                {timer.mode.replace("_", " ")} • {timer.status}
              </div>
            </div>
          </div>

          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", justifyContent: "center" }}>
            {timer.status === "idle" && (
              <button type="button" className="btn btn-primary" onClick={() => timer.start()}>
                <Play size={16} /> {t("focus.startSession")}
              </button>
            )}
            {timer.status === "running" && (
              <button type="button" className="btn" onClick={timer.pause}>
                <Pause size={16} /> {t("focus.pause")}
              </button>
            )}
            {timer.status === "paused" && (
              <button type="button" className="btn btn-primary" onClick={timer.resume}>
                <Play size={16} /> {t("focus.resume")}
              </button>
            )}
            {timer.status !== "idle" && (
              <button
                type="button"
                className="btn btn-danger"
                onClick={async () => {
                  await timer.endSession();
                  setDismissedBreak(false);
                  loadHistory();
                }}
              >
                <Square size={16} /> {t("focus.endAndSave")}
              </button>
            )}
          </div>

          <div style={{ width: "100%", marginTop: 22, display: "flex", flexDirection: "column", gap: 12 }}>
            <div className="grid-2">
              <div>
                <label className="muted" style={{ fontSize: "0.8rem", display: "block", marginBottom: 4 }}>
                  {t("focus.customDuration")}
                </label>
                <input
                  className="input"
                  type="number"
                  min="1"
                  max="240"
                  disabled={timer.status !== "idle"}
                  value={timer.plannedMinutes}
                  onChange={(e) => timer.setCustomDuration(e.target.value)}
                />
              </div>
              <div>
                <label className="muted" style={{ fontSize: "0.8rem", display: "block", marginBottom: 4 }}>
                  {t("focus.linkTask")}
                </label>
                <select
                  className="select"
                  value={timer.selectedTaskId}
                  onChange={(e) => timer.setSelectedTaskId(e.target.value)}
                >
                  <option value="">{t("focus.noLinkedTask")}</option>
                  {tasks
                    .filter((task) => task.status !== "completed")
                    .map((task) => (
                      <option key={task.id} value={task.id}>
                        {task.title}
                      </option>
                    ))}
                </select>
              </div>
            </div>

            <input
              className="input"
              placeholder={t("focus.notesPlaceholder")}
              value={timer.notes}
              onChange={(e) => timer.setNotes(e.target.value)}
            />
          </div>
        </div>

        {/* Right Column: Completion Card, Smart Break & Recovery Assistant, History */}
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {timer.lastCompleted && (
            <div className="card" style={{ borderColor: "var(--primary)" }}>
              <h3 style={{ marginTop: 0, color: "var(--primary)" }}>
                {timer.lastCompleted.mode === "focus" ? t("focus.focusSaved") : t("focus.breakCompleted")}
              </h3>
              <p className="muted" style={{ margin: 0, fontSize: "0.9rem" }}>
                {t("focus.recordedSummary", {
                  mins: Math.round(timer.lastCompleted.actual_seconds / 60),
                  secs: Math.round(timer.lastCompleted.actual_seconds),
                  mode: timer.lastCompleted.mode.replace("_", " "),
                })}
              </p>
              {timer.lastCompleted.mode !== "focus" && rec?.unfinished_task && (
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ marginTop: 12 }}
                  onClick={() => {
                    timer.setSelectedTaskId(String(rec.unfinished_task.id));
                    timer.start("focus", focusInt);
                  }}
                >
                  <RotateCcw size={14} /> {t("focus.resumeTaskBtn", { title: rec.unfinished_task.title })}
                </button>
              )}
            </div>
          )}

          {/* Smart Break Summary & Custom Intervals */}
          <div className="card">
            <h3 style={{ marginTop: 0 }}>{t("focus.assistantTitle")}</h3>
            <div className="grid-3" style={{ gap: 10, marginBottom: 14 }}>
              <div>
                <span className="muted" style={{ fontSize: "0.76rem" }}>{t("overview.breaksToday")}</span>
                <div style={{ fontSize: "1.25rem", fontWeight: 700, color: "var(--secondary)" }}>
                  {breakInfo?.today?.total_breaks || 0}
                </div>
              </div>
              <div>
                <span className="muted" style={{ fontSize: "0.76rem" }}>{t("focus.todayFocusBreak")}</span>
                <div style={{ fontSize: "1.05rem", fontWeight: 600 }}>
                  {breakInfo?.today?.focus_minutes || 0}m / {breakInfo?.today?.break_minutes || 0}m
                </div>
              </div>
              <div>
                <span className="muted" style={{ fontSize: "0.76rem" }}>{t("focus.weeklyFocusBreak")}</span>
                <div style={{ fontSize: "1.05rem", fontWeight: 600 }}>
                  {breakInfo?.weekly?.focus_minutes || 0}m / {breakInfo?.weekly?.break_minutes || 0}m
                </div>
              </div>
            </div>

            <form onSubmit={handleSaveBreakPrefs} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <div className="grid-3" style={{ gap: 8 }}>
                <div>
                  <label className="muted" style={{ fontSize: "0.76rem" }}>{t("focus.focusMin")}</label>
                  <input className="input" type="number" min="5" max="180" value={focusInt} onChange={(e) => setFocusInt(e.target.value)} />
                </div>
                <div>
                  <label className="muted" style={{ fontSize: "0.76rem" }}>{t("focus.shortBreakMin")}</label>
                  <input className="input" type="number" min="1" max="60" value={shortBreakInt} onChange={(e) => setShortBreakInt(e.target.value)} />
                </div>
                <div>
                  <label className="muted" style={{ fontSize: "0.76rem" }}>{t("focus.longBreakMin")}</label>
                  <input className="input" type="number" min="5" max="90" value={longBreakInt} onChange={(e) => setLongBreakInt(e.target.value)} />
                </div>
              </div>
              <button type="submit" className="btn">{t("focus.saveBreakIntervals")}</button>
            </form>
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>{t("focus.recentHistory")}</h3>
            {sessions.length === 0 ? (
              <div style={{ padding: "8px 0" }}>
                <p className="muted" style={{ marginTop: 0 }}>
                  {t("focus.emptySessions")}
                </p>
                {timer.status === "idle" && (
                  <button type="button" className="btn btn-primary" onClick={() => timer.start()}>
                    {t("overview.startFocus")}
                  </button>
                )}
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {sessions.slice(0, 8).map((s) => (
                  <div
                    key={s.id}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      paddingBottom: 8,
                      borderBottom: "1px solid var(--border)",
                      fontSize: "0.86rem",
                    }}
                  >
                    <div>
                      <strong style={{ textTransform: "capitalize" }}>{s.mode.replace("_", " ")}</strong>
                      <div className="muted" style={{ fontSize: "0.78rem" }}>
                        {s.session_date} {s.notes ? `• ${s.notes}` : ""}
                      </div>
                    </div>
                    <span className={`badge ${s.mode === "focus" ? "badge-ok" : "badge-warn"}`}>
                      {Math.round(s.actual_seconds / 60)}m
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
