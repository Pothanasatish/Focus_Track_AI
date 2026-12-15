import React from "react";
import { useTranslation } from "react-i18next";
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  Calendar,
  CheckCircle2,
  CheckSquare,
  Clock,
  Coffee,
  Lightbulb,
  Sparkles,
  Zap,
} from "lucide-react";

function fmtMins(val) {
  const m = Math.round(Number(val) || 0);
  const h = Math.floor(m / 60);
  const rem = m % 60;
  return h > 0 ? `${h}h ${rem}m` : `${m}m`;
}

const PRIORITY_STYLES = {
  High: {
    bg: "rgba(251, 146, 60, 0.14)",
    color: "#FB923C",
    border: "rgba(251, 146, 60, 0.35)",
  },
  Medium: {
    bg: "rgba(120, 216, 242, 0.14)",
    color: "var(--secondary)",
    border: "rgba(120, 216, 242, 0.35)",
  },
  Low: {
    bg: "rgba(128, 235, 211, 0.14)",
    color: "var(--primary)",
    border: "rgba(128, 235, 211, 0.35)",
  },
};

export function AIReportDashboard({ aiReport, fallbackDate, translatedStructured }) {
  const { t } = useTranslation();
  const structured = translatedStructured || aiReport?.structured_report;
  if (!structured) {
    const cleanText = (aiReport?.report_markdown || t("ai.notEnoughData"))
      .replace(/\*\*/g, "")
      .replace(/---/g, "");
    return (
      <div className="card" style={{ marginTop: 14 }}>
        <p style={{ margin: 0, lineHeight: 1.6 }}>{cleanText}</p>
      </div>
    );
  }

  const metrics = structured.productivity_metrics || {};
  const summary = structured.daily_summary || {};
  const observations = structured.behavior_observations || [];
  const strengths = structured.strengths || [];
  const improvements = structured.areas_to_improve || [];
  const recommendations = structured.recommendations || [];
  const tomorrowPlan = structured.tomorrow_focus_plan || [];
  const analysisDate = metrics.date || fallbackDate || "Today";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18, marginTop: 16 }}>
      {/* A. Daily Productivity Summary */}
      <div className="card" style={{ borderColor: "rgba(128, 235, 211, 0.3)" }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 10,
            marginBottom: 14,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Sparkles size={18} color="var(--primary)" />
            <h3 style={{ margin: 0 }}>{t("ai.dailySummaryTitle")}</h3>
          </div>
          <span className="badge badge-ok">
            {analysisDate} • {aiReport.model_used || "Groq AI"}
          </span>
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
            gap: 12,
            marginBottom: 16,
          }}
        >
          <MetricMiniCard
            icon={<Calendar size={15} color="var(--secondary)" />}
            label={t("ai.analysisDate")}
            value={analysisDate}
            accent="var(--secondary)"
          />
          <MetricMiniCard
            icon={<Clock size={15} color="var(--secondary)" />}
            label={t("ai.totalActiveTime")}
            value={fmtMins(metrics.total_active_minutes)}
            accent="var(--text)"
          />
          <MetricMiniCard
            icon={<Zap size={15} color="var(--primary)" />}
            label={t("ai.productiveTime")}
            value={fmtMins(metrics.productive_minutes)}
            accent="var(--primary)"
          />
          <MetricMiniCard
            icon={<AlertCircle size={15} color="#FB923C" />}
            label={t("ai.distractionTime")}
            value={fmtMins(metrics.distraction_minutes)}
            accent="#FB923C"
          />
          <MetricMiniCard
            icon={<Coffee size={15} color="var(--muted)" />}
            label={t("ai.idleTime")}
            value={fmtMins(metrics.idle_minutes)}
            accent="var(--muted)"
          />
        </div>

        <div
          style={{
            background: "var(--bg)",
            border: "1px solid var(--border)",
            borderLeft: "3px solid var(--primary)",
            borderRadius: 10,
            padding: "14px 16px",
          }}
        >
          <div style={{ fontWeight: 600, fontSize: "0.94rem", color: "var(--primary)", marginBottom: 4 }}>
            {summary.headline || t("ai.overallObservation")}
          </div>
          <p className="muted" style={{ margin: 0, fontSize: "0.9rem", lineHeight: 1.6 }}>
            {summary.overall_observation || t("ai.notEnoughData")}
          </p>
        </div>
      </div>

      {/* B. Productivity Behavior Observations */}
      <div className="card">
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 14 }}>
          <Activity size={18} color="var(--secondary)" />
          <h3 style={{ margin: 0 }}>{t("ai.behaviorObservations")}</h3>
        </div>
        {observations.length === 0 ? (
          <span className="muted" style={{ fontSize: "0.86rem" }}>{t("ai.notEnoughData")}</span>
        ) : (
          <div className="grid-3">
            {observations.map((obs, idx) => (
              <div
                key={idx}
                className="card"
                style={{
                  background: "var(--bg)",
                  padding: 14,
                  borderColor: "rgba(120, 216, 242, 0.25)",
                }}
              >
                <span
                  className="badge"
                  style={{
                    background: "rgba(120, 216, 242, 0.12)",
                    color: "var(--secondary)",
                    borderColor: "rgba(120, 216, 242, 0.3)",
                    marginBottom: 8,
                  }}
                >
                  {obs.title}
                </span>
                <p style={{ margin: 0, fontSize: "0.86rem", lineHeight: 1.55 }}>{obs.detail}</p>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* C. Focus Strengths & D. Areas to Improve */}
      <div className="grid-2">
        <div className="card">
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
            <CheckCircle2 size={18} color="var(--primary)" />
            <h3 style={{ margin: 0 }}>{t("ai.focusStrengths")}</h3>
          </div>
          {strengths.length === 0 ? (
            <span className="muted" style={{ fontSize: "0.86rem" }}>{t("ai.notEnoughData")}</span>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {strengths.map((item, idx) => (
                <div
                  key={idx}
                  style={{
                    background: "rgba(128, 235, 211, 0.08)",
                    border: "1px solid rgba(128, 235, 211, 0.25)",
                    borderRadius: 10,
                    padding: "12px 14px",
                  }}
                >
                  <div style={{ fontWeight: 600, fontSize: "0.9rem", color: "var(--primary)" }}>
                    {item.title}
                  </div>
                  <div className="muted" style={{ fontSize: "0.84rem", marginTop: 4, lineHeight: 1.5 }}>
                    {item.detail}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card">
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
            <AlertTriangle size={18} color="#FB923C" />
            <h3 style={{ margin: 0 }}>{t("ai.areasToImprove")}</h3>
          </div>
          {improvements.length === 0 ? (
            <span className="muted" style={{ fontSize: "0.86rem" }}>{t("ai.notEnoughData")}</span>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {improvements.map((item, idx) => (
                <div
                  key={idx}
                  style={{
                    background: "rgba(251, 146, 60, 0.08)",
                    border: "1px solid rgba(251, 146, 60, 0.28)",
                    borderRadius: 10,
                    padding: "12px 14px",
                  }}
                >
                  <div style={{ fontWeight: 600, fontSize: "0.9rem", color: "#FB923C" }}>
                    {item.title}
                  </div>
                  <div className="muted" style={{ fontSize: "0.84rem", marginTop: 4, lineHeight: 1.5 }}>
                    {item.detail}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* E. Personalized AI Recommendations */}
      <div className="card">
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 14 }}>
          <Lightbulb size={18} color="var(--primary)" />
          <h3 style={{ margin: 0 }}>{t("ai.recommendations")}</h3>
        </div>
        {recommendations.length === 0 ? (
          <span className="muted" style={{ fontSize: "0.86rem" }}>{t("ai.notEnoughData")}</span>
        ) : (
          <div className="grid-3">
            {recommendations.map((rec, idx) => {
              const pStyle = PRIORITY_STYLES[rec.priority] || PRIORITY_STYLES.Medium;
              return (
                <div
                  key={idx}
                  className="card"
                  style={{
                    background: "var(--bg)",
                    display: "flex",
                    flexDirection: "column",
                    justifyContent: "space-between",
                    gap: 10,
                    padding: 16,
                  }}
                >
                  <div>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 8 }}>
                      <strong style={{ fontSize: "0.94rem" }}>{rec.title}</strong>
                      <span
                        className="badge"
                        style={{
                          background: pStyle.bg,
                          color: pStyle.color,
                          borderColor: pStyle.border,
                        }}
                      >
                        {rec.priority}
                      </span>
                    </div>
                    <p className="muted" style={{ margin: 0, fontSize: "0.84rem", lineHeight: 1.55 }}>
                      {rec.explanation}
                    </p>
                  </div>
                  <div
                    style={{
                      background: "rgba(128, 235, 211, 0.08)",
                      border: "1px solid rgba(128, 235, 211, 0.22)",
                      borderRadius: 8,
                      padding: "8px 10px",
                      fontSize: "0.82rem",
                    }}
                  >
                    <strong style={{ color: "var(--primary)" }}>{t("ai.actionLabel")}: </strong>
                    {rec.action}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* F. Tomorrow's Focus Plan */}
      <div className="card">
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
          <CheckSquare size={18} color="var(--accent)" />
          <h3 style={{ margin: 0 }}>{t("ai.tomorrowPlan")}</h3>
        </div>
        {tomorrowPlan.length === 0 ? (
          <span className="muted" style={{ fontSize: "0.86rem" }}>{t("ai.notEnoughData")}</span>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {tomorrowPlan.map((step, idx) => (
              <div
                key={idx}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 12,
                  background: "var(--bg)",
                  border: "1px solid var(--border)",
                  borderRadius: 10,
                  padding: "10px 14px",
                  fontSize: "0.88rem",
                }}
              >
                <CheckSquare size={16} color="var(--primary)" style={{ flexShrink: 0 }} />
                <div>
                  <strong style={{ color: "var(--secondary)", marginRight: 8 }}>{step.label}:</strong>
                  <span>{step.task}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function MetricMiniCard({ icon, label, value, accent }) {
  return (
    <div
      style={{
        background: "var(--bg)",
        border: "1px solid var(--border)",
        borderRadius: 10,
        padding: "12px 14px",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: "0.78rem", color: "var(--muted)" }}>
        {icon}
        <span>{label}</span>
      </div>
      <div style={{ fontSize: "1.2rem", fontWeight: 700, color: accent, marginTop: 6 }}>
        {value}
      </div>
    </div>
  );
}
