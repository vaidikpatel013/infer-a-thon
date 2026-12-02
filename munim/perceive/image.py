"""Image OCR perception via SIE lightonai/LightOnOCR-3-4B with region provenance."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from munim.sie import SIEGateway

OCR_MODEL = "lightonai/LightOnOCR-3-4B"


def perceive_image(
    sie: SIEGateway,
    image_path: Path | str,
    *,
    is_blurry_hint: bool = False,
) -> dict[str, Any]:
    """Run LightOnOCR-3-4B on an image and return markdown + region provenance."""
    path = Path(image_path)
    img_bytes = path.read_bytes()

    resp = sie.extract(OCR_MODEL, {"images": [img_bytes]})
    latency_ms = resp.get("latency_ms", 0.0)
    raw = resp.get("result", {})

    entities = raw.get("entities", []) if isinstance(raw, dict) else []
    segments: list[dict[str, Any]] = []
    texts: list[str] = []
    scores: list[float] = []

    for idx, ent in enumerate(entities):
        if not isinstance(ent, dict):
            continue
        txt = (ent.get("text") or "").strip()
        if txt:
            texts.append(txt)
        sc = float(ent.get("score") if ent.get("score") is not None else 0.88)
        scores.append(sc)
        segments.append(
            {
                "region_id": f"img:box{idx}",
                "text": txt,
                "bbox": ent.get("bbox") or ent.get("box"),
                "confidence": round(sc, 3),
            }
        )

    if not texts and isinstance(raw, dict):
        fallback_txt = (raw.get("text") or raw.get("markdown") or "").strip()
        if fallback_txt:
            texts.append(fallback_txt)
            segments.append({"region_id": "img:box0", "text": fallback_txt, "bbox": None, "confidence": 0.85})
            scores.append(0.85)

    markdown = "\n".join(texts).strip()
    avg_conf = round(sum(scores) / len(scores), 3) if scores else 0.0
    if is_blurry_hint:
        avg_conf = min(avg_conf, 0.35)

    return {
        "engine": "ocr",
        "model": OCR_MODEL,
        "text": markdown,
        "segments": segments,
        "avg_conf": avg_conf,
        "low_confidence": avg_conf < 0.50 or len(markdown) < 10,
        "timing_ms": latency_ms,
    }
