import React, { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  Activity,
  BarChart3,
  Bell,
  CalendarCheck,
  Clock,
  Download,
  Globe,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Settings,
  Sparkles,
  Sun,
  Trophy,
} from "lucide-react";
import { useFocusTimer } from "../context/FocusTimerContext";
import { usePwaInstall } from "../hooks/usePwaInstall";
import { SUPPORTED_LANGUAGES } from "../i18n";

const NAV_ITEMS = [
  { id: "overview", key: "nav.overview", icon: LayoutDashboard },
  { id: "focus", key: "nav.focus", icon: Clock },
  { id: "planner", key: "nav.planner", icon: CalendarCheck },
  { id: "timeline", key: "nav.timeline", icon: Activity },
  { id: "analytics", key: "nav.analytics", icon: BarChart3 },
  { id: "achievements", key: "nav.achievements", icon: Trophy },
  { id: "ai", key: "nav.ai", icon: Sparkles },
  { id: "settings", key: "nav.settings", icon: Settings },
];

export function Layout({
  activePage,
  onNavigate,
  user,
  theme,
  onToggleTheme,
  language,
  onChangeLanguage,
  backendHealthy,
  notifications = [],
  onLogout,
  children,
}) {
  const { t } = useTranslation();
  const [isMobile, setIsMobile] = useState(
    () => typeof window !== "undefined" && window.innerWidth <= 760
  );
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [showNotif, setShowNotif] = useState(false);
  const timer = useFocusTimer();
  const { canInstall, promptInstall } = usePwaInstall();

  useEffect(() => {
    const onResize = () => {
      const mobile = window.innerWidth <= 760;
      setIsMobile(mobile);
      if (!mobile) setMobileOpen(false);
    };
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const handleNavClick = (id) => {
    onNavigate(id);
    if (isMobile) setMobileOpen(false);
  };

  const todayStr = new Date().toLocaleDateString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
  });

  const initials = (user?.full_name || "FT")
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  const fmtTimer = (secs) => {
    const m = Math.floor(secs / 60);
    const s = secs % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  };

  const isSidebarCollapsed = !isMobile && collapsed;

  return (
    <div className="app-shell">
      {isMobile && mobileOpen && (
        <div
          className="mobile-backdrop"
          aria-hidden="true"
          onClick={() => setMobileOpen(false)}
        />
      )}

      <aside
        className={`sidebar ${isSidebarCollapsed ? "collapsed" : ""} ${
          isMobile && !mobileOpen ? "mobile-closed" : ""
        }`}
        aria-label="Sidebar Navigation"
      >
        <div className="brand-row">
          {!isSidebarCollapsed && (
            <div className="brand-logo">
              <span className="brand-dot" />
              <span>{t("common.appName")}</span>
            </div>
          )}
          <button
            type="button"
            className="btn"
            style={{ padding: "6px 8px" }}
            onClick={() => (isMobile ? setMobileOpen(false) : setCollapsed((c) => !c))}
            aria-label={t("common.toggleSidebar")}
          >
            <Menu size={16} />
          </button>
        </div>

        <nav className="nav-list">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = activePage === item.id;
            const label = t(item.key);
            return (
              <button
                key={item.id}
                type="button"
                className={`nav-item ${isActive ? "active" : ""}`}
                onClick={() => handleNavClick(item.id)}
                title={label}
              >
                <Icon size={18} />
                {!isSidebarCollapsed && <span>{label}</span>}
              </button>
            );
          })}
        </nav>

        <button
          type="button"
          className="nav-item"
          onClick={() => {
            if (isMobile) setMobileOpen(false);
            onLogout();
          }}
          title={t("nav.logout")}
          style={{ marginTop: 12 }}
        >
          <LogOut size={18} />
          {!isSidebarCollapsed && <span>{t("nav.logout")}</span>}
        </button>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="btn mobile-menu-btn"
              onClick={() => setMobileOpen((o) => !o)}
              aria-label={t("common.toggleSidebar")}
            >
              <Menu size={16} />
            </button>
            <span className="muted topbar-date" style={{ fontSize: "0.88rem" }}>
              {todayStr}
            </span>
            <span className={`badge ${backendHealthy ? "badge-ok" : "badge-err"}`}>
              {backendHealthy ? `● ${t("common.apiConnected")}` : `● ${t("common.backendOffline")}`}
            </span>
            {timer && timer.status !== "idle" && (
              <button
                type="button"
                className="badge badge-warn"
                onClick={() => onNavigate("focus")}
                style={{ cursor: "pointer" }}
              >
                ⏱ {fmtTimer(timer.secondsLeft)} ({timer.status})
              </button>
            )}
          </div>

          <div className="topbar-right" style={{ position: "relative" }}>
            {canInstall && (
              <button
                type="button"
                className="btn"
                style={{ padding: "6px 11px", fontSize: "0.82rem" }}
                onClick={promptInstall}
                aria-label={t("common.installApp")}
                title={t("common.installApp")}
              >
                <Download size={15} />
                <span>{t("common.installApp")}</span>
              </button>
            )}

            <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <Globe size={15} className="muted" />
              <select
                className="input"
                aria-label={t("common.language")}
                title={t("common.language")}
                value={language || "en"}
                onChange={(e) => onChangeLanguage?.(e.target.value)}
                style={{
                  width: "auto",
                  minWidth: 112,
                  padding: "5px 10px",
                  fontSize: "0.82rem",
                }}
              >
                {SUPPORTED_LANGUAGES.map((lang) => (
                  <option key={lang.code} value={lang.code}>
                    {lang.nativeName}
                  </option>
                ))}
              </select>
            </div>

            <button
              type="button"
              className="btn"
              style={{ padding: "7px 10px" }}
              onClick={onToggleTheme}
              aria-label={t("common.toggleTheme")}
              title={t("common.toggleTheme")}
            >
              {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
            </button>

            <button
              type="button"
              className="btn"
              style={{ padding: "7px 10px" }}
              onClick={() => setShowNotif((s) => !s)}
              aria-label={t("common.notifications")}
            >
              <Bell size={16} />
            </button>

            {showNotif && (
              <div
                className="card topbar-notif-panel"
                style={{
                  position: "absolute",
                  top: 48,
                  right: 52,
                  width: 280,
                  zIndex: 50,
                  padding: 14,
                }}
              >
                <strong style={{ fontSize: "0.86rem" }}>{t("common.notifications")}</strong>
                <div style={{ marginTop: 8, display: "flex", flexDirection: "column", gap: 6 }}>
                  {notifications.length === 0 ? (
                    <span className="muted" style={{ fontSize: "0.82rem" }}>
                      {t("common.allCaughtUp")}
                    </span>
                  ) : (
                    notifications.slice(0, 4).map((n, idx) => (
                      <div key={idx} style={{ fontSize: "0.82rem", color: "var(--muted)" }}>
                        • {n}
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}

            <button
              type="button"
              onClick={() => onNavigate("settings")}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 8,
                background: "transparent",
                border: "none",
                color: "var(--text)",
              }}
            >
              <span
                style={{
                  width: 34,
                  height: 34,
                  borderRadius: "999px",
                  background: user?.avatar_color || "var(--primary)",
                  color: "#0D1117",
                  display: "inline-flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontWeight: 700,
                  fontSize: "0.82rem",
                }}
              >
                {initials}
              </span>
              <span className="topbar-username" style={{ fontSize: "0.88rem", fontWeight: 600 }}>
                {user?.full_name || "User"}
              </span>
            </button>
          </div>
        </header>

        <main className="page-content">{children}</main>
      </div>
    </div>
  );
}
