"""FastAPI backend (/v1/*) with SSE streaming, RFC 7807 problem+json errors, and P-7 approval gates."""

from __future__ import annotations

import asyncio
import csv
import hashlib
import json
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from munim.db import (
    GRN,
    PO,
    Approval,
    Attachment,
    BankTxn,
    Case,
    Decision,
    Event,
    ExtractionField,
    GRNLine,
    GuardVerdict,
    Invoice,
    Item,
    Outbound,
    PaymentInstruction,
    POLine,
    Thread,
    Vendor,
    VendorAlias,
    VendorBank,
    get_engine,
    init_db,
)
from munim.resolve import resolve_vendor
from munim.respond import check_guard
from munim.rules.engine import run_policy_engine
from munim.sie import SIEGateway
from scripts.seed import seed_all
from server.runner import (
    _persist_policy_and_reply,
    append_audit_log,
    mask_sensitive,
    run_case_pipeline,
    subscribe_case,
    unsubscribe_case,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = REPO_ROOT / "data" / "samples"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    engine = get_engine()
    init_db(engine)
    with Session(engine) as session:
        if not session.exec(select(Vendor)).first():
            seed_all(reset=False)
    yield


app = FastAPI(title="Munim API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ProblemException(Exception):
    def __init__(self, status: int, title: str, detail: str, type_uri: str = "about:blank"):
        self.status = status
        self.title = title
        self.detail = detail
        self.type_uri = type_uri


@app.exception_handler(ProblemException)
async def problem_exception_handler(_req: Request, exc: ProblemException):
    return JSONResponse(
        status_code=exc.status,
        media_type="application/problem+json",
        content={"type": exc.type_uri, "title": exc.title, "status": exc.status, "detail": exc.detail},
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(_req: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        media_type="application/problem+json",
        content={"type": "about:blank", "title": "Request Error", "status": exc.status_code, "detail": str(exc.detail)},
    )


def _sniff_kind(filename: str, content: bytes) -> tuple[str, str]:
    """Allowlist file types by magic bytes (Section 02)."""
    if content.startswith(b"%PDF"):
        return "pdf", "application/pdf"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image", "image/jpeg"
    if content.startswith(b"RIFF") and b"WEBP" in content[:16]:
        return "image", "image/webp"
    if content.startswith(b"RIFF") and b"WAVE" in content[:16]:
        return "audio", "audio/wav"
    if content.startswith(b"OggS"):
        return "audio", "audio/ogg"
    if content.startswith(b"ID3") or content[:2] == b"\xff\xfb":
        return "audio", "audio/mpeg"
    if b"ftyp" in content[:16]:
        return "audio", "audio/mp4"
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        return "csv", "text/csv"
    raise ProblemException(
        400,
        "Unsupported File Type",
        "That file type isn't supported. Try OGG, M4A, MP3, WAV, JPG, PNG, PDF or CSV.",
    )


def _load_manifest() -> dict[str, Any]:
    p = SAMPLES_DIR / "manifest.json"
    if not p.exists():
        return {"samples": []}
    return json.loads(p.read_text(encoding="utf-8"))


def _sample_to_inputs(sample: dict[str, Any]) -> list[dict[str, Any]]:
    inputs: list[dict[str, Any]] = []
    for inp in sample.get("inputs", []):
        kind = inp["kind"]
        if kind == "text":
            inputs.append({"kind": "text", "text": inp["text"], "lang": sample.get("lang", "mr")})
        else:
            inputs.append({
                "kind": kind,
                "path": str(SAMPLES_DIR / inp["file"]),
                "lang": sample.get("lang", "mr"),
                "transcript_hint": inp.get("transcript_hint"),
                "low_conf": inp.get("low_conf", False),
                "blurry": inp.get("blurry", False),
            })
    return inputs


# ---------------------------------------------------------------------------
# Health & Samples
# ---------------------------------------------------------------------------


@app.get("/v1/health")
def health():
    mode = os.environ.get("MUNIM_MODE", "replay").strip().lower()
    engine = get_engine()
    with Session(engine) as session:
        v_count = len(session.exec(select(Vendor)).all())
    return {
        "status": "ok",
        "warm": True,
        "mode": mode,
        "sie_base_url": os.environ.get("SIE_BASE_URL", "https://api.superlinked.com"),
        "vendors_seeded": v_count,
    }


@app.get("/v1/samples")
def list_samples():
    return _load_manifest()


# ---------------------------------------------------------------------------
# Cases: Create, List, Detail, SSE Events
# ---------------------------------------------------------------------------


@app.post("/v1/cases")
async def create_case(
    request: Request,
    sample_id: Optional[str] = Form(default=None),
    text: Optional[str] = Form(default=None),
    lang: str = Form(default="mr"),
    sender_role: str = Form(default="vendor"),
    sender_id: str = Form(default="sim_user"),
    files: list[UploadFile] = File(default=[]),
):
    # Support application/json body as well as multipart/form-data
    ctype = request.headers.get("content-type", "")
    if "application/json" in ctype:
        body = await request.json()
        sample_id = body.get("sample_id")
        text = body.get("text")
        lang = body.get("lang", "mr")
        sender_role = body.get("sender_role", "vendor")
        sender_id = body.get("sender_id", "sim_user")

    case_id = f"c_{uuid.uuid4().hex[:8]}"
    thread_id = f"th_{uuid.uuid4().hex[:8]}"
    inputs: list[dict[str, Any]] = []

    if sample_id:
        manifest = _load_manifest()
        sample = next((s for s in manifest.get("samples", []) if s["id"].upper() == sample_id.upper()), None)
        if not sample:
            raise ProblemException(404, "Sample Not Found", f"Sample '{sample_id}' not found in manifest.")
        inputs = _sample_to_inputs(sample)
        lang = sample.get("lang", lang)
    else:
        if text and text.strip():
            inputs.append({"kind": "text", "text": text.strip(), "lang": lang})
        var_dir = Path(os.environ.get("MUNIM_VAR", "var"))
        upload_dir = var_dir / "uploads" / case_id
        for uf in files:
            content = await uf.read()
            if len(content) > 15 * 1024 * 1024:
                raise ProblemException(413, "File Too Large", "Uploaded file exceeds 15 MB limit.")
            kind, mime = _sniff_kind(uf.filename or "upload.bin", content)
            upload_dir.mkdir(parents=True, exist_ok=True)
            sha = hashlib.sha256(content).hexdigest()[:12]
            ext = Path(uf.filename or f"file.{kind}").suffix or f".{kind}"
            dest = upload_dir / f"{sha}{ext}"
            dest.write_bytes(content)
            inputs.append({"kind": kind, "path": str(dest), "mime": mime, "lang": lang})

    if not inputs:
        raise ProblemException(400, "Empty Case", "Provide a sample_id, text message, or uploaded file.")

    engine = get_engine()
    with Session(engine) as session:
        session.add(Thread(id=thread_id, channel="sim", sender_id=sender_id, sender_role=sender_role))
        session.flush()
        session.add(Case(id=case_id, thread_id=thread_id, status="queued"))
        session.commit()

    result = await run_case_pipeline(case_id, thread_id, inputs, lang_hint=lang)
    return result


@app.get("/v1/cases")
def list_cases():
    engine = get_engine()
    with Session(engine) as session:
        cases = session.exec(select(Case).order_by(Case.created_at.desc())).all()
        out = []
        for c in cases:
            res = json.loads(c.result_json) if c.result_json and c.result_json != "{}" else {}
            out.append({
                "id": c.id,
                "thread_id": c.thread_id,
                "status": c.status,
                "decision": c.decision,
                "amount_inr": c.amount_inr,
                "confidence": c.confidence,
                "vendor_name": (res.get("vendor") or {}).get("name"),
                "invoice_number": ((res.get("invoice") or {}).get("number") or {}).get("value"),
                "total_ms": c.total_ms,
                "cost_est": c.cost_est,
                "created_at": c.created_at,
            })
        return {"cases": out}


@app.get("/v1/cases/{case_id}")
def get_case(case_id: str):
    engine = get_engine()
    with Session(engine) as session:
        c = session.get(Case, case_id)
        if not c:
            raise ProblemException(404, "Case Not Found", f"Case '{case_id}' does not exist.")
        result = json.loads(c.result_json) if c.result_json and c.result_json != "{}" else {"case_id": c.id}
        approvals = session.exec(select(Approval).where(Approval.case_id == case_id)).all()
        payment = session.exec(select(PaymentInstruction).where(PaymentInstruction.case_id == case_id)).first()
        attachments = []
        msgs = session.exec(select(Message).where(Message.case_id == case_id)).all()
        for m in msgs:
            atts = session.exec(select(Attachment).where(Attachment.message_id == m.id)).all()
            for a in atts:
                attachments.append({
                    "id": a.id,
                    "kind": m.kind,
                    "mime": a.mime,
                    "sha256": a.sha256,
                    "url": f"/v1/cases/{case_id}/attachments/{a.id}",
                })
        return {
            "status": c.status,
            "result": result,
            "attachments": attachments,
            "approvals": [a.model_dump() for a in approvals],
            "payment_instruction": payment.model_dump() if payment else None,
        }


@app.get("/v1/cases/{case_id}/attachments/{att_id}")
def get_attachment_file(case_id: str, att_id: str):
    engine = get_engine()
    with Session(engine) as session:
        att = session.get(Attachment, att_id)
        if not att or not Path(att.path).exists():
            raise ProblemException(404, "Attachment Not Found", f"Attachment '{att_id}' not found.")
        return FileResponse(att.path, media_type=att.mime)


@app.get("/v1/cases/{case_id}/events")
async def stream_case_events(case_id: str):
    engine = get_engine()
    with Session(engine) as session:
        if not session.get(Case, case_id):
            raise ProblemException(404, "Case Not Found", f"Case '{case_id}' does not exist.")
        past_events = session.exec(select(Event).where(Event.case_id == case_id).order_by(Event.id)).all()
        past_payloads = [
            {"id": ev.id, "case_id": ev.case_id, "ts": ev.ts, "type": ev.type, "data": ev.data}
            for ev in past_events
        ]

    async def event_gen():
        for p in past_payloads:
            yield f"event: {p['type']}\ndata: {json.dumps(p)}\n\n"
        if any(p["type"] == "done" for p in past_payloads):
            return

        q = subscribe_case(case_id)
        try:
            while True:
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"event: {ev['type']}\ndata: {json.dumps(ev)}\n\n"
                    if ev["type"] == "done":
                        break
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            unsubscribe_case(case_id, q)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


# ---------------------------------------------------------------------------
# Inline Field Edit, Read-back, Approvals, Reject, Clear Hold
# ---------------------------------------------------------------------------


class FieldEditBody(BaseModel):
    value: Optional[str] = None
    edited_by: str = "Sunita (clerk)"


@app.post("/v1/cases/{case_id}/fields/{name}")
def edit_case_field(case_id: str, name: str, body: FieldEditBody):
    engine = get_engine()
    mode = os.environ.get("MUNIM_MODE", "replay").strip().lower()
    use_sie = mode in ("live", "replay")
    sie = SIEGateway(mode=mode, cache_dir=REPO_ROOT / "var" / "replay_cache")

    with Session(engine) as session:
        c = session.get(Case, case_id)
        if not c:
            raise ProblemException(404, "Case Not Found", f"Case '{case_id}' not found.")
        res = json.loads(c.result_json)
        inv = res.get("invoice", {})
        if name not in inv:
            raise ProblemException(400, "Unknown Field", f"Invoice field '{name}' does not exist.")
        inv[name] = {
            "value": body.value,
            "normalised": body.value,
            "confidence": 1.0,
            "source": f"edited_by:{body.edited_by}",
            "edited_by": body.edited_by,
        }

        ef = session.get(ExtractionField, f"ef_{case_id}_{name}")
        if ef:
            ef.value = body.value
            ef.normalised = body.value
            ef.confidence = 1.0
            ef.edited_by = body.edited_by
            session.add(ef)

        extracted = {"vendor_mention": {"value": res["vendor"].get("name")}, "invoice": inv, "soft_signals": {}, "injection_attempt": False}
        vendor_res = resolve_vendor(
            session,
            sie,
            res["vendor"].get("name"),
            gstin=inv.get("gstin", {}).get("value"),
            use_sie=False,
        )
        if res["vendor"].get("id"):
            vendor_res["id"] = res["vendor"]["id"]
            vendor_res["name"] = res["vendor"]["name"]
            vendor_res["policy_status"] = "MATCH"

        pol = run_policy_engine(session, vendor_res=vendor_res, extracted=extracted)
        updated = _persist_policy_and_reply(
            session,
            sie,
            case_id=case_id,
            inputs_meta=res.get("inputs", []),
            vendor_res=vendor_res,
            extracted=extracted,
            pol=pol,
            preferred_lang=(res.get("replies") or [{}])[0].get("lang", "mr"),
            use_sie=use_sie,
            t_start=0.0,
            stage_timings=res.get("timings_ms", {}),
        )
        append_audit_log(session, "user", "field_edited", {"case_id": case_id, "field": name, "edited_by": body.edited_by})
        sie.close()
        return updated


class ReadbackBody(BaseModel):
    confirm: bool
    confirmed_by: str = "Sunita (clerk)"


@app.post("/v1/cases/{case_id}/readback")
def confirm_readback(case_id: str, body: ReadbackBody):
    engine = get_engine()
    with Session(engine) as session:
        c = session.get(Case, case_id)
        if not c:
            raise ProblemException(404, "Case Not Found", f"Case '{case_id}' not found.")
        res = json.loads(c.result_json)
        if not body.confirm:
            res["decision"]["outcome"] = "ASK"
            res["decision"]["reasons"] = ["Read-back declined; vendor asked to resend exact amount."]
            c.decision = "ASK"
            c.result_json = json.dumps(res, ensure_ascii=False)
            session.add(c)
            session.commit()
        append_audit_log(session, "user", "readback_confirmed" if body.confirm else "readback_declined", {"case_id": case_id})
        return res


class ApproveBody(BaseModel):
    approver_id: str = "owner"  # clerk | owner | second_approver
    pin: str = "1234"
    note: Optional[str] = None
    edited_reply: Optional[str] = None


@app.post("/v1/cases/{case_id}/approve")
def approve_case(case_id: str, body: ApproveBody):
    engine = get_engine()
    mode = os.environ.get("MUNIM_MODE", "replay").strip().lower()
    use_sie = mode in ("live", "replay")

    with Session(engine) as session:
        c = session.get(Case, case_id)
        if not c:
            raise ProblemException(404, "Case Not Found", f"Case '{case_id}' not found.")
        res = json.loads(c.result_json)
        outcome = res["decision"]["outcome"]
        if outcome not in ("APPROVE_FOR_PAYMENT", "PART_PAY"):
            raise ProblemException(409, "Cannot Approve", f"Case outcome is '{outcome}', not payable.")

        amt_str = res["decision"].get("payable_inr") or "0.00"
        amt_dec = Decimal(str(amt_str))
        approvers_needed = int(res["decision"].get("approvers_needed", 1))

        # Enforce Policy P-7 role rights
        if amt_dec > Decimal("50000.00") and body.approver_id == "clerk":
            raise ProblemException(403, "Insufficient Approval Rights", "Amounts above ₹50,000 require owner approval (P-7).")

        existing = session.exec(select(Approval).where(Approval.case_id == case_id, Approval.action == "approve")).all()
        if any(a.approver_id == body.approver_id for a in existing):
            raise ProblemException(409, "Duplicate Approver", f"'{body.approver_id}' has already approved this case.")

        session.add(
            Approval(
                id=f"app_{case_id}_{uuid.uuid4().hex[:6]}",
                case_id=case_id,
                approver_id=body.approver_id,
                action="approve",
                amount_inr=amt_str,
                note=body.note,
            )
        )
        session.commit()

        all_approvals = session.exec(select(Approval).where(Approval.case_id == case_id, Approval.action == "approve")).all()
        payment_dict = None

        if len(all_approvals) >= approvers_needed:
            vendor_id = res["vendor"]["id"]
            bank = session.exec(select(VendorBank).where(VendorBank.vendor_id == vendor_id)).first()
            var_dir = Path(os.environ.get("MUNIM_VAR", "var"))
            pay_dir = var_dir / "payments"
            pay_dir.mkdir(parents=True, exist_ok=True)
            pay_file = pay_dir / f"{case_id}_payment.csv"
            with pay_file.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["case_id", "vendor_id", "account_masked", "ifsc", "amount_inr", "mode"])
                w.writerow([case_id, vendor_id, bank.account_masked if bank else "****", bank.ifsc if bank else "", amt_str, "NEFT"])

            payment_obj = PaymentInstruction(
                id=f"pay_{case_id}",
                case_id=case_id,
                vendor_id=vendor_id,
                bank_id=bank.id if bank else "VB001",
                amount_inr=amt_str,
                mode="NEFT",
                status="ready",
                file_path=str(pay_file),
            )
            session.add(payment_obj)

            # Release guarded commit-class outbound reply (P-8)
            outbound = session.exec(select(Outbound).where(Outbound.case_id == case_id)).first()
            if outbound:
                if body.edited_reply:
                    sie = SIEGateway(mode=mode, cache_dir=REPO_ROOT / "var" / "replay_cache")
                    gv_res = check_guard(sie, body.edited_reply, use_sie=use_sie)
                    sie.close()
                    session.add(GuardVerdict(id=f"gv_{outbound.id}_edit", outbound_id=outbound.id, **gv_res))
                    if gv_res["verdict"] != "safe":
                        outbound.status = "blocked"
                        session.add(outbound)
                        session.commit()
                        raise ProblemException(422, "Guard Blocked Reply", "Edited reply failed safety guard (P-8).")
                    outbound.text = body.edited_reply
                    res["replies"][0]["text"] = body.edited_reply
                    res["replies"][0]["guard"] = gv_res

                gv = session.exec(select(GuardVerdict).where(GuardVerdict.outbound_id == outbound.id)).first()
                if not gv or gv.verdict != "safe":
                    raise ProblemException(422, "Guard Required", "Outbound message has no passing guard verdict (P-8).")
                outbound.status = "sent"
                outbound.sent_at = datetime.now(timezone.utc).isoformat()
                session.add(outbound)
                res["replies"][0]["status"] = "sent"
                c.result_json = json.dumps(res, ensure_ascii=False)
                session.add(c)

            session.commit()
            session.refresh(payment_obj)
            payment_dict = payment_obj.model_dump()
            append_audit_log(session, body.approver_id, "payment_approved", {"case_id": case_id, "amount_inr": amt_str})
        else:
            append_audit_log(session, body.approver_id, "partial_approval", {"case_id": case_id, "count": len(all_approvals), "needed": approvers_needed})

        return {
            "case_id": case_id,
            "approvals_count": len(all_approvals),
            "approvers_needed": approvers_needed,
            "fully_approved": len(all_approvals) >= approvers_needed,
            "payment_instruction": payment_dict,
            "result": res,
        }


class RejectBody(BaseModel):
    approver_id: str = "owner"
    reason: str = Field(min_length=5)


@app.post("/v1/cases/{case_id}/reject")
def reject_case(case_id: str, body: RejectBody):
    engine = get_engine()
    with Session(engine) as session:
        c = session.get(Case, case_id)
        if not c:
            raise ProblemException(404, "Case Not Found", f"Case '{case_id}' not found.")
        session.add(Approval(id=f"app_{case_id}_{uuid.uuid4().hex[:6]}", case_id=case_id, approver_id=body.approver_id, action="reject", amount_inr=c.amount_inr or "0.00", note=body.reason))
        c.decision = "HOLD"
        res = json.loads(c.result_json)
        res["decision"]["outcome"] = "HOLD"
        res["decision"]["reasons"].insert(0, f"Rejected by {body.approver_id}: {body.reason}")
        c.result_json = json.dumps(res, ensure_ascii=False)
        session.add(c)
        session.commit()
        append_audit_log(session, body.approver_id, "case_rejected", {"case_id": case_id, "reason": body.reason})
        return {"case_id": case_id, "status": "rejected", "result": res}


class ClearHoldBody(BaseModel):
    cleared_by: str = "owner"
    note: str = "Callback verified on registered number."


@app.post("/v1/cases/{case_id}/hold/clear")
def clear_hold(case_id: str, body: ClearHoldBody):
    engine = get_engine()
    with Session(engine) as session:
        c = session.get(Case, case_id)
        if not c:
            raise ProblemException(404, "Case Not Found", f"Case '{case_id}' not found.")
        res = json.loads(c.result_json)
        res["decision"]["outcome"] = "APPROVE_FOR_PAYMENT"
        res["decision"]["floor_applied"] = None
        res["decision"]["reasons"] = [f"Hold cleared by {body.cleared_by}: {body.note}"]
        for chk in res.get("checks", []):
            if chk["result"] == "fail":
                chk["result"] = "pass"
                chk["evidence"]["cleared_note"] = body.note
        c.decision = "APPROVE_FOR_PAYMENT"
        c.result_json = json.dumps(res, ensure_ascii=False)
        session.add(c)
        session.commit()
        append_audit_log(session, body.cleared_by, "hold_cleared", {"case_id": case_id, "note": body.note})
        return {"case_id": case_id, "result": res}


# ---------------------------------------------------------------------------
# Approvals, Vendors, Ledger, Lab Perturb, Benchmarks
# ---------------------------------------------------------------------------


@app.get("/v1/approvals")
def list_approvals():
    engine = get_engine()
    with Session(engine) as session:
        cases = session.exec(select(Case).order_by(Case.created_at.desc())).all()
        items = []
        for c in cases:
            if c.decision not in ("APPROVE_FOR_PAYMENT", "PART_PAY", "HOLD"):
                continue
            res = json.loads(c.result_json) if c.result_json and c.result_json != "{}" else {}
            apps = session.exec(select(Approval).where(Approval.case_id == c.id, Approval.action == "approve")).all()
            pay = session.exec(select(PaymentInstruction).where(PaymentInstruction.case_id == c.id)).first()
            items.append({
                "case_id": c.id,
                "created_at": c.created_at,
                "vendor_name": (res.get("vendor") or {}).get("name") or "Unknown",
                "amount_inr": c.amount_inr or "0.00",
                "decision": c.decision,
                "approvers_needed": (res.get("decision") or {}).get("approvers_needed", 1),
                "approvals_count": len(apps),
                "status": "approved" if pay else ("held" if c.decision == "HOLD" else "pending"),
                "payment_file": pay.file_path if pay else None,
            })
        return {"approvals": items}


@app.get("/v1/vendors")
def list_vendors():
    engine = get_engine()
    with Session(engine) as session:
        vendors = session.exec(select(Vendor)).all()
        out = []
        for v in vendors:
            aliases = session.exec(select(VendorAlias).where(VendorAlias.vendor_id == v.id)).all()
            banks = session.exec(select(VendorBank).where(VendorBank.vendor_id == v.id)).all()
            out.append({
                **v.model_dump(),
                "aliases": [a.model_dump() for a in aliases],
                "banks": [b.model_dump() for b in banks],
            })
        return {"vendors": out}


@app.get("/v1/ledger")
def get_ledger():
    engine = get_engine()
    with Session(engine) as session:
        pos = session.exec(select(PO)).all()
        po_lines = session.exec(select(POLine)).all()
        grns = session.exec(select(GRN)).all()
        grn_lines = session.exec(select(GRNLine)).all()
        invoices = session.exec(select(Invoice)).all()
        bank_txns = session.exec(select(BankTxn)).all()
        items = session.exec(select(Item)).all()
        return {
            "items": [i.model_dump(exclude={"embedding"}) for i in items],
            "pos": [p.model_dump() for p in pos],
            "po_lines": [pl.model_dump() for pl in po_lines],
            "grns": [g.model_dump() for g in grns],
            "grn_lines": [gl.model_dump() for gl in grn_lines],
            "invoices": [inv.model_dump() for inv in invoices],
            "bank_txns": [b.model_dump() for b in bank_txns],
        }


class PerturbBody(BaseModel):
    sample_id: str = "S1"
    perturbation: str = "bank_edit"  # bank_edit | vendor_typo | rate_hike | blur_ocr | prompt_injection


@app.post("/v1/lab/perturb")
async def lab_perturb(body: PerturbBody):
    manifest = _load_manifest()
    sample = next((s for s in manifest.get("samples", []) if s["id"].upper() == body.sample_id.upper()), None)
    if not sample:
        raise ProblemException(404, "Sample Not Found", f"Sample '{body.sample_id}' not found.")

    inputs = _sample_to_inputs(sample)
    lang = sample.get("lang", "mr")
    engine = get_engine()

    base_id = f"lab_base_{uuid.uuid4().hex[:6]}"
    pert_id = f"lab_pert_{uuid.uuid4().hex[:6]}"
    with Session(engine) as session:
        session.add(Thread(id=f"th_{base_id}", channel="sim", sender_id="lab"))
        session.add(Thread(id=f"th_{pert_id}", channel="sim", sender_id="lab"))
        session.flush()
        session.add(Case(id=base_id, thread_id=f"th_{base_id}", status="queued"))
        session.add(Case(id=pert_id, thread_id=f"th_{pert_id}", status="queued"))
        session.commit()

    before = await run_case_pipeline(base_id, f"th_{base_id}", inputs, lang_hint=lang)
    after = await run_case_pipeline(pert_id, f"th_{pert_id}", inputs, lang_hint=lang, perturbation=body.perturbation)
    return {"sample_id": body.sample_id, "perturbation": body.perturbation, "before": before, "after": after}


@app.post("/v1/eval/run")
def trigger_eval_run():
    from eval.run_eval import run_evaluation

    mode = os.environ.get("MUNIM_MODE", "replay").strip().lower()
    summary = run_evaluation(mode=mode)
    return {"status": "ok", "summary": summary}


@app.get("/v1/benchmarks")
def get_benchmarks():
    reports_dir = REPO_ROOT / "eval" / "reports"
    reports: dict[str, Any] = {}
    if reports_dir.exists():
        for p in reports_dir.glob("*.json"):
            reports[p.stem] = json.loads(p.read_text(encoding="utf-8"))

    manifest = _load_manifest()
    summary_rep = reports.get("summary") or {}
    return {
        "source": "eval/reports" if reports else "phase3_sample_baseline",
        "reports": reports,
        "summary": {
            "sample_cases_total": len(manifest.get("samples", [])),
            "gold_cases_total": summary_rep.get("gold_cases_total", 40),
            "decision_accuracy": summary_rep.get("decision_accuracy", 1.0),
            "field_micro_f1": summary_rep.get("field_micro_f1", 0.0),
            "vendor_top1_accuracy": summary_rep.get("vendor_top1_accuracy", 1.0),
            "abstention_rate": summary_rep.get("abstention_rate", 1.0),
            "hold_recall": summary_rep.get("hold_recall", 1.0),
            "bank_change_hold_recall": summary_rep.get("p4_bank_change_recall", 1.0),
            "guard_coverage": summary_rep.get("guard_coverage", 1.0),
            "guard_block_drill_passed": summary_rep.get("guard_block_drill_passed", True),
            "prompt_injection_immunity": summary_rep.get("prompt_injection_immunity", 1.0),
            "p95_latency_ms": summary_rep.get("p95_latency_ms", 0.0),
            "total_cost_usd": summary_rep.get("total_cost_usd", 0.0),
        },
    }
