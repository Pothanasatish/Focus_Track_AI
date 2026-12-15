import React, { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { LANGUAGE_STORAGE_KEY, SUPPORTED_LANGUAGES } from "./i18n";
import { api, getStoredToken, setStoredToken } from "./services/api";
import { FocusTimerProvider } from "./context/FocusTimerContext";
import { Layout } from "./components/Layout";
import { AuthPage } from "./pages/AuthPage";
import { OnboardingPage } from "./pages/OnboardingPage";
import { OverviewPage } from "./pages/OverviewPage";
import { FocusModePage } from "./pages/FocusModePage";
import { StudyPlannerPage } from "./pages/StudyPlannerPage";
import { TimelinePage } from "./pages/TimelinePage";
import { AnalyticsInsightsPage } from "./pages/AnalyticsInsightsPage";
import { AchievementsPage } from "./pages/AchievementsPage";
import { ProfileSettingsPage } from "./pages/ProfileSettingsPage";

export default function App() {
  const { t, i18n } = useTranslation();
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(true);
  const [activePage, setActivePage] = useState("overview");
  const [theme, setTheme] = useState("dark");
  const [backendHealthy, setBackendHealthy] = useState(true);
  const [toasts, setToasts] = useState([]);
  const [notifications, setNotifications] = useState([]);

  const applyLanguage = useCallback(
    (langCode) => {
      const valid = SUPPORTED_LANGUAGES.some((l) => l.code === langCode) ? langCode : "en";
      i18n.changeLanguage(valid);
      try {
        window.localStorage.setItem(LANGUAGE_STORAGE_KEY, valid);
      } catch {
        // Ignore storage restrictions
      }
      document.documentElement.setAttribute("lang", valid);
    },
    [i18n]
  );

  const handleChangeLanguage = useCallback(
    async (langCode) => {
      applyLanguage(langCode);
      if (user) {
        try {
          const updated = await api.patchMe({ language: langCode });
          setUser(updated);
        } catch {
          // Keep client-side language active even if offline
        }
      }
    },
    [applyLanguage, user]
  );

  const notify = useCallback((message, type = "info") => {
    const id = Date.now() + Math.random();
    setToasts((prev) => [...prev, { id, message, type }]);
    setNotifications((prev) => [message, ...prev].slice(0, 10));
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3500);
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  useEffect(() => {
    const init = async () => {
      try {
        await api.health();
        setBackendHealthy(true);
      } catch {
        setBackendHealthy(false);
      }

      if (getStoredToken()) {
        try {
          const me = await api.getMe();
          setUser(me);
          if (me?.preferences?.theme) setTheme(me.preferences.theme);
          if (me?.preferences?.language) applyLanguage(me.preferences.language);
        } catch {
          setStoredToken("");
          setUser(null);
        }
      }
      setBooting(false);
    };
    init();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleLogout = async () => {
    try {
      await api.logout();
    } catch {
      // Clear local token even if server already expired it
    }
    setStoredToken("");
    setUser(null);
    setActivePage("overview");
    notify(t("common.signedOut"));
  };

  const handleToggleTheme = async () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    if (user) {
      try {
        const updated = await api.patchMe({ theme: next });
        setUser(updated);
      } catch {
        // Ignore if offline
      }
    }
  };

  let view;
  if (booting) {
    view = (
      <div style={{ padding: 40, maxWidth: 600, margin: "60px auto" }}>
        <div className="skeleton" />
      </div>
    );
  } else if (!user) {
    view = (
      <AuthPage
        onAuthSuccess={(u) => {
          setUser(u);
          if (u?.preferences?.theme) setTheme(u.preferences.theme);
          if (u?.preferences?.language) applyLanguage(u.preferences.language);
        }}
        language={i18n.resolvedLanguage || i18n.language || "en"}
        onChangeLanguage={handleChangeLanguage}
        onNotify={notify}
      />
    );
  } else if (!user.onboarding_completed) {
    view = (
      <OnboardingPage
        user={user}
        onComplete={(updated) => setUser(updated)}
        onNotify={notify}
      />
    );
  } else {
    view = (
      <Layout
        activePage={activePage}
        onNavigate={setActivePage}
        user={user}
        theme={theme}
        onToggleTheme={handleToggleTheme}
        language={i18n.resolvedLanguage || i18n.language || "en"}
        onChangeLanguage={handleChangeLanguage}
        backendHealthy={backendHealthy}
        notifications={notifications}
        onLogout={handleLogout}
      >
        {activePage === "overview" && (
          <OverviewPage user={user} onNavigate={setActivePage} onNotify={notify} />
        )}
        {activePage === "focus" && <FocusModePage onNotify={notify} />}
        {activePage === "planner" && <StudyPlannerPage onNotify={notify} />}
        {activePage === "timeline" && <TimelinePage />}
        {activePage === "analytics" && (
          <AnalyticsInsightsPage mode="analytics" onNotify={notify} />
        )}
        {activePage === "achievements" && <AchievementsPage onNotify={notify} />}
        {activePage === "ai" && (
          <AnalyticsInsightsPage mode="ai" onNotify={notify} />
        )}
        {activePage === "settings" && (
          <ProfileSettingsPage
            user={user}
            onUserUpdated={(u) => {
              setUser(u);
              if (u?.preferences?.theme) setTheme(u.preferences.theme);
              if (u?.preferences?.language) applyLanguage(u.preferences.language);
            }}
            onDeleted={() => setUser(null)}
            onNotify={notify}
          />
        )}
      </Layout>
    );
  }

  return (
    <FocusTimerProvider onNotify={notify}>
      {view}
      <div className="toast-stack" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.type === "error" ? "error" : ""}`}>
            {t.message}
          </div>
        ))}
      </div>
    </FocusTimerProvider>
  );
}
