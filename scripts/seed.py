"""Seed SQLite ledger (var/munim.db) for Bhosale Polymers & Packaging Pvt Ltd (Section 10 §1)."""

from __future__ import annotations

import csv
import hashlib
import os
import sys
from pathlib import Path

from sqlmodel import Session, delete

# Ensure repo root is importable when invoked as `python scripts/seed.py`
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from munim.db import (
    GRN,
    PO,
    BankTxn,
    GRNLine,
    Invoice,
    InvoiceLine,
    Item,
    POLine,
    Vendor,
    VendorAlias,
    VendorBank,
    get_db_path,
    get_engine,
    init_db,
)

_GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def compute_gstin_check_digit(prefix14: str) -> str:
    """Compute the 15th check character for a 14-char GSTIN prefix (mod-36 weighted)."""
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


def make_fictional_gstin(pan10: str, state: str = "27", entity: str = "1") -> str:
    prefix14 = f"{state}{pan10}{entity}Z"
    return prefix14 + compute_gstin_check_digit(prefix14)


VENDORS_DATA = [
    {
        "id": "V001",
        "name": "Sharma Polymers",
        "pan": "AABCS1001A",
        "msme_class": "small",
        "terms_days": 30,
        "language": "mr",
        "callback_phone": "+919820010001",
        "tds_hint": "194C",
        "bank": {"id": "VB001", "account_masked": "****4021", "ifsc": "HDFC0001001", "upi": "sharmapoly@hdfcbank"},
        "aliases": [
            ("Sharma Polymers", "latin"),
            ("Sharma Poly", "latin"),
            ("Sharma Plastics", "latin"),
            ("शर्मा पॉलिमर्स", "devanagari"),
            ("शर्मा पॉली", "devanagari"),
        ],
    },
    {
        "id": "V002",
        "name": "Shree Ganesh Corrugated Boxes",
        "pan": "AABCS1002B",
        "msme_class": "micro",
        "terms_days": 30,
        "language": "mr",
        "callback_phone": "+919820010002",
        "tds_hint": "194C",
        "bank": {"id": "VB002", "account_masked": "****7733", "ifsc": "ICIC0001002", "upi": "ganeshbox@icici"},
        "aliases": [
            ("Shree Ganesh Corrugated Boxes", "latin"),
            ("Ganesh Boxes", "latin"),
            ("Shree Ganesh Boxes", "latin"),
            ("श्री गणेश कोरुगेटेड बॉक्सेस", "devanagari"),
            ("गणेश बॉक्स", "devanagari"),
        ],
    },
    {
        "id": "V003",
        "name": "Om Sai Transport",
        "pan": "AABCO1003C",
        "msme_class": "small",
        "terms_days": 15,
        "language": "hi",
        "callback_phone": "+919820010003",
        "tds_hint": "194C",
        "bank": {"id": "VB003", "account_masked": "****1189", "ifsc": "SBIN0001003", "upi": "omsaitrans@sbi"},
        "aliases": [
            ("Om Sai Transport", "latin"),
            ("Om Sai Logistics", "latin"),
            ("OST Transport", "latin"),
            ("ओम साईं ट्रांसपोर्ट", "devanagari"),
            ("ओम साई ट्रांसपोर्ट", "devanagari"),
        ],
    },
    {
        "id": "V004",
        "name": "Patil Engineering Works",
        "pan": "AABCP1004D",
        "msme_class": "small",
        "terms_days": 30,
        "language": "mr",
        "callback_phone": "+919820010004",
        "tds_hint": "194C",
        "bank": {"id": "VB004", "account_masked": "****5520", "ifsc": "AXIS0001004", "upi": "patilengg@axisbank"},
        "aliases": [
            ("Patil Engineering Works", "latin"),
            ("Patil Engg", "latin"),
            ("Patil Engg Works", "latin"),
            ("पाटील इंजि.", "devanagari"),
            ("पाटील इंजिनिअरिंग वर्क्स", "devanagari"),
        ],
    },
    {
        "id": "V005",
        "name": "Sharma Freight Services",
        "pan": "AABCS1005E",
        "msme_class": "micro",
        "terms_days": 15,
        "language": "hi",
        "callback_phone": "+919820010005",
        "tds_hint": "194C",
        "bank": {"id": "VB005", "account_masked": "****9061", "ifsc": "KKBK0001005", "upi": "sharmafreight@kotak"},
        "aliases": [
            ("Sharma Freight Services", "latin"),
            ("Sharma Freight", "latin"),
            ("Sharma Transport", "latin"),
            ("शर्मा फ्रेट सर्विसेस", "devanagari"),
            ("शर्मा फ्रेट", "devanagari"),
        ],
    },
    {
        "id": "V006",
        "name": "Deshmukh Lubricants",
        "pan": "AABCD1006F",
        "msme_class": "small",
        "terms_days": 30,
        "language": "mr",
        "callback_phone": "+919820010006",
        "tds_hint": "194Q",
        "bank": {"id": "VB006", "account_masked": "****3348", "ifsc": "BARB0BHOSAR", "upi": "deshmukhlube@bob"},
        "aliases": [
            ("Deshmukh Lubricants", "latin"),
            ("Deshmukh Lube", "latin"),
            ("Deshmukh Oil", "latin"),
            ("देशमुख लुब्रिकंट्स", "devanagari"),
            ("देशमुख ऑइल", "devanagari"),
        ],
    },
]

