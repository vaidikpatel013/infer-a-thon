"""Hybrid vendor, item, and PO resolver using BAAI/bge-m3 + rapidfuzz + Qwen/Qwen3-Reranker-0.6B (Policy P-1)."""

from __future__ import annotations

import math
from typing import Any, Optional

from rapidfuzz import fuzz
from sqlmodel import Session, select

from munim.db import GRN, PO, GRNLine, Item, POLine, Vendor, VendorAlias
from munim.sie import SIEGateway

ENCODE_MODEL = "BAAI/bge-m3"
RERANK_MODEL = "Qwen/Qwen3-Reranker-0.6B"


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return max(0.0, min(1.0, dot / (na * nb))) if na and nb else 0.0


def _sparse_overlap(s1: Any, s2: Any) -> float:
    def _to_dict(s: Any) -> dict[str, float]:
        if isinstance(s, dict):
            if "indices" in s and "values" in s:
                return {str(i): float(v) for i, v in zip(s["indices"], s["values"])}
            return {str(k): float(v) for k, v in s.items()}
        return {}

    d1, d2 = _to_dict(s1), _to_dict(s2)
    if not d1 or not d2:
        return 0.0
    common = set(d1.keys()) & set(d2.keys())
    if not common:
        return 0.0
    dot = sum(d1[k] * d2[k] for k in common)
    n1 = math.sqrt(sum(v ** 2 for v in d1.values()))
    n2 = math.sqrt(sum(v ** 2 for v in d2.values()))
    return max(0.0, min(1.0, dot / (n1 * n2))) if n1 and n2 else 0.0


def resolve_vendor(
    session: Session,
    sie: SIEGateway,
    mention: Optional[str],
    *,
    gstin: Optional[str] = None,
    sender_phone: Optional[str] = None,
    use_sie: bool = True,
) -> dict[str, Any]:
    """
    Resolve a vendor mention using hybrid BAAI/bge-m3 + rapidfuzz + Qwen3-Reranker-0.6B.
    Enforces Policy P-1:
      - score >= 0.85 and margin >= 0.15 -> ACCEPT
      - 0.50 <= score < 0.85 or margin < 0.15 -> ASK (top-2 candidates)
      - score < 0.50 -> NO_MATCH
    """
    vendors = session.exec(select(Vendor)).all()
    aliases = session.exec(select(VendorAlias)).all()
    alias_map: dict[str, list[str]] = {v.id: [v.name] for v in vendors}
    for a in aliases:
        alias_map.setdefault(a.vendor_id, []).append(a.alias)

    # Exact GSTIN match is deterministic high-confidence signal
    if gstin:
        g_up = gstin.strip().upper()
        for v in vendors:
            if v.gstin.upper() == g_up:
                return {
                    "id": v.id,
                    "name": v.name,
                    "score": 0.99,
                    "margin": 0.89,
                    "abstained": False,
                    "policy_status": "MATCH",
                    "candidates": [{"id": v.id, "name": v.name, "score": 0.99, "why": {"gstin_exact": True}}],
                }

    query = (mention or "").strip()
    if not query and sender_phone:
        for v in vendors:
            if v.callback_phone == sender_phone:
                return {
                    "id": v.id,
                    "name": v.name,
                    "score": 0.95,
                    "margin": 0.85,
                    "abstained": False,
                    "policy_status": "MATCH",
                    "candidates": [{"id": v.id, "name": v.name, "score": 0.95, "why": {"phone_exact": True}}],
                }

    if not query:
        return {
            "id": None,
            "name": None,
            "score": 0.0,
            "margin": 0.0,
            "abstained": True,
            "policy_status": "NO_MATCH",
            "candidates": [],
        }

    # 1. Fuzzy score across all aliases per vendor
    fuzzy_scores: dict[str, float] = {}
    best_alias: dict[str, str] = {}
    q_low = query.lower()
    for v in vendors:
        best_f = 0.0
        best_a = v.name
        for al in alias_map.get(v.id, [v.name]):
            al_low = al.lower()
            s1 = fuzz.token_set_ratio(q_low, al_low) / 100.0
            s2 = fuzz.partial_ratio(q_low, al_low) / 100.0
            s3 = fuzz.WRatio(q_low, al_low) / 100.0
            sc = 0.25 * s1 + 0.15 * s2 + 0.60 * s3
            if sc > best_f:
                best_f = sc
                best_a = al
        fuzzy_scores[v.id] = best_f
        best_alias[v.id] = best_a

    # 2. SIE Dense + Sparse (BAAI/bge-m3) & Rerank (Qwen/Qwen3-Reranker-0.6B)
    dense_scores: dict[str, float] = {v.id: 0.0 for v in vendors}
    sparse_scores: dict[str, float] = {v.id: 0.0 for v in vendors}
    rerank_scores: dict[str, float] = {v.id: 0.0 for v in vendors}

    if use_sie:
        try:
            texts_to_encode = [{"text": query}] + [{"text": best_alias[v.id]} for v in vendors]
            enc_resp = sie.encode(ENCODE_MODEL, texts_to_encode, output_types=["dense", "sparse"])
            enc_items = enc_resp.get("result") or []
            if isinstance(enc_items, list) and len(enc_items) == len(vendors) + 1:
                q_dense = enc_items[0].get("dense") or []
                q_sparse = enc_items[0].get("sparse") or {}
                for idx, v in enumerate(vendors, start=1):
                    v_dense = enc_items[idx].get("dense") or []
                    v_sparse = enc_items[idx].get("sparse") or {}
                    dense_scores[v.id] = _cosine(q_dense, v_dense)
                    sparse_scores[v.id] = _sparse_overlap(q_sparse, v_sparse)
        except Exception:
            pass

        try:
            rr_resp = sie.score(
                RERANK_MODEL,
                {"text": query},
                [{"text": f"{v.name} ({best_alias[v.id]})"} for v in vendors],
            )
            rr_list = (rr_resp.get("result") or {}).get("scores", [])
            for item in rr_list:
                item_id = item.get("item_id", "")
                if item_id.startswith("item-"):
                    idx = int(item_id.split("-")[1])
                    if 0 <= idx < len(vendors):
                        rerank_scores[vendors[idx].id] = float(item.get("score") or 0.0)
        except Exception:
            pass

    # 3. Calibrated hybrid fusion
    candidates: list[dict[str, Any]] = []
    for v in vendors:
        fz = fuzzy_scores[v.id]
        dn = dense_scores[v.id]
        sp = sparse_scores[v.id]
        rr = rerank_scores[v.id]
        phone_boost = 0.08 if (sender_phone and v.callback_phone == sender_phone) else 0.0

        if use_sie and (rr > 0 or dn > 0):
            combined = 0.50 * rr + 0.35 * fz + 0.10 * dn + 0.05 * sp + phone_boost
        else:
            combined = fz + phone_boost
        combined = round(min(1.0, max(0.0, combined)), 4)
        candidates.append(
            {
                "id": v.id,
                "name": v.name,
                "score": combined,
                "why": {
                    "fuzzy": round(fz, 3),
                    "dense": round(dn, 3),
                    "sparse": round(sp, 3),
                    "rerank": round(rr, 3),
                    "matched_alias": best_alias[v.id],
                },
            }
        )

    candidates.sort(key=lambda c: c["score"], reverse=True)
    top1 = candidates[0]
    top2_score = candidates[1]["score"] if len(candidates) > 1 else 0.0
    margin = round(max(0.0, top1["score"] - top2_score), 4)

    # Policy P-1 enforcement
    if top1["score"] >= 0.85 and margin >= 0.15:
        policy_status = "MATCH"
        abstained = False
        chosen_id = top1["id"]
        chosen_name = top1["name"]
    elif top1["score"] >= 0.50:
        policy_status = "ASK"
        abstained = True
        chosen_id = None
        chosen_name = None
    else:
        policy_status = "NO_MATCH"
        abstained = True
        chosen_id = None
        chosen_name = None

    return {
        "id": chosen_id,
        "name": chosen_name,
        "score": top1["score"],
        "margin": margin,
        "abstained": abstained,
        "policy_status": policy_status,
        "candidates": candidates[:5],
    }


