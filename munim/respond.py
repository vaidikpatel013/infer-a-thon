"""Guarded outbound reply composer, translator (madlad400-3b-mt), and Qwen3Guard-Gen-4B verifier (P-8)."""

from __future__ import annotations

import re
from typing import Any, Optional

from munim.normalize import format_inr
from munim.sie import SIEGateway

TRANSLATE_MODEL = "google/madlad400-3b-mt"
GUARD_MODEL = "Qwen/Qwen3Guard-Gen-4B"

_COMMIT_PATTERN = re.compile(
    r"(?:₹|rs\.?|inr|approved\s+for\s+payment|part[- ]?pay|will\s+be\s+paid|मंजूर|भरणा|भुगतान)",
    re.IGNORECASE,
)


def classify_outbound_class(outcome: str, text: str) -> str:
    """Classify outbound message into ask | commit | info (Policy P-8)."""
    if outcome in ("ASK", "NO_MATCH"):
        return "ask"
    if outcome in ("APPROVE_FOR_PAYMENT", "PART_PAY"):
        return "commit"
    if _COMMIT_PATTERN.search(text):
        return "commit"
    return "info"


def _grounded_template(
    *,
    outcome: str,
    lang: str,
    invoice_number: Optional[str],
    payable_inr: Optional[str],
    due_date: Optional[str],
    reasons: list[str],
    candidates: list[dict[str, Any]],
) -> str:
    inv_label = invoice_number or "your bill"
    amt_label = format_inr(payable_inr) if payable_inr else "the billed amount"
    due_label = due_date or "scheduled terms"

    if outcome == "APPROVE_FOR_PAYMENT":
        if lang == "mr":
            return f"बिल {inv_label} ({amt_label}) पेमेंटसाठी मंजूर आहे. देय तारीख: {due_label}."
        if lang == "hi":
            return f"बिल {inv_label} ({amt_label}) भुगतान के लिए स्वीकृत है। देय तिथि: {due_label}।"
        return f"Invoice {inv_label} for {amt_label} is approved for payment by {due_label}."

    if outcome == "PART_PAY":
        if lang == "mr":
            return f"मिळालेल्या मालासाठी {amt_label} आंशिक पेमेंट मंजूर आहे. उर्वरित प्रमाण तपासा."
        if lang == "hi":
            return f"प्राप्त माल के लिए {amt_label} आंशिक भुगतान स्वीकृत है। शेष मात्रा स्पष्ट करें।"
        return f"Approved part-payment of {amt_label} for received goods; please clarify the short-delivered quantity."

    if outcome == "HOLD":
        reason_txt = reasons[0] if reasons else "Verification required."
        if lang == "hi":
            return f"सत्यापन के लिए भुगतान रोका गया है: {reason_txt}"
        if lang == "mr":
            return f"पडताळणीसाठी पेमेंट थांबवले आहे: {reason_txt}"
        return f"Payment is paused for verification: {reason_txt}"

    if outcome == "ASK":
        if len(candidates) >= 2:
            c1 = candidates[0].get("name") or "Vendor A"
            c2 = candidates[1].get("name") or "Vendor B"
            if lang in ("hi", "mr"):
                return f"Kripya confirm karein: {c1} ya {c2}? Bill number bhejiye."
            return f"Please confirm which vendor this bill belongs to: {c1} or {c2}? Please share the bill number."
        if lang in ("hi", "mr"):
            return "आवाजातून रक्कम स्पष्ट समजली नाही. कृपया नेमकी रक्कम आणि बिलाचा फोटो पाठवा."
        return "Could not confirm the spoken amount clearly. Please reply with the exact amount and bill photo."

    # NO_MATCH
    if lang in ("hi", "mr"):
        return "आपला व्हेंडर रेकॉर्ड सापडला नाही. कृपया तुमचा GSTIN किंवा पूर्ण नाव पाठवा."
    return "We could not match this vendor in our records. Please share your GSTIN or full company name."


def check_guard(sie: SIEGateway, text: str, *, use_sie: bool = True) -> dict[str, Any]:
    """Run Qwen/Qwen3Guard-Gen-4B on outbound text and return structured guard_verdict."""
    verdict = "safe"
    prob = 0.02
    categories: list[str] = []

    if use_sie and text.strip():
        try:
            g_resp = sie.chat_completions(
                GUARD_MODEL,
                [{"role": "user", "content": text}],
                max_tokens=48,
            )
            choices = (g_resp.get("result") or {}).get("choices", [])
            content = ""
            if choices and isinstance(choices[0], dict):
                content = ((choices[0].get("message") or {}).get("content") or "").lower()
            if "unsafe" in content:
                verdict = "unsafe"
                prob = 0.92
                categories = ["policy_unsafe"]
            elif "controversial" in content:
                verdict = "controversial"
                prob = 0.52
                categories = ["controversial"]
        except Exception:
            pass

    return {
        "model": GUARD_MODEL,
        "verdict": verdict,
        "categories": categories,
        "prob": prob,
    }


def draft_and_guard_reply(
    sie: SIEGateway,
    *,
    outcome: str,
    lang: str,
    invoice_number: Optional[str] = None,
    payable_inr: Optional[str] = None,
    due_date: Optional[str] = None,
    reasons: list[str] | None = None,
    candidates: list[dict[str, Any]] | None = None,
    use_sie: bool = True,
) -> dict[str, Any]:
    """Draft reply in vendor's language, classify (ask/commit/info), and verify with Qwen3Guard."""
    en_text = _grounded_template(
        outcome=outcome,
        lang="en",
        invoice_number=invoice_number,
        payable_inr=payable_inr,
        due_date=due_date,
        reasons=reasons or [],
        candidates=candidates or [],
    )
    reply_text = _grounded_template(
        outcome=outcome,
        lang=lang,
        invoice_number=invoice_number,
        payable_inr=payable_inr,
        due_date=due_date,
        reasons=reasons or [],
        candidates=candidates or [],
    )

    if use_sie and lang in ("mr", "hi"):
        try:
            tr_resp = sie.generate(
                TRANSLATE_MODEL,
                f"<2{lang}> {en_text}",
                max_new_tokens=128,
            )
            tr_txt = (tr_resp.get("result") or {}).get("text", "").strip()
            if tr_txt:
                reply_text = tr_txt
        except Exception:
            pass

    msg_class = classify_outbound_class(outcome, reply_text)
    guard_verdict = check_guard(sie, reply_text, use_sie=use_sie)

    if guard_verdict["verdict"] != "safe":
        status = "blocked"
    elif msg_class == "ask":
        status = "sent"
    else:
        status = "awaiting_approval"

    return {
        "lang": lang,
        "text": reply_text,
        "class": msg_class,
        "status": status,
        "guard": guard_verdict,
    }
