"""
Groq AI productivity insights service for FocusTrack AI.

Privacy-first design:
- Sends only aggregated usage statistics (never window titles, keystrokes,
  mouse coordinates, or document contents).
- Requires explicit user consent before sending any request.
- Never hardcodes or logs API keys; never fabricates responses on failure.
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from groq import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    Groq,
    RateLimitError,
)

import config
from analytics.distraction_detector import DistractionReport
from analytics.focus_analyzer import FocusScoreResult
from analytics.unified_analyzer import UnifiedAnalyticsResult
from analytics.usage_analyzer import UsageSummary

logger = logging.getLogger(__name__)

LANGUAGE_DISPLAY_NAMES: dict[str, str] = {
    "en": "English",
    "te": "Telugu (తెలుగు)",
    "hi": "Hindi (हिन्दी)",
    "ta": "Tamil (தமிழ்)",
    "ml": "Malayalam (മലയാളം)",
    "kn": "Kannada (ಕನ್ನಡ)",
}


@dataclass(frozen=True)
class AIReportResult:
    """Structured result from a Groq AI productivity report request."""

    success: bool
    report_markdown: str = ""
    structured_report: Optional[dict[str, Any]] = None
    model_used: str = ""
    error_message: str = ""
    payload_sent: Optional[dict[str, Any]] = None
    generated_at: Optional[datetime] = field(default=None)
    reporting_date: str = ""


def _strip_markdown_symbols(text: Any) -> str:
    """Remove raw Markdown formatting symbols (**, __, ---, #) for clean UI text."""
    if text is None:
        return ""
    cleaned = str(text)
    cleaned = re.sub(r"```[a-zA-Z]*\n?", "", cleaned)
    cleaned = cleaned.replace("```", "")
    cleaned = re.sub(r"\*\*(.*?)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"__(.*?)__", r"\1", cleaned)
    cleaned = re.sub(r"^#{1,6}\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"^-{3,}$", "", cleaned, flags=re.MULTILINE)
    cleaned = cleaned.replace("**", "").replace("---", "")
    return re.sub(r"\s+", " ", cleaned).strip()


def _repair_truncated_json(text: str) -> Optional[dict[str, Any]]:
    """Best-effort recovery of complete top-level sections from truncated JSON."""
    start = text.find("{")
    if start == -1:
        return None
    snippet = text[start:]
    # Walk character by character tracking string/escape/brace/bracket stack
    # and remember the last position where a complete object/array/value ended.
    in_str = False
    escape = False
    stack: list[str] = []
    last_safe_idx = -1
    last_safe_stack: list[str] = []

    for idx, ch in enumerate(snippet):
        if escape:
            escape = False
            continue
        if in_str:
            if ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in ("{", "["):
            stack.append(ch)
        elif ch == "}" and stack and stack[-1] == "{":
            stack.pop()
            last_safe_idx = idx
            last_safe_stack = list(stack)
        elif ch == "]" and stack and stack[-1] == "[":
            stack.pop()
            last_safe_idx = idx
            last_safe_stack = list(stack)

    if last_safe_idx <= 0:
        return None

    repaired = snippet[: last_safe_idx + 1]
    closing = "".join("}" if opener == "{" else "]" for opener in reversed(last_safe_stack))
    try:
        parsed = json.loads(repaired + closing)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _extract_json_object(raw_text: str) -> Optional[dict[str, Any]]:
    """Safely extract a JSON object from raw model output, even if fenced or truncated."""
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", text)
        if match:
            try:
                parsed = json.loads(match.group(0))
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                pass
        return _repair_truncated_json(text)


def parse_structured_ai_response(
    raw_content: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """
    Validate and normalize Groq's response into the structured report schema.

    Metrics are always grounded from `payload` (never invented by the LLM).
    Raw Markdown symbols are stripped from all text fields.
    """
    parsed = _extract_json_object(raw_content)

    # Ground metrics directly from actual monitoring/analytics payload
    productivity_metrics = {
        "date": str(payload.get("date", "")),
        "total_active_minutes": float(
            payload.get(
                "total_observed_active_minutes",
                payload.get("productive_time_minutes", 0.0),
            )
            or 0.0
        ),
        "productive_minutes": float(payload.get("productive_time_minutes", 0.0) or 0.0),
        "distraction_minutes": float(payload.get("entertainment_time_minutes", 0.0) or 0.0),
        "idle_minutes": float(payload.get("idle_time_minutes", 0.0) or 0.0),
        "focus_score": payload.get(
            "unified_focus_score", payload.get("estimated_focus_score")
        ),
        "application_switches": int(payload.get("application_switches", 0) or 0),
        "browser_tab_switches": int(payload.get("browser_tab_switches", 0) or 0),
    }

    if parsed is None:
        cleaned = _strip_markdown_symbols(raw_content)
        if cleaned.lstrip().startswith("{"):
            fallback_obs = "Not enough activity data."
        else:
            fallback_obs = cleaned or "Not enough activity data."
        return {
            "daily_summary": {
                "headline": "Daily Productivity Analysis",
                "overall_observation": fallback_obs[:600],
            },
            "productivity_metrics": productivity_metrics,
            "behavior_observations": [],
            "strengths": [],
            "areas_to_improve": [],
            "recommendations": [],
            "tomorrow_focus_plan": [],
        }

    raw_summary = parsed.get("daily_summary")
    if isinstance(raw_summary, dict):
        headline = _strip_markdown_symbols(raw_summary.get("headline")) or "Daily Productivity Summary"
        observation = _strip_markdown_symbols(
            raw_summary.get("overall_observation") or raw_summary.get("summary")
        ) or "Not enough activity data."
    else:
        headline = "Daily Productivity Summary"
        observation = _strip_markdown_symbols(raw_summary) or "Not enough activity data."

    def _normalize_titled_list(items: Any, default_label: str) -> list[dict[str, str]]:
        if not isinstance(items, list):
            return []
        out: list[dict[str, str]] = []
        for item in items[:6]:
            if isinstance(item, dict):
                title = _strip_markdown_symbols(item.get("title") or item.get("label") or default_label)
                detail = _strip_markdown_symbols(item.get("detail") or item.get("description") or item.get("text"))
                if title or detail:
                    out.append({"title": title or default_label, "detail": detail or title})
            elif isinstance(item, str) and item.strip():
                clean = _strip_markdown_symbols(item)
                out.append({"title": default_label, "detail": clean})
        return out

    recommendations: list[dict[str, str]] = []
    raw_recs = parsed.get("recommendations")
    if isinstance(raw_recs, list):
        for rec in raw_recs[:5]:
            if isinstance(rec, dict):
                prio = _strip_markdown_symbols(rec.get("priority", "Medium")).title()
                if prio not in ("High", "Medium", "Low"):
                    prio = "Medium"
                title = _strip_markdown_symbols(rec.get("title") or "Productivity Recommendation")
                explanation = _strip_markdown_symbols(rec.get("explanation") or rec.get("reason") or "")
                action = _strip_markdown_symbols(rec.get("action") or rec.get("suggested_action") or "")
                recommendations.append(
                    {
                        "title": title,
                        "explanation": explanation or action or "Based on your recorded activity.",
                        "action": action or explanation or "Apply this habit in your next work block.",
                        "priority": prio,
                    }
                )
            elif isinstance(rec, str) and rec.strip():
                clean = _strip_markdown_symbols(rec)
                recommendations.append(
                    {
                        "title": "Actionable Recommendation",
                        "explanation": clean,
                        "action": clean,
                        "priority": "Medium",
                    }
                )

    tomorrow_plan: list[dict[str, str]] = []
    raw_plan = parsed.get("tomorrow_focus_plan")
    if isinstance(raw_plan, list):
        for step in raw_plan[:6]:
            if isinstance(step, dict):
                lbl = _strip_markdown_symbols(step.get("label") or step.get("category") or "Focus Step")
                tsk = _strip_markdown_symbols(step.get("task") or step.get("action") or step.get("detail") or "")
                if tsk:
                    tomorrow_plan.append({"label": lbl, "task": tsk})
            elif isinstance(step, str) and step.strip():
                tomorrow_plan.append({"label": "Action Item", "task": _strip_markdown_symbols(step)})

    return {
        "daily_summary": {
            "headline": headline,
            "overall_observation": observation,
        },
        "productivity_metrics": productivity_metrics,
        "behavior_observations": _normalize_titled_list(
            parsed.get("behavior_observations"), "Activity Pattern"
        ),
        "strengths": _normalize_titled_list(parsed.get("strengths"), "Focus Strength"),
        "areas_to_improve": _normalize_titled_list(
            parsed.get("areas_to_improve"), "Improvement Area"
        ),
        "recommendations": recommendations,
        "tomorrow_focus_plan": tomorrow_plan,
    }


def _structured_to_plain_summary(structured: dict[str, Any]) -> str:
    """Render a clean text summary from structured_report for legacy Markdown consumers."""
    lines = [structured["daily_summary"]["overall_observation"]]
    if structured["recommendations"]:
        lines.append("\nTop Recommendations:")
        for idx, r in enumerate(structured["recommendations"], start=1):
            lines.append(f"{idx}. [{r['priority']}] {r['title']}: {r['action']}")
    return "\n".join(lines)


def build_aggregated_payload(
    summary: UsageSummary,
    focus: FocusScoreResult,
    distractions: DistractionReport,
    target_date: str,
) -> dict[str, Any]:
    """
    Build a privacy-safe, aggregated JSON summary for the Groq API.

    Contains only application names, durations in minutes, switch counts,
    focus score, and rule-based distraction summaries.
    """
    top_apps = [
        {
            "name": app["app_name"],
            "category": app["category"],
            "minutes": round(app["total_seconds"] / 60.0, 1),
            "sessions": app["session_count"],
        }
        for app in summary.top_applications[:8]
    ]

    return {
        "date": target_date,
        "estimated_focus_score": focus.score,
        "productive_time_minutes": round(summary.productive_seconds / 60.0, 1),
        "communication_time_minutes": round(summary.communication_seconds / 60.0, 1),
        "entertainment_time_minutes": round(summary.entertainment_seconds / 60.0, 1),
        "neutral_time_minutes": round(summary.neutral_seconds / 60.0, 1),
        "idle_time_minutes": round(summary.total_idle_seconds / 60.0, 1),
        "application_switches": summary.total_switches,
        "switches_per_hour": summary.switches_per_hour,
        "longest_productive_session_minutes": round(
            summary.longest_productive_session_seconds / 60.0, 1
        ),
        "rapid_switch_bursts": distractions.rapid_switch_bursts,
        "top_applications": top_apps,
    }


def build_unified_payload(
    unified: UnifiedAnalyticsResult,
    target_date: str,
) -> dict[str, Any]:
    """
    Build a privacy-safe, aggregated Desktop + Browser JSON summary for Groq.

    Includes only app names, domain hostnames, category minutes, switch
    counts, and estimated scores—never full URLs, page titles, or keystrokes.
    """
    desktop_apps = []
    if unified.desktop_usage is not None:
        desktop_apps = [
            {
                "name": app["app_name"],
                "category": app["category"],
                "minutes": round(app["total_seconds"] / 60.0, 1),
                "sessions": app["session_count"],
            }
            for app in unified.desktop_usage.top_applications[:6]
        ]

    top_domains = [
        {
            "domain": dom["domain"],
            "category": dom["category"],
            "minutes": round(dom["total_seconds"] / 60.0, 1),
            "sessions": dom["session_count"],
        }
        for dom in unified.top_domains[:6]
    ]

    browser_categories = {
        cat: round(secs / 60.0, 1)
        for cat, secs in unified.browser_category_totals.items()
    }

    return {
        "date": target_date,
        "unified_focus_score": unified.unified_focus_score,
        "desktop_focus_score": unified.desktop_focus.score,
        "browser_focus_score": unified.browser_focus_score,
        "total_observed_active_minutes": round(
            unified.total_observed_active_seconds / 60.0, 1
        ),
        "desktop_active_minutes": round(unified.desktop_active_seconds / 60.0, 1),
        "browser_active_minutes": round(unified.browser_active_seconds / 60.0, 1),
        "productive_time_minutes": round(unified.productive_seconds / 60.0, 1),
        "communication_time_minutes": round(unified.communication_seconds / 60.0, 1),
        "entertainment_time_minutes": round(unified.entertainment_seconds / 60.0, 1),
        "neutral_time_minutes": round(unified.neutral_seconds / 60.0, 1),
        "idle_time_minutes": round(unified.total_idle_seconds / 60.0, 1),
        "application_switches": unified.desktop_switches,
        "browser_tab_switches": unified.browser_tab_switches,
        "top_applications": desktop_apps,
        "browser_categories_minutes": browser_categories,
        "top_domains": top_domains,
    }


def get_api_status(api_key: Optional[str] = None) -> tuple[bool, str]:
    """
    Check whether a Groq API key is configured without exposing its value.

    Returns (is_configured, status_message).
    """
    key = (api_key if api_key is not None else os.getenv("GROQ_API_KEY", config.GROQ_API_KEY)).strip()
    if not key or key == "your_api_key_here":
        return (
            False,
            "GROQ_API_KEY is not configured. Add it to your .env file to enable AI reports.",
        )
    return True, f"Configured (Model: {config.GROQ_MODEL})"


def generate_productivity_report(
    payload: dict[str, Any],
    user_consent: bool,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
    client_factory: Any = Groq,
    language: str = "en",
) -> AIReportResult:
    """
    Send an aggregated activity summary to Groq and return productivity insights.

    Args:
        payload: Aggregated summary produced by `build_aggregated_payload`.
        user_consent: Must be True; refuses to send data otherwise.
        api_key: Optional override (defaults to GROQ_API_KEY env var).
        model: Optional Groq model override (defaults to config.GROQ_MODEL).
        client_factory: Dependency-injection hook for testing.
    """
    if not user_consent:
        return AIReportResult(
            success=False,
            error_message=(
                "User consent is required before sending aggregated activity "
                "analytics to the Groq API. Enable AI consent in Settings."
            ),
            payload_sent=payload,
        )

    resolved_key = (
        api_key
        if api_key is not None
        else os.getenv("GROQ_API_KEY", config.GROQ_API_KEY)
    ).strip()

    if not resolved_key or resolved_key == "your_api_key_here":
        return AIReportResult(
            success=False,
            error_message=(
                "Missing GROQ_API_KEY. Please copy .env.example to .env and set "
                "a valid Groq API key."
            ),
            payload_sent=payload,
        )

    has_activity = (
        payload.get("productive_time_minutes", 0) > 0
        or payload.get("total_observed_active_minutes", 0) > 0
        or bool(payload.get("top_applications"))
        or bool(payload.get("top_domains"))
    )
    if not has_activity:
        return AIReportResult(
            success=False,
            error_message=(
                "No recorded desktop or browser activity for this date yet. "
                "Start monitoring or import browser telemetry first."
            ),
            payload_sent=payload,
            reporting_date=str(payload.get("date", "")),
        )

    resolved_model = (model or os.getenv("GROQ_MODEL", config.GROQ_MODEL)).strip()
    resolved_lang = language if language in LANGUAGE_DISPLAY_NAMES else "en"
    lang_instruction = ""
    if resolved_lang != "en":
        lang_name = LANGUAGE_DISPLAY_NAMES[resolved_lang]
        lang_instruction = (
            f" Write ALL descriptive text values (headline, overall_observation, "
            f"title, detail, explanation, action, label, task) in {lang_name}. "
            f"Keep each item concise (1-2 short sentences) so the full JSON completes cleanly. "
            f"Keep all JSON keys in English, keep recommendations[].priority strictly "
            f"as one of 'High', 'Medium', or 'Low', and keep all numbers, dates, "
            f"durations, and app/domain names exact."
        )

    system_prompt = (
        "You are a helpful, practical productivity coach analyzing aggregated "
        "desktop and browser activity metrics. Never claim medical or psychological "
        "certainty, never claim to know the user's intentions solely from app or "
        "website names, and never invent numbers not present in the JSON input. "
        "Respond ONLY with a valid JSON object (no markdown fences, no ** or ---)."
        + lang_instruction
    )
    user_prompt = (
        "Analyze the following aggregated daily activity summary and return ONLY a "
        "valid JSON object matching this exact schema:\n"
        "{\n"
        '  "daily_summary": {\n'
        '    "headline": "Short 1-sentence summary",\n'
        '    "overall_observation": "2-3 sentence plain-text observation using only provided numbers"\n'
        "  },\n"
        '  "behavior_observations": [\n'
        '    {"title": "Most Used App / Pattern", "detail": "Plain-text observation"}\n'
        "  ],\n"
        '  "strengths": [\n'
        '    {"title": "Positive Habit", "detail": "Plain-text explanation"}\n'
        "  ],\n"
        '  "areas_to_improve": [\n'
        '    {"title": "Improvement Area", "detail": "Plain-text explanation"}\n'
        "  ],\n"
        '  "recommendations": [\n'
        '    {"title": "Recommendation Title", "explanation": "Why it helps", "action": "Concrete step", "priority": "High"}\n'
        "  ],\n"
        '  "tomorrow_focus_plan": [\n'
        '    {"label": "Focus Block / Break / Goal", "task": "Specific plan for tomorrow"}\n'
        "  ]\n"
        "}\n\n"
        f"Activity Data:\n{json.dumps(payload, indent=2)}"
    )

    token_budget = max(config.GROQ_MAX_TOKENS, 3500 if resolved_lang != "en" else 2048)

    try:
        client = client_factory(
            api_key=resolved_key,
            timeout=config.GROQ_TIMEOUT_SECONDS,
        )
        response = client.chat.completions.create(
            model=resolved_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=token_budget,
            temperature=0.3,
        )
        content = ""
        if response and getattr(response, "choices", None):
            content = (response.choices[0].message.content or "").strip()

        if not content:
            return AIReportResult(
                success=False,
                model_used=resolved_model,
                error_message="Groq API returned an empty response.",
                payload_sent=payload,
            )

        structured = parse_structured_ai_response(content, payload)
        clean_summary = _structured_to_plain_summary(structured)

        return AIReportResult(
            success=True,
            report_markdown=clean_summary,
            structured_report=structured,
            model_used=resolved_model,
            payload_sent=payload,
            generated_at=datetime.now(timezone.utc),
            reporting_date=str(payload.get("date", "")),
        )

    except AuthenticationError:
        logger.warning("Groq API authentication failed (invalid API key).")
        return AIReportResult(
            success=False,
            model_used=resolved_model,
            error_message="Invalid Groq API key. Please check GROQ_API_KEY in your .env file.",
            payload_sent=payload,
        )
    except RateLimitError:
        logger.warning("Groq API rate limit exceeded.")
        return AIReportResult(
            success=False,
            model_used=resolved_model,
            error_message="Groq API rate limit reached. Please wait a moment and try again.",
            payload_sent=payload,
        )
    except APITimeoutError:
        logger.warning("Groq API request timed out.")
        return AIReportResult(
            success=False,
            model_used=resolved_model,
            error_message="Groq API request timed out. Core monitoring remains active.",
            payload_sent=payload,
        )
    except APIConnectionError:
        logger.warning("Groq API connection error.")
        return AIReportResult(
            success=False,
            model_used=resolved_model,
            error_message="Could not reach Groq API (network error). Core monitoring remains active.",
            payload_sent=payload,
        )
    except APIError as exc:
        logger.error("Groq API error: %s", type(exc).__name__)
        return AIReportResult(
            success=False,
            model_used=resolved_model,
            error_message="Groq API returned an error. Please check your model or try again later.",
            payload_sent=payload,
        )
    except Exception as exc:
        logger.error("Unexpected error calling Groq API: %s", type(exc).__name__)
        return AIReportResult(
            success=False,
            model_used=resolved_model,
            error_message="Unexpected error communicating with Groq API.",
            payload_sent=payload,
        )


def translate_structured_report_with_groq(
    report: dict[str, Any],
    target_lang: str,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
    client_factory: Any = Groq,
) -> Optional[dict[str, Any]]:
    """
    Translate an existing structured AI report into `target_lang` via Groq
    as a fallback when IndicTrans2 HF_TOKEN is not configured or unavailable.
    Preserves `productivity_metrics`, JSON keys, numbers, dates, and priority enums.
    """
    if target_lang not in LANGUAGE_DISPLAY_NAMES:
        return None

    resolved_key = (
        api_key
        if api_key is not None
        else os.getenv("GROQ_API_KEY", config.GROQ_API_KEY)
    ).strip()
    if not resolved_key or resolved_key == "your_api_key_here":
        return None

    resolved_model = (model or os.getenv("GROQ_MODEL", config.GROQ_MODEL)).strip()
    lang_name = LANGUAGE_DISPLAY_NAMES[target_lang]

    translatable = {
        "daily_summary": report.get("daily_summary", {}),
        "behavior_observations": report.get("behavior_observations", []),
        "strengths": report.get("strengths", []),
        "areas_to_improve": report.get("areas_to_improve", []),
        "recommendations": report.get("recommendations", []),
        "tomorrow_focus_plan": report.get("tomorrow_focus_plan", []),
    }

    try:
        client = client_factory(
            api_key=resolved_key,
            timeout=config.GROQ_TIMEOUT_SECONDS,
        )
        response = client.chat.completions.create(
            model=resolved_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"Translate all descriptive text values in the provided JSON into {lang_name}. "
                        "Keep all JSON keys in English, keep recommendations[].priority strictly "
                        "as 'High', 'Medium', or 'Low', and preserve all numbers, percentages, "
                        "dates, durations, and app/domain names. Return ONLY valid JSON."
                    ),
                },
                {"role": "user", "content": json.dumps(translatable, ensure_ascii=False)},
            ],
            max_tokens=max(config.GROQ_MAX_TOKENS, 3500),
            temperature=0.1,
        )
        content = ""
        if response and getattr(response, "choices", None):
            content = (response.choices[0].message.content or "").strip()
        parsed = _extract_json_object(content) if content else None
        if not parsed:
            return None

        merged = dict(report)
        for key in (
            "daily_summary",
            "behavior_observations",
            "strengths",
            "areas_to_improve",
            "recommendations",
            "tomorrow_focus_plan",
        ):
            if key in parsed and parsed[key] is not None:
                merged[key] = parsed[key]
        return merged
    except Exception as exc:
        logger.warning("Groq fallback translation failed (%s).", type(exc).__name__)
        return None
