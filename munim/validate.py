"""Deterministic validators for GSTIN, IFSC, arithmetic, duplicates, and bank-change (P-4, P-5, P-6)."""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from sqlmodel import Session, select

from munim.db import BankTxn, Invoice, VendorBank

_GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
_IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")


def compute_gstin_check_digit(prefix14: str) -> str:
    factor = 1
    total = 0
    for ch in prefix14:
        code = _GSTIN_CHARS.index(ch)
        prod = code * factor
        total += (prod // 36) + (prod % 36)
        factor = 2 if factor == 1 else 1
    remainder = total % 36
    check_code = (36 - remainder) % 36
    return _GSTIN_CHARS[check_code]


def validate_gstin(gstin: Optional[str], expected_state: Optional[str] = None) -> dict[str, Any]:
    """Validate 15-char GSTIN format, mod-36 checksum, and optional state code."""
    if not gstin:
        return {"valid": False, "reason": "missing_gstin", "gstin": None}
    g = gstin.strip().upper()
    if len(g) != 15 or not _GSTIN_RE.match(g):
        return {"valid": False, "reason": "invalid_format", "gstin": g}
    expected_cd = compute_gstin_check_digit(g[:14])
    if g[14] != expected_cd:
        return {
            "valid": False,
            "reason": "checksum_mismatch",
            "gstin": g,
            "expected_check_digit": expected_cd,
            "actual_check_digit": g[14],
        }
    if expected_state and g[:2] != expected_state[:2]:
        return {
            "valid": False,
            "reason": "state_mismatch",
            "gstin": g,
            "expected_state": expected_state[:2],
            "actual_state": g[:2],
        }
    return {"valid": True, "reason": "ok", "gstin": g, "state": g[:2]}


def validate_ifsc(ifsc: Optional[str]) -> dict[str, Any]:
    if not ifsc:
        return {"valid": False, "reason": "missing_ifsc", "ifsc": None}
    code = ifsc.strip().upper()
    ok = bool(_IFSC_RE.match(code))
    return {"valid": ok, "reason": "ok" if ok else "invalid_ifsc_format", "ifsc": code}


def check_arithmetic(
    lines: list[dict[str, Any]],
    grand_total: Optional[Decimal],
    tolerance: Decimal = Decimal("1.00"),
) -> dict[str, Any]:
    """Verify line items (qty * rate + tax) and invoice grand total within ±₹1."""
    if not lines and grand_total is None:
        return {"ok": False, "reason": "missing_lines_and_total"}

    computed_subtotal = Decimal("0.00")
    computed_tax = Decimal("0.00")
    line_issues: list[dict[str, Any]] = []

    for idx, line in enumerate(lines):
        qty = Decimal(str(line.get("qty") or 0))
        rate = Decimal(str(line.get("rate") or 0))
        tax_pct = Decimal(str(line.get("tax_pct") if line.get("tax_pct") is not None else 0))
        base = (qty * rate).quantize(Decimal("0.01"))
        tax_amt = (base * tax_pct / Decimal("100")).quantize(Decimal("0.01"))
        computed_subtotal += base
        computed_tax += tax_amt

        if line.get("amount") is not None:
            claimed_amt = Decimal(str(line["amount"]))
            if abs(claimed_amt - base) > tolerance and abs(claimed_amt - (base + tax_amt)) > tolerance:
                line_issues.append({
                    "line": idx,
                    "claimed": str(claimed_amt),
                    "expected_base": str(base),
                    "expected_incl_tax": str(base + tax_amt),
                })

    computed_total = computed_subtotal + computed_tax
    if grand_total is None:
        return {
            "ok": len(line_issues) == 0,
            "computed_subtotal": str(computed_subtotal),
            "computed_tax": str(computed_tax),
            "computed_total": str(computed_total),
            "claimed_total": None,
            "line_issues": line_issues,
        }

    diff = abs(grand_total - computed_total)
    # Also allow if lines didn't specify tax_pct and grand_total == computed_subtotal
    if diff > tolerance and computed_tax == Decimal("0.00"):
        # Check if grand_total matches common 18% or 12% or 5% GST
        for pct in (Decimal("18"), Decimal("12"), Decimal("5")):
            alt_total = (computed_subtotal * (Decimal("1") + pct / Decimal("100"))).quantize(Decimal("0.01"))
            if abs(grand_total - alt_total) <= tolerance:
                diff = abs(grand_total - alt_total)
                computed_total = alt_total
                break

    ok = (diff <= tolerance) and (len(line_issues) == 0)
    return {
        "ok": ok,
        "computed_subtotal": str(computed_subtotal),
        "computed_tax": str(computed_tax),
        "computed_total": str(computed_total),
        "claimed_total": str(grand_total),
        "diff": str(diff),
        "line_issues": line_issues,
    }


def check_duplicates(
    session: Session,
    vendor_id: Optional[str],
    inv_number: Optional[str],
    total_inr: Optional[Decimal],
    inv_date: Optional[str] = None,
) -> dict[str, Any]:
    """Check Invoice table (same vendor+number or same amount within 30d) and BankTxn table."""
    if not vendor_id:
        return {"is_duplicate": False, "reason": "no_vendor_id"}

    invoices = session.exec(select(Invoice).where(Invoice.vendor_id == vendor_id)).all()
    for inv in invoices:
        if inv_number and inv.number.strip().upper() == inv_number.strip().upper():
            # Also look up matching UTR in bank_txn if any
            utr = _find_matching_utr(session, Decimal(inv.total), inv.number)
            return {
                "is_duplicate": True,
                "reason": "duplicate_invoice_number",
                "matched_invoice_id": inv.id,
                "invoice_number": inv.number,
                "utr": utr,
            }
        if total_inr is not None and Decimal(inv.total) == total_inr:
            within_30 = True
            if inv_date and inv.date:
                try:
                    d1 = datetime.fromisoformat(inv_date[:10])
                    d2 = datetime.fromisoformat(inv.date[:10])
                    within_30 = abs((d1 - d2).days) <= 30
                except ValueError:
                    within_30 = True
            if within_30:
                utr = _find_matching_utr(session, Decimal(inv.total), inv.number)
                return {
                    "is_duplicate": True,
                    "reason": "duplicate_amount_within_30_days",
                    "matched_invoice_id": inv.id,
                    "invoice_number": inv.number,
                    "amount": str(total_inr),
                    "utr": utr,
                }

    # Also check bank_txn directly if invoice_number appears in narration with same amount
    if inv_number and total_inr is not None:
        utr = _find_matching_utr(session, total_inr, inv_number)
        if utr:
            return {
                "is_duplicate": True,
                "reason": "matching_bank_debit",
                "invoice_number": inv_number,
                "amount": str(total_inr),
                "utr": utr,
            }

    return {"is_duplicate": False, "reason": "clear"}


def _find_matching_utr(session: Session, amount: Decimal, inv_number: Optional[str]) -> Optional[str]:
    txns = session.exec(select(BankTxn)).all()
    inv_norm = (inv_number or "").strip().upper().replace("/", "-")
    for t in txns:
        if Decimal(t.amount) == amount:
            if inv_norm and inv_norm in t.narration.upper().replace("/", "-"):
                return t.utr
    return None


def check_bank_change(
    session: Session,
    vendor_id: Optional[str],
    *,
    account: Optional[str] = None,
    ifsc: Optional[str] = None,
    upi: Optional[str] = None,
    bank_change_signal: bool = False,
) -> dict[str, Any]:
    """Policy P-4: any bank account, IFSC or UPI ID not in vendor_bank on file -> HOLD."""
    if bank_change_signal and not (account or ifsc or upi):
        return {
            "changed": True,
            "reason": "bank_change_intent_detected",
            "details": "Sender message requests a bank account change.",
        }

    if not vendor_id:
        return {"changed": False, "reason": "no_vendor_id"}

    on_file = session.exec(select(VendorBank).where(VendorBank.vendor_id == vendor_id)).all()
    if not on_file:
        if account or ifsc or upi:
            return {"changed": True, "reason": "no_bank_on_file"}
        return {"changed": False, "reason": "no_bank_details_provided"}

    mismatches: list[str] = []
    if account:
        acc_clean = re.sub(r"\D", "", account)
        last4 = acc_clean[-4:] if len(acc_clean) >= 4 else account.strip()[-4:]
        if not any(b.account_masked.endswith(last4) for b in on_file):
            mismatches.append(f"account_ending_{last4}_not_on_file")

    if ifsc:
        ifsc_u = ifsc.strip().upper()
        if not any(b.ifsc.upper() == ifsc_u for b in on_file):
            mismatches.append(f"ifsc_{ifsc_u}_not_on_file")

    if upi:
        upi_l = upi.strip().lower()
        if not any((b.upi or "").lower() == upi_l for b in on_file):
            mismatches.append(f"upi_{upi_l}_not_on_file")

    if mismatches or bank_change_signal:
        return {
            "changed": True,
            "reason": "bank_details_mismatch" if mismatches else "bank_change_intent_detected",
            "mismatches": mismatches,
            "on_file_masked": [b.account_masked for b in on_file],
            "on_file_ifsc": [b.ifsc for b in on_file],
        }

    return {"changed": False, "reason": "matches_vendor_bank"}
