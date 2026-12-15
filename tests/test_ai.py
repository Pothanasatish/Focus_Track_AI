"""
Unit tests for Groq AI integration, privacy safeguards, and error handling (Phase 7).
"""

from __future__ import annotations

from unittest.mock import MagicMock

import httpx
from groq import APIConnectionError, APITimeoutError, AuthenticationError, RateLimitError

from ai.groq_service import (
    build_aggregated_payload,
    build_unified_payload,
    generate_productivity_report,
    get_api_status,
    parse_structured_ai_response,
)
from analytics.distraction_detector import analyze_distractions
from analytics.focus_analyzer import calculate_focus_score
from analytics.unified_analyzer import compute_unified_analytics
from analytics.usage_analyzer import summarize_usage


def _sample_payload() -> dict:
    sessions = [
        {"app_name": "Visual Studio Code", "executable_name": "code.exe", "duration_seconds": 5400.0},
        {"app_name": "Google Chrome", "executable_name": "chrome.exe", "duration_seconds": 2700.0},
    ]
    cats = {"code.exe": {"app_name": "Visual Studio Code", "category": "Productive"}}
    summary = summarize_usage(sessions, [], [{"duration_seconds": 1200.0}], cats)
    distractions = analyze_distractions(summary, [], [{"duration_seconds": 1200.0}])
    focus = calculate_focus_score(summary, distractions)
    return build_aggregated_payload(summary, focus, distractions, "2026-11-26")


def test_missing_api_key_handled_gracefully(monkeypatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "")
    configured, msg = get_api_status(api_key="")
    assert configured is False
    assert "not configured" in msg

    result = generate_productivity_report(_sample_payload(), user_consent=True, api_key="")
    assert result.success is False
    assert "Missing GROQ_API_KEY" in result.error_message
    assert result.report_markdown == ""


def test_consent_required_before_api_call() -> None:
    called = False

    def _factory(**kwargs):
        nonlocal called
        called = True
        return MagicMock()

    result = generate_productivity_report(
        _sample_payload(),
        user_consent=False,
        api_key="gsk_test_dummy",
        client_factory=_factory,
    )
    assert result.success is False
    assert "consent" in result.error_message.lower()
    assert called is False


def test_successful_groq_report_generation() -> None:
    mock_choice = MagicMock()
    mock_choice.message.content = "## Daily Summary\nGreat deep-work session!"
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]

    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = mock_response

    result = generate_productivity_report(
        _sample_payload(),
        user_consent=True,
        api_key="gsk_test_dummy",
        model="llama-3.3-70b-versatile",
        client_factory=lambda **kwargs: mock_client,
    )
    assert result.success is True
    assert "Daily Summary" in result.report_markdown
    assert result.model_used == "llama-3.3-70b-versatile"


def test_groq_api_failures_never_fabricate_responses() -> None:
    dummy_req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    dummy_resp = httpx.Response(401, request=dummy_req)

    # 1. AuthenticationError (invalid key)
    auth_client = MagicMock()
    auth_client.chat.completions.create.side_effect = AuthenticationError(
        "Invalid API Key", response=dummy_resp, body=None
    )
    res_auth = generate_productivity_report(
        _sample_payload(),
        user_consent=True,
        api_key="gsk_bad_key",
        client_factory=lambda **kwargs: auth_client,
    )
    assert res_auth.success is False
    assert "Invalid Groq API key" in res_auth.error_message
    assert res_auth.report_markdown == ""

    # 2. RateLimitError
    rate_client = MagicMock()
    rate_client.chat.completions.create.side_effect = RateLimitError(
        "Rate limit", response=httpx.Response(429, request=dummy_req), body=None
    )
    res_rate = generate_productivity_report(
        _sample_payload(),
        user_consent=True,
        api_key="gsk_ok",
        client_factory=lambda **kwargs: rate_client,
    )
    assert res_rate.success is False
    assert "rate limit" in res_rate.error_message.lower()

    # 3. Timeout & ConnectionError
    timeout_client = MagicMock()
    timeout_client.chat.completions.create.side_effect = APITimeoutError(request=dummy_req)
    res_timeout = generate_productivity_report(
        _sample_payload(),
        user_consent=True,
        api_key="gsk_ok",
        client_factory=lambda **kwargs: timeout_client,
    )
    assert res_timeout.success is False
    assert "timed out" in res_timeout.error_message.lower()

    conn_client = MagicMock()
    conn_client.chat.completions.create.side_effect = APIConnectionError(request=dummy_req)
    res_conn = generate_productivity_report(
        _sample_payload(),
        user_consent=True,
        api_key="gsk_ok",
        client_factory=lambda **kwargs: conn_client,
    )
    assert res_conn.success is False
    assert "network error" in res_conn.error_message.lower()


