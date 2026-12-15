import React, { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, setStoredToken } from "../services/api";
import { LANGUAGE_STORAGE_KEY, SUPPORTED_LANGUAGES } from "../i18n";

export function ProfileSettingsPage({ user, onUserUpdated, onDeleted, onNotify }) {
  const { t, i18n } = useTranslation();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [dailyTarget, setDailyTarget] = useState(
    user?.preferences?.daily_focus_target_minutes || 240
  );
  const [workStart, setWorkStart] = useState(user?.preferences?.work_start_hour || "09:00");
  const [workEnd, setWorkEnd] = useState(user?.preferences?.work_end_hour || "18:00");
  const [aiConsent, setAiConsent] = useState(Boolean(user?.preferences?.ai_consent));
  const [theme, setTheme] = useState(user?.preferences?.theme || "dark");
  const [language, setLanguage] = useState(
    user?.preferences?.language || i18n.resolvedLanguage || i18n.language || "en"
  );
  const [monitorInfo, setMonitorInfo] = useState(null);
  const [showDeleteModal, setShowDeleteModal] = useState(false);

  useEffect(() => {
    api.monitorStatus().then(setMonitorInfo).catch(() => {});
  }, []);

  const handleLanguageSelect = (nextLang) => {
    setLanguage(nextLang);
    i18n.changeLanguage(nextLang);
    try {
      window.localStorage.setItem(LANGUAGE_STORAGE_KEY, nextLang);
    } catch {
      // Ignore storage restrictions
    }
    document.documentElement.setAttribute("lang", nextLang);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    try {
      const updated = await api.patchMe({
        full_name: fullName.trim(),
        daily_focus_target_minutes: Number(dailyTarget),
        work_start_hour: workStart,
        work_end_hour: workEnd,
        ai_consent: aiConsent,
        theme,
        language,
      });
      onUserUpdated(updated);
      onNotify?.(t("settings.savedToast"));
    } catch (err) {
      onNotify?.(err.message || "Failed to update settings.", "error");
    }
  };

  const handleDeleteAccount = async () => {
    try {
      await api.deleteMe();
      setStoredToken("");
      onNotify?.(t("settings.accountDeleted"));
      onDeleted();
    } catch (err) {
      onNotify?.(err.message || "Failed to delete account.", "error");
    }
  };

  const pairingToken = monitorInfo?.browser_receiver?.pairing_token;

  return (
    <div className="grid-2" style={{ alignItems: "start" }}>
      <form className="card" onSubmit={handleSave} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <h2 style={{ margin: 0 }}>{t("settings.title")}</h2>
        <div>
          <label className="muted" style={{ fontSize: "0.82rem", display: "block", marginBottom: 6 }}>
            {t("settings.fullName")}
          </label>
          <input className="input" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
        </div>
        <div>
          <label className="muted" style={{ fontSize: "0.82rem", display: "block", marginBottom: 6 }}>
            {t("settings.dailyTarget")}
          </label>
          <input className="input" type="number" min="15" max="720" value={dailyTarget} onChange={(e) => setDailyTarget(e.target.value)} />
        </div>
        <div className="grid-2">
          <div>
            <label className="muted" style={{ fontSize: "0.82rem", display: "block", marginBottom: 6 }}>{t("settings.workStart")}</label>
            <input className="input" type="time" value={workStart} onChange={(e) => setWorkStart(e.target.value)} />
          </div>
          <div>
            <label className="muted" style={{ fontSize: "0.82rem", display: "block", marginBottom: 6 }}>{t("settings.workEnd")}</label>
            <input className="input" type="time" value={workEnd} onChange={(e) => setWorkEnd(e.target.value)} />
          </div>
        </div>
        <div className="grid-2">
          <div>
            <label className="muted" style={{ fontSize: "0.82rem", display: "block", marginBottom: 6 }}>{t("settings.theme")}</label>
            <select className="select" value={theme} onChange={(e) => setTheme(e.target.value)}>
              <option value="dark">{t("settings.darkDefault")}</option>
              <option value="light">{t("settings.light")}</option>
            </select>
          </div>
          <div>
            <label className="muted" style={{ fontSize: "0.82rem", display: "block", marginBottom: 6 }}>{t("settings.languageLabel")}</label>
            <select
              className="select"
              aria-label={t("settings.languageLabel")}
              value={language}
              onChange={(e) => handleLanguageSelect(e.target.value)}
            >
              {SUPPORTED_LANGUAGES.map((lang) => (
                <option key={lang.code} value={lang.code}>
                  {lang.nativeName}
                </option>
              ))}
            </select>
          </div>
        </div>
        <label style={{ display: "flex", alignItems: "center", gap: 10, fontSize: "0.86rem" }}>
          <input type="checkbox" checked={aiConsent} onChange={(e) => setAiConsent(e.target.checked)} />
          {t("settings.aiConsent")}
        </label>
        <button type="submit" className="btn btn-primary">{t("settings.saveBtn")}</button>
      </form>

      <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        <div className="card">
          <h3 style={{ marginTop: 0 }}>{t("settings.pairingTitle")}</h3>
          <p className="muted" style={{ fontSize: "0.84rem" }}>
            {t("settings.receiverStatus")}:{" "}
            <strong>
              {monitorInfo?.browser_receiver?.receiver_running ? t("settings.listening") : t("settings.offline")}
            </strong>
          </p>
          {pairingToken && (
            <pre style={{ background: "var(--bg)", padding: 12, borderRadius: 10, overflowX: "auto", fontSize: "0.8rem" }}>
              {`setPairingToken("${pairingToken}")`}
            </pre>
          )}
        </div>

        <div className="card" style={{ borderColor: "rgba(248,113,113,0.4)" }}>
          <h3 style={{ marginTop: 0, color: "var(--danger)" }}>{t("settings.dangerZone")}</h3>
          <p className="muted" style={{ fontSize: "0.84rem" }}>
            {t("settings.dangerDesc")}
          </p>
          <button type="button" className="btn btn-danger" onClick={() => setShowDeleteModal(true)}>
            {t("settings.deleteAccount")}
          </button>
        </div>
      </div>

      {showDeleteModal && (
        <div className="modal-backdrop" role="dialog" aria-modal="true">
          <div className="modal-panel">
            <h3 style={{ marginTop: 0 }}>{t("settings.confirmDeleteTitle")}</h3>
            <p className="muted" style={{ fontSize: "0.88rem" }}>
              {t("settings.confirmDeleteDesc")}
            </p>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 18 }}>
              <button type="button" className="btn" onClick={() => setShowDeleteModal(false)}>{t("common.cancel")}</button>
              <button type="button" className="btn btn-danger" onClick={handleDeleteAccount}>{t("settings.confirmDeleteBtn")}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