ITEMS_DATA = [
    ("I01", "HDPE Granules (25 kg bag)", "39012000", "kg", ["resin bag", "HDPE", "दाणे", "रेझिन"]),
    ("I02", "LDPE Film Granules", "39011010", "kg", ["LDPE", "film resin", "एलडीपीई"]),
    ("I03", "PP Copolymer Granules", "39023000", "kg", ["PPCP", "polypropylene", "पीपी दाणे"]),
    ("I04", "Masterbatch Black 25kg", "32064990", "kg", ["black MB", "colour batch", "काळा रंग"]),
    ("I05", "5-Ply Corrugated Box 18x12x10", "48191010", "pcs", ["5-ply box", "carton 18x12", "खोके", "कार्टन"]),
    ("I06", "3-Ply Corrugated Box 12x10x8", "48191010", "pcs", ["3-ply box", "small carton", "लहान खोके"]),
    ("I07", "BOPP Packing Tape 48mm", "39191000", "roll", ["packing tape", "BOPP tape", "चिकटपट्टी"]),
    ("I08", "Deep Groove Bearing 6205", "84821011", "pcs", ["bearing 6205", "6205ZZ", "बेरिंग ६२०५"]),
    ("I09", "MS Flat Bar 40x6mm", "72149190", "kg", ["MS flat 40x6", "mild steel flat", "एमएस पट्टी"]),
    ("I10", "SS Hex Bolt M10x40", "73181500", "pcs", ["M10 bolt", "hex bolt", "बोल्ट"]),
    ("I11", "Heater Band 1500W Barrel", "85168000", "pcs", ["barrel heater", "1500W band", "हीटर"]),
    ("I12", "Hydraulic Oil ISO VG 68 (20L)", "27101980", "ltr", ["oil 20 L", "VG 68", "हायड्रॉलिक ऑइल"]),
    ("I13", "Mould Release Spray 500ml", "34039900", "can", ["release spray", "silicone spray", "स्प्रे"]),
    ("I14", "Road Freight Charge (Pune-Mumbai)", "996511", "trip", ["freight charge", "bhada", "भाडे", "ट्रांसपोर्ट"]),
]

POS_DATA = [
    ("PO-2026-001", "V001", "2026-11-10", "open", [("I01", 800.0, "50.00", 18.0)]),
    ("PO-2026-002", "V001", "2026-11-18", "open", [("I01", 5000.0, "57.63", 18.0)]),  # ~3.4L total for S12
    ("PO-2026-003", "V002", "2026-11-12", "open", [("I05", 1000.0, "42.00", 18.0)]),  # S5 short delivery
    ("PO-2026-004", "V002", "2026-11-20", "open", [("I06", 500.0, "24.00", 18.0)]),
    ("PO-2026-005", "V003", "2026-11-14", "open", [("I14", 2.0, "8500.00", 12.0)]),  # S4 bank change
    ("PO-2026-006", "V004", "2026-11-15", "open", [("I08", 20.0, "450.00", 18.0), ("I09", 100.0, "62.54", 18.0)]),  # S2 (~18k incl GST)
    ("PO-2026-007", "V004", "2026-11-25", "open", [("I11", 4.0, "2200.00", 18.0)]),  # S9 no GRN
    ("PO-2026-008", "V005", "2026-11-16", "open", [("I14", 3.0, "7500.00", 12.0)]),  # S7 / S3
    ("PO-2026-009", "V006", "2026-11-05", "closed", [("I12", 40.0, "210.00", 18.0)]),  # S6 already paid
    ("PO-2026-010", "V006", "2026-11-26", "open", [("I13", 24.0, "320.00", 18.0)]),  # S11 clean + injection
]

