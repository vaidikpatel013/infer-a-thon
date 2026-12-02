"""Deterministic UPI/NEFT bank statement CSV parser."""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path
from typing import Any

from sqlmodel import Session, select

from munim.db import BankTxn
from munim.normalize import parse_indian_amount


def parse_bank_csv(
    csv_path: Path | str,
    *,
    session: Session | None = None,
) -> dict[str, Any]:
    """Parse a bank statement CSV into structured rows and optionally upsert into bank_txn."""
    path = Path(csv_path)
    rows: list[dict[str, Any]] = []
    inserted = 0

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for idx, raw in enumerate(reader):
            norm_map = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
            date_val = norm_map.get("date") or norm_map.get("txn_date") or ""
            amt_raw = norm_map.get("amount") or norm_map.get("debit") or "0"
            amt_dec = parse_indian_amount(amt_raw)
            amt_str = f"{amt_dec:.2f}" if amt_dec is not None else "0.00"
            narration = norm_map.get("narration") or norm_map.get("description") or ""
            counterparty = norm_map.get("counterparty") or norm_map.get("party") or ""
            utr = norm_map.get("utr") or norm_map.get("ref") or f"UTR-{idx:04d}"
            row_id = norm_map.get("id") or hashlib.sha256(f"{date_val}|{amt_str}|{utr}".encode()).hexdigest()[:12]

            row_obj = {
                "id": row_id,
                "date": date_val,
                "amount": amt_str,
                "narration": narration,
                "counterparty": counterparty,
                "utr": utr,
            }
            rows.append(row_obj)

            if session is not None:
                existing = session.exec(select(BankTxn).where(BankTxn.id == row_id)).first()
                if existing is None:
                    session.add(BankTxn(**row_obj))
                    inserted += 1

    if session is not None and inserted > 0:
        session.commit()

    return {
        "engine": "csv",
        "model": "deterministic_csv",
        "rows": rows,
        "row_count": len(rows),
        "inserted": inserted,
    }
