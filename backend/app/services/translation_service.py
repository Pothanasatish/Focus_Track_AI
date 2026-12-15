"""
IndicTrans2 dynamic translation service for FocusTrack AI.

Uses Hugging Face's IndicTrans2 model (ai4bharat/indictrans2-en-indic-dist-200M)
via the Hugging Face Inference API (configured via HF_TOKEN) to translate
dynamic Groq AI insights and reports into Telugu, Hindi, Tamil, Malayalam,
and Kannada, while caching translations and preserving numbers, percentages,
dates, durations, and application identifiers.
"""

from __future__ import annotations

import logging
import os
import re
import threading
from dataclasses import dataclass
from typing import Any, Callable, Optional

import httpx

logger = logging.getLogger(__name__)

# Official FLORES-200 / IndicTrans2 language tags for the 6 supported languages
INDICTRANS_LANG_CODES: dict[str, str] = {
    "en": "eng_Latn",
    "te": "tel_Telu",
    "hi": "hin_Deva",
    "ta": "tam_Taml",
    "ml": "mal_Mlym",
    "kn": "kan_Knda",
}

DEFAULT_INDICTRANS_MODEL = "ai4bharat/indictrans2-en-indic-dist-200M"

# Protects dates, durations, percentages, numbers, and common app/domain tokens
_PROTECTED_PATTERN = re.compile(
    r"(\b\d{4}-\d{2}-\d{2}\b"
    r"|\b\d+(?:\.\d+)?%"
    r"|\b\d+[hms]\b"
    r"|\b[a-z0-9.-]+\.(?:com|org|net|io|edu|gov|exe)\b"
    r"|\b(?:VS Code|FocusTrack AI|Groq|Chrome|PyCharm|YouTube)\b"
    r"|\b\d+(?:\.\d+)?\b)"
)

_CACHE_LOCK = threading.Lock()
_TRANSLATION_CACHE: dict[tuple[str, str, str], str] = {}
_MAX_CACHE_SIZE = 1000


@dataclass(frozen=True)
class TranslationOutcome:
    """Result of translating a text string."""

    text: str
    translated: bool
    fallback_used: bool
    cached: bool = False


def clear_translation_cache() -> None:
    """Clear the in-memory translation cache (used in tests)."""
    with _CACHE_LOCK:
        _TRANSLATION_CACHE.clear()


def _mask_protected_tokens(text: str) -> tuple[str, list[str]]:
    tokens: list[str] = []

    def _repl(match: re.Match[str]) -> str:
        idx = len(tokens)
        tokens.append(match.group(0))
        return f"__FT{idx}__"

    masked = _PROTECTED_PATTERN.sub(_repl, text)
    return masked, tokens


def _unmask_protected_tokens(text: str, tokens: list[str]) -> str:
    restored = text
    for idx, original in enumerate(tokens):
        restored = restored.replace(f"__FT{idx}__", original)
    return restored


