# FocusTrack AI – 8-Minute Mentor Demonstration Script

1. **Introduction (0:00 – 0:45)**:
   - Introduce **FocusTrack AI – Unified Digital Attention Management and Productivity Analytics System** (System Team + Browser Team integration for Infosys Virtual Internship 7.0 Milestone 1).
2. **Problem Statement (0:45 – 1:30)**:
   - Explain why desktop-only tracking misses browser context (`chrome.exe`) while browser-only extensions miss IDEs/OS idle and lose in-memory state.
3. **Start Unified Dashboard (1:30 – 2:15)**:
   - Run `.\venv\Scripts\python.exe -m streamlit run app.py`.
   - Point out the header badges (`DESKTOP STOPPED` + `BROWSER RECEIVER ON`) and click **▶ Start** in the sidebar.
4. **Live Desktop + Browser Activity (2:15 – 4:15)**:
   - Open **VS Code**, then open **Chrome** and visit a programming tutorial and Python documentation, switching between tabs, then open **File Explorer**.
   - Show **Executive Overview** (Unified Focus Score, Observed Active Time without double-counting, Desktop vs. Browser active time, App/Tab switches).
   - Open **Live Desktop** and **Live Browser** tabs to show real-time synced sessions in SQLite.
5. **Analytics, Idle & Split-Screen (4:15 – 5:30)**:
   - Show **App Analytics** and **Browser Analytics** (top domains + 9 behavioral categories).
   - Snap two windows side-by-side and show **Idle & Split-Screen**.
   - Open **Focus & Distractions** to show Unified, Desktop, and Browser scores side-by-side.
6. **Unified Groq AI Coach & Privacy (5:30 – 6:30)**:
   - Open **Settings & Integration**, show pairing token and enable **AI Privacy Consent**.
   - Open **AI Coach**, expand **Preview Aggregated Payload** (no URLs/titles/keystrokes), and click **✨ Generate Unified AI Report**.
7. **JSON Fallback & Stop (6:30 – 7:15)**:
   - Click **■ Stop** in the sidebar.
   - In **Settings & Integration**, demonstrate **Export Unified Activity JSON** and **Import Browser Telemetry JSON** (showing duplicate prevention).
8. **Automated Tests & Conclusion (7:15 – 8:00)**:
   - Run `.\venv\Scripts\python.exe -m pytest -v` showing **42/42 passed** (including real JS-to-Python E2E). Thank your mentor and invite questions.
