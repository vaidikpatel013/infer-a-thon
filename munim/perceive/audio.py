"""Audio perception via SIE openai/whisper-large-v3-turbo with P-2 read-back flagging."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from munim.normalize import extract_amounts_from_text, normalize_digits
from munim.sie import SIEGateway

ASR_MODEL = "openai/whisper-large-v3-turbo"
_DATE_RE = re.compile(
    r"\b(?:\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|kal|parso|aaj|सोमवार|मंगळवार|बुधवार|गुरुवार|शुक्रवार|शनिवार)\b",
    flags=re.IGNORECASE,
)


def _detect_lang(text: str, hint: str | None = None) -> str:
    if hint:
        return hint
    if re.search(r"[\u0900-\u097F]", text):
        # Simple Marathi vs Hindi marker check
        if any(w in text for w in ("आहे", "का", "केव्हा", "मिळेल", "पाठवला", "रुपये", "हजार")):
            return "mr"
        return "hi"
    lower = text.lower()
    if any(w in lower for w in ("ahe", "kadhi", "milel", "pathvala", "saheb")):
        return "mr"
    if any(w in lower for w in ("hai", "kab", "bhej", "hazaar", "wala", "dena")):
        return "hi"
    return "en"


def perceive_audio(
    sie: SIEGateway,
    audio_path: Path | str,
    *,
    lang_hint: str | None = None,
    transcript_override: str | None = None,
) -> dict[str, Any]:
    """Transcribe audio via Whisper on SIE and flag spoken amounts/dates for P-2 read-back."""
    path = Path(audio_path)
    audio_bytes = path.read_bytes()

    if transcript_override is not None:
        text = transcript_override
        segments: list[dict[str, Any]] = [{"start": 0.0, "end": 3.0, "text": text}]
        avg_conf = 0.85
        latency_ms = 0.0
    else:
        resp = sie.extract(ASR_MODEL, {"audio": audio_bytes})
        latency_ms = resp.get("latency_ms", 0.0)
        raw = resp.get("result", {})
        data = raw.get("data", raw) if isinstance(raw, dict) else {}
        text = (data.get("text") or "").strip()
        segments = data.get("segments") or data.get("chunks") or []
        confs = [
            float(s["confidence"])
            for s in segments
            if isinstance(s, dict) and s.get("confidence") is not None
        ]
        avg_conf = round(sum(confs) / len(confs), 3) if confs else (0.78 if text else 0.0)

    lang = _detect_lang(text, lang_hint)
    norm_text = normalize_digits(text)
    spoken_amounts = extract_amounts_from_text(norm_text)
    spoken_dates = _DATE_RE.findall(norm_text)

    readback_required: list[dict[str, Any]] = []
    for amt in spoken_amounts:
        readback_required.append(
            {
                "kind": "amount",
                "raw": amt["raw"],
                "normalised": amt["normalised"],
                "source_ref": "audio:0.0-end",
                "confirmed": False,
            }
        )
    for dt in spoken_dates:
        readback_required.append(
            {
                "kind": "date",
                "raw": dt,
                "normalised": dt,
                "source_ref": "audio:0.0-end",
                "confirmed": False,
            }
        )

    low_confidence = avg_conf < 0.45 or not text
    return {
        "engine": "asr",
        "model": ASR_MODEL,
        "text": text,
        "normalised_text": norm_text,
        "lang": lang,
        "segments": segments,
        "avg_conf": avg_conf,
        "low_confidence": low_confidence,
        "readback_required": readback_required,
        "timing_ms": latency_ms,
    }
