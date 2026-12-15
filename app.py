"""
FocusTrack AI - Unified Digital Attention Management & Productivity Analytics Dashboard.

Run with:
    python -m streamlit run app.py
"""

from __future__ import annotations

import atexit
import json
from datetime import date

import streamlit as st

import config
from ai.groq_service import (
    build_unified_payload,
    generate_productivity_report,
    get_api_status,
)
from analytics.unified_analyzer import compute_unified_analytics
from dashboard.components import (
    build_browser_category_chart,
    build_category_distribution_chart,
    build_domain_bar_chart,
    build_focus_gauge,
    build_usage_bar_chart,
    format_duration,
    format_time_str,
    inject_custom_css,
    render_status_banner,
)
from database.db_manager import DatabaseManager
from integration.receiver import BrowserTelemetryReceiver
from integration.sync_manager import SyncManager
from integration.telemetry_service import TelemetryService
from integration.telemetry_validator import TelemetryValidationError
from monitor.activity_tracker import ActivityTracker
from monitor.split_screen_detector import detect_split_screen

st.set_page_config(
    page_title="FocusTrack AI",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def get_services() -> tuple[
    DatabaseManager,
    ActivityTracker,
    SyncManager,
    BrowserTelemetryReceiver,
    TelemetryService,
]:
    """Initialize singleton backend services once per Streamlit server process."""
    db = DatabaseManager(config.DB_PATH)
    tracker = ActivityTracker(db_manager=db)
    sync_manager = SyncManager()
    receiver = BrowserTelemetryReceiver(db_manager=db, sync_manager=sync_manager)
    receiver.start()
    telemetry_service = TelemetryService(db)

    atexit.register(tracker.stop)
    atexit.register(receiver.stop)
    return db, tracker, sync_manager, receiver, telemetry_service


def _init_session_state() -> None:
    if "ai_consent" not in st.session_state:
        st.session_state.ai_consent = False
    if "ai_report" not in st.session_state:
        st.session_state.ai_report = None
    if "auto_refresh" not in st.session_state:
        st.session_state.auto_refresh = True


def main() -> None:
    inject_custom_css()
    _init_session_state()
    db, tracker, sync_manager, receiver, telemetry_service = get_services()

    today_str = date.today().isoformat()
    available_dates = db.get_available_dates()
    if today_str not in available_dates:
        available_dates = [today_str] + available_dates

    # ------------------------------------------------------------------
    # Sidebar: Controls & Date Selection
    # ------------------------------------------------------------------
    with st.sidebar:
        st.markdown("### Desktop Controls")
        status = tracker.status
        col_s1, col_s2 = st.columns(2)
        with col_s1:
            if status == "stopped":
                if st.button("▶ Start", width="stretch", type="primary"):
                    tracker.start()
                    st.rerun()
            elif status == "paused":
                if st.button("▶ Resume", width="stretch", type="primary"):
                    tracker.resume()
                    st.rerun()
            else:
                if st.button("❚❚ Pause", width="stretch"):
                    tracker.pause()
                    st.rerun()
        with col_s2:
            if st.button("■ Stop", width="stretch", disabled=(status == "stopped")):
                tracker.stop()
                st.rerun()

        st.divider()
        selected_date = st.selectbox("Activity Date", options=available_dates, index=0)
        st.session_state.auto_refresh = st.toggle(
            "Live Auto-Refresh (2s)",
            value=st.session_state.auto_refresh,
            help="Updates live monitoring panels every 2 seconds while active.",
        )
        if st.button("↻ Refresh Now", width="stretch"):
            st.rerun()

        st.divider()
        rx_status = sync_manager.get_status()
        if rx_status["receiver_running"]:
            st.success(f"Browser Receiver: Ready (`127.0.0.1:{receiver.bound_port}`)")
        else:
            st.warning(f"Browser Receiver Offline: {rx_status['last_error']}")

        st.caption(
            "Privacy: FocusTrack AI stores only app names, domain hostnames, "
            "and durations. Full URLs, page titles, and keystrokes are never persisted."
        )

    # ------------------------------------------------------------------
    # Load Unified Analytics
    # ------------------------------------------------------------------
    live = tracker.get_live_status()
    rx_status = sync_manager.get_status()
    render_status_banner(
        live["status"],
        is_idle=live["is_idle"],
        receiver_running=rx_status["receiver_running"],
    )

    sessions = db.get_sessions_by_date(selected_date)
    switches = db.get_switches_by_date(selected_date, limit=500)
    idle_sessions = db.get_idle_sessions_by_date(selected_date)
    categories = db.get_app_categories()
    browser_sessions = db.get_browser_sessions_by_date(selected_date)

    unified = compute_unified_analytics(
        sessions, switches, idle_sessions, categories, browser_sessions
    )

    # ------------------------------------------------------------------
    # SECTION 1: EXECUTIVE OVERVIEW
    # ------------------------------------------------------------------
    st.subheader("Executive Overview")
    score_display = (
        "Insufficient Data"
        if unified.insufficient_data or unified.unified_focus_score is None
        else f"{unified.unified_focus_score:.1f} / 100"
    )
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Unified Focus Score", score_display)
    k2.metric("Observed Active Time", format_duration(unified.total_observed_active_seconds))
    k3.metric("Desktop Active Time", format_duration(unified.desktop_active_seconds))
    k4.metric("Browser Active Time", format_duration(unified.browser_active_seconds))
    k5.metric("OS Idle Time", format_duration(unified.total_idle_seconds))
    k6.metric(
        "Switches (App / Tab)",
        f"{unified.desktop_switches} / {unified.browser_tab_switches}",
    )

    tabs = st.tabs(
        [
            "Live Desktop",
            "Live Browser",
            "App Analytics",
            "Browser Analytics",
            "Idle & Split-Screen",
            "Focus & Distractions",
            "AI Coach",
            "Settings & Integration",
        ]
    )

    # ------------------------------------------------------------------
    # SECTION 2: LIVE DESKTOP MONITORING
    # ------------------------------------------------------------------
    with tabs[0]:
        @st.fragment(
            run_every=2
            if (st.session_state.auto_refresh and tracker.status == "running")
            else None
        )
        def _render_live_desktop() -> None:
            snap = tracker.get_live_status()
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Current Application", snap["current_app"] or "Not monitoring")
            c2.metric("Executable", snap["current_executable"] or "—")
            start_str = (
                snap["session_start_time"].strftime("%H:%M:%S")
                if snap["session_start_time"]
                else "—"
            )
            c3.metric("Session Start Time", start_str)
            c4.metric(
                "Current Session Duration",
                format_duration(snap["current_session_duration"]),
            )

            st.markdown("#### Recent Application Switching History")
            recent_sw = db.get_switches_by_date(selected_date, limit=50)
            if recent_sw:
                sw_rows = [
                    {
                        "Time": format_time_str(r["switch_time"]),
                        "From App": r["from_app"],
                        "To App": r["to_app"],
                        "From Exe": r["from_executable"],
                        "To Exe": r["to_executable"],
                    }
                    for r in recent_sw
                ]
                st.dataframe(sw_rows, width="stretch", hide_index=True)
            else:
                st.info("No desktop application switches recorded for this date yet.")

        _render_live_desktop()

    # ------------------------------------------------------------------
    # SECTION 3: LIVE BROWSER MONITORING
    # ------------------------------------------------------------------
    with tabs[1]:
        latest_br = db.get_latest_browser_session()
        b1, b2, b3, b4 = st.columns(4)
        b1.metric(
            "Receiver Status",
            "Connected / Listening" if rx_status["receiver_running"] else "Offline",
        )
        last_sync_str = (
            rx_status["last_sync_at"].astimezone().strftime("%H:%M:%S")
            if rx_status["last_sync_at"]
            else (
                format_time_str(latest_br["received_at"], to_local=True)
                if latest_br and latest_br.get("received_at")
                else "No sync yet"
            )
        )
        b2.metric("Last Sync", last_sync_str)
        b3.metric("Recent Domain", latest_br["domain"] if latest_br else "—")
        b4.metric("Recent Category", latest_br["category"] if latest_br else "—")

        if browser_sessions:
            st.markdown("#### Recent Synchronized Browser Sessions")
            br_rows = [
                {
                    "Start (Local)": format_time_str(r["start_time"], to_local=True),
                    "Browser": r["browser_name"],
                    "Domain": r["domain"],
                    "Category": r["category"],
                    "Duration": format_duration(r["duration_seconds"]),
                    "Event": r["event_type"],
                }
                for r in browser_sessions[:30]
            ]
            st.dataframe(br_rows, width="stretch", hide_index=True)
        else:
            st.info(
                "No browser telemetry synchronized for this date yet. Load the "
                "`Browser-Team-Project` Chrome extension and pair it in **Settings & Integration**, "
                "or import an `exportTelemetryJSON()` file."
            )

    # ------------------------------------------------------------------
    # SECTION 4: APPLICATION ANALYTICS
    # ------------------------------------------------------------------
    with tabs[2]:
        usage = unified.desktop_usage
        if usage and usage.top_applications:
            c_left, c_right = st.columns(2)
            with c_left:
                st.plotly_chart(
                    build_usage_bar_chart(usage.top_applications),
                    width="stretch",
                )
            with c_right:
                st.plotly_chart(
                    build_category_distribution_chart(
                        usage.productive_seconds,
                        usage.communication_seconds,
                        usage.entertainment_seconds,
                        usage.neutral_seconds,
                        title="Desktop Time Distribution (Minutes)",
                    ),
                    width="stretch",
                )

            st.markdown("#### Desktop Application Usage Summary")
            app_rows = [
                {
                    "Application": a["app_name"],
                    "Executable": a["executable_name"],
                    "Category": a["category"],
                    "Total Time": format_duration(a["total_seconds"]),
                    "Sessions": a["session_count"],
                }
                for a in usage.top_applications
            ]
            st.dataframe(app_rows, width="stretch", hide_index=True)

            st.markdown("#### Desktop Session History")
            sess_rows = [
                {
                    "Application": s["app_name"],
                    "Executable": s["executable_name"],
                    "Start": format_time_str(s["start_time"]),
                    "End": format_time_str(s["end_time"]),
                    "Duration": format_duration(s["duration_seconds"]),
                }
                for s in sessions[:50]
            ]
            st.dataframe(sess_rows, width="stretch", hide_index=True)
        else:
            st.info("No desktop sessions recorded for this date yet.")

    # ------------------------------------------------------------------
    # SECTION 5: BROWSER ANALYTICS
    # ------------------------------------------------------------------
    with tabs[3]:
        if unified.top_domains:
            bc_left, bc_right = st.columns(2)
            with bc_left:
                st.plotly_chart(
                    build_domain_bar_chart(unified.top_domains),
                    width="stretch",
                )
            with bc_right:
                st.plotly_chart(
                    build_browser_category_chart(unified.browser_category_totals),
                    width="stretch",
                )

            st.markdown("#### Top Visited Domains")
            dom_rows = [
                {
                    "Domain": d["domain"],
                    "Category": d["category"],
                    "Total Time": format_duration(d["total_seconds"]),
                    "Sessions": d["session_count"],
                }
                for d in unified.top_domains
            ]
            st.dataframe(dom_rows, width="stretch", hide_index=True)
        else:
            st.info("No browser domain analytics available for this date yet.")

    # ------------------------------------------------------------------
    # SECTION 6: IDLE & SPLIT-SCREEN ANALYTICS
    # ------------------------------------------------------------------
    with tabs[4]:
        st.markdown("#### Idle Analytics (OS vs. Browser)")
        i1, i2, i3, i4 = st.columns(4)
        i1.metric("Current Input State", "Idle" if live["is_idle"] else "Active")
        i2.metric("Idle Threshold", f"{live['idle_threshold_seconds']}s")
        i3.metric("Desktop OS Idle", format_duration(unified.total_idle_seconds))
        i4.metric(
            "Browser Reported Idle",
            format_duration(unified.browser_reported_idle_seconds),
        )
        st.caption(
            "Desktop OS idle and browser-reported idle are shown separately and "
            "never added together to avoid double-counting overlapping idle periods."
        )

        if idle_sessions:
            idle_rows = [
                {
                    "Start": format_time_str(i["start_time"]),
                    "End": format_time_str(i["end_time"]),
                    "Duration": format_duration(i["duration_seconds"]),
                }
                for i in idle_sessions
            ]
            st.dataframe(idle_rows, width="stretch", hide_index=True)

        st.divider()
        st.markdown("#### Split-Screen & Multi-Window Analysis")
        split_res = live["split_screen"] or detect_split_screen()
        sp1, sp2 = st.columns(2)
        sp1.metric("Split-Screen Status", "Detected" if split_res.is_split_screen else "Not Detected")
        sp2.metric("Layout Classification", split_res.layout_type)
        if split_res.windows:
            win_rows = [
                {
                    "Application": w.app_name,
                    "Executable": w.executable_name,
                    "Width (px)": w.width,
                    "Height (px)": w.height,
                    "Rect (L, T, R, B)": f"({w.left}, {w.top}, {w.right}, {w.bottom})",
                }
                for w in split_res.windows
            ]
            st.dataframe(win_rows, width="stretch", hide_index=True)

    # ------------------------------------------------------------------
    # SECTION 7: FOCUS AND DISTRACTION ANALYSIS
    # ------------------------------------------------------------------
    with tabs[5]:
        f_left, f_right = st.columns([1, 1.4])
        with f_left:
            if unified.insufficient_data or unified.unified_focus_score is None:
                st.info("Insufficient Data (< 60s observed active time) to compute Unified Focus Score.")
            else:
                st.plotly_chart(
                    build_focus_gauge(unified.unified_focus_score, title="Unified Focus Score"),
                    width="stretch",
                )
        with f_right:
            s1, s2, s3 = st.columns(3)
            s1.metric(
                "Unified Score",
                f"{unified.unified_focus_score:.1f}" if unified.unified_focus_score is not None else "—",
            )
            s2.metric("Desktop Score", f"{unified.desktop_focus.score:.1f}")
            s3.metric(
                "Browser Score",
                f"{unified.browser_focus_score:.1f}" if unified.browser_focus_score is not None else "—",
            )

            m1, m2, m3 = st.columns(3)
            m1.metric("Productive Time", format_duration(unified.productive_seconds))
            m2.metric("Non-Productive Time", format_duration(unified.entertainment_seconds))
            m3.metric("Switches / Hour", f"{unified.combined_switches_per_hour:.1f}")

            bd_rows = [
                {"Factor": k.replace("_", " ").title(), "Points": v}
                for k, v in unified.unified_breakdown.items()
            ]
            st.dataframe(bd_rows, width="stretch", hide_index=True)

        st.markdown("#### Potential Distraction Indicators")
        if unified.distraction_indicators:
            for ind in unified.distraction_indicators:
                if ind.severity == "high":
                    st.error(f"**{ind.title}**: {ind.description}")
                elif ind.severity == "medium":
                    st.warning(f"**{ind.title}**: {ind.description}")
                else:
                    st.info(f"**{ind.title}**: {ind.description}")
        else:
            st.success("No distraction indicators triggered for this period.")
        st.caption(f"{unified.focus_disclaimer} {unified.distraction_disclaimer}")

    # ------------------------------------------------------------------
    # SECTION 8: AI PRODUCTIVITY COACH
    # ------------------------------------------------------------------
    with tabs[6]:
        configured, api_msg = get_api_status()
        if configured:
            st.success(f"Groq API Status: {api_msg}")
        else:
            st.warning(f"Groq API Status: {api_msg}")

        unified_payload = build_unified_payload(unified, selected_date)
        with st.expander("Preview Aggregated Desktop + Browser Payload (Privacy Check)"):
            st.json(unified_payload)

        if st.button("✨ Generate Unified AI Report", type="primary"):
            with st.spinner("Generating unified insights with Groq AI..."):
                st.session_state.ai_report = generate_productivity_report(
                    payload=unified_payload,
                    user_consent=st.session_state.ai_consent,
                )

        report = st.session_state.ai_report
        if report is not None:
            if report.success:
                st.markdown(report.report_markdown)
                gen_ts = (
                    report.generated_at.astimezone().strftime("%Y-%m-%d %H:%M:%S")
                    if report.generated_at
                    else "—"
                )
                st.caption(
                    f"Generated at {gen_ts} | Reporting Date: {report.reporting_date} "
                    f"| Model: `{report.model_used}`"
                )
            else:
                st.error(report.error_message)

    # ------------------------------------------------------------------
    # SECTION 9: SETTINGS AND INTEGRATION
    # ------------------------------------------------------------------
    with tabs[7]:
        st.markdown("#### Browser Extension Pairing (Live Localhost Sync)")
        st.write(
            f"Receiver Endpoint: `http://127.0.0.1:{receiver.bound_port}/api/browser-telemetry`"
        )
        st.write("Pairing Token (saved locally in `data/.pairing_token`):")
        st.code(sync_manager.pairing_token, language="text")
        st.caption(
            "In Chrome (`chrome://extensions` → FocusTrack/Attention Tracker → Service worker console), "
            "run the command below once to pair the extension:"
        )
        st.code(f'setPairingToken("{sync_manager.pairing_token}")', language="javascript")

        st.divider()
        st.markdown("#### JSON Fallback Import & Export")
        imp_col, exp_col = st.columns(2)
        with imp_col:
            uploaded_json = st.file_uploader(
                "Upload exportTelemetryJSON() file", type=["json"]
            )
            pasted_json = st.text_area(
                "Or paste JSON from exportTelemetryJSON()", height=110
            )
            if st.button("Import Browser Telemetry JSON"):
                raw_text = (
                    uploaded_json.read().decode("utf-8")
                    if uploaded_json is not None
                    else pasted_json
                )
                if not raw_text.strip():
                    st.warning("Please upload or paste a JSON payload first.")
                else:
                    try:
                        res = telemetry_service.ingest_payload(raw_text)
                        st.success(
                            f"Imported: {res.accepted_count} | Duplicates skipped: "
                            f"{res.duplicate_count} | Errors: {res.error_count}"
                        )
                        for err in res.errors[:5]:
                            st.error(err)
                        if res.accepted_count > 0:
                            st.rerun()
                    except TelemetryValidationError as exc:
                        st.error(f"Validation failed: {exc}")

        with exp_col:
            export_bundle = json.dumps(
                {
                    "date": selected_date,
                    "desktop_sessions": sessions,
                    "browser_sessions": browser_sessions,
                    "idle_sessions": idle_sessions,
                },
                indent=2,
            )
            st.download_button(
                "⬇ Export Unified Activity JSON",
                data=export_bundle,
                file_name=f"focustrack_{selected_date}.json",
                mime="application/json",
                width="stretch",
            )

        st.divider()
        st.markdown("#### Idle Threshold & AI Privacy Consent")
        new_threshold = st.slider(
            "Desktop Idle Threshold (seconds)",
            min_value=30,
            max_value=600,
            value=int(tracker.idle_threshold_seconds),
            step=15,
        )
        if new_threshold != tracker.idle_threshold_seconds:
            tracker.set_idle_threshold(new_threshold)
            st.success(f"Idle threshold updated to {new_threshold} seconds.")

        st.session_state.ai_consent = st.checkbox(
            "I consent to sending aggregated Desktop + Browser summaries to the Groq API.",
            value=st.session_state.ai_consent,
        )

        st.divider()
        st.markdown("#### Desktop Application Categories")
        with st.form("category_form"):
            c_exe = st.text_input("Executable Name (e.g. chrome.exe)")
            c_app = st.text_input("Display Name (e.g. Google Chrome)")
            c_cat = st.selectbox("Category", options=list(config.VALID_CATEGORIES))
            if st.form_submit_button("Save Category"):
                if c_exe.strip():
                    db.upsert_app_category(
                        c_exe.strip(), c_app.strip() or c_exe.strip(), c_cat
                    )
                    st.success(f"Saved {c_exe.strip().lower()} as {c_cat}.")
                    st.rerun()

        st.divider()
        st.markdown("#### Data Retention & Clear History")
        confirm_clear = st.checkbox("Confirm permanent deletion of activity records")
        d1, d2 = st.columns(2)
        with d1:
            if st.button(
                f"Clear History for {selected_date}",
                disabled=not confirm_clear,
                width="stretch",
            ):
                db.clear_history(target_date=selected_date)
                st.success(f"Cleared activity history for {selected_date}.")
                st.rerun()
        with d2:
            if st.button(
                "Clear All Activity History",
                disabled=not confirm_clear,
                width="stretch",
            ):
                db.clear_history(target_date=None)
                st.success("Cleared all activity history.")
                st.rerun()


if __name__ == "__main__":
    main()
