"""
Automated tests for IndicTrans2 dynamic translation service and /translation/translate API.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.services.translation_service import (
    clear_translation_cache,
    translate_structured_report,
    translate_text,
)


@pytest.fixture(autouse=True)
def _reset_cache():
    clear_translation_cache()
    yield
    clear_translation_cache()


@pytest.fixture()
def client(tmp_path: Path):
    app = create_app(db_path=str(tmp_path / "m2_tr.db"), start_receiver=False)
    with TestClient(app) as tc:
        yield tc


def test_indictrans2_protects_numbers_and_caches_translations() -> None:
    calls = 0

    def _mock_post(url, headers=None, json=None, timeout=None):
        nonlocal calls
        calls += 1
        assert json["parameters"]["src_lang"] == "eng_Latn"
        assert json["parameters"]["tgt_lang"] == "tel_Telu"
        masked = json["inputs"]
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = [{"translation_text": f"తెలుగు {masked}"}]
        return resp

    out1 = translate_text(
        "Focus score is 85% in VS Code on 2026-12-06.",
        source_lang="en",
        target_lang="te",
        hf_token="hf_test_token",
        http_post=_mock_post,
    )
    assert out1.translated is True
    assert out1.fallback_used is False
    assert "85%" in out1.text
    assert "VS Code" in out1.text
    assert "2026-12-06" in out1.text
    assert calls == 1

    # Second identical call hits cache
    out2 = translate_text(
        "Focus score is 85% in VS Code on 2026-12-06.",
        source_lang="en",
        target_lang="te",
        hf_token="hf_test_token",
        http_post=_mock_post,
    )
    assert out2.cached is True
    assert calls == 1


def test_indictrans2_graceful_fallback_without_token() -> None:
    out = translate_text("Keep up the good work.", "en", "hi", hf_token="")
    assert out.translated is False
    assert out.fallback_used is True
    assert out.text == "Keep up the good work."


def test_structured_report_translation_preserves_metrics() -> None:
    sample_report = {
        "daily_summary": {"headline": "Great focus", "overall_observation": "You focused 60m."},
        "productivity_metrics": {"productive_minutes": 60, "idle_minutes": 5},
        "behavior_observations": [{"title": "Top App", "detail": "VS Code"}],
        "strengths": [{"title": "Consistency", "detail": "Steady work"}],
        "areas_to_improve": [],
        "recommendations": [
            {"title": "Take breaks", "explanation": "Helps focus", "action": "5m break", "priority": "High"}
        ],
        "tomorrow_focus_plan": [{"label": "Goal", "task": "90m coding"}],
    }

    def _mock_post(url, headers=None, json=None, timeout=None):
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = [{"translation_text": f"[HI] {json['inputs']}"}]
        return resp

    tr_rep, did_tr, used_fb = translate_structured_report(
        sample_report, "en", "hi", hf_token="hf_test", http_post=_mock_post
    )
    assert did_tr is True
    assert used_fb is False
    assert tr_rep["productivity_metrics"]["productive_minutes"] == 60
    assert tr_rep["recommendations"][0]["priority"] == "High"
    assert tr_rep["daily_summary"]["headline"].startswith("[HI]")


def test_translation_endpoint_validation_and_user_language_persistence(client: TestClient) -> None:
    client.post(
        "/auth/register",
        json={"email": "lang@example.com", "full_name": "Lang User", "password": "Password123!"},
    )
    login = client.post(
        "/auth/login",
        json={"email": "lang@example.com", "password": "Password123!"},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Default language is 'en'
    me = client.get("/users/me", headers=headers).json()
    assert me["preferences"]["language"] == "en"

    # Persist 'te'
    upd = client.patch("/users/me", headers=headers, json={"language": "te"}).json()
    assert upd["preferences"]["language"] == "te"

    # Unsupported language rejected with 422
    bad = client.post(
        "/translation/translate",
        headers=headers,
        json={"source_language": "en", "target_language": "xx", "text": "Hello"},
    )
    assert bad.status_code == 422

    # Valid call without HF_TOKEN falls back gracefully to English with 200
    ok = client.post(
        "/translation/translate",
        headers=headers,
        json={"source_language": "en", "target_language": "te", "text": "Hello world"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["indictrans_target_code"] == "tel_Telu"
    assert body["translated_text"] == "Hello world"
    assert body["fallback_used"] is True


def test_groq_generates_and_translates_in_selected_language() -> None:
    import json
    from ai.groq_service import generate_productivity_report, translate_structured_report_with_groq

    captured_messages = []

    class _FakeCompletions:
        def create(self, model=None, messages=None, max_tokens=None, temperature=None):
            captured_messages.append(messages)
            msg = MagicMock()
            msg.content = json.dumps(
                {
                    "daily_summary": {
                        "headline": "తెలుగు సారాంశం",
                        "overall_observation": "మీరు 60 నిమిషాలు పనిచేశారు.",
                    },
                    "behavior_observations": [{"title": "VS Code", "detail": "60m"}],
                    "strengths": [{"title": "ఫోకస్", "detail": "మంచి ఏకాగ్రత"}],
                    "areas_to_improve": [],
                    "recommendations": [
                        {
                            "title": "విరామం",
                            "explanation": "సహాయం చేస్తుంది",
                            "action": "5m విరామం తీసుకోండి",
                            "priority": "High",
                        }
                    ],
                    "tomorrow_focus_plan": [{"label": "లక్ష్యం", "task": "90m కోడింగ్"}],
                },
                ensure_ascii=False,
            )
            choice = MagicMock()
            choice.message = msg
            resp = MagicMock()
            resp.choices = [choice]
            return resp

    class _FakeClient:
        def __init__(self, api_key=None, timeout=None):
            self.chat = MagicMock()
            self.chat.completions = _FakeCompletions()

    res = generate_productivity_report(
        payload={"date": "2026-12-07", "productive_time_minutes": 60},
        user_consent=True,
        api_key="test-key",
        client_factory=_FakeClient,
        language="te",
    )
    assert res.success is True
    assert "Telugu" in captured_messages[0][0]["content"]
    assert res.structured_report["daily_summary"]["headline"] == "తెలుగు సారాంశం"

    translated = translate_structured_report_with_groq(
        report={
            "daily_summary": {"headline": "Great focus", "overall_observation": "60m"},
            "productivity_metrics": {"productive_minutes": 60},
            "behavior_observations": [],
            "strengths": [],
            "areas_to_improve": [],
            "recommendations": [],
            "tomorrow_focus_plan": [],
        },
        target_lang="te",
        api_key="test-key",
        client_factory=_FakeClient,
    )
    assert translated is not None
    assert translated["productivity_metrics"]["productive_minutes"] == 60
    assert translated["daily_summary"]["headline"] == "తెలుగు సారాంశం"


def test_truncated_indic_json_is_repaired_without_exposing_raw_json() -> None:
    from ai.groq_service import parse_structured_ai_response

    truncated = (
        '{ "daily_summary": { "headline": "సమగ్రంగా 115.2 నిమిషాలు", '
        '"overall_observation": "ఈ రోజు మొత్తం 115.2 నిమిషాలు." }, '
        '"behavior_observations": [ { "title": "Google Chrome", "detail": "111.2 నిమిషాలు" } ], '
        '"strengths": [ { "title": "Positive Habit", "detail":'
    )
    parsed = parse_structured_ai_response(truncated, {"date": "2026-12-07", "productive_time_minutes": 9})
    assert parsed["daily_summary"]["headline"] == "సమగ్రంగా 115.2 నిమిషాలు"
    assert not parsed["daily_summary"]["overall_observation"].lstrip().startswith("{")
    assert len(parsed["behavior_observations"]) == 1
    assert parsed["behavior_observations"][0]["title"] == "Google Chrome"