def translate_text(
    text: str,
    source_lang: str,
    target_lang: str,
    hf_token: Optional[str] = None,
    model_id: Optional[str] = None,
    http_post: Callable[..., Any] = httpx.post,
) -> TranslationOutcome:
    """
    Translate a single string from `source_lang` to `target_lang` via IndicTrans2.

    Falls back gracefully to the original text if `target_lang == source_lang`,
    `HF_TOKEN` is missing, or the Hugging Face endpoint is unreachable.
    """
    if not text or not text.strip():
        return TranslationOutcome(text=text, translated=False, fallback_used=False)

    if source_lang not in INDICTRANS_LANG_CODES or target_lang not in INDICTRANS_LANG_CODES:
        raise ValueError(f"Unsupported language code: {source_lang} -> {target_lang}")

    if source_lang == target_lang:
        return TranslationOutcome(text=text, translated=False, fallback_used=False)

    cache_key = (source_lang, target_lang, text)
    with _CACHE_LOCK:
        if cache_key in _TRANSLATION_CACHE:
            return TranslationOutcome(
                text=_TRANSLATION_CACHE[cache_key],
                translated=True,
                fallback_used=False,
                cached=True,
            )

    resolved_token = (
        hf_token if hf_token is not None else os.getenv("HF_TOKEN", "")
    ).strip()
    if not resolved_token or resolved_token == "your_huggingface_token_here":
        return TranslationOutcome(text=text, translated=False, fallback_used=True)

    resolved_model = (
        model_id or os.getenv("HF_INDICTRANS_MODEL", DEFAULT_INDICTRANS_MODEL)
    ).strip()
    endpoint = os.getenv(
        "HF_INDICTRANS_URL",
        f"https://router.huggingface.co/hf-inference/models/{resolved_model}",
    ).strip()

    masked_text, tokens = _mask_protected_tokens(text)
    payload = {
        "inputs": masked_text,
        "parameters": {
            "src_lang": INDICTRANS_LANG_CODES[source_lang],
            "tgt_lang": INDICTRANS_LANG_CODES[target_lang],
        },
    }

    try:
        resp = http_post(
            endpoint,
            headers={
                "Authorization": f"Bearer {resolved_token}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=15.0,
        )
        if resp.status_code != 200:
            logger.warning(
                "IndicTrans2 inference returned HTTP %s; falling back to source text.",
                resp.status_code,
            )
            return TranslationOutcome(text=text, translated=False, fallback_used=True)

        data = resp.json()
        raw_translated = ""
        if isinstance(data, list) and data and isinstance(data[0], dict):
            raw_translated = str(
                data[0].get("translation_text") or data[0].get("generated_text") or ""
            ).strip()
        elif isinstance(data, dict):
            raw_translated = str(
                data.get("translation_text") or data.get("generated_text") or ""
            ).strip()

        if not raw_translated:
            return TranslationOutcome(text=text, translated=False, fallback_used=True)

        final_text = _unmask_protected_tokens(raw_translated, tokens)
        with _CACHE_LOCK:
            if len(_TRANSLATION_CACHE) >= _MAX_CACHE_SIZE:
                _TRANSLATION_CACHE.clear()
            _TRANSLATION_CACHE[cache_key] = final_text

        return TranslationOutcome(
            text=final_text,
            translated=True,
            fallback_used=False,
            cached=False,
        )
    except Exception as exc:
        logger.warning("IndicTrans2 translation error (%s); using fallback.", type(exc).__name__)
        return TranslationOutcome(text=text, translated=False, fallback_used=True)


def translate_structured_report(
    report: dict[str, Any],
    source_lang: str,
    target_lang: str,
    hf_token: Optional[str] = None,
    http_post: Callable[..., Any] = httpx.post,
) -> tuple[dict[str, Any], bool, bool]:
    """
    Translate descriptive fields of a structured Groq AI report while keeping
    all numeric `productivity_metrics`, priority enums, and dates untouched.

    Returns:
        (translated_report, any_translated, fallback_used)
    """
    if source_lang == target_lang:
        return report, False, False

    any_translated = False
    any_fallback = False

    def _tr(val: Any) -> str:
        nonlocal any_translated, any_fallback
        if not isinstance(val, str) or not val.strip():
            return str(val or "")
        out = translate_text(
            val,
            source_lang=source_lang,
            target_lang=target_lang,
            hf_token=hf_token,
            http_post=http_post,
        )
        if out.translated:
            any_translated = True
        if out.fallback_used:
            any_fallback = True
        return out.text

    cloned: dict[str, Any] = {
        "daily_summary": {
            "headline": _tr((report.get("daily_summary") or {}).get("headline", "")),
            "overall_observation": _tr(
                (report.get("daily_summary") or {}).get("overall_observation", "")
            ),
        },
        "productivity_metrics": dict(report.get("productivity_metrics") or {}),
        "behavior_observations": [
            {"title": _tr(item.get("title", "")), "detail": _tr(item.get("detail", ""))}
            for item in (report.get("behavior_observations") or [])
            if isinstance(item, dict)
        ],
        "strengths": [
            {"title": _tr(item.get("title", "")), "detail": _tr(item.get("detail", ""))}
            for item in (report.get("strengths") or [])
            if isinstance(item, dict)
        ],
        "areas_to_improve": [
            {"title": _tr(item.get("title", "")), "detail": _tr(item.get("detail", ""))}
            for item in (report.get("areas_to_improve") or [])
            if isinstance(item, dict)
        ],
        "recommendations": [
            {
                "title": _tr(rec.get("title", "")),
                "explanation": _tr(rec.get("explanation", "")),
                "action": _tr(rec.get("action", "")),
                "priority": rec.get("priority", "Medium"),
            }
            for rec in (report.get("recommendations") or [])
            if isinstance(rec, dict)
        ],
        "tomorrow_focus_plan": [
            {"label": _tr(step.get("label", "")), "task": _tr(step.get("task", ""))}
            for step in (report.get("tomorrow_focus_plan") or [])
            if isinstance(step, dict)
        ],
    }

    return cloned, any_translated, any_fallback
