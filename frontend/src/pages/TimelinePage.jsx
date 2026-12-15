import React, { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../services/api";
import { HourlyTimelineChart } from "../components/Charts";

export function TimelinePage() {
  const { t } = useTranslation();
  const [targetDate, setTargetDate] = useState(new Date().toISOString().slice(0, 10));
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api
      .overview(targetDate, "day")
      .then((res) => setOverview(res))
      .catch(() => setOverview(null))
      .finally(() => setLoading(false));
  }, [targetDate]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div>
          <h2 style={{ margin: 0 }}>{t("timeline.title")}</h2>
          <span className="muted" style={{ fontSize: "0.86rem" }}>
            {t("timeline.subtitle")}
          </span>
        </div>
        <input
          type="date"
          className="input"
          style={{ width: 165 }}
          value={targetDate}
          onChange={(e) => setTargetDate(e.target.value)}
        />
      </div>

      {loading ? (
        <div className="skeleton" />
      ) : (
        <>
          <div className="card">
            <h3 style={{ marginTop: 0 }}>{t("timeline.chartTitle")}</h3>
            <HourlyTimelineChart data={overview?.hourly_timeline || []} />
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>{t("timeline.distractionsTitle")}</h3>
            {(overview?.distraction_indicators || []).length === 0 ? (
              <span className="muted">{t("timeline.noDistractions", { date: targetDate })}</span>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {overview.distraction_indicators.map((ind, idx) => (
                  <div key={idx} className={`badge ${ind.severity === "high" ? "badge-err" : "badge-warn"}`} style={{ borderRadius: 10, padding: "10px 12px" }}>
                    <strong>{ind.title}:</strong> {ind.description}
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
