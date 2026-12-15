import React, { useState } from "react";
import { useTranslation } from "react-i18next";
import { Globe } from "lucide-react";
import { api, setStoredToken } from "../services/api";
import { SUPPORTED_LANGUAGES } from "../i18n";

export function AuthPage({ onAuthSuccess, language = "en", onChangeLanguage, onNotify }) {
  const { t } = useTranslation();
  const [mode, setMode] = useState("login"); // login | register
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    if (!email.trim() || !password) {
      setError(t("auth.errEmpty"));
      return;
    }
    if (mode === "register") {
      if (fullName.trim().length < 2) {
        setError(t("auth.errName"));
        return;
      }
      if (password.length < 8) {
        setError(t("auth.errPassword"));
        return;
      }
    }

    setLoading(true);
    try {
      if (mode === "register") {
        await api.register({
          email: email.trim(),
          full_name: fullName.trim(),
          password,
        });
        onNotify?.(t("auth.accountCreated"));
      }
      const loginData = await api.login({ email: email.trim(), password });
      setStoredToken(loginData.access_token);
      onAuthSuccess(loginData.user);
    } catch (err) {
      setError(err.message || t("auth.errFailed"));
    } finally {
      setLoading(false);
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
        background: "var(--bg)",
      }}
    >
      <div className="card" style={{ width: "100%", maxWidth: 420, padding: 28 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, marginBottom: 8 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span className="brand-dot" />
            <h1 style={{ margin: 0, fontSize: "1.35rem" }}>{t("common.appName")}</h1>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <Globe size={14} className="muted" />
            <select
              className="input"
              aria-label={t("common.language")}
              value={language}
              onChange={(e) => onChangeLanguage?.(e.target.value)}
              style={{ width: "auto", padding: "4px 8px", fontSize: "0.78rem" }}
            >
              {SUPPORTED_LANGUAGES.map((lang) => (
                <option key={lang.code} value={lang.code}>
                  {lang.nativeName}
                </option>
              ))}
            </select>
          </div>
        </div>
        <p className="muted" style={{ marginTop: 0, fontSize: "0.88rem" }}>
          {mode === "login"
            ? t("auth.subtitleLogin")
            : t("auth.subtitleRegister")}
        </p>

        <div style={{ display: "flex", gap: 8, marginBottom: 18 }}>
          <button
            type="button"
            className={`btn ${mode === "login" ? "btn-primary" : ""}`}
            style={{ flex: 1 }}
            onClick={() => {
              setMode("login");
              setError("");
            }}
          >
            {t("auth.signIn")}
          </button>
          <button
            type="button"
            className={`btn ${mode === "register" ? "btn-primary" : ""}`}
            style={{ flex: 1 }}
            onClick={() => {
              setMode("register");
              setError("");
            }}
          >
            {t("auth.register")}
          </button>
        </div>

        {error && (
          <div
            className="badge badge-err"
            style={{ width: "100%", padding: "10px 12px", borderRadius: 10, marginBottom: 14 }}
            role="alert"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          {mode === "register" && (
            <div>
              <label style={{ fontSize: "0.82rem", color: "var(--muted)", display: "block", marginBottom: 6 }}>
                {t("auth.fullName")}
              </label>
              <input
                className="input"
                type="text"
                placeholder="Alex Sharma"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
            </div>
          )}

          <div>
            <label style={{ fontSize: "0.82rem", color: "var(--muted)", display: "block", marginBottom: 6 }}>
              {t("auth.email")}
            </label>
            <input
              className="input"
              type="email"
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>

          <div>
            <label style={{ fontSize: "0.82rem", color: "var(--muted)", display: "block", marginBottom: 6 }}>
              {t("auth.password")}
            </label>
            <input
              className="input"
              type="password"
              placeholder={mode === "register" ? "Minimum 8 characters" : "••••••••"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          <button type="submit" className="btn btn-primary" disabled={loading} style={{ marginTop: 4 }}>
            {loading ? t("auth.pleaseWait") : mode === "login" ? t("auth.signIn") : t("auth.createAccount")}
          </button>
        </form>
      </div>
    </div>
  );
}
