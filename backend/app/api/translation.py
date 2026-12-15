"""Translation routes powered by IndicTrans2 for dynamic AI content."""

from __future__ import annotations

from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ai.groq_service import translate_structured_report_with_groq
from backend.app.api.deps import AuthenticatedContext, get_current_auth
from backend.app.services.translation_service import (
    INDICTRANS_LANG_CODES,
    translate_structured_report,
    translate_text,
)

router = APIRouter(prefix="/translation", tags=["Translation"])

SupportedLang = Literal["en", "te", "hi", "ta", "ml", "kn"]


class TranslateRequest(BaseModel):
    source_language: SupportedLang = "en"
    target_language: SupportedLang
    text: Optional[str] = Field(default=None, max_length=8000)
    structured_report: Optional[dict[str, Any]] = None


class TranslateResponse(BaseModel):
    source_language: str
    target_language: str
    indictrans_source_code: str
    indictrans_target_code: str
    translated_text: Optional[str] = None
    translated_structured_report: Optional[dict[str, Any]] = None
    translated: bool
    fallback_used: bool


@router.post("/translate", response_model=TranslateResponse)
def translate_dynamic_content(
    payload: TranslateRequest,
    auth: AuthenticatedContext = Depends(get_current_auth),
) -> TranslateResponse:
    """
    Translate dynamic text or a structured Groq AI report using IndicTrans2.

    Falls back gracefully to the original text if HF_TOKEN is not configured
    or the inference endpoint is temporarily unavailable.
    """
    if payload.text is None and payload.structured_report is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either 'text' or 'structured_report' to translate.",
        )

    src_code = INDICTRANS_LANG_CODES[payload.source_language]
    tgt_code = INDICTRANS_LANG_CODES[payload.target_language]

    if payload.structured_report is not None:
        tr_report, did_tr, used_fb = translate_structured_report(
            payload.structured_report,
            source_lang=payload.source_language,
            target_lang=payload.target_language,
        )
        if not did_tr and payload.source_language != payload.target_language:
            groq_tr = translate_structured_report_with_groq(
                payload.structured_report,
                target_lang=payload.target_language,
            )
            if groq_tr is not None:
                tr_report = groq_tr
                did_tr = True
                used_fb = False
        return TranslateResponse(
            source_language=payload.source_language,
            target_language=payload.target_language,
            indictrans_source_code=src_code,
            indictrans_target_code=tgt_code,
            translated_structured_report=tr_report,
            translated=did_tr,
            fallback_used=used_fb,
        )

    outcome = translate_text(
        payload.text or "",
        source_lang=payload.source_language,
        target_lang=payload.target_language,
    )
    return TranslateResponse(
        source_language=payload.source_language,
        target_language=payload.target_language,
        indictrans_source_code=src_code,
        indictrans_target_code=tgt_code,
        translated_text=outcome.text,
        translated=outcome.translated,
        fallback_used=outcome.fallback_used,
    )