GRNS_DATA = [
    ("GRN-2026-001", "PO-2026-001", "2026-11-15", "Ramesh (Stores)", [("I01", 800.0)]),
    ("GRN-2026-002", "PO-2026-002", "2026-11-22", "Ramesh (Stores)", [("I01", 5000.0)]),
    ("GRN-2026-003", "PO-2026-003", "2026-11-16", "Ramesh (Stores)", [("I05", 940.0)]),  # Short 60 for S5
    ("GRN-2026-004", "PO-2026-005", "2026-11-17", "Sunita (Desk)", [("I14", 2.0)]),
    ("GRN-2026-005", "PO-2026-006", "2026-11-19", "Ramesh (Stores)", [("I08", 20.0), ("I09", 100.0)]),
    ("GRN-2026-006", "PO-2026-008", "2026-11-20", "Sunita (Desk)", [("I14", 3.0)]),
    ("GRN-2026-007", "PO-2026-009", "2026-11-08", "Ramesh (Stores)", [("I12", 40.0)]),
    ("GRN-2026-008", "PO-2026-010", "2026-11-28", "Ramesh (Stores)", [("I13", 24.0)]),
]


def _build_bank_txns() -> list[dict]:
    """Generate 30 realistic bank CSV rows including paid history for duplicate checks."""
    rows = [
        {"id": "BTX-001", "date": "2026-11-10", "amount": "9912.00", "narration": "NEFT/DESHMUKH LUBRICANTS/INV-DL-881", "counterparty": "Deshmukh Lubricants", "utr": "HDFC261110000101"},
        {"id": "BTX-002", "date": "2026-11-02", "amount": "35400.00", "narration": "NEFT/SHARMA POLYMERS/SP-2026-0399", "counterparty": "Sharma Polymers", "utr": "HDFC261102000102"},
        {"id": "BTX-003", "date": "2026-11-03", "amount": "18500.00", "narration": "UPI/OM SAI TRANSPORT/OST-112", "counterparty": "Om Sai Transport", "utr": "SBI261103000103"},
        {"id": "BTX-004", "date": "2026-11-04", "amount": "24780.00", "narration": "NEFT/SHREE GANESH BOXES/SGB-401", "counterparty": "Shree Ganesh Corrugated Boxes", "utr": "ICIC261104000104"},
        {"id": "BTX-005", "date": "2026-11-05", "amount": "14200.00", "narration": "NEFT/PATIL ENGG WORKS/PEW-221", "counterparty": "Patil Engineering Works", "utr": "AXIS261105000105"},
    ]
    base_parties = [
        ("Sharma Polymers", "HDFC", "31200.00", "HDPE lot"),
        ("Shree Ganesh Corrugated Boxes", "ICIC", "19800.00", "Cartons batch"),
        ("Om Sai Transport", "SBI", "9500.00", "Freight Pune-Chakan"),
        ("Patil Engineering Works", "AXIS", "11250.00", "Spares & bolts"),
        ("Sharma Freight Services", "KKBK", "16800.00", "Linehaul Mumbai"),
        ("Deshmukh Lubricants", "BARB", "7450.00", "VG68 drum"),
        ("MIDC Power & Water", "MAHB", "12400.00", "Utility bill"),
        ("Bhosari Industrial Gas", "HDFC", "5600.00", "Nitrogen cyl"),
    ]
    for idx in range(6, 31):
        party, bank_code, amt, desc = base_parties[(idx - 6) % len(base_parties)]
        day = ((idx - 1) % 28) + 1
        rows.append(
            {
                "id": f"BTX-{idx:03d}",
                "date": f"2026-11-{day:02d}",
                "amount": amt,
                "narration": f"NEFT/{party.upper()}/{desc.upper()} #{idx}",
                "counterparty": party,
                "utr": f"{bank_code}2611{day:02d}{idx:06d}",
            }
        )
    return rows


