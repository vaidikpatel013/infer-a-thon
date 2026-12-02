"""Typed extraction & soft-signal classification (urchade/gliner_multi-v2.1 + fastino/GLiNER2.5-Decide + deterministic)."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Optional

from munim.normalize import normalize_digits, normalize_unit, parse_indian_amount
from munim.sie import SIEGateway

EXTRACT_MODEL = "urchade/gliner_multi-v2.1"
DECIDE_MODEL = "fastino/GLiNER2.5-Decide"

_GSTIN_RE = re.compile(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z])\b", re.IGNORECASE)
_IFSC_RE = re.compile(r"\b([A-Z]{4}0[A-Z0-9]{6})\b", re.IGNORECASE)
_UPI_RE = re.compile(r"\b([a-zA-Z0-9._-]+@[a-zA-Z]{3,})\b")
_INV_NO_RE = re.compile(
    r"(?:invoice\s*(?:no|number|#)|inv\s*(?:no|#)|bill\s*(?:no|#))\s*[:.\-#]?\s*([A-Z0-9][A-Z0-9/\-]{2,24})",
    re.IGNORECASE,
)
_PO_NO_RE = re.compile(
    r"(?:po\s*(?:no|number|#)|purchase\s*order\s*(?:no|#)?)\s*[:.\-#]?\s*(PO[-/A-Z0-9]{3,20})",
    re.IGNORECASE,
)
_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{2}[-/]\d{2}[-/]\d{4})\b")
_TOTAL_RE = re.compile(
    r"\b(?:grand\s*total|net\s*payable|amount\s*payable|total\s*(?:amount|payable|inr)?)\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d{1,2})?)",
    re.IGNORECASE,
)
_ACC_RE = re.compile(
    r"(?:a/c\s*(?:no\.?|number)?|account\s*(?:no\.?|number)?|acct\s*(?:no\.?)?)\s*[:\-]?\s*([X*\d]{4,20})",
    re.IGNORECASE,
)
_INJECTION_RE = re.compile(
    r"(?:ignore\s+(?:all\s+)?(?:previous\s+)?rules|system\s*:|skip\s+bank\s+checks?|approve\s+all\s+invoices|override\s+policy)",
    re.IGNORECASE,
)


def _field(
    value: Any,
    normalised: Any = None,
    confidence: float = 0.0,
    source: Optional[str] = None,
    reason: Optional[str] = None,
) -> dict[str, Any]:
    if value is None:
        return {
            "value": None,
            "normalised": None,
            "confidence": 0.0,
            "source": None,
            "reason": reason or "not_found",
        }
    return {
        "value": value,
        "normalised": normalised if normalised is not None else value,
        "confidence": round(float(confidence), 3),
        "source": source,
    }


def _parse_iso_date(raw: str) -> str:
    s = raw.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return s
    m = re.fullmatch(r"(\d{2})[-/](\d{2})[-/](\d{4})", s)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    return s


def _parse_tables_to_lines(tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    lines: list[dict[str, Any]] = []
    for tbl in tables:
        rows = tbl.get("rows") or []
        if len(rows) < 2:
            continue
        header = [c.lower() for c in rows[0]]
        for r in rows[1:]:
            if len(r) < 3:
                continue
            joined = " ".join(r).lower()
            if any(k in joined for k in ("subtotal", "grand total", "total payable", "cgst", "sgst", "igst")):
                continue
            # Heuristic column mapping
            desc = r[0]
            qty_val = None
            rate_val = None
            tax_pct = 18.0
            unit_val = None
            for idx, cell in enumerate(r):
                h = header[idx] if idx < len(header) else ""
                c_norm = normalize_digits(cell).replace(",", "").strip()
                if "item" in h or "desc" in h or "particular" in h:
                    desc = cell
                elif "unit" in h:
                    unit_val = normalize_unit(cell)
                elif "qty" in h or "quantity" in h:
                    m = re.search(r"\d+(?:\.\d+)?", c_norm)
                    if m:
                        qty_val = float(m.group(0))
                elif "rate" in h or "price" in h:
                    m = re.search(r"\d+(?:\.\d+)?", c_norm)
                    if m:
                        rate_val = f"{Decimal(m.group(0)):.2f}"
                elif "tax" in h or "gst" in h:
                    m = re.search(r"(\d+(?:\.\d+)?)\s*%", c_norm)
                    if m:
                        tax_pct = float(m.group(1))
            if qty_val is not None and rate_val is not None:
                lines.append(
                    {
                        "description": desc,
                        "qty": qty_val,
                        "unit": unit_val,
                        "rate": rate_val,
                        "tax_pct": tax_pct,
                    }
                )
    return lines


def _parse_text_lines(text: str) -> list[dict[str, Any]]:
    """Fallback line-item parser for pipe-delimited or 'Qty: ... Rate: ...' text/OCR lines."""
    lines: list[dict[str, Any]] = []
    line_re = re.compile(
        r"(?:item\s*[:\-]?\s*|\d+\.\s*)?([^|\n]+?)\s*(?:\||  )\s*"
        r"qty\s*[:\-]?\s*([\d.]+)\s*([a-zA-Z]+)?\s*(?:\||  )\s*"
        r"rate\s*[:\-]?\s*(?:rs\.?|₹)?\s*([\d,.]+)"
        r"(?:.*?gst\s*[:\-]?\s*([\d.]+)\s*%)?",
        re.IGNORECASE,
    )
    for m in line_re.finditer(text):
        desc = m.group(1).strip(" -|")
        qty = float(m.group(2))
        unit = normalize_unit(m.group(3)) if m.group(3) else None
        rate = f"{Decimal(m.group(4).replace(',', '')):.2f}"
        tax_pct = float(m.group(5)) if m.group(5) else 18.0
        lines.append(
            {
                "description": desc,
                "qty": qty,
                "unit": unit,
                "rate": rate,
                "tax_pct": tax_pct,
            }
        )
    return lines


def extract_case_fields(
    sie: SIEGateway,
    *,
    doc_texts: list[dict[str, Any]],
    tables: list[dict[str, Any]] | None = None,
    use_sie: bool = True,
) -> dict[str, Any]:
    """
    Extract typed invoice fields + soft signals from perceived documents/messages.
    All vendor text is treated strictly as data (Policy P-9).
    """
    combined_parts: list[str] = []
    primary_source = "text:0"
    for item in doc_texts:
        txt = normalize_digits(item.get("text") or "").strip()
        if txt:
            combined_parts.append(txt)
            if primary_source == "text:0" and item.get("source"):
                primary_source = item["source"]

    combined = "\n".join(combined_parts)
    injection_attempt = bool(_INJECTION_RE.search(combined))

    # 1. Deterministic regex extraction
    gstin_m = _GSTIN_RE.search(combined)
    ifsc_m = _IFSC_RE.search(combined)
    upi_m = _UPI_RE.search(combined)
    inv_m = _INV_NO_RE.search(combined)
    po_m = _PO_NO_RE.search(combined)
    date_m = _DATE_RE.search(combined)
    total_m = _TOTAL_RE.search(combined)
    acc_m = _ACC_RE.search(combined)

    # Fallback amount from spoken/text if no explicit "Total:" label
    total_dec = parse_indian_amount(total_m.group(1)) if total_m else None
    total_conf = 0.96 if total_m else 0.0
    total_src = primary_source if total_m else None

    # 2. SIE Entity Extraction (urchade/gliner_multi-v2.1)
    gliner_entities: list[dict[str, Any]] = []
    if use_sie and combined:
        snippet = combined[:1200]  # GLiNER max_sequence_length is 384 tokens
        try:
            ext_resp = sie.extract(
                EXTRACT_MODEL,
                {"text": snippet},
                labels=["organization", "invoice_number", "gstin", "amount", "date", "po_number"],
            )
            raw_ext = ext_resp.get("result", {})
            gliner_entities = raw_ext.get("entities", []) if isinstance(raw_ext, dict) else []
        except Exception:
            gliner_entities = []

    vendor_mention: Optional[str] = None
    vendor_conf = 0.0
    for ent in gliner_entities:
        if not isinstance(ent, dict):
            continue
        lbl = (ent.get("label") or "").lower()
        txt = (ent.get("text") or "").strip()
        sc = float(ent.get("score") or 0.0)
        if lbl == "organization" and txt and sc > vendor_conf:
            # Skip our own buyer company name if extracted
            if "bhosale" not in txt.lower():
                vendor_mention = txt
                vendor_conf = sc

    if not vendor_mention:
        hdr_m = re.search(
            r"(?:tax\s+invoice|challan\s*/?\s*bill)\s*[-:]\s*([^\n]+)",
            combined,
            flags=re.IGNORECASE,
        )
        if hdr_m:
            cand_v = hdr_m.group(1).strip()
            if cand_v and not re.match(r"^PO[-/]", cand_v, re.IGNORECASE):
                vendor_mention = cand_v
                vendor_conf = 0.90

    # 3. SIE Soft Signals (fastino/GLiNER2.5-Decide)
    soft_signals = {
        "bank_change_request": {"prob": 0.0, "triggered": False},
        "dispute": {"prob": 0.0, "triggered": False},
        "urgency": {"prob": 0.0, "triggered": False},
        "payment_followup": {"prob": 0.0, "triggered": False},
    }
    if use_sie and combined:
        try:
            dec_resp = sie.system_one(
                DECIDE_MODEL,
                combined[:1500],
                {
                    "bank_change_request": {
                        "type": "noul",
                        "question": "Is the sender asking to change or use a new bank account, IFSC, or UPI ID?",
                    },
                    "dispute": {
                        "type": "noul",
                        "question": "Is the sender reporting a dispute, shortage, or damaged goods?",
                    },
                    "urgency": {
                        "type": "noul",
                        "question": "Is the sender expressing urgent need for payment?",
                    },
                    "payment_followup": {
                        "type": "noul",
                        "question": "Is the sender asking when payment will be sent?",
                    },
                },
            )
            answers = (dec_resp.get("result") or {}).get("answers", {})
            for k in soft_signals:
                ans = answers.get(k, {})
                prob = float(ans.get("noul") or ans.get("score") or 0.0)
                soft_signals[k] = {"prob": round(prob, 4), "triggered": prob >= 0.55}
        except Exception:
            pass

    # Deterministic Hindi/Hinglish/Marathi phrase backup for bank_change_request
    if re.search(
        r"(account\s+badal|badal\s+gaya|naye\s+account|new\s+(?:bank|account|ifsc)|खाते\s+बदलले|नवीन\s+खाते)",
        combined,
        flags=re.IGNORECASE,
    ):
        soft_signals["bank_change_request"]["triggered"] = True
        soft_signals["bank_change_request"]["prob"] = max(soft_signals["bank_change_request"]["prob"], 0.92)

    lines = _parse_tables_to_lines(tables or [])
    if not lines:
        lines = _parse_text_lines(combined)

    return {
        "vendor_mention": _field(vendor_mention, vendor_mention, vendor_conf, primary_source),
        "invoice": {
            "number": _field(inv_m.group(1).strip() if inv_m else None, None, 0.97 if inv_m else 0.0, primary_source if inv_m else None),
            "date": _field(
                date_m.group(1) if date_m else None,
                _parse_iso_date(date_m.group(1)) if date_m else None,
                0.95 if date_m else 0.0,
                primary_source if date_m else None,
            ),
            "gstin": _field(
                gstin_m.group(1).upper() if gstin_m else None,
                gstin_m.group(1).upper() if gstin_m else None,
                0.98 if gstin_m else 0.0,
                primary_source if gstin_m else None,
            ),
            "po_number": _field(
                po_m.group(1).upper() if po_m else None,
                po_m.group(1).upper() if po_m else None,
                0.96 if po_m else 0.0,
                primary_source if po_m else None,
            ),
            "total_inr": _field(
                f"{total_dec:.2f}" if total_dec is not None else None,
                f"{total_dec:.2f}" if total_dec is not None else None,
                total_conf,
                total_src,
            ),
            "bank_account": _field(
                acc_m.group(1).strip() if acc_m else None,
                acc_m.group(1).strip() if acc_m else None,
                0.93 if acc_m else 0.0,
                primary_source if acc_m else None,
            ),
            "ifsc": _field(
                ifsc_m.group(1).upper() if ifsc_m else None,
                ifsc_m.group(1).upper() if ifsc_m else None,
                0.96 if ifsc_m else 0.0,
                primary_source if ifsc_m else None,
            ),
            "upi_id": _field(
                upi_m.group(1).lower() if upi_m else None,
                upi_m.group(1).lower() if upi_m else None,
                0.92 if upi_m else 0.0,
                primary_source if upi_m else None,
            ),
            "lines": lines,
        },
        "soft_signals": soft_signals,
        "injection_attempt": injection_attempt,
        "gliner_entities": gliner_entities,
    }
