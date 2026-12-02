"""PDF perception: deterministic pdfplumber table/text first, LightOnOCR-3-4B fallback."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pdfplumber

from munim.perceive.image import OCR_MODEL
from munim.sie import SIEGateway


def perceive_pdf(sie: SIEGateway, pdf_path: Path | str) -> dict[str, Any]:
    """Extract text & tables from PDF using pdfplumber, falling back to LightOnOCR-3-4B for scanned pages."""
    path = Path(pdf_path)
    pages_text: list[str] = []
    tables: list[dict[str, Any]] = []
    segments: list[dict[str, Any]] = []
    used_ocr = False
    total_ms = 0.0

    with pdfplumber.open(path) as pdf:
        num_pages = len(pdf.pages)
        for p_idx, page in enumerate(pdf.pages, start=1):
            txt = (page.extract_text() or "").strip()
            page_tables = page.extract_tables() or []

            for t_idx, tbl in enumerate(page_tables):
                cleaned_rows = [
                    [(c or "").strip() for c in row]
                    for row in tbl
                    if row and any((c or "").strip() for c in row)
                ]
                if cleaned_rows:
                    tables.append(
                        {
                            "source_ref": f"pdf:p{p_idx}:table{t_idx + 1}",
                            "rows": cleaned_rows,
                        }
                    )

            if len(txt) >= 25:
                pages_text.append(txt)
                segments.append(
                    {
                        "source_ref": f"pdf:p{p_idx}:text",
                        "text": txt,
                        "confidence": 0.98,
                    }
                )
            else:
                # Scanned page fallback to SIE LightOnOCR-3-4B
                used_ocr = True
                pil_img = page.to_image(resolution=150).original
                buf = io.BytesIO()
                pil_img.save(buf, format="PNG")
                resp = sie.extract(OCR_MODEL, {"images": [buf.getvalue()]})
                total_ms += resp.get("latency_ms", 0.0)
                raw = resp.get("result", {})
                ocr_txt = "\n".join(
                    (e.get("text") or "").strip()
                    for e in (raw.get("entities", []) if isinstance(raw, dict) else [])
                    if isinstance(e, dict) and e.get("text")
                ).strip()
                pages_text.append(ocr_txt)
                segments.append(
                    {
                        "source_ref": f"pdf:p{p_idx}:ocr",
                        "text": ocr_txt,
                        "confidence": 0.85 if ocr_txt else 0.0,
                    }
                )

    full_text = "\n\n".join(t for t in pages_text if t).strip()
    confs = [s["confidence"] for s in segments]
    avg_conf = round(sum(confs) / len(confs), 3) if confs else 0.0

    return {
        "engine": "pdf+ocr" if used_ocr else "pdf",
        "model": OCR_MODEL if used_ocr else "pdfplumber",
        "pages": num_pages,
        "text": full_text,
        "tables": tables,
        "segments": segments,
        "avg_conf": avg_conf,
        "timing_ms": round(total_ms, 2),
    }