def seed_all(reset: bool = True) -> dict[str, int]:
    engine = get_engine()
    init_db(engine)

    bank_rows = _build_bank_txns()
    csv_dir = REPO_ROOT / "data" / "seed"
    csv_dir.mkdir(parents=True, exist_ok=True)
    csv_path = csv_dir / "bank_statement.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "date", "amount", "narration", "counterparty", "utr"])
        writer.writeheader()
        writer.writerows(bank_rows)

    with Session(engine) as session:
        if reset:
            for model in (
                InvoiceLine,
                Invoice,
                GRNLine,
                GRN,
                POLine,
                PO,
                Item,
                VendorBank,
                VendorAlias,
                Vendor,
                BankTxn,
            ):
                session.exec(delete(model))
            session.commit()

        for v in VENDORS_DATA:
            gstin = make_fictional_gstin(v["pan"])
            session.add(
                Vendor(
                    id=v["id"],
                    name=v["name"],
                    gstin=gstin,
                    pan=v["pan"],
                    msme_class=v["msme_class"],
                    terms_days=v["terms_days"],
                    language=v["language"],
                    callback_phone=v["callback_phone"],
                    tds_hint=v["tds_hint"],
                )
            )
            b = v["bank"]
            session.add(
                VendorBank(
                    id=b["id"],
                    vendor_id=v["id"],
                    account_masked=b["account_masked"],
                    ifsc=b["ifsc"],
                    upi=b["upi"],
                )
            )
            for alias_text, script in v["aliases"]:
                session.add(
                    VendorAlias(
                        vendor_id=v["id"],
                        alias=alias_text,
                        script=script,
                        source="seeded",
                    )
                )

        for item_id, name, hsn, unit, aliases in ITEMS_DATA:
            session.add(
                Item(
                    id=item_id,
                    name=name,
                    hsn_sac=hsn,
                    unit=unit,
                    aliases=aliases,
                )
            )

        session.flush()

        for po_id, vendor_id, po_date, status, lines in POS_DATA:
            session.add(PO(id=po_id, vendor_id=vendor_id, date=po_date, status=status))
            for item_id, qty, rate, tax_pct in lines:
                session.add(
                    POLine(po_id=po_id, item_id=item_id, qty=qty, rate=rate, tax_pct=tax_pct)
                )

        session.flush()

        for grn_id, po_id, grn_date, recv_by, lines in GRNS_DATA:
            session.add(GRN(id=grn_id, po_id=po_id, date=grn_date, received_by=recv_by))
            for item_id, qty in lines:
                session.add(GRNLine(grn_id=grn_id, item_id=item_id, qty=qty))

        session.flush()

        # Seed 1 historical paid invoice for S6 duplicate check (V006 INV-DL-881 = 9912.00)
        inv_hash = hashlib.sha256(b"V006|DL-881|9912.00").hexdigest()
        session.add(
            Invoice(
                id="INV-HIST-001",
                case_id=None,
                vendor_id="V006",
                number="DL-881",
                date="2026-11-08",
                total="9912.00",
                hash=inv_hash,
            )
        )
        session.add(
            InvoiceLine(
                invoice_id="INV-HIST-001",
                item_id="I12",
                qty=40.0,
                rate="210.00",
                amount="8400.00",
                tax="1512.00",
            )
        )

        for row in bank_rows:
            session.add(BankTxn(**row))

        session.commit()

    return {
        "vendors": len(VENDORS_DATA),
        "aliases": sum(len(v["aliases"]) for v in VENDORS_DATA),
        "items": len(ITEMS_DATA),
        "pos": len(POS_DATA),
        "grns": len(GRNS_DATA),
        "bank_txns": len(bank_rows),
    }


if __name__ == "__main__":
    counts = seed_all(reset=True)
    db_path = get_db_path()
    print(f"Seeded {db_path}: {counts}")
