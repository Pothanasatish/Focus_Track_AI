import React, { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../services/api";

const GOAL_OPTIONS = [
  "Deep Work Coding",
  "Exam & Study Prep",
  "Reduce Context Switching",
  "Limit Social Media",
  "Consistent Daily Routine",
];

const AVATAR_COLORS = ["#80EBD3", "#78D8F2", "#617DF5", "#FBBF24", "#FB7185"];

export function OnboardingPage({ user, onComplete, onNotify }) {
  const { t } = useTranslation();
  const [step, setStep] = useState(1);
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [avatarColor, setAvatarColor] = useState(user?.avatar_color || "#80EBD3");
  const [goals, setGoals] = useState(user?.preferences?.productivity_goals || ["Deep Work Coding"]);
  const [dailyTarget, setDailyTarget] = useState(
    user?.preferences?.daily_focus_target_minutes || 240
  );
  const [workStart, setWorkStart] = useState(user?.preferences?.work_start_hour || "09:00");
  const [workEnd, setWorkEnd] = useState(user?.preferences?.work_end_hour || "18:00");
  const [saving, setSaving] = useState(false);

  const toggleGoal = (goal) => {
    setGoals((prev) =>
      prev.includes(goal) ? prev.filter((g) => g !== goal) : [...prev, goal]
    );
  };

  const handleFinish = async () => {
    if (fullName.trim().length < 2) {
      onNotify?.("Please enter a valid display name.", "error");
      setStep(2);
      return;
    }
    setSaving(true);
    try {
      const updated = await api.putMe({
        full_name: fullName.trim(),
        avatar_color: avatarColor,
        onboarding_completed: true,
        productivity_goals: goals,
        daily_focus_target_minutes: Number(dailyTarget),
        work_start_hour: workStart,
        work_end_hour: workEnd,
        theme: user?.preferences?.theme || "dark",
        ai_consent: user?.preferences?.ai_consent || false,
      });
      onNotify?.(t("onboarding.savedToast"));
      onComplete(updated);
    } catch (err) {
      onNotify?.(err.message || "Failed to save onboarding preferences.", "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 20,
      }}
    >
      <div className="card" style={{ width: "100%", maxWidth: 560, padding: 28 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
          <span className="badge badge-ok">{t("onboarding.stepOf", { step })}</span>
          <div style={{ display: "flex", gap: 6 }}>
            {[1, 2, 3, 4].map((s) => (
              <span
                key={s}
                style={{
                  width: 28,
                  height: 6,
                  borderRadius: 99,
                  background: s <= step ? "var(--primary)" : "var(--border)",
                }}
              />
            ))}
          </div>
        </div>

        {step === 1 && (
          <div>
            <h2 style={{ marginTop: 0 }}>{t("onboarding.welcomeTitle")}</h2>
            <p className="muted" style={{ lineHeight: 1.6 }}>
              {t("onboarding.welcomeDesc")}
            </p>
          </div>
        )}

        {step === 2 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <h2 style={{ margin: 0 }}>{t("onboarding.profileTitle")}</h2>
            <div>
              <label className="muted" style={{ fontSize: "0.84rem", display: "block", marginBottom: 6 }}>
                {t("onboarding.displayName")}
              </label>
              <input
                className="input"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
            </div>
            <div>
              <label className="muted" style={{ fontSize: "0.84rem", display: "block", marginBottom: 8 }}>
                {t("onboarding.avatarColor")}
              </label>
              <div style={{ display: "flex", gap: 10 }}>
                {AVATAR_COLORS.map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setAvatarColor(c)}
                    style={{
                      width: 34,
                      height: 34,
                      borderRadius: "999px",
                      background: c,
                      border: avatarColor === c ? "3px solid var(--text)" : "1px solid var(--border)",
                    }}
                    aria-label={`Select color ${c}`}
                  />
                ))}
              </div>
            </div>
          </div>
        )}

        {step === 3 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <h2 style={{ margin: 0 }}>{t("onboarding.goalsTitle")}</h2>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              {GOAL_OPTIONS.map((g) => {
                const selected = goals.includes(g);
                return (
                  <button
                    key={g}
                    type="button"
                    className={`btn ${selected ? "btn-primary" : ""}`}
                    onClick={() => toggleGoal(g)}
                  >
                    {selected ? `✓ ${g}` : g}
                  </button>
                );
              })}
            </div>
            <div>
              <label className="muted" style={{ fontSize: "0.84rem", display: "block", marginBottom: 6 }}>
                {t("onboarding.dailyTarget")}: <strong>{dailyTarget} {t("common.min")}</strong> ({(dailyTarget / 60).toFixed(1)}h)
              </label>
              <input
                type="range"
                min="60"
                max="480"
                step="30"
                value={dailyTarget}
                onChange={(e) => setDailyTarget(Number(e.target.value))}
                style={{ width: "100%" }}
              />
            </div>
          </div>
        )}

        {step === 4 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <h2 style={{ margin: 0 }}>{t("onboarding.hoursTitle")}</h2>
            <div className="grid-2">
              <div>
                <label className="muted" style={{ fontSize: "0.84rem", display: "block", marginBottom: 6 }}>
                  {t("onboarding.startHour")}
                </label>
                <input
                  className="input"
                  type="time"
                  value={workStart}
                  onChange={(e) => setWorkStart(e.target.value)}
                />
              </div>
              <div>
                <label className="muted" style={{ fontSize: "0.84rem", display: "block", marginBottom: 6 }}>
                  {t("onboarding.endHour")}
                </label>
                <input
                  className="input"
                  type="time"
                  value={workEnd}
                  onChange={(e) => setWorkEnd(e.target.value)}
                />
              </div>
            </div>
          </div>
        )}

        <div style={{ display: "flex", justifyContent: "space-between", marginTop: 24 }}>
          <button
            type="button"
            className="btn"
            disabled={step === 1}
            onClick={() => setStep((s) => Math.max(1, s - 1))}
          >
            {t("onboarding.back")}
          </button>
          {step < 4 ? (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => setStep((s) => Math.min(4, s + 1))}
            >
              {t("onboarding.continue")}
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-primary"
              disabled={saving}
              onClick={handleFinish}
            >
              {saving ? t("onboarding.saving") : t("onboarding.finish")}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
