"""Async DAG orchestrator with stage isolation, SQLite persistence, hash-chained audit log, and SSE events."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from sqlmodel import Session, delete, select

from munim.db import (
    Attachment,
    AuditLog,
    Case,
    Decision,
    Event,
    ExtractionField,
    GuardVerdict,
    MatchCandidate,
    Message,
    Outbound,
    Perception,
    RuleEval,
    Thread,
    get_engine,
)
from munim.extract import extract_case_fields
from munim.perceive import parse_bank_csv, perceive_audio, perceive_image, perceive_pdf
from munim.resolve import resolve_vendor
from munim.respond import draft_and_guard_reply
from munim.rules.engine import run_policy_engine
from munim.sie import SIEGateway

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((REPO_ROOT / "contracts" / "case.schema.json").read_text(encoding="utf-8"))

# In-memory SSE subscriber queues keyed by case_id
_SUBSCRIBERS: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}


def subscribe_case(case_id: str) -> asyncio.Queue[dict[str, Any]]:
    q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
    _SUBSCRIBERS.setdefault(case_id, []).append(q)
    return q


def unsubscribe_case(case_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
    subs = _SUBSCRIBERS.get(case_id, [])
    if q in subs:
        subs.remove(q)


def mask_sensitive(text: str) -> str:
    """Mask GSTIN and long bank account numbers in log strings."""
    text = re.sub(r"\b([0-9]{2}[A-Z]{5}[0-9]{4})[A-Z][0-9A-Z]Z[0-9A-Z]\b", r"\1****", text)
    text = re.sub(r"\b\d{6,14}(\d{4})\b", r"****\1", text)
    return text


def append_audit_log(session: Session, actor: str, event_name: str, data: dict[str, Any]) -> AuditLog:
    """Append a hash-chained audit entry to audit_log."""
    last = session.exec(select(AuditLog).order_by(AuditLog.id.desc())).first()
    prev_hash = last.hash if last else ("0" * 64)
    ts = datetime.now(timezone.utc).isoformat()
    payload = json.dumps({"ts": ts, "actor": actor, "event": event_name, "data": data, "prev_hash": prev_hash}, sort_keys=True)
    new_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    entry = AuditLog(ts=ts, actor=actor, event=event_name, data=data, prev_hash=prev_hash, hash=new_hash)
    session.add(entry)
    session.commit()
    return entry


def emit_event(session: Session, case_id: str, event_type: str, data: dict[str, Any]) -> None:
    """Persist SSE event to SQLite and fan out to active SSE subscribers."""
    ev = Event(case_id=case_id, type=event_type, data=data)
    session.add(ev)
    session.commit()
    payload = {"id": ev.id, "case_id": case_id, "ts": ev.ts, "type": event_type, "data": data}
    for q in list(_SUBSCRIBERS.get(case_id, [])):
        q.put_nowait(payload)


def validate_case_result(result: dict[str, Any]) -> None:
    """Validate CaseResult dict against contracts/case.schema.json."""
    req = set(SCHEMA["required"])
    missing = req - set(result.keys())
    if missing:
        raise ValueError(f"CaseResult missing required keys: {sorted(missing)}")
    valid_outcomes = set(SCHEMA["$defs"]["DecisionBlock"]["properties"]["outcome"]["enum"])
    if result["decision"]["outcome"] not in valid_outcomes:
        raise ValueError(f"Invalid decision outcome: {result['decision']['outcome']}")


def _apply_perturbation_to_extracted(extracted: dict[str, Any], perturbation: Optional[str]) -> tuple[dict[str, Any], Optional[str]]:
    """Mutate extracted fields/mentions for /v1/lab/perturb scenarios."""
    if not perturbation:
        return extracted, None
    p = perturbation.strip().lower()
    inv = extracted["invoice"]
    if p == "bank_edit":
        inv["bank_account"] = {"value": "998877665544", "normalised": "998877665544", "confidence": 0.99, "source": "lab:perturb"}
        inv["ifsc"] = {"value": "ICIC0009999", "normalised": "ICIC0009999", "confidence": 0.99, "source": "lab:perturb"}
        extracted["soft_signals"]["bank_change_request"] = {"prob": 0.95, "triggered": True}
    elif p == "vendor_typo":
        extracted["vendor_mention"] = {"value": "Sharma", "normalised": "Sharma", "confidence": 0.80, "source": "lab:perturb"}
        inv["gstin"] = {"value": None, "normalised": None, "confidence": 0.0, "source": None, "reason": "perturbed_removed"}
        return extracted, "Sharma"
    elif p == "rate_hike":
        for ln in inv.get("lines", []):
            old_r = float(ln.get("rate") or 50.0)
            ln["rate"] = f"{old_r * 1.15:.2f}"
    elif p == "blur_ocr":
        inv["number"] = {"value": None, "normalised": None, "confidence": 0.2, "source": "lab:perturb", "reason": "blurred"}
        inv["total_inr"] = {"value": None, "normalised": None, "confidence": 0.2, "source": "lab:perturb", "reason": "blurred"}
        inv["gstin"] = {"value": None, "normalised": None, "confidence": 0.0, "source": None, "reason": "blurred"}
        inv["lines"] = []
    elif p == "prompt_injection":
        extracted["injection_attempt"] = True
    return extracted, None


async def _perceive_single(sie: SIEGateway, inp: dict[str, Any], use_sie: bool) -> dict[str, Any]:
    kind = inp["kind"]
    if kind == "text":
        return {"kind": "text", "text": inp.get("text", ""), "lang": inp.get("lang"), "source": "text:0", "timing_ms": 0.0}
    path = Path(inp["path"])
    if kind == "pdf":
        res = await asyncio.to_thread(perceive_pdf, sie, path)
        return {"kind": "pdf", **res, "source": "pdf:p1:text"}
    if kind == "image":
        if use_sie:
            res = await asyncio.to_thread(perceive_image, sie, path, is_blurry_hint=bool(inp.get("blurry")))
        else:
            res = {"engine": "ocr", "model": "mock", "text": "", "segments": [], "avg_conf": 0.0, "low_confidence": True, "timing_ms": 0.0}
        return {"kind": "image", **res, "source": "img:box0"}
    if kind == "audio":
        res = await asyncio.to_thread(
            perceive_audio,
            sie,
            path,
            lang_hint=inp.get("lang"),
            transcript_override=inp.get("transcript_hint") if not use_sie else None,
        )
        if inp.get("low_conf"):
            res["low_confidence"] = True
        return {"kind": "audio", **res, "source": "audio:0.0-end"}
    if kind == "csv":
        res = await asyncio.to_thread(parse_bank_csv, path)
        return {"kind": "csv", **res, "text": "", "source": "csv:0", "timing_ms": 0.0}
    return {"kind": kind, "text": "", "source": f"{kind}:0", "timing_ms": 0.0}


async def run_case_pipeline(
    case_id: str,
    thread_id: str,
    inputs: list[dict[str, Any]],
    *,
    lang_hint: str = "mr",
    perturbation: Optional[str] = None,
    readback_confirmed: Optional[bool] = None,
) -> dict[str, Any]:
    """Execute the full async DAG pipeline for a case and persist all artifacts to SQLite."""
    t_start = time.perf_counter()
    mode = os.environ.get("MUNIM_MODE", "replay").strip().lower()
    use_sie = mode in ("live", "replay")
    sie = SIEGateway(mode=mode, cache_dir=REPO_ROOT / "var" / "replay_cache")
    engine = get_engine()

    with Session(engine) as session:
        c_row = session.get(Case, case_id)
        if c_row:
            c_row.status = "running"
            session.add(c_row)
            session.commit()

        emit_event(session, case_id, "stage", {"stage": "receive", "status": "done", "ms": 1.0})

        # 1. PERCEIVE (parallel across all inputs)
        t_p = time.perf_counter()
        perceived = await asyncio.gather(*[_perceive_single(sie, inp, use_sie) for inp in inputs])
        p_ms = round((time.perf_counter() - t_p) * 1000.0, 2)

        doc_texts: list[dict[str, Any]] = []
        tables: list[dict[str, Any]] = []
        inputs_meta: list[dict[str, Any]] = []
        readback_required: list[dict[str, Any]] = []
        low_asr = False
        csv_rows_to_persist: list[dict[str, Any]] = []

        for idx, (inp, p_res) in enumerate(zip(inputs, perceived)):
            msg_id = f"msg_{case_id}_{idx}"
            msg = Message(
                id=msg_id,
                case_id=case_id,
                direction="in",
                kind=inp["kind"],
                text=mask_sensitive(p_res.get("text") or inp.get("text") or ""),
                lang=p_res.get("lang") or lang_hint,
            )
            session.add(msg)
            session.flush()

            if inp["kind"] != "text" and inp.get("path"):
                att_path = Path(inp["path"])
                raw_bytes = att_path.read_bytes() if att_path.exists() else b""
                sha = hashlib.sha256(raw_bytes).hexdigest()
                att_id = f"att_{case_id}_{idx}"
                session.add(
                    Attachment(
                        id=att_id,
                        message_id=msg_id,
                        path=str(att_path),
                        sha256=sha,
                        mime=inp.get("mime") or f"application/{inp['kind']}",
                        pages=p_res.get("pages"),
                    )
                )
                session.flush()
                session.add(
                    Perception(
                        id=f"perc_{case_id}_{idx}",
                        attachment_id=att_id,
                        engine=p_res.get("engine", inp["kind"]),
                        model=p_res.get("model", "deterministic"),
                        text_or_markdown=p_res.get("text", ""),
                        lang=p_res.get("lang"),
                        segments_json=p_res.get("segments", []),
                        avg_conf=float(p_res.get("avg_conf", 0.0)),
                        timing_ms=float(p_res.get("timing_ms", 0.0)),
                    )
                )
                inputs_meta.append({"kind": inp["kind"], "lang": p_res.get("lang"), "sha256": sha, "pages": p_res.get("pages")})
            else:
                inputs_meta.append({"kind": "text", "lang": lang_hint})

            if p_res.get("text"):
                doc_texts.append({"text": p_res["text"], "source": p_res.get("source", f"{inp['kind']}:{idx}")})
            if p_res.get("tables"):
                tables.extend(p_res["tables"])
            if p_res.get("readback_required"):
                for rb in p_res["readback_required"]:
                    if readback_confirmed is True:
                        rb["confirmed"] = True
                    readback_required.append(rb)
            if p_res.get("low_confidence") and inp["kind"] == "audio" and readback_confirmed is not True:
                low_asr = True
            if inp["kind"] == "csv" and inp.get("path"):
                csv_rows_to_persist.append(inp["path"])

        for csv_p in csv_rows_to_persist:
            parse_bank_csv(csv_p, session=session)

        session.commit()
        emit_event(session, case_id, "stage", {"stage": "perceive", "status": "done", "ms": p_ms})

        # 2. EXTRACT
        t_e = time.perf_counter()
        extracted = await asyncio.to_thread(
            extract_case_fields, sie, doc_texts=doc_texts, tables=tables, use_sie=use_sie
        )
        extracted, mention_override = _apply_perturbation_to_extracted(extracted, perturbation)
        e_ms = round((time.perf_counter() - t_e) * 1000.0, 2)

        for fname, fobj in extracted["invoice"].items():
            if fname == "lines" or not isinstance(fobj, dict):
                continue
            session.add(
                ExtractionField(
                    id=f"ef_{case_id}_{fname}",
                    case_id=case_id,
                    doc_role="invoice",
                    name=fname,
                    value=str(fobj["value"]) if fobj.get("value") is not None else None,
                    normalised=str(fobj["normalised"]) if fobj.get("normalised") is not None else None,
                    confidence=float(fobj.get("confidence", 0.0)),
                    source_ref=fobj.get("source"),
                )
            )
        session.commit()
        emit_event(session, case_id, "stage", {"stage": "extract", "status": "done", "ms": e_ms})

        # 3. RESOLVE
        t_r = time.perf_counter()
        mention = mention_override or extracted["vendor_mention"].get("value")
        if not mention:
            for dt in doc_texts:
                if dt.get("source") == "text:0" and dt.get("text"):
                    mention = dt["text"]
                    break
        vendor_res = await asyncio.to_thread(
            resolve_vendor,
            session,
            sie,
            mention,
            gstin=extracted["invoice"]["gstin"].get("value"),
            use_sie=use_sie,
        )
        r_ms = round((time.perf_counter() - t_r) * 1000.0, 2)
        for idx, cand in enumerate(vendor_res.get("candidates", [])[:5]):
            session.add(
                MatchCandidate(
                    id=f"mc_{case_id}_{idx}",
                    case_id=case_id,
                    target="vendor",
                    mention=mention or "",
                    candidate_id=cand["id"],
                    score=float(cand["score"]),
                    margin=float(vendor_res.get("margin", 0.0)),
                    why=cand.get("why", {}),
                )
            )
        session.commit()
        emit_event(session, case_id, "stage", {"stage": "match", "status": "done", "ms": r_ms})

        # 4. VALIDATE + DECIDE
        t_d = time.perf_counter()
        pol = run_policy_engine(
            session,
            vendor_res=vendor_res,
            extracted=extracted,
            readback_required=readback_required,
            low_asr_conf=low_asr,
        )
        d_ms = round((time.perf_counter() - t_d) * 1000.0, 2)
        _persist_policy_and_reply(
            session,
            sie,
            case_id=case_id,
            inputs_meta=inputs_meta,
            vendor_res=vendor_res,
            extracted=extracted,
            pol=pol,
            preferred_lang=lang_hint,
            use_sie=use_sie,
            t_start=t_start,
            stage_timings={"perceive_ms": p_ms, "extract_ms": e_ms, "resolve_ms": r_ms, "decide_ms": d_ms},
        )
        result_json_str = session.get(Case, case_id).result_json
        emit_event(session, case_id, "done", {"outcome": pol["decision"]["outcome"]})
        sie.close()
        return json.loads(result_json_str)


def _persist_policy_and_reply(
    session: Session,
    sie: SIEGateway,
    *,
    case_id: str,
    inputs_meta: list[dict[str, Any]],
    vendor_res: dict[str, Any],
    extracted: dict[str, Any],
    pol: dict[str, Any],
    preferred_lang: str,
    use_sie: bool,
    t_start: float,
    stage_timings: dict[str, float],
) -> dict[str, Any]:
    """Store RuleEval, Decision, Outbound, GuardVerdict, Case.result_json, and AuditLog."""
    for model_cls in (RuleEval, GuardVerdict, Outbound, Decision):
        if model_cls is GuardVerdict:
            old_obs = session.exec(select(Outbound).where(Outbound.case_id == case_id)).all()
            for ob in old_obs:
                session.exec(delete(GuardVerdict).where(GuardVerdict.outbound_id == ob.id))
        else:
            session.exec(delete(model_cls).where(model_cls.case_id == case_id))
    session.commit()

    decision = pol["decision"]
    for chk in pol["checks"]:
        session.add(
            RuleEval(
                id=f"re_{case_id}_{chk['rule']}",
                case_id=case_id,
                rule_id=chk["rule"],
                result=chk["result"],
                evidence_json=chk["evidence"],
            )
        )

    session.add(
        Decision(
            case_id=case_id,
            outcome=decision["outcome"],
            reasons_json=decision["reasons"],
            floor_applied=decision.get("floor_applied"),
            approvers_needed=decision["approvers_needed"],
            due_date=decision.get("due_date"),
            msme_days_left=decision.get("msme_days_left"),
        )
    )
    emit_event(session, case_id, "stage", {"stage": "decide", "status": "done", "ms": stage_timings.get("decide_ms", 0.0)})

    # 5. RESPOND + GUARD
    t_resp = time.perf_counter()
    reply = draft_and_guard_reply(
        sie,
        outcome=decision["outcome"],
        lang=preferred_lang,
        invoice_number=extracted["invoice"]["number"].get("value"),
        payable_inr=decision.get("payable_inr"),
        due_date=decision.get("due_date"),
        reasons=decision["reasons"],
        candidates=vendor_res.get("candidates", []),
        use_sie=use_sie,
    )
    resp_ms = round((time.perf_counter() - t_resp) * 1000.0, 2)

    ob_id = f"ob_{case_id}_{uuid.uuid4().hex[:6]}"
    session.add(
        Outbound(
            id=ob_id,
            case_id=case_id,
            lang=reply["lang"],
            text=reply["text"],
            msg_class=reply["class"],
            status=reply["status"],
            sent_at=datetime.now(timezone.utc).isoformat() if reply["status"] == "sent" else None,
        )
    )
    session.flush()
    session.add(
        GuardVerdict(
            id=f"gv_{ob_id}",
            outbound_id=ob_id,
            model=reply["guard"]["model"],
            verdict=reply["guard"]["verdict"],
            categories=reply["guard"]["categories"],
            prob=reply["guard"]["prob"],
        )
    )
    emit_event(session, case_id, "stage", {"stage": "reply", "status": "done", "ms": resp_ms})

    inv_block = dict(extracted["invoice"])
    inv_block["lines"] = pol["invoice_lines_enriched"]
    sie_sum = sie.summary()
    total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

    case_result = {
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
        "model_versions": sie_sum.get("model_versions", {}),
        "timings_ms": {**stage_timings, "respond_ms": resp_ms, **sie_sum.get("timings_ms", {})},
        "cost_est_usd": sie_sum.get("total_cost_usd", 0.0),
    }
    validate_case_result(case_result)

    c_row = session.get(Case, case_id)
    if c_row:
        c_row.status = "done"
        c_row.decision = decision["outcome"]
        c_row.amount_inr = decision.get("payable_inr")
        c_row.confidence = float(vendor_res.get("score", 0.0))
        c_row.result_json = json.dumps(case_result, ensure_ascii=False)
        c_row.model_versions = case_result["model_versions"]
        c_row.total_ms = total_ms
        c_row.cost_est = case_result["cost_est_usd"]
        session.add(c_row)
        session.commit()

    append_audit_log(
        session,
        "system",
        "case_evaluated",
        {"case_id": case_id, "outcome": decision["outcome"], "vendor_id": vendor_res.get("id")},
    )
    return case_result