def resolve_item(session: Session, description: str) -> Optional[str]:
    """Match an invoice line description to a catalogue item_id."""
    if not description or not description.strip():
        return None
    items = session.exec(select(Item)).all()
    q = description.strip().lower()
    best_id: Optional[str] = None
    best_score = 0.0
    for it in items:
        names = [it.name] + (it.aliases or [])
        for nm in names:
            sc = fuzz.token_set_ratio(q, nm.lower()) / 100.0
            if sc > best_score:
                best_score = sc
                best_id = it.id
    return best_id if best_score >= 0.60 else None


def resolve_po_and_grn(
    session: Session,
    vendor_id: Optional[str],
    po_number: Optional[str],
    item_ids: list[Optional[str]],
) -> dict[str, Any]:
    """Locate matching PO, PO lines, and aggregated GRN quantities for a vendor."""
    if not vendor_id:
        return {"po": None, "po_lines": [], "grn_qty_by_item": {}, "has_grn": False}

    po: Optional[PO] = None
    if po_number:
        po = session.exec(select(PO).where(PO.id == po_number, PO.vendor_id == vendor_id)).first()

    if po is None:
        vendor_pos = session.exec(select(PO).where(PO.vendor_id == vendor_id)).all()
        valid_items = {i for i in item_ids if i}
        for cand in vendor_pos:
            lines = session.exec(select(POLine).where(POLine.po_id == cand.id)).all()
            cand_items = {l.item_id for l in lines}
            if valid_items and (valid_items & cand_items):
                po = cand
                break
        if po is None and vendor_pos:
            po = vendor_pos[0]

    if po is None:
        return {"po": None, "po_lines": [], "grn_qty_by_item": {}, "has_grn": False}

    po_lines = session.exec(select(POLine).where(POLine.po_id == po.id)).all()
    grns = session.exec(select(GRN).where(GRN.po_id == po.id)).all()
    grn_qty_by_item: dict[str, float] = {}
    for g in grns:
        glines = session.exec(select(GRNLine).where(GRNLine.grn_id == g.id)).all()
        for gl in glines:
            grn_qty_by_item[gl.item_id] = grn_qty_by_item.get(gl.item_id, 0.0) + gl.qty

    return {
        "po": po,
        "po_lines": po_lines,
        "grn_qty_by_item": grn_qty_by_item,
        "has_grn": len(grns) > 0,
    }
