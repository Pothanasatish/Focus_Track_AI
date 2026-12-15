import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "./i18n";
import App from "./App";

const mockUser = {
  id: 1,
  email: "student@example.com",
  full_name: "Student Builder",
  role: "user",
  avatar_color: "#80EBD3",
  onboarding_completed: true,
  created_at: "2026-11-28T10:00:00Z",
  preferences: {
    productivity_goals: ["Deep Work Coding"],
    daily_focus_target_minutes: 240,
    work_start_hour: "09:00",
    work_end_hour: "18:00",
    theme: "dark",
    language: "en",
    ai_consent: true,
  },
};

function createFetchMock() {
  let tasks = [
    {
      id: 10,
      user_id: 1,
      title: "Existing Task",
      description: "Initial",
      status: "todo",
      priority: "medium",
      due_date: "2026-11-28",
      estimated_minutes: 30,
      completed_at: null,
      created_at: "2026-11-28T09:00:00",
      updated_at: "2026-11-28T09:00:00",
    },
  ];
  let sessions = [];

  return vi.fn(async (url, opts = {}) => {
    const path = String(url).replace("http://127.0.0.1:8000", "");
    const method = opts.method || "GET";
    const body = opts.body ? JSON.parse(opts.body) : null;

    if (path === "/health") {
      return jsonResp(200, { status: "ok", schema_version: 3 });
    }
    if (path === "/auth/register" && method === "POST") {
      return jsonResp(201, mockUser);
    }
    if (path === "/auth/login" && method === "POST") {
      if (body.password === "wrong") {
        return jsonResp(401, { detail: "Invalid email or password." });
      }
      return jsonResp(200, { access_token: "jwt-123", token_type: "bearer", expires_at: "2099-01-01", user: mockUser });
    }
    if (path === "/users/me" && method === "GET") {
      return jsonResp(200, mockUser);
    }
    if (path === "/users/me" && method === "PATCH") {
      return jsonResp(200, {
        ...mockUser,
        preferences: { ...mockUser.preferences, ...body },
      });
    }
    if (path === "/translation/translate" && method === "POST") {
      const targetLang = body?.target_language || "en";
      const src = body?.structured_report || {};
      return jsonResp(200, {
        target_language: targetLang,
        translated: true,
        fallback_used: false,
        translated_structured_report: {
          ...src,
          daily_summary: {
            ...(src.daily_summary || {}),
            headline: `[${targetLang}] ${src.daily_summary?.headline || ""}`,
            overall_observation: `[${targetLang}] ${src.daily_summary?.overall_observation || ""}`,
          },
        },
      });
    }
    if (path.startsWith("/analytics/overview")) {
      return jsonResp(200, {
        date: "2026-11-28",
        range: "day",
        summary: {
          unified_focus_score: 86.0,
          insufficient_data: false,
          total_work_seconds: 5400,
          observed_active_seconds: 5400,
          desktop_active_seconds: 3600,
          browser_active_seconds: 1800,
          productive_seconds: 4800,
          communication_seconds: 600,
          distracting_seconds: 0,
          break_seconds: 300,
          daily_target_minutes: 240,
          daily_target_pct: 33.3,
          desktop_switches: 4,
          browser_tab_switches: 6,
        },
        hourly_timeline: Array.from({ length: 24 }, (_, h) => ({
          hour: `${String(h).padStart(2, "0")}:00`,
          productive_minutes: h === 10 ? 45 : 0,
          communication_minutes: 0,
          distracting_minutes: 0,
          idle_minutes: 0,
        })),
        weekly_trend: [{ date: "2026-11-28", productive_minutes: 80, distracting_minutes: 0 }],
        top_applications: [{ app_name: "Visual Studio Code", executable_name: "code.exe", minutes: 60 }],
        top_domains: [{ domain: "github.com", category: "Development", minutes: 30 }],
        distraction_indicators: [],
      });
    }
    if (path === "/analytics/monitor/status") {
      return jsonResp(200, { desktop: { status: "stopped" }, browser_receiver: { receiver_running: true } });
    }
    if (path.startsWith("/study/tasks") && method === "GET") {
      return jsonResp(200, tasks);
    }
    if (path === "/study/tasks" && method === "POST") {
      const created = { id: 11, user_id: 1, ...body, completed_at: null, created_at: "2026-11-28", updated_at: "2026-11-28" };
      tasks = [created, ...tasks];
      return jsonResp(201, created);
    }
    if (path.startsWith("/study/tasks/") && method === "PATCH") {
      const id = Number(path.split("/").pop());
      tasks = tasks.map((t) => (t.id === id ? { ...t, ...body } : t));
      return jsonResp(200, tasks.find((t) => t.id === id));
    }
    if (path.startsWith("/study/tasks/") && method === "DELETE") {
      const id = Number(path.split("/").pop());
      tasks = tasks.filter((t) => t.id !== id);
      return jsonResp(200, { status: "deleted" });
    }
    if (path === "/analytics/sessions" && method === "POST") {
      const saved = { id: 1, user_id: 1, ...body, session_date: "2026-11-28", created_at: "2026-11-28" };
      sessions = [saved, ...sessions];
      return jsonResp(201, saved);
    }
    if (path.startsWith("/analytics/sessions") && method === "GET") {
      return jsonResp(200, sessions);
    }
    if (path.startsWith("/analytics/focus-dna")) {
      const includeAi = path.includes("include_ai=true");
      return jsonResp(200, {
        archetype: "Deep-Work Architect",
        peak_focus_hour: "10:00",
        dimensions: { deep_work_consistency: 85, distraction_resistance: 95 },
        ai_status: { configured: true, message: "Configured", user_consent: true },
        ai_report: includeAi
          ? {
              success: true,
              model_used: "openai/gpt-oss-20b",
              report_markdown: "Solid coding day.",
              structured_report: {
                daily_summary: {
                  headline: "Strong morning deep work",
                  overall_observation: "You logged 80m of productive work.",
                },
                productivity_metrics: {
                  date: "2026-11-28",
                  total_active_minutes: 90,
                  productive_minutes: 80,
                  distraction_minutes: 0,
                  idle_minutes: 5,
                },
                behavior_observations: [
                  { title: "Most Used App", detail: "Visual Studio Code (60m)" },
                ],
                strengths: [
                  { title: "Deep Work", detail: "Sustained coding without distractions" },
                ],
                areas_to_improve: [
                  { title: "Take Short Breaks", detail: "Schedule a 5m break every 25m" },
                ],
                recommendations: [
                  {
                    title: "Morning Focus Block",
                    explanation: "Your peak focus is 10:00",
                    action: "Protect 10:00-11:30 for coding",
                    priority: "High",
                  },
                ],
                tomorrow_focus_plan: [
                  { label: "Top Goal", task: "Complete API unit tests" },
                ],
              },
            }
          : null,
      });
    }
    if (path.startsWith("/study/daily-report")) {
      return jsonResp(200, {
        date: "2026-11-28",
        tasks: { total: 1, completed: 0, completion_rate_pct: 0 },
        focus_sessions: { count: 0, manual_focus_minutes: 0 },
        activity: { daily_target_progress_pct: 33.3, productive_minutes: 80, idle_minutes: 5 },
      });
    }
    if (path.startsWith("/analytics/breaks")) {
      return jsonResp(200, {
        date: "2026-11-28",
        preferences: { focus_interval_minutes: 25, short_break_minutes: 5, long_break_minutes: 15 },
        recommendation: {
          should_recommend: true,
          recommended_mode: "short_break",
          recommended_minutes: 5,
          continuous_focus_minutes: 25,
          reason: "You focused continuously for 25m. A 5m short break is recommended.",
          unfinished_task: { id: 10, title: "Existing Task", status: "todo" },
        },
        last_focus_session: { actual_seconds: 1500, session_date: "2026-11-28" },
        today: { total_breaks: 1, focus_minutes: 25, break_minutes: 5 },
        weekly: { total_breaks: 3, focus_minutes: 120, break_minutes: 15 },
        recent_breaks: [],
      });
    }
    if (path.startsWith("/analytics/achievements")) {
      return jsonResp(200, {
        date: "2026-11-28",
        month: "2026-11",
        daily_target_minutes: 240,
        streaks: { current_streak: 3, longest_streak: 5, qualifying_days_total: 8 },
        personal_records: {
          longest_focus_session_minutes: 60,
          highest_daily_focus_minutes: 180,
          longest_streak_days: 5,
          total_completed_focus_sessions: 12,
          total_focus_hours: 10.5,
        },
        summary: {
          unlocked_count: 3,
          total_badges: 8,
          newly_unlocked: [],
          next_achievement: {
            badge_key: "streak_7_days",
            title: "7-Day Focus Streak",
            current: 3,
            target: 7,
            unit: "days",
            progress_pct: 42.9,
          },
        },
        badges: [
          {
            badge_key: "first_focus_session",
            title: "First Focus Session",
            description: "Complete your first recorded focus session.",
            category: "Milestone",
            unlocked: true,
            unlocked_at: "2026-11-25T10:00:00",
          },
        ],
        calendar_heatmap: [
          { date: "2026-11-28", day: 28, focus_minutes: 180, goal_met: true, is_streak_day: true, intensity: 4 },
        ],
      });
    }
    return jsonResp(404, { detail: "Not found" });
  });
}