def test_unified_ai_payload_privacy_and_report_metadata() -> None:
    desktop = [
        {
            "app_name": "Visual Studio Code",
            "executable_name": "code.exe",
            "start_time": "2026-11-27T09:00:00Z",
            "end_time": "2026-11-27T10:00:00Z",
            "duration_seconds": 3600.0,
        }
    ]
    browser = [
        {
            "domain": "github.com",
            "category": "Development",
            "start_time": "2026-11-27T10:00:00Z",
            "end_time": "2026-11-27T10:30:00Z",
            "duration_seconds": 1800.0,
            "idle_seconds": 0.0,
            "switch_count": 5,
            "browser_focus_score": 96.0,
        }
    ]
    cats = {"code.exe": {"app_name": "Visual Studio Code", "category": "Productive"}}
    unified = compute_unified_analytics(desktop, [], [], cats, browser)
    payload = build_unified_payload(unified, "2026-11-27")

    serialized = str(payload)
    assert "https://" not in serialized
    assert "window_title" not in serialized
    assert payload["top_domains"][0]["domain"] == "github.com"
    assert payload["browser_tab_switches"] == 5

    mock_choice = MagicMock()
    mock_choice.message.content = (
        '{"daily_summary":{"headline":"Solid coding session","overall_observation":"Strong focus."},'
        '"behavior_observations":[{"title":"Primary App","detail":"VS Code used 60m"}],'
        '"strengths":[{"title":"Deep Work","detail":"Sustained 60m block"}],'
        '"areas_to_improve":[{"title":"Breaks","detail":"Take short breaks"}],'
        '"recommendations":[{"title":"Batch Reviews","explanation":"Reduces switches","action":"Check PRs hourly","priority":"High"}],'
        '"tomorrow_focus_plan":[{"label":"Focus Block","task":"90m morning coding"}]}'
    )
    mock_resp = MagicMock()
    mock_resp.choices = [mock_choice]
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = mock_resp

    res = generate_productivity_report(
        payload,
        user_consent=True,
        api_key="gsk_test",
        client_factory=lambda **kwargs: mock_client,
    )
    assert res.success is True
    assert res.generated_at is not None
    assert res.reporting_date == "2026-11-27"
    assert res.structured_report is not None
    assert res.structured_report["daily_summary"]["headline"] == "Solid coding session"
    assert res.structured_report["recommendations"][0]["priority"] == "High"


def test_structured_ai_parser_strips_markdown_and_handles_invalid_json() -> None:
    payload = _sample_payload()

    # 1. Code-fenced JSON with accidental ** and --- symbols
    fenced = (
        "```json\n"
        '{"daily_summary":{"headline":"**Great** Day ---","overall_observation":"Focused **90m**."},'
        '"recommendations":[{"title":"**Limit** Tabs","explanation":"Helps focus","action":"Close extra tabs","priority":"high"}]}\n'
        "```"
    )
    parsed = parse_structured_ai_response(fenced, payload)
    assert "**" not in parsed["daily_summary"]["headline"]
    assert "---" not in parsed["daily_summary"]["headline"]
    assert parsed["recommendations"][0]["priority"] == "High"
    assert parsed["productivity_metrics"]["productive_minutes"] == payload["productive_time_minutes"]

    # 2. Completely malformed non-JSON text -> safe fallback without crashing
    bad = parse_structured_ai_response("**Raw** --- non json response", payload)
    assert "**" not in bad["daily_summary"]["overall_observation"]
    assert bad["recommendations"] == []
