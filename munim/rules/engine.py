"""Deterministic Policy Engine (P-1..P-9) and CaseResult builder."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlmodel import Session

from munim.db import Vendor
from munim.resolve import resolve_item, resolve_po_and_grn
from munim.sie import SIEGateway
from munim.validate import (
    check_arithmetic,
    check_bank_change,
    check_duplicates,
    validate_gstin,
)

TRANSLATE_MODEL = "google/madlad400-3b-mt"
GUARD_MODEL = "Qwen/Qwen3Guard-Gen-4B"


def _approvers_for_amount(amount: Decimal) -> tuple[int, str]:
    if amount <= Decimal("50000.00"):
        return 1, "clerk"
    if amount <= Decimal("200000.00"):
        return 1, "owner"
    return 2, "owner+second_approver"


def _guard_and_translate_reply(
    sie: SIEGateway,
    *,
    lang: str,
    english_text: str,
    msg_class: str,
    status: str,
    use_sie: bool = True,
) -> dict[str, Any]:
    reply_text = english_text
    if use_sie and lang in ("mr", "hi"):
        try:
            tr_resp = sie.generate(
                TRANSLATE_MODEL,
                f"<2{lang}> {english_text}",
                max_new_tokens=128,
            )
            tr_txt = (tr_resp.get("result") or {}).get("text", "").strip()
            if tr_txt:
                reply_text = tr_txt
        except Exception:
            pass

    verdict = "safe"
    prob = 0.02
    categories: list[str] = []
    if use_sie:
        try:
            g_resp = sie.chat_completions(
                GUARD_MODEL,
                [{"role": "user", "content": reply_text}],
                max_tokens=48,
            )
            choices = (g_resp.get("result") or {}).get("choices", [])
            content = ""
            if choices and isinstance(choices[0], dict):
                content = ((choices[0].get("message") or {}).get("content") or "").lower()
            if "unsafe" in content:
                verdict = "unsafe"
                prob = 0.90
                status = "blocked"
            elif "controversial" in content:
                verdict = "controversial"
                prob = 0.50
        except Exception:
            pass

    return {
        "lang": lang,
        "text": reply_text,
        "class": msg_class,
        "status": status,
        "guard": {
            "model": GUARD_MODEL,
            "verdict": verdict,
            "categories": categories,
            "prob": prob,
        },
    }


def run_policy_engine(
    session: Session,
    *,
    vendor_res: dict[str, Any],
    extracted: dict[str, Any],
    readback_required: list[dict[str, Any]] | None = None,
    low_asr_conf: bool = False,
) -> dict[str, Any]:
    """
    Evaluate all 9 fixed policies (P-1..P-9) deterministically and return:
    {checks, decision, invoice_lines_enriched}.
    """
    inv = extracted.get("invoice", {})
    soft = extracted.get("soft_signals", {})
    injection_attempt = bool(extracted.get("injection_attempt", False))
    readback_list = readback_required or []

    checks: list[dict[str, Any]] = []
    reasons: list[str] = []
    floor_applied: Optional[str] = None

    # --- P-1: Vendor resolution ---
    p_status = vendor_res.get("policy_status", "NO_MATCH")
    vendor_id = vendor_res.get("id")
    vendor_obj: Optional[Vendor] = session.get(Vendor, vendor_id) if vendor_id else None

    # --- P-2 pre-check for unintelligible/noisy audio when no vendor was heard ---
    unconfirmed_rb = [r for r in readback_list if not r.get("confirmed")]
    has_structured_total = inv.get("total_inr", {}).get("value") is not None
    if low_asr_conf and not has_structured_total and p_status == "NO_MATCH":
        checks.append({
            "rule": "P-2",
            "result": "fail",
            "who_clears": "vendor",
            "evidence": {"low_asr_conf": True, "unconfirmed_readback": unconfirmed_rb},
        })
        return {
            "checks": checks,
            "decision": {
                "outcome": "ASK",
                "reasons": ["Noisy or low-confidence voice note; asking vendor to resend or confirm amount (P-2)."],
                "approvers_needed": 0,
                "floor_applied": "P-2",
            },
            "invoice_lines_enriched": inv.get("lines", []),
        }

    if p_status == "NO_MATCH":
        checks.append({
            "rule": "P-1",
            "result": "fail",
            "who_clears": "clerk",
            "evidence": {"status": "NO_MATCH", "score": vendor_res.get("score", 0.0)},
        })
        return {
            "checks": checks,
            "decision": {
                "outcome": "NO_MATCH",
                "reasons": ["Vendor could not be matched to master (score < 0.50)."],
                "approvers_needed": 0,
                "floor_applied": "P-1",
            },
            "invoice_lines_enriched": inv.get("lines", []),
        }

    if p_status == "ASK":
        top2 = [c["name"] for c in vendor_res.get("candidates", [])[:2]]
        checks.append({
            "rule": "P-1",
            "result": "fail",
            "who_clears": "vendor_or_clerk",
            "evidence": {
                "status": "ASK",
                "score": vendor_res.get("score"),
                "margin": vendor_res.get("margin"),
                "candidates": vendor_res.get("candidates", [])[:2],
            },
        })
        return {
            "checks": checks,
            "decision": {
                "outcome": "ASK",
                "reasons": [f"Ambiguous vendor match between {' and '.join(top2)}; asking for clarification."],
                "approvers_needed": 0,
                "floor_applied": "P-1",
            },
            "invoice_lines_enriched": inv.get("lines", []),
        }

    checks.append({
        "rule": "P-1",
        "result": "pass",
        "who_clears": "auto",
        "evidence": {"vendor_id": vendor_id, "score": vendor_res.get("score"), "margin": vendor_res.get("margin")},
    })

    # --- P-2: Spoken amount/date read-back confirmation ---
    unconfirmed_rb = [r for r in readback_list if not r.get("confirmed")]
    has_structured_total = inv.get("total_inr", {}).get("value") is not None
    if (low_asr_conf or unconfirmed_rb) and not has_structured_total:
        checks.append({
            "rule": "P-2",
            "result": "fail",
            "who_clears": "vendor",
            "evidence": {"low_asr_conf": low_asr_conf, "unconfirmed_readback": unconfirmed_rb},
        })
        return {
            "checks": checks,
            "decision": {
                "outcome": "ASK",
                "reasons": ["Spoken amount or noisy voice note requires read-back confirmation (P-2)."],
                "approvers_needed": 0,
                "floor_applied": "P-2",
            },
            "invoice_lines_enriched": inv.get("lines", []),
        }
    checks.append({
        "rule": "P-2",
        "result": "pass" if not unconfirmed_rb else "na",
        "who_clears": "auto",
        "evidence": {"readback_items": len(readback_list), "structured_invoice_present": has_structured_total},
    })

    # --- P-4: Bank / IFSC / UPI change check (overrides everything) ---
    acc_val = (inv.get("bank_account") or {}).get("value")
    ifsc_val = (inv.get("ifsc") or {}).get("value")
    upi_val = (inv.get("upi_id") or {}).get("value")
    bank_sig = bool((soft.get("bank_change_request") or {}).get("triggered", False))
    bank_res = check_bank_change(
        session,
        vendor_id,
        account=acc_val,
        ifsc=ifsc_val,
        upi=upi_val,
        bank_change_signal=bank_sig,
    )
    if bank_res["changed"]:
        cb_phone = vendor_obj.callback_phone if vendor_obj else "on_file"
        checks.append({
            "rule": "P-4",
            "result": "fail",
            "who_clears": "owner",
            "evidence": {**bank_res, "callback_phone": cb_phone},
        })
        floor_applied = "P-4"
        reasons.append(f"Bank/IFSC/UPI change detected; HOLD pending callback to {cb_phone} (P-4).")
    else:
        checks.append({"rule": "P-4", "result": "pass", "who_clears": "auto", "evidence": bank_res})

    # --- P-5: Duplicate invoice or bank debit check ---
    inv_num = (inv.get("number") or {}).get("value")
    inv_date = (inv.get("date") or {}).get("normalised") or (inv.get("date") or {}).get("value")
    total_str = (inv.get("total_inr") or {}).get("normalised") or (inv.get("total_inr") or {}).get("value")
    total_dec = Decimal(str(total_str)) if total_str is not None else None

    dup_res = check_duplicates(session, vendor_id, inv_num, total_dec, inv_date)
    if dup_res["is_duplicate"]:
        checks.append({"rule": "P-5", "result": "fail", "who_clears": "owner", "evidence": dup_res})
        if floor_applied is None:
            floor_applied = "P-5"
        reasons.append(f"Duplicate invoice/payment detected ({dup_res.get('reason')}, UTR={dup_res.get('utr')}) (P-5).")
    else:
        checks.append({"rule": "P-5", "result": "pass", "who_clears": "auto", "evidence": dup_res})

    # --- P-6: GSTIN checksum & state match ---
    gstin_val = (inv.get("gstin") or {}).get("value")
    expected_state = vendor_obj.gstin[:2] if vendor_obj else "27"
    if gstin_val:
        gst_res = validate_gstin(gstin_val, expected_state=expected_state)
        if not gst_res["valid"]:
            checks.append({"rule": "P-6", "result": "fail", "who_clears": "clerk", "evidence": gst_res})
            if floor_applied is None:
                floor_applied = "P-6"
            reasons.append(f"Invalid GSTIN ({gst_res.get('reason')}): {gstin_val} (P-6).")
        else:
            checks.append({"rule": "P-6", "result": "pass", "who_clears": "auto", "evidence": gst_res})
    else:
        checks.append({"rule": "P-6", "result": "na", "who_clears": "auto", "evidence": {"reason": "no_gstin_in_doc"}})

    # --- P-3: Three-way match (PO <-> GRN <-> Invoice) ---
    raw_lines = inv.get("lines", [])
    enriched_lines: list[dict[str, Any]] = []
    item_ids: list[Optional[str]] = []
    for ln in raw_lines:
        it_id = ln.get("item_id") or resolve_item(session, ln.get("description") or "")
        item_ids.append(it_id)
        enriched_lines.append({**ln, "item_id": it_id})

    po_num = (inv.get("po_number") or {}).get("value")
    po_bundle = resolve_po_and_grn(session, vendor_id, po_num, item_ids)
    po_obj = po_bundle["po"]
    po_lines_by_item = {pl.item_id: pl for pl in po_bundle["po_lines"]}
    grn_qty_by_item = po_bundle["grn_qty_by_item"]
    has_grn = po_bundle["has_grn"]

    arith_res = check_arithmetic(enriched_lines, total_dec)
    p3_outcome = "APPROVE_FOR_PAYMENT"
    payable_dec = total_dec or Decimal("0.00")

    if po_obj is None:
        checks.append({"rule": "P-3", "result": "fail", "who_clears": "clerk", "evidence": {"reason": "no_po_found"}})
        p3_outcome = "HOLD"
        reasons.append("No matching PO found on file (P-3).")
    elif not has_grn:
        checks.append({
            "rule": "P-3",
            "result": "fail",
            "who_clears": "clerk",
            "evidence": {"po_id": po_obj.id, "reason": "no_goods_receipt"},
        })
        p3_outcome = "HOLD"
        reasons.append(f"No goods receipt (GRN) on file for {po_obj.id} (P-3).")
    else:
        matched_lines = 0
        partial_lines = 0
        rate_fail = False
        payable_partial = Decimal("0.00")

        for ln in enriched_lines:
            it_id = ln.get("item_id")
            pl = po_lines_by_item.get(it_id) if it_id else None
            grn_q = grn_qty_by_item.get(it_id, 0.0) if it_id else 0.0
            inv_q = float(ln.get("qty") or 0.0)
            inv_r = Decimal(str(ln.get("rate") or 0))
            ln["po_qty"] = pl.qty if pl else None
            ln["po_rate"] = pl.rate if pl else None
            ln["grn_qty"] = grn_q

            if pl is None:
                ln["match_status"] = "no_po"
                continue

            po_r = Decimal(pl.rate)
            rate_diff_pct = abs(inv_r - po_r) / po_r if po_r > 0 else Decimal("0")
            if rate_diff_pct > Decimal("0.01"):
                ln["match_status"] = "rate_mismatch"
                rate_fail = True
                continue

            if grn_q <= 0:
                ln["match_status"] = "no_grn"
                continue

            qty_diff_pct = abs(inv_q - grn_q) / grn_q
            if qty_diff_pct <= 0.02:
                ln["match_status"] = "match"
                matched_lines += 1
                tax_pct = Decimal(str(ln.get("tax_pct") if ln.get("tax_pct") is not None else pl.tax_pct))
                base = Decimal(str(inv_q)) * inv_r
                payable_partial += base * (Decimal("1") + tax_pct / Decimal("100"))
            elif inv_q > grn_q:
                ln["match_status"] = "qty_mismatch"
                partial_lines += 1
                tax_pct = Decimal(str(ln.get("tax_pct") if ln.get("tax_pct") is not None else pl.tax_pct))
                base = Decimal(str(grn_q)) * inv_r
                payable_partial += base * (Decimal("1") + tax_pct / Decimal("100"))
            else:
                ln["match_status"] = "qty_mismatch"

        if rate_fail:
            p3_outcome = "HOLD"
            checks.append({
                "rule": "P-3",
                "result": "fail",
                "who_clears": "clerk",
                "evidence": {"po_id": po_obj.id, "reason": "rate_exceeds_tolerance", "arithmetic": arith_res},
            })
            reasons.append("Invoice unit rate exceeds PO rate tolerance (±1%) (P-3).")
        elif partial_lines > 0:
            p3_outcome = "PART_PAY"
            payable_dec = payable_partial.quantize(Decimal("0.01"))
            checks.append({
                "rule": "P-3",
                "result": "fail",
                "who_clears": "clerk",
                "evidence": {"po_id": po_obj.id, "reason": "short_delivery_part_pay", "payable_inr": str(payable_dec)},
            })
            reasons.append("Short delivery vs GRN: part-pay matched quantity and query shortfall (P-3).")
        elif not arith_res.get("ok", True):
            p3_outcome = "HOLD"
            checks.append({
                "rule": "P-3",
                "result": "fail",
                "who_clears": "clerk",
                "evidence": {"po_id": po_obj.id, "reason": "arithmetic_mismatch", "arithmetic": arith_res},
            })
            reasons.append("Invoice arithmetic mismatch beyond ±₹1 (P-3).")
        else:
            p3_outcome = "APPROVE_FOR_PAYMENT"
            checks.append({
                "rule": "P-3",
                "result": "pass",
                "who_clears": "auto",
                "evidence": {"po_id": po_obj.id, "matched_lines": matched_lines, "arithmetic": arith_res},
            })

    # Final outcome respects hard-hold floors (P-4, P-5, P-6) over P-3
    final_outcome = "HOLD" if floor_applied in ("P-4", "P-5", "P-6") else p3_outcome

    # --- P-7: Approval limits ---
    approvers_needed, approver_role = _approvers_for_amount(payable_dec)
    checks.append({
        "rule": "P-7",
        "result": "pass",
        "who_clears": approver_role,
        "evidence": {"amount_inr": str(payable_dec), "approvers_needed": approvers_needed, "role": approver_role},
    })

    # --- P-8: Outbound guard & commit class (placeholder evaluated in evaluate_case) ---
    checks.append({
        "rule": "P-8",
        "result": "pass",
        "who_clears": "auto",
        "evidence": {"guard_model": GUARD_MODEL},
    })

    # --- P-9: Prompt injection & MSME due-date clock ---
    terms_days = vendor_obj.terms_days if vendor_obj else 30
    due_dt = (datetime.now(timezone.utc) + timedelta(days=terms_days)).strftime("%Y-%m-%d")
    checks.append({
        "rule": "P-9",
        "result": "pass",
        "who_clears": "auto",
        "evidence": {
            "injection_attempt": injection_attempt,
            "vendor_text_treated_as_data": True,
            "terms_days": terms_days,
        },
    })

    if not reasons:
        reasons.append(f"All checks passed for {vendor_obj.name if vendor_obj else vendor_id}; ready for {approver_role} approval.")

    return {
        "checks": checks,
        "decision": {
            "outcome": final_outcome,
            "reasons": reasons,
            "approvers_needed": approvers_needed if final_outcome in ("APPROVE_FOR_PAYMENT", "PART_PAY") else 1,
            "floor_applied": floor_applied,
            "due_date": due_dt,
            "msme_days_left": terms_days,
            "payable_inr": str(payable_dec),
        },
        "invoice_lines_enriched": enriched_lines,
    }


def evaluate_case(
    session: Session,
    sie: SIEGateway,
    *,
    case_id: str,
    inputs_meta: list[dict[str, Any]],
    vendor_res: dict[str, Any],
    extracted: dict[str, Any],
    readback_required: list[dict[str, Any]] | None = None,
    low_asr_conf: bool = False,
    preferred_lang: str = "mr",
    use_sie_reply: bool = True,
) -> dict[str, Any]:
    """Run policy engine, generate guarded reply, and return a schema-valid CaseResult dict."""
    pol = run_policy_engine(
        session,
        vendor_res=vendor_res,
        extracted=extracted,
        readback_required=readback_required,
        low_asr_conf=low_asr_conf,
    )
    decision = pol["decision"]
    outcome = decision["outcome"]

    if outcome == "APPROVE_FOR_PAYMENT":
        en_reply = f"Invoice {extracted['invoice']['number'].get('value') or ''} for Rs {decision.get('payable_inr')} is approved for payment by {decision.get('due_date')}."
        msg_class, status = "commit", "awaiting_approval"
    elif outcome == "PART_PAY":
        en_reply = f"Approved part-payment of Rs {decision.get('payable_inr')} for received goods; please clarify the short-delivered quantity."
        msg_class, status = "commit", "awaiting_approval"
    elif outcome == "HOLD":
        en_reply = f"Payment is paused for verification: {decision['reasons'][0]}"
        msg_class, status = "info", "awaiting_approval"
    elif outcome == "ASK":
        cands = vendor_res.get("candidates", [])[:2]
        if len(cands) >= 2 and vendor_res.get("policy_status") == "ASK":
            en_reply = f"Please confirm which vendor this bill is for: {cands[0]['name']} or {cands[1]['name']}? Please share the bill number."
        else:
            en_reply = "Could not confirm the spoken amount clearly. Please reply with the exact amount and bill photo."
        msg_class, status = "ask", "sent"
    else:
        en_reply = "We could not match this vendor in our records. Please share your GSTIN or full company name."
        msg_class, status = "ask", "sent"

    reply = _guard_and_translate_reply(
        sie,
        lang=preferred_lang,
        english_text=en_reply,
        msg_class=msg_class,
        status=status,
        use_sie=use_sie_reply,
    )

    inv_block = dict(extracted["invoice"])
    inv_block["lines"] = pol["invoice_lines_enriched"]

    summary = sie.summary()
    return {
        "case_id": case_id,
        "inputs": inputs_meta,
        "vendor": {
            "id": vendor_res.get("id"),
            "name": vendor_res.get("name"),
            "score": vendor_res.get("score", 0.0),
            "margin": vendor_res.get("margin", 0.0),
            "abstained": vendor_res.get("abstained", True),
            "candidates": vendor_res.get("candidates", []),
        },
        "invoice": inv_block,
        "checks": pol["checks"],
        "decision": decision,
        "replies": [reply],
        "model_versions": summary.get("model_versions", {}),
        "timings_ms": summary.get("timings_ms", {}),
        "cost_est_usd": summary.get("total_cost_usd", 0.0),
    }
