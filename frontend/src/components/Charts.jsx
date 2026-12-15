import React, { useState } from "react";
import { useTranslation } from "react-i18next";

export function DonutChart({ focusMins = 0, commMins = 0, breakMins = 0, centerLabel = "0m" }) {
  const { t } = useTranslation();
  const total = Math.max(1, focusMins + commMins + breakMins);
  const r = 64;
  const c = 2 * Math.PI * r;

  const focusLen = (focusMins / total) * c;
  const commLen = (commMins / total) * c;
  const breakLen = (breakMins / total) * c;

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 24, flexWrap: "wrap" }}>
      <svg width="164" height="164" viewBox="0 0 164 164" aria-label="Daily Summary Donut Chart">
        <circle cx="82" cy="82" r={r} fill="none" stroke="var(--border)" strokeWidth="18" />
        {focusMins > 0 && (
          <circle
            cx="82"
            cy="82"
            r={r}
            fill="none"
            stroke="var(--primary)"
            strokeWidth="18"
            strokeDasharray={`${focusLen} ${c - focusLen}`}
            strokeDashoffset={c * 0.25}
            strokeLinecap="butt"
          />
        )}
        {commMins > 0 && (
          <circle
            cx="82"
            cy="82"
            r={r}
            fill="none"
            stroke="var(--secondary)"
            strokeWidth="18"
            strokeDasharray={`${commLen} ${c - commLen}`}
            strokeDashoffset={c * 0.25 - focusLen}
          />
        )}
        {breakMins > 0 && (
          <circle
            cx="82"
            cy="82"
            r={r}
            fill="none"
            stroke="var(--accent)"
            strokeWidth="18"
            strokeDasharray={`${breakLen} ${c - breakLen}`}
            strokeDashoffset={c * 0.25 - focusLen - commLen}
          />
        )}
        <text
          x="82"
          y="78"
          textAnchor="middle"
          fill="var(--text)"
          fontSize="18"
          fontWeight="700"
        >
          {centerLabel}
        </text>
        <text x="82" y="98" textAnchor="middle" fill="var(--muted)" fontSize="11">
          {t("charts.observed")}
        </text>
      </svg>

      <div style={{ display: "flex", flexDirection: "column", gap: 10, fontSize: "0.86rem" }}>
        <LegendRow color="var(--primary)" label={t("charts.focusProductive")} value={`${focusMins.toFixed(0)}m`} />
        <LegendRow color="var(--secondary)" label={t("charts.communication")} value={`${commMins.toFixed(0)}m`} />
        <LegendRow color="var(--accent)" label={t("charts.breakIdle")} value={`${breakMins.toFixed(0)}m`} />
      </div>
    </div>
  );
}

function LegendRow({ color, label, value }) {
  return (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 18 }}>
      <span style={{ display: "inline-flex", alignItems: "center", gap: 8, color: "var(--muted)" }}>
        <span style={{ width: 10, height: 10, borderRadius: 3, background: color }} />
        {label}
      </span>
      <strong style={{ color: "var(--text)" }}>{value}</strong>
    </div>
  );
}