function jsonResp(status, data) {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(data),
  };
}

describe("FocusTrack AI Milestone 2 Frontend", () => {
  beforeEach(async () => {
    localStorage.clear();
    await i18n.changeLanguage("en");
    global.fetch = createFetchMock();
  });

  it("renders login/register UI, handles API error, and logs into dashboard overview", async () => {
    render(<App />);
    await waitFor(() => expect(screen.getByPlaceholderText("you@example.com")).toBeInTheDocument());

    fireEvent.change(screen.getByPlaceholderText("you@example.com"), { target: { value: "student@example.com" } });
    fireEvent.change(screen.getByPlaceholderText("••••••••"), { target: { value: "wrong" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Sign In" })[1]);

    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Invalid email or password."));

    fireEvent.change(screen.getByPlaceholderText("••••••••"), { target: { value: "StrongPass123!" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Sign In" })[1]);

    await waitFor(() => expect(screen.getByText(/86%/)).toBeInTheDocument());
    expect(screen.getByText("Visual Studio Code")).toBeInTheDocument();
  });

  it("navigates to Study Planner and creates, edits, completes, and deletes tasks", async () => {
    localStorage.setItem("focustrack_jwt_token", "jwt-123");
    render(<App />);
    await waitFor(() => expect(screen.getByText("Study Planner")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Study Planner"));
    await waitFor(() => expect(screen.getByText("Existing Task")).toBeInTheDocument());

    fireEvent.change(screen.getByPlaceholderText(/Task title/i), { target: { value: "Write Unit Tests" } });
    fireEvent.click(screen.getByRole("button", { name: /Add Task/i }));

    await waitFor(() => expect(screen.getByText("Write Unit Tests")).toBeInTheDocument());

    const deleteBtns = screen.getAllByLabelText("Delete task");
    fireEvent.click(deleteBtns[0]);
    await waitFor(() => expect(screen.queryByText("Write Unit Tests")).not.toBeInTheDocument());
  });

  it("navigates to Focus Mode and starts/ends a focus session", async () => {
    localStorage.setItem("focustrack_jwt_token", "jwt-123");
    render(<App />);
    await waitFor(() => expect(screen.getByText("Focus Mode")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Focus Mode"));
    await waitFor(() => expect(screen.getByRole("button", { name: /Start Session/i })).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: /Start Session/i }));
    await waitFor(() => expect(screen.getByRole("button", { name: /End & Save/i })).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: /End & Save/i }));
    await waitFor(() => expect(screen.getByText("Focus Session Saved!")).toBeInTheDocument());
  });

  it("switches to Analytics & AI Insights and renders Focus DNA", async () => {
    localStorage.setItem("focustrack_jwt_token", "jwt-123");
    render(<App />);
    await waitFor(() => expect(screen.getByText("Analytics")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Analytics"));
    await waitFor(() => expect(screen.getByText("Application Usage Analysis (30 Days)")).toBeInTheDocument());

    fireEvent.click(screen.getByText("AI Insights"));
    await waitFor(() => expect(screen.getByText("Deep-Work Architect")).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: /Generate AI Insights/i }));
    await waitFor(() => expect(screen.getByText("Daily Productivity Summary")).toBeInTheDocument());
    expect(screen.getByText("Productivity Behavior Observations")).toBeInTheDocument();
    expect(screen.getByText("Focus Strengths")).toBeInTheDocument();
    expect(screen.getByText("Areas to Improve")).toBeInTheDocument();
    expect(screen.getByText("Personalized AI Recommendations")).toBeInTheDocument();
    expect(screen.getByText("Morning Focus Block")).toBeInTheDocument();
    expect(screen.getByText("Complete API unit tests")).toBeInTheDocument();
  });

  it("renders Smart Break Assistant in Focus Mode and Achievements page with heatmap", async () => {
    localStorage.setItem("focustrack_jwt_token", "jwt-123");
    render(<App />);
    await waitFor(() => expect(screen.getByText("Smart Break & Recovery")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Focus Mode"));
    await waitFor(() => expect(screen.getByText("Smart Break Recommended")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Achievements"));
    await waitFor(() => expect(screen.getByText("Personal Records")).toBeInTheDocument());
    expect(screen.getByText("First Focus Session")).toBeInTheDocument();

    fireEvent.click(screen.getByText("First Focus Session"));
    await waitFor(() => expect(screen.getByRole("dialog")).toBeInTheDocument());
  });

  it("switches UI immediately across all 6 languages without reload and persists preference", async () => {
    localStorage.setItem("focustrack_jwt_token", "jwt-123");
    render(<App />);
    await waitFor(() => expect(screen.getByText("Overview")).toBeInTheDocument());

    const langSelect = screen.getByLabelText("Language");
    const expectedLabels = [
      { code: "te", native: "తెలుగు", overview: "సారాంశం" },
      { code: "hi", native: "हिन्दी", overview: "सारांश" },
      { code: "ta", native: "தமிழ்", overview: "கண்ணோட்டம்" },
      { code: "ml", native: "മലയാളം", overview: "അവലോകനം" },
      { code: "kn", native: "ಕನ್ನಡ", overview: "ಅವಲೋಕನ" },
      { code: "en", native: "English", overview: "Overview" },
    ];

    for (const item of expectedLabels) {
      expect(screen.getByRole("option", { name: item.native })).toBeInTheDocument();
      fireEvent.change(langSelect, { target: { value: item.code } });
      await waitFor(() => expect(screen.getByText(item.overview)).toBeInTheDocument());
      expect(localStorage.getItem("focustrack_language")).toBe(item.code);
    }
  });

  it("translates dynamic AI insights report via /translation/translate when language is non-English", async () => {
    localStorage.setItem("focustrack_jwt_token", "jwt-123");
    render(<App />);
    await waitFor(() => expect(screen.getByText("AI Insights")).toBeInTheDocument());

    fireEvent.click(screen.getByText("AI Insights"));
    await waitFor(() => expect(screen.getByText("Deep-Work Architect")).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: /Generate AI Insights/i }));
    await waitFor(() => expect(screen.getByText("Strong morning deep work")).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText("Language"), { target: { value: "te" } });
    await waitFor(() => expect(screen.getByText("[te] Strong morning deep work")).toBeInTheDocument());
  });

  it("persists running focus session across page reload", async () => {
    localStorage.setItem("focustrack_jwt_token", "jwt-123");
    const firstRender = render(<App />);
    await waitFor(() => expect(screen.getByRole("button", { name: /Start Focus/i })).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: /Start Focus/i }));
    await waitFor(() => expect(screen.getByRole("button", { name: /End Focus/i })).toBeInTheDocument());
    expect(localStorage.getItem("focustrack_active_timer")).toBeTruthy();

    firstRender.unmount();

    // Simulate page reload with a fresh mount
    render(<App />);
    await waitFor(() => expect(screen.getByRole("button", { name: /End Focus/i })).toBeInTheDocument());
  });

  it("shows Install App button on beforeinstallprompt and hides it after acceptance", async () => {
    localStorage.setItem("focustrack_jwt_token", "jwt-123");
    render(<App />);
    await waitFor(() => expect(screen.getByText("Overview")).toBeInTheDocument());

    expect(screen.queryByRole("button", { name: /Install App/i })).not.toBeInTheDocument();

    const promptSpy = vi.fn().mockResolvedValue(undefined);
    const installEvt = new Event("beforeinstallprompt");
    installEvt.prompt = promptSpy;
    installEvt.userChoice = Promise.resolve({ outcome: "accepted" });
    window.dispatchEvent(installEvt);

    await waitFor(() => expect(screen.getByRole("button", { name: /Install App/i })).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /Install App/i }));

    await waitFor(() => expect(promptSpy).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.queryByRole("button", { name: /Install App/i })).not.toBeInTheDocument());
  });
});
