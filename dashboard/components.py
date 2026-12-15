"""
Reusable UI styling, formatting helpers, and Plotly charts for the
FocusTrack AI Unified Dashboard.
"""

from __future__ import annotations

from datetime import datetime

import plotly.graph_objects as go
import streamlit as st

CATEGORY_COLORS: dict[str, str] = {
    "Productive": "#22C55E",
    "Communication": "#38BDF8",
    "Entertainment": "#F43F5E",
    "Neutral": "#94A3B8",
}

BROWSER_CATEGORY_COLORS: dict[str, str] = {
    "Development": "#22C55E",
    "Learning": "#10B981",
    "Professional": "#38BDF8",
    "Communication": "#60A5FA",
    "Browsing": "#94A3B8",
    "News": "#A78BFA",
    "Entertainment": "#F43F5E",
    "Social Media": "#FB7185",
    "Shopping": "#F59E0B",
    "Other": "#64748B",
}


def inject_custom_css() -> None:
    """Apply dark-mode SaaS typography, cards, and status badges."""
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 1.4rem;
            padding-bottom: 2.5rem;
            max-width: 1380px;
        }
        .ft-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 0.75rem;
            padding: 1rem 1.35rem;
            background-color: #111827;
            border: 1px solid #1E293B;
            border-left: 4px solid #38BDF8;
            border-radius: 12px;
            margin-bottom: 1.25rem;
        }
        .ft-title {
            font-size: 1.7rem;
            font-weight: 700;
            color: #F8FAFC;
            margin: 0;
            letter-spacing: -0.02em;
        }
        .ft-subtitle {
            font-size: 0.9rem;
            color: #94A3B8;
            margin: 0.2rem 0 0 0;
        }
        .ft-badges {
            display: flex;
            gap: 0.5rem;
            flex-wrap: wrap;
        }
        .ft-badge {
            display: inline-flex;
            align-items: center;
            gap: 0.4rem;
            padding: 0.38rem 0.8rem;
            border-radius: 9999px;
            font-size: 0.8rem;
            font-weight: 600;
        }
        .ft-badge-running {
            background-color: rgba(34, 197, 94, 0.14);
            color: #4ADE80;
            border: 1px solid rgba(34, 197, 94, 0.35);
        }
        .ft-badge-paused {
            background-color: rgba(245, 158, 11, 0.14);
            color: #FBBF24;
            border: 1px solid rgba(245, 158, 11, 0.35);
        }
        .ft-badge-stopped {
            background-color: rgba(148, 163, 184, 0.12);
            color: #CBD5E1;
            border: 1px solid rgba(148, 163, 184, 0.3);
        }
        .ft-badge-browser {
            background-color: rgba(56, 189, 248, 0.14);
            color: #38BDF8;
            border: 1px solid rgba(56, 189, 248, 0.35);
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def format_duration(seconds: float) -> str:
    """Format seconds into a human-readable 'Xh Ym Zs' string."""
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}h {minutes}m {secs}s"
    if minutes > 0:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def render_status_banner(
    desktop_status: str,
    is_idle: bool = False,
    receiver_running: bool = False,
) -> None:
    """Render the unified FocusTrack AI header with desktop & browser badges."""
    if desktop_status == "running":
        badge_cls = "ft-badge-running"
        label = "● DESKTOP ACTIVE (IDLE)" if is_idle else "● DESKTOP MONITORING"
    elif desktop_status == "paused":
        badge_cls = "ft-badge-paused"
        label = "❚❚ DESKTOP PAUSED"
    else:
        badge_cls = "ft-badge-stopped"
        label = "■ DESKTOP STOPPED"

    rx_badge = (
        '<span class="ft-badge ft-badge-browser">⇄ BROWSER RECEIVER ON</span>'
        if receiver_running
        else '<span class="ft-badge ft-badge-stopped">⇄ BROWSER RECEIVER OFF</span>'
    )

    st.markdown(
        f"""
        <div class="ft-header">
            <div>
                <div class="ft-title">FocusTrack AI</div>
                <div class="ft-subtitle">Unified Digital Attention Management and Productivity Analytics System</div>
            </div>
            <div class="ft-badges">
                <span class="ft-badge {badge_cls}">{label}</span>
                {rx_badge}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def format_time_str(raw_ts: object, to_local: bool = False) -> str:
    """Format an ISO-8601 timestamp string into HH:MM:SS safely."""
    if not raw_ts:
        return "—"
    try:
        s = str(raw_ts).strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if to_local and dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt.strftime("%H:%M:%S")
    except ValueError:
        return str(raw_ts)


def build_usage_bar_chart(top_apps: list[dict]) -> go.Figure:
    """Create a horizontal Plotly bar chart of desktop application usage."""
    items = list(reversed(top_apps[:10]))
    names = [item["app_name"] for item in items]
    minutes = [round(item["total_seconds"] / 60.0, 1) for item in items]
    colors = [CATEGORY_COLORS.get(item["category"], "#94A3B8") for item in items]
    categories = [item["category"] for item in items]

    fig = go.Figure(
        go.Bar(
            x=minutes,
            y=names,
            orientation="h",
            marker_color=colors,
            text=[f"{m:.1f}m" for m in minutes],
            textposition="outside",
            customdata=categories,
            hovertemplate="%{y} (%{customdata}): %{x:.1f} min<extra></extra>",
        )
    )
    fig.update_layout(
        title="Top Desktop Applications by Usage Duration",
        xaxis_title="Usage (minutes)",
        yaxis_title="Application",
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=30, t=45, b=20),
        height=350,
    )
    return fig


def build_domain_bar_chart(top_domains: list[dict]) -> go.Figure:
    """Create a horizontal Plotly bar chart of top visited browser domains."""
    items = list(reversed(top_domains[:10]))
    domains = [item["domain"] for item in items]
    minutes = [round(item["total_seconds"] / 60.0, 1) for item in items]
    colors = [BROWSER_CATEGORY_COLORS.get(item["category"], "#64748B") for item in items]
    categories = [item["category"] for item in items]

    fig = go.Figure(
        go.Bar(
            x=minutes,
            y=domains,
            orientation="h",
            marker_color=colors,
            text=[f"{m:.1f}m" for m in minutes],
            textposition="outside",
            customdata=categories,
            hovertemplate="%{y} (%{customdata}): %{x:.1f} min<extra></extra>",
        )
    )
    fig.update_layout(
        title="Top Browser Domains by Duration",
        xaxis_title="Time (minutes)",
        yaxis_title="Domain",
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=30, t=45, b=20),
        height=350,
    )
    return fig


def build_category_distribution_chart(
    productive_s: float,
    communication_s: float,
    entertainment_s: float,
    neutral_s: float,
    title: str = "Unified Active Time Distribution (Minutes)",
) -> go.Figure:
    """Create a Plotly donut chart showing time distribution by unified tier."""
    labels = ["Productive", "Communication", "Entertainment", "Neutral"]
    values = [
        round(productive_s / 60.0, 1),
        round(communication_s / 60.0, 1),
        round(entertainment_s / 60.0, 1),
        round(neutral_s / 60.0, 1),
    ]
    colors = [CATEGORY_COLORS[lbl] for lbl in labels]
    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hole=0.55,
                marker=dict(colors=colors),
                textinfo="label+percent",
            )
        ]
    )
    fig.update_layout(
        title=title,
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=45, b=20),
        height=350,
    )
    return fig


def build_browser_category_chart(browser_cat_totals: dict[str, float]) -> go.Figure:
    """Create a Plotly donut chart of Browser Team's 9 behavioral categories."""
    labels = list(browser_cat_totals.keys())
    values = [round(v / 60.0, 1) for v in browser_cat_totals.values()]
    colors = [BROWSER_CATEGORY_COLORS.get(lbl, "#64748B") for lbl in labels]
    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hole=0.55,
                marker=dict(colors=colors),
                textinfo="label+percent",
            )
        ]
    )
    fig.update_layout(
        title="Browser Category Distribution (Minutes)",
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=45, b=20),
        height=350,
    )
    return fig


def build_focus_gauge(score: float, title: str = "Unified Focus Score") -> go.Figure:
    """Create a Plotly gauge chart for a 0-100 estimated focus score."""
    bar_color = "#22C55E" if score >= 70 else ("#F59E0B" if score >= 45 else "#F43F5E")
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=score,
            number={"suffix": " / 100"},
            title={"text": title},
            gauge={
                "axis": {"range": [0, 100]},
                "bar": {"color": bar_color},
                "bgcolor": "#1E293B",
                "steps": [
                    {"range": [0, 45], "color": "rgba(244, 63, 94, 0.15)"},
                    {"range": [45, 70], "color": "rgba(245, 158, 11, 0.15)"},
                    {"range": [70, 100], "color": "rgba(34, 197, 94, 0.15)"},
                ],
            },
        )
    )
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=20, r=20, t=50, b=20),
        height=280,
    )
    return fig
