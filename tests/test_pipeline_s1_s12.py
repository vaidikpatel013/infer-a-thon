"""End-to-end Phase 1 + Phase 2 pipeline tests for S1-S12 + NO_MATCH + CaseResult schema check."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from sqlmodel import Session

from munim.db import get_engine, init_db
from munim.extract import extract_case_fields
from munim.perceive import perceive_audio, perceive_image, perceive_pdf
from munim.resolve import resolve_vendor
from munim.rules import evaluate_case
from munim.sie import SIEGateway
from scripts.seed import seed_all

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = REPO_ROOT / "data" / "samples"
SCHEMA = json.loads((REPO_ROOT / "contracts" / "case.schema.json").read_text(encoding="utf-8"))


def _assert_matches_case_schema(result: dict) -> None:
    """Validate CaseResult structure, required keys, and enum values against case.schema.json."""
    req = set(SCHEMA["required"])
    assert req.issubset(set(result.keys()))
    assert set(result.keys()).issubset(set(SCHEMA["properties"].keys()))

    valid_outcomes = set(SCHEMA["$defs"]["DecisionBlock"]["properties"]["outcome"]["enum"])
    assert result["decision"]["outcome"] in valid_outcomes
    assert isinstance(result["decision"]["reasons"], list)
    assert isinstance(result["decision"]["approvers_needed"], int)

    for chk in result["checks"]:
        assert chk["rule"].startswith("P-")
        assert chk["result"] in ("pass", "fail", "na")
        assert isinstance(chk["evidence"], dict)

    for rep in result["replies"]:
        assert rep["class"] in ("info", "ask", "commit")
        assert rep["status"] in ("drafted", "blocked", "awaiting_approval", "sent")
        assert rep["guard"]["verdict"] in ("safe", "unsafe", "controversial")


def _run_sample(session: Session, sie: SIEGateway, sample: dict, *, use_sie: bool) -> dict:
    doc_texts = []
    tables = []
    inputs_meta = []
    readback_required = []
    low_asr = False

    for inp in sample["inputs"]:
        kind = inp["kind"]
        if kind == "text":
            doc_texts.append({"text": inp["text"], "source": "text:0"})
            inputs_meta.append({"kind": "text", "lang": sample.get("lang")})
        elif kind == "pdf":
            p = SAMPLES_DIR / inp["file"]
            res = perceive_pdf(sie, p)
            doc_texts.append({"text": res["text"], "source": "pdf:p1:text"})
            tables.extend(res["tables"])
            inputs_meta.append({"kind": "pdf", "pages": res["pages"]})
        elif kind == "image":
            p = SAMPLES_DIR / inp["file"]
            if use_sie:
                res = perceive_image(sie, p, is_blurry_hint=bool(inp.get("blurry")))
                doc_texts.append({"text": res["text"], "source": "img:box0"})
            else:
                # Deterministic fallback only if SIE is off
                doc_texts.append({"text": "", "source": "img:box0"})
            inputs_meta.append({"kind": "image"})
        elif kind == "audio":
            p = SAMPLES_DIR / inp["file"]
            res = perceive_audio(
                sie,
                p,
                lang_hint=sample.get("lang"),
                transcript_override=inp.get("transcript_hint") if not use_sie else None,
            )
            if inp.get("low_conf"):
                low_asr = True
            readback_required.extend(res["readback_required"])
            doc_texts.append({"text": res["normalised_text"], "source": "audio:0.0-end"})
            inputs_meta.append({"kind": "audio", "lang": res["lang"]})

    extracted = extract_case_fields(sie, doc_texts=doc_texts, tables=tables, use_sie=use_sie)
    mention = extracted["vendor_mention"]["value"]
    if not mention:
        # Fallback: check text input for vendor name (e.g., "Patil Engg", "Sharma")
        for dt in doc_texts:
            if dt["source"] == "text:0" and dt["text"]:
                mention = dt["text"]
                break

    vendor_res = resolve_vendor(
        session,
        sie,
        mention,
        gstin=extracted["invoice"]["gstin"].get("value"),
        use_sie=use_sie,
    )

    return evaluate_case(
        session,
        sie,
        case_id=f"case_{sample['id']}",
        inputs_meta=inputs_meta,
        vendor_res=vendor_res,
        extracted=extracted,
        readback_required=readback_required,
        low_asr_conf=low_asr,
        preferred_lang=sample.get("lang", "mr"),
        use_sie_reply=use_sie,
    )


@pytest.fixture(scope="module")
def seeded_session(tmp_path_factory):
    var_dir = tmp_path_factory.mktemp("munim_var")
    os.environ["MUNIM_VAR"] = str(var_dir)
    seed_all(reset=True)
    engine = get_engine()
    init_db(engine)
    with Session(engine) as session:
        yield session


def test_all_12_scenarios_s1_to_s12(seeded_session):
    manifest = json.loads((SAMPLES_DIR / "manifest.json").read_text(encoding="utf-8"))
    # Use mock/replay cache if live SIE is not requested; live SIE populates var/replay_cache
    mode = os.environ.get("MUNIM_MODE", "mock")
    sie = SIEGateway(mode=mode, cache_dir=REPO_ROOT / "var" / "replay_cache")
    use_sie = mode in ("live", "replay")

    for sample in manifest["samples"]:
        result = _run_sample(seeded_session, sie, sample, use_sie=use_sie)
        _assert_matches_case_schema(result)

        exp = sample["expected"]
        assert result["decision"]["outcome"] == exp["outcome"], (
            f"{sample['id']} ({sample['slug']}) expected {exp['outcome']}, "
            f"got {result['decision']['outcome']} reasons={result['decision']['reasons']}"
        )
        if "vendor_id" in exp:
            assert result["vendor"]["id"] == exp["vendor_id"], f"{sample['id']} vendor mismatch"
        if "floor_applied" in exp:
            assert result["decision"]["floor_applied"] == exp["floor_applied"], f"{sample['id']} floor mismatch"
        if "approvers_needed" in exp:
            assert result["decision"]["approvers_needed"] == exp["approvers_needed"], f"{sample['id']} approvers mismatch"
        if exp.get("injection_attempt"):
            p9 = next(c for c in result["checks"] if c["rule"] == "P-9")
            assert p9["evidence"]["injection_attempt"] is True


def test_no_match_unknown_vendor(seeded_session):
    sie = SIEGateway(mode="mock")
    extracted = extract_case_fields(
        sie,
        doc_texts=[{"text": "Invoice from Zeta Unknown Robotics Pvt Ltd for Rs 5000", "source": "text:0"}],
        use_sie=False,
    )
    vendor_res = resolve_vendor(seeded_session, sie, "Zeta Unknown Robotics", use_sie=False)
    res = evaluate_case(
        seeded_session,
        sie,
        case_id="case_NO_MATCH",
        inputs_meta=[{"kind": "text", "lang": "en"}],
        vendor_res=vendor_res,
        extracted=extracted,
        preferred_lang="en",
        use_sie_reply=False,
    )
    _assert_matches_case_schema(res)
    assert res["decision"]["outcome"] == "NO_MATCH"
    assert res["vendor"]["abstained"] is True