export function HourlyTimelineChart({ data = [] }) {
  const { t } = useTranslation();
  const [hovered, setHovered] = useState(null);
  const maxVal = Math.max(
    60,
    ...data.map(
      (d) =>
        (d.productive_minutes || 0) +
        (d.communication_minutes || 0) +
        (d.distracting_minutes || 0) +
        (d.idle_minutes || 0)
    )
  );

  return (
    <div>
      <div style={{ display: "flex", alignItems: "flex-end", gap: 4, height: 150, paddingTop: 12 }}>
        {data.map((bucket) => {
          const prodH = ((bucket.productive_minutes || 0) / maxVal) * 120;
          const commH = ((bucket.communication_minutes || 0) / maxVal) * 120;
          const distH = ((bucket.distracting_minutes || 0) / maxVal) * 120;
          const idleH = ((bucket.idle_minutes || 0) / maxVal) * 120;
          const totalH = prodH + commH + distH + idleH;
          return (
            <div
              key={bucket.hour}
              onMouseEnter={() => setHovered(bucket)}
              onMouseLeave={() => setHovered(null)}
              style={{
                flex: 1,
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                justifyContent: "flex-end",
                height: "100%",
                cursor: "pointer",
              }}
              title={`${bucket.hour}: ${bucket.productive_minutes}m prod, ${bucket.distracting_minutes}m dist`}
            >
              <div
                style={{
                  width: "100%",
                  maxWidth: 16,
                  display: "flex",
                  flexDirection: "column-reverse",
                  borderRadius: 4,
                  overflow: "hidden",
                  background: totalH === 0 ? "rgba(255,255,255,0.04)" : "transparent",
                  minHeight: totalH === 0 ? 4 : 0,
                }}
              >
                {prodH > 0 && <div style={{ height: prodH, background: "var(--primary)" }} />}
                {commH > 0 && <div style={{ height: commH, background: "var(--secondary)" }} />}
                {distH > 0 && <div style={{ height: distH, background: "var(--danger)" }} />}
                {idleH > 0 && <div style={{ height: idleH, background: "var(--muted)" }} />}
              </div>
              <span style={{ fontSize: 10, color: "var(--muted)", marginTop: 4 }}>
                {Number(bucket.hour.slice(0, 2)) % 4 === 0 ? bucket.hour.slice(0, 2) : ""}
              </span>
            </div>
          );
        })}
      </div>

      <div
        style={{
          marginTop: 10,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          fontSize: "0.78rem",
          color: "var(--muted)",
          flexWrap: "wrap",
          gap: 8,
        }}
      >
        <span>
          {hovered
            ? `${hovered.hour} — ${t("charts.productive")}: ${hovered.productive_minutes}m | ${t("charts.comm")}: ${hovered.communication_minutes}m | ${t("charts.distracting")}: ${hovered.distracting_minutes}m | ${t("charts.idle")}: ${hovered.idle_minutes}m${hovered.top_source ? ` (${hovered.top_source})` : ""}`
            : t("charts.hoverHour")}
        </span>
        <span style={{ display: "inline-flex", gap: 12 }}>
          <span style={{ color: "var(--primary)" }}>■ {t("charts.productive")}</span>
          <span style={{ color: "var(--secondary)" }}>■ {t("charts.comm")}</span>
          <span style={{ color: "var(--danger)" }}>■ {t("charts.distracting")}</span>
          <span style={{ color: "var(--muted)" }}>■ {t("charts.idle")}</span>
        </span>
      </div>
    </div>
  );
}

export function WeeklyComparisonChart({ data = [] }) {
  const maxVal = Math.max(
    30,
    ...data.map((d) => Math.max(d.productive_minutes || 0, d.distracting_minutes || 0))
  );
  return (
    <div style={{ display: "flex", alignItems: "flex-end", gap: 12, height: 150, paddingTop: 10 }}>
      {data.map((d) => {
        const pH = Math.max(4, ((d.productive_minutes || 0) / maxVal) * 110);
        const distH = Math.max(2, ((d.distracting_minutes || 0) / maxVal) * 110);
        return (
          <div
            key={d.date}
            style={{
              flex: 1,
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              gap: 6,
            }}
            title={`${d.date}: ${d.productive_minutes}m productive, ${d.distracting_minutes}m distracting`}
          >
            <div style={{ display: "flex", alignItems: "flex-end", gap: 4, height: 115 }}>
              <div
                style={{
                  width: 12,
                  height: pH,
                  background: "var(--primary)",
                  borderRadius: "4px 4px 0 0",
                }}
              />
              <div
                style={{
                  width: 12,
                  height: distH,
                  background: "var(--danger)",
                  borderRadius: "4px 4px 0 0",
                }}
              />
            </div>
            <span style={{ fontSize: 11, color: "var(--muted)" }}>{d.date.slice(5)}</span>
          </div>
        );
      })}
    </div>
  );
}
