"""SQLite database models and engine configuration (SQLModel, WAL mode)."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import Column, event as sa_event
from sqlalchemy.types import JSON, LargeBinary
from sqlmodel import Field, Session, SQLModel, create_engine


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_db_path() -> Path:
    var_dir = Path(os.environ.get("MUNIM_VAR", "var"))
    var_dir.mkdir(parents=True, exist_ok=True)
    return var_dir / "munim.db"


def get_engine(db_path: Optional[Path] = None):
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{path.as_posix()}",
        echo=False,
        connect_args={"check_same_thread": False},
    )

    @sa_event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.close()

    return engine


def init_db(engine=None) -> None:
    eng = engine or get_engine()
    SQLModel.metadata.create_all(eng)


def get_session(engine=None) -> Session:
    eng = engine or get_engine()
    return Session(eng)


# ---------------------------------------------------------------------------
# Case-side tables (Section 05)
# ---------------------------------------------------------------------------


class Thread(SQLModel, table=True):
    __tablename__ = "thread"

    id: str = Field(primary_key=True)
    channel: str = Field(default="sim")  # whatsapp | sim
    sender_id: str
    sender_role: str = Field(default="vendor")  # vendor | staff
    vendor_id: Optional[str] = Field(default=None, foreign_key="vendor.id")
    opened_at: str = Field(default_factory=_utcnow_iso)


class Case(SQLModel, table=True):
    __tablename__ = "case"

    id: str = Field(primary_key=True)
    thread_id: str = Field(foreign_key="thread.id")
    status: str = Field(default="queued", index=True)  # queued | running | done | error
    decision: Optional[str] = Field(default=None)  # APPROVE_FOR_PAYMENT | PART_PAY | HOLD | ASK | NO_MATCH
    amount_inr: Optional[str] = Field(default=None)  # Decimal string
    confidence: float = Field(default=0.0)
    result_json: str = Field(default="{}")
    model_versions: dict = Field(default_factory=dict, sa_column=Column(JSON))
    total_ms: float = Field(default=0.0)
    cost_est: float = Field(default=0.0)
    created_at: str = Field(default_factory=_utcnow_iso, index=True)


class Message(SQLModel, table=True):
    __tablename__ = "message"

    id: str = Field(primary_key=True)
    case_id: str = Field(foreign_key="case.id", index=True)
    direction: str = Field(default="in")  # in | out
    kind: str = Field(default="text")  # text | audio | image | pdf | csv
    text: Optional[str] = Field(default=None)
    lang: Optional[str] = Field(default=None)
    received_at: str = Field(default_factory=_utcnow_iso)


class Attachment(SQLModel, table=True):
    __tablename__ = "attachment"

    id: str = Field(primary_key=True)
    message_id: str = Field(foreign_key="message.id", index=True)
    path: str
    sha256: str
    mime: str
    duration_s: Optional[float] = Field(default=None)
    pages: Optional[int] = Field(default=None)
    width: Optional[int] = Field(default=None)
    height: Optional[int] = Field(default=None)


class Perception(SQLModel, table=True):
    __tablename__ = "perception"

    id: str = Field(primary_key=True)
    attachment_id: str = Field(foreign_key="attachment.id", index=True)
    engine: str  # asr | ocr | pdf | csv
    model: str
    text_or_markdown: str = Field(default="")
    lang: Optional[str] = Field(default=None)
    segments_json: list = Field(default_factory=list, sa_column=Column(JSON))
    avg_conf: float = Field(default=0.0)
    timing_ms: float = Field(default=0.0)


class ExtractionField(SQLModel, table=True):
    __tablename__ = "extraction_field"

    id: str = Field(primary_key=True)
    case_id: str = Field(foreign_key="case.id", index=True)
    doc_role: str  # invoice | po | grn | voice | text
    name: str = Field(index=True)
    value: Optional[str] = Field(default=None)
    normalised: Optional[str] = Field(default=None)
    confidence: float = Field(default=0.0)
    source_ref: Optional[str] = Field(default=None)
    edited_by: Optional[str] = Field(default=None)


class MatchCandidate(SQLModel, table=True):
    __tablename__ = "match_candidate"

    id: str = Field(primary_key=True)
    case_id: str = Field(foreign_key="case.id", index=True)
    target: str  # vendor | item | po
    mention: str
    candidate_id: str
    score: float
    margin: float = Field(default=0.0)
    why: dict = Field(default_factory=dict, sa_column=Column(JSON))


class RuleEval(SQLModel, table=True):
    __tablename__ = "rule_eval"

    id: str = Field(primary_key=True)
    case_id: str = Field(foreign_key="case.id", index=True)
    rule_id: str  # P-1..P-9
    result: str  # pass | fail | na
    evidence_json: dict = Field(default_factory=dict, sa_column=Column(JSON))


class Decision(SQLModel, table=True):
    __tablename__ = "decision"

    case_id: str = Field(primary_key=True, foreign_key="case.id")
    outcome: str  # APPROVE_FOR_PAYMENT | PART_PAY | HOLD | ASK | NO_MATCH
    reasons_json: list = Field(default_factory=list, sa_column=Column(JSON))
    floor_applied: Optional[str] = Field(default=None)
    approvers_needed: int = Field(default=1)
    due_date: Optional[str] = Field(default=None)
    msme_days_left: Optional[int] = Field(default=None)


class Outbound(SQLModel, table=True):
    __tablename__ = "outbound"

    id: str = Field(primary_key=True)
    case_id: str = Field(foreign_key="case.id", index=True)
    lang: str
    text: str
    msg_class: str = Field(sa_column_kwargs={"name": "class"})  # info | ask | commit
    status: str = Field(default="drafted")  # drafted | blocked | awaiting_approval | sent
    sent_at: Optional[str] = Field(default=None)


class GuardVerdict(SQLModel, table=True):
    __tablename__ = "guard_verdict"

    id: str = Field(primary_key=True)
    outbound_id: str = Field(foreign_key="outbound.id", index=True)
    model: str
    verdict: str  # safe | unsafe | controversial
    categories: list = Field(default_factory=list, sa_column=Column(JSON))
    prob: float = Field(default=0.0)


class Approval(SQLModel, table=True):
    __tablename__ = "approval"

    id: str = Field(primary_key=True)
    case_id: str = Field(foreign_key="case.id", index=True)
    approver_id: str
    action: str  # approve | reject | edit
    amount_inr: str
    note: Optional[str] = Field(default=None)
    at: str = Field(default_factory=_utcnow_iso)


class PaymentInstruction(SQLModel, table=True):
    __tablename__ = "payment_instruction"

    id: str = Field(primary_key=True)
    case_id: str = Field(foreign_key="case.id", index=True)
    vendor_id: str = Field(foreign_key="vendor.id")
    bank_id: str = Field(foreign_key="vendor_bank.id")
    amount_inr: str
    mode: str = Field(default="NEFT")  # UPI | NEFT (mock)
    status: str = Field(default="queued")
    file_path: Optional[str] = Field(default=None)


class AuditLog(SQLModel, table=True):
    __tablename__ = "audit_log"

    id: Optional[int] = Field(default=None, primary_key=True)
    ts: str = Field(default_factory=_utcnow_iso)
    actor: str  # system | user | model
    event: str
    data: dict = Field(default_factory=dict, sa_column=Column(JSON))
    prev_hash: str = Field(default="0" * 64)
    hash: str


class Event(SQLModel, table=True):
    __tablename__ = "event"

    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: str = Field(foreign_key="case.id", index=True)
    ts: str = Field(default_factory=_utcnow_iso)
    type: str
    data: dict = Field(default_factory=dict, sa_column=Column(JSON))


# ---------------------------------------------------------------------------
# Ledger-side tables (Section 05)
# ---------------------------------------------------------------------------


class Vendor(SQLModel, table=True):
    __tablename__ = "vendor"

    id: str = Field(primary_key=True)
    name: str = Field(index=True)
    gstin: str
    pan: Optional[str] = Field(default=None)
    msme_class: Optional[str] = Field(default=None)  # micro | small | medium | none
    terms_days: int = Field(default=30)
    language: str = Field(default="mr")
    callback_phone: str
    tds_hint: Optional[str] = Field(default=None)


class VendorAlias(SQLModel, table=True):
    __tablename__ = "vendor_alias"

    id: Optional[int] = Field(default=None, primary_key=True)
    vendor_id: str = Field(foreign_key="vendor.id", index=True)
    alias: str = Field(index=True)
    script: str  # latin | devanagari
    source: str = Field(default="seeded")  # seeded | learned


class VendorBank(SQLModel, table=True):
    __tablename__ = "vendor_bank"

    id: str = Field(primary_key=True)
    vendor_id: str = Field(foreign_key="vendor.id", index=True)
    account_masked: str
    ifsc: str
    upi: Optional[str] = Field(default=None)
    verified_at: str = Field(default_factory=_utcnow_iso)


class Item(SQLModel, table=True):
    __tablename__ = "item"

    id: str = Field(primary_key=True)
    name: str = Field(index=True)
    hsn_sac: str
    unit: str
    aliases: list = Field(default_factory=list, sa_column=Column(JSON))
    embedding: Optional[bytes] = Field(default=None, sa_column=Column(LargeBinary))


class PO(SQLModel, table=True):
    __tablename__ = "po"

    id: str = Field(primary_key=True)
    vendor_id: str = Field(foreign_key="vendor.id", index=True)
    date: str
    status: str = Field(default="open")  # open | partial | closed


class POLine(SQLModel, table=True):
    __tablename__ = "po_line"

    id: Optional[int] = Field(default=None, primary_key=True)
    po_id: str = Field(foreign_key="po.id", index=True)
    item_id: str = Field(foreign_key="item.id")
    qty: float
    rate: str  # Decimal string
    tax_pct: float = Field(default=18.0)


class GRN(SQLModel, table=True):
    __tablename__ = "grn"

    id: str = Field(primary_key=True)
    po_id: str = Field(foreign_key="po.id", index=True)
    date: str
    received_by: str


class GRNLine(SQLModel, table=True):
    __tablename__ = "grn_line"

    id: Optional[int] = Field(default=None, primary_key=True)
    grn_id: str = Field(foreign_key="grn.id", index=True)
    item_id: str = Field(foreign_key="item.id")
    qty: float


class Invoice(SQLModel, table=True):
    __tablename__ = "invoice"

    id: str = Field(primary_key=True)
    case_id: Optional[str] = Field(default=None, foreign_key="case.id")
    vendor_id: str = Field(foreign_key="vendor.id", index=True)
    number: str = Field(index=True)
    date: str
    total: str  # Decimal string
    hash: str = Field(index=True)


class InvoiceLine(SQLModel, table=True):
    __tablename__ = "invoice_line"

    id: Optional[int] = Field(default=None, primary_key=True)
    invoice_id: str = Field(foreign_key="invoice.id", index=True)
    item_id: Optional[str] = Field(default=None, foreign_key="item.id")
    qty: float
    rate: str
    amount: str
    tax: str


class BankTxn(SQLModel, table=True):
    __tablename__ = "bank_txn"

    id: str = Field(primary_key=True)
    date: str
    amount: str  # Decimal string
    narration: str
    counterparty: str
    utr: str = Field(index=True)


# ---------------------------------------------------------------------------
# Evaluation tables (Section 05)
# ---------------------------------------------------------------------------


class EvalCase(SQLModel, table=True):
    __tablename__ = "eval_case"

    id: str = Field(primary_key=True)
    split: str = Field(default="gold")
    inputs_json: list = Field(default_factory=list, sa_column=Column(JSON))
    expected_json: dict = Field(default_factory=dict, sa_column=Column(JSON))


class EvalRun(SQLModel, table=True):
    __tablename__ = "eval_run"

    id: str = Field(primary_key=True)
    config_json: dict = Field(default_factory=dict, sa_column=Column(JSON))
    git_sha: str = Field(default="")
    created_at: str = Field(default_factory=_utcnow_iso)


class EvalResult(SQLModel, table=True):
    __tablename__ = "eval_result"

    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: str = Field(foreign_key="eval_run.id", index=True)
    eval_case_id: str = Field(foreign_key="eval_case.id")
    outcome: str
    metrics_json: dict = Field(default_factory=dict, sa_column=Column(JSON))
