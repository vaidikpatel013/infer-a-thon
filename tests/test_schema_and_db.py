"""Phase 0 verification tests: CaseResult schema & SQLite seed integrity."""

from __future__ import annotations

import json
from pathlib import Path

from sqlmodel import Session, select

from munim.db import GRN, PO, BankTxn, Item, Vendor, VendorAlias, VendorBank, get_engine, init_db
from scripts.seed import make_fictional_gstin, seed_all

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_case_schema_valid_json():
    schema_path = REPO_ROOT / "contracts" / "case.schema.json"
    assert schema_path.exists()
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert schema["title"] == "CaseResult"
    expected_keys = {
        "case_id",
        "inputs",
        "vendor",
        "invoice",
        "checks",
        "decision",
        "replies",
        "model_versions",
        "timings_ms",
        "cost_est_usd",
    }
    assert expected_keys.issubset(set(schema["required"]))
    assert expected_keys.issubset(set(schema["properties"].keys()))


def test_seed_counts(tmp_path, monkeypatch):
    monkeypatch.setenv("MUNIM_VAR", str(tmp_path))
    counts = seed_all(reset=True)
    assert counts["vendors"] == 6
    assert counts["items"] == 14
    assert counts["pos"] == 10
    assert counts["grns"] == 8
    assert counts["bank_txns"] == 30

    engine = get_engine()
    init_db(engine)
    with Session(engine) as session:
        vendors = session.exec(select(Vendor)).all()
        aliases = session.exec(select(VendorAlias)).all()
        banks = session.exec(select(VendorBank)).all()
        items = session.exec(select(Item)).all()
        pos = session.exec(select(PO)).all()
        grns = session.exec(select(GRN)).all()
        txns = session.exec(select(BankTxn)).all()

        assert len(vendors) == 6
        assert len(banks) == 6
        assert any(a.script == "devanagari" for a in aliases)
        assert any(a.script == "latin" for a in aliases)
        assert len(items) == 14
        assert len(pos) == 10
        assert len(grns) == 8
        assert len(txns) == 30
        assert all(len(v.gstin) == 15 for v in vendors)


def test_gstin_generation():
    g = make_fictional_gstin("AABCS1001A")
    assert len(g) == 15
    assert g.startswith("27AABCS1001A1Z")
