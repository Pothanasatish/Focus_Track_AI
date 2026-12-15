# FocusTrack AI

**AI-Powered Digital Attention Management System for Distraction Detection and Focus Enhancement**

FocusTrack AI is a full-stack productivity and attention-analytics platform that combines **OS-level Windows desktop monitoring** (`PyWin32` + `psutil`), **Chrome browser telemetry** (`Browser-Team-Project/` Manifest V3 extension), a **FastAPI + JWT REST backend**, a **responsive React + Vite PWA frontend** (`frontend/`), **6-language i18n + IndicTrans2 support**, and **consent-gated Groq AI productivity coaching**.

---

## Key Features

- **Desktop Activity Monitoring**: Tracks active foreground applications, session durations, application switching, 180-second idle detection (`GetLastInputInfo`), and heuristic split-screen usage.
- **Chrome Extension Telemetry**: Manifest V3 browser extension (`Browser-Team-Project/`) that streams sanitized domain/category activity to `127.0.0.1:8765` with an offline `chrome.storage.local` retry queue.
- **Unified Focus Analytics**: Interval-union active time calculation (preventing double-counting between Chrome and desktop sessions), Unified Focus Score (`0–100`), distraction burst alerts, and Day/Week/Month/Year views.
- **Smart Productivity Command Center**: Greeting, live persistent focus timer, KPI summary cards, daily summary donut chart, 24-hour stacked activity timeline, and 7-day comparison charts.
- **Interactive Study Planner**: Task CRUD with priority/status filters, List view, 3-column Kanban board (`To Do`, `In Progress`, `Completed`), and Calendar view.
- **Immersive Focus Mode & Smart Break Assistant**: Persistent countdown timer across page reloads, Focus / Short Break / Long Break modes, task linking, break recommendations, and SQLite session tracking.
- **Streaks & Achievements**: Daily goal streak tracking, personal records, monthly productivity heatmap, and unlockable achievement badges.
- **Focus Intelligence & Structured Groq AI Insights**: Focus DNA profile, exportable JSON reports, and a structured AI Productivity Report (Summary, Behavior Observations, Strengths, Areas to Improve, Recommendations, and Tomorrow's Focus Plan) gated by explicit user consent.
- **Multilingual Support (6 Languages)**: Instant reload-free switching across **English (`en`)**, **Telugu (`te`)**, **Hindi (`hi`)**, **Tamil (`ta`)**, **Malayalam (`ml`)**, and **Kannada (`kn`)** via `react-i18next`, with per-user DB persistence and dynamic AI report translation (`IndicTrans2` + Groq fallback).
- **Progressive Web App (PWA)**: Installable standalone app with Workbox service worker caching for static assets and strict `NetworkOnly` handling for all authenticated API routes.

---

## Technology Stack

- **Backend**: Python 3.11+, FastAPI, Uvicorn, Pydantic, PyJWT, bcrypt, SQLite (WAL mode), `pywin32`, `psutil`, `groq`, `httpx`, `python-dotenv`
- **Frontend**: React 19, Vite 6, `vite-plugin-pwa`, `i18next`, `react-i18next`, Lucide Icons, Responsive Dark/Light CSS (`#101114` / `#15171B` / `#202226` / `#80EBD3` / `#78D8F2` / `#617DF5`)
- **Testing**: `pytest`, `FastAPI TestClient`, `Vitest`, `@testing-library/react`

---

## Installation & Startup

### 1. Python Virtual Environment & Backend Dependencies
```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Environment Variables (`.env`)
```powershell
copy .env.example .env
```
Set `GROQ_API_KEY` and `GROQ_MODEL=openai/gpt-oss-20b` in `.env` (and optionally `HF_TOKEN` for Hugging Face IndicTrans2 inference). `JWT_SECRET_KEY` is auto-generated into `data/.jwt_secret` if omitted. Never commit `.env`.

### 3. Start the FastAPI Backend
```powershell
.\venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --port 8000
```
- **API Base**: `http://127.0.0.1:8000`
- **Swagger UI**: `http://127.0.0.1:8000/docs`

### 4. Start the React Frontend
In a second PowerShell window:
```powershell
cd frontend
npm install
npm run dev
```
- **Web App**: `http://127.0.0.1:5173`

*(The legacy Streamlit dashboard is also available via `.\venv\Scripts\python.exe -m streamlit run app.py`.)*

---

## Progressive Web App (PWA) Support

- **Install**: Click **Install App** in the top navigation bar (Chrome/Edge) or use **Share → Add to Home Screen** on iOS Safari.
- **Caching & Privacy**: Only static frontend assets (`js`, `css`, `html`, icons, fonts) are cached. All backend API endpoints (`/auth/*`, `/users/*`, `/analytics/*`, `/study/*`, `/translation/*`, `/health`, and port `8000`) use `NetworkOnly` so JWT tokens and personal analytics data are never cached.
- **Local PWA Preview**:
  ```powershell
  cd frontend
  npm run build
  npm run preview -- --host 127.0.0.1 --port 4173
  ```
  Open `http://127.0.0.1:4173` in Chrome and inspect **DevTools → Application → Manifest** and **Service Workers**.

---

## Automated Testing

- **Backend & Core Analytics Tests**:
  ```powershell
  .\venv\Scripts\python.exe -m pytest -v tests backend/tests
  ```
- **Frontend Tests**:
  ```powershell
  cd frontend
  npm run test
  ```

---

## Troubleshooting

- **`streamlit.exe` or `pytest.exe` blocked by Windows Application Control**: Invoke via `.\venv\Scripts\python.exe -m ...`.
- **Frontend shows `Cannot reach FocusTrack backend server`**: Ensure Uvicorn is running on `http://127.0.0.1:8000`.
- **Groq AI shows consent warning**: Enable AI consent in **Profile & Settings** (or during onboarding).
