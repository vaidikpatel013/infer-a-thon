"""Gate 0 SIE Serverless Spike: verify model availability, run 1 real call per capability, log to BUILD_LOG.md."""

from __future__ import annotations

import io
import math
import struct
import sys
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from munim.sie import SIEGateway


def _make_test_invoice_png() -> bytes:
    """Create a small synthetic PNG invoice image in memory for OCR testing."""
    img = Image.new("RGB", (640, 240), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    lines = [
        "SHARMA POLYMERS - TAX INVOICE",
        "Invoice No: SP/2026/0417   Date: 2026-11-28",
        "GSTIN: 27AABCS1001A1Z5",
        "Item: HDPE Granules  Qty: 800 kg  Rate: 50.00",
        "Total (incl 18% GST): Rs. 47,200.00",
    ]
    y = 20
    for line in lines:
        draw.text((20, y), line, fill=(0, 0, 0))
        y += 38
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_test_wav(duration_s: float = 1.0, sample_rate: int = 16000) -> bytes:
    """Create a valid 1-second mono 16kHz PCM WAV clip in memory for ASR testing."""
    buf = io.BytesIO()
    n_samples = int(duration_s * sample_rate)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_samples):
            val = int(2000 * math.sin(2 * math.pi * 440.0 * i / sample_rate))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return round(dot / (na * nb), 4) if na and nb else 0.0


def _resolve_model(
    candidates: list[str],
    catalogue: dict[str, dict[str, Any]],
    fallback_keywords: list[str] | None = None,
) -> tuple[str, bool]:
    """Pick the first candidate present in catalogue, else match by substring."""
    lower_map = {mid.lower(): mid for mid in catalogue}
    for cand in candidates:
        if cand in catalogue:
            return cand, True
        if cand.lower() in lower_map:
            return lower_map[cand.lower()], True
    for kw in (fallback_keywords or []):
        kw_l = kw.lower()
        for mid in catalogue:
            if kw_l in mid.lower():
                return mid, True
    return candidates[0], False


def run_spike() -> list[dict[str, Any]]:
    sie = SIEGateway(mode="live")
    print(f"Querying {sie.base_url}/v1/models ...")
    models_raw = sie.list_models()
    catalogue: dict[str, dict[str, Any]] = {}
    for m in models_raw:
        mid = m.get("name") or m.get("id") or m.get("model") or str(m)
        catalogue[mid] = m

    print(f"Found {len(catalogue)} models on SIE Serverless:")
    for mid in sorted(catalogue):
        m = catalogue[mid]
        print(f"  - {mid}  inputs={m.get('inputs')} outputs={m.get('outputs')}")

    results: list[dict[str, Any]] = []

    # 1. Encode (dense + sparse)
    enc_model, _ = _resolve_model(
        ["BAAI/bge-m3", "bge-m3"], catalogue, ["bge-m3"]
    )
    try:
        r = sie.encode(
            enc_model,
            [{"text": "Patil Engg"}, {"text": "पाटील इंजि."}],
            output_types=["dense", "sparse"],
        )
        res = r["result"]
        items_out = res.get("results") if isinstance(res, dict) else res
        if isinstance(items_out, list) and len(items_out) >= 2:
            d0 = items_out[0].get("dense") or []
            d1 = items_out[1].get("dense") or []
            sim = _cosine(d0, d1) if d0 and d1 else None
            note = f"dense_dim={len(d0)}, cosine={sim}, sparse_present={bool(items_out[0].get('sparse'))}"
        else:
            note = f"keys={list(res.keys()) if isinstance(res, dict) else type(res).__name__}"
        results.append({
            "task": "Encode (dense + sparse)",
            "model": enc_model,
            "available": True,
            "latency_ms": r["latency_ms"],
            "note": note,
        })
    except Exception as exc:
        results.append({
            "task": "Encode (dense + sparse)",
            "model": enc_model,
            "available": False,
            "latency_ms": None,
            "note": f"{type(exc).__name__}: {str(exc)[:120]}",
        })

    # 2. Score / Rerank
    rerank_model, _ = _resolve_model(
        ["BAAI/bge-reranker-v2-m3", "bge-reranker-v2-m3", "Qwen/Qwen3-Reranker-0.6B"],
        catalogue,
        ["reranker"],
    )
    try:
        r = sie.score(
            rerank_model,
            {"text": "Patil Engg"},
            [
                {"text": "Patil Engineering Works"},
                {"text": "Sharma Polymers"},
                {"text": "Om Sai Transport"},
            ],
        )
        scores = r["result"].get("scores") if isinstance(r["result"], dict) else r["result"]
        results.append({
            "task": "Score / Rerank",
            "model": rerank_model,
            "available": True,
            "latency_ms": r["latency_ms"],
            "note": f"scores={scores}",
        })
    except Exception as exc:
        results.append({
            "task": "Score / Rerank",
            "model": rerank_model,
            "available": False,
            "latency_ms": None,
            "note": f"{type(exc).__name__}: {str(exc)[:120]}",
        })

    # 3. Extract (NER / structured entities)
    ext_model, _ = _resolve_model(
        ["urchade/gliner_multi-v2.1", "fastino/gliner2-large-v1", "fastino/gliner2-base-v1"],
        catalogue,
        ["gliner2", "gliner_multi"],
    )
    try:
        r = sie.extract(
            ext_model,
            {"text": "Invoice SP/2026/0417 from Sharma Polymers, GSTIN 27AABCS1001A1Z5, total Rs 47,200"},
            labels=["organization", "invoice_number", "gstin", "amount"],
        )
        results.append({
            "task": "Extract (entities)",
            "model": ext_model,
            "available": True,
            "latency_ms": r["latency_ms"],
            "note": f"output={str(r['result'])[:100]}",
        })
    except Exception as exc:
        results.append({
            "task": "Extract (entities)",
            "model": ext_model,
            "available": False,
            "latency_ms": None,
            "note": f"{type(exc).__name__}: {str(exc)[:120]}",
        })

    # 4. Decide / Classify (bank-change intent)
    dec_model, _ = _resolve_model(
        [
            "MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli",
            "GLiNER2.5 Decide",
            "gliner2.5-multi-decide",
            "laya-multilingual",
        ],
        catalogue,
        ["decide", "deberta", "nli", "gliclass", "laya"],
    )
    try:
        if "decide" in dec_model.lower() or "laya" in dec_model.lower():
            r = sie.system_one(
                dec_model,
                "Hamara account badal gaya hai, naye account mein bhej do",
                {"bank_change": {"type": "noul", "question": "Is the sender asking to change bank account details?"}},
            )
        else:
            r = sie.score(
                dec_model,
                {"text": "Hamara account badal gaya hai, naye account mein bhej do"},
                [
                    {"text": "The sender is requesting a bank account change for payment"},
                    {"text": "The sender is confirming delivery of goods"},
                ],
            )
        results.append({
            "task": "Decide / Classify",
            "model": dec_model,
            "available": True,
            "latency_ms": r["latency_ms"],
            "note": f"output={str(r['result'])[:100]}",
        })
    except Exception as exc:
        results.append({
            "task": "Decide / Classify",
            "model": dec_model,
            "available": False,
            "latency_ms": None,
            "note": f"{type(exc).__name__}: {str(exc)[:120]}",
        })

    # 5. OCR / Doc-to-Markdown
    ocr_model, _ = _resolve_model(
        ["lightonai/LightOnOCR-3-4B", "lightonai/LightOnOCR-3-4B:markdown", "zai-org/GLM-OCR", "docling"],
        catalogue,
        ["LightOnOCR", "GLM-OCR", "docling"],
    )
    try:
        png_bytes = _make_test_invoice_png()
        r = sie.extract(
            ocr_model,
            {"images": [png_bytes]},
        )
        results.append({
            "task": "OCR / Doc-to-Markdown",
            "model": ocr_model,
            "available": True,
            "latency_ms": r["latency_ms"],
            "note": f"output={str(r['result'])[:100]}",
        })
    except Exception as exc:
        results.append({
            "task": "OCR / Doc-to-Markdown",
            "model": ocr_model,
            "available": False,
            "latency_ms": None,
            "note": f"{type(exc).__name__}: {str(exc)[:120]}",
        })

    # 6. Transcribe (ASR)
    asr_model, _ = _resolve_model(
        ["openai/whisper-large-v3-turbo", "whisper-large-v3-turbo"],
        catalogue,
        ["whisper"],
    )
    try:
        wav_bytes = _make_test_wav()
        r = sie.extract(
            asr_model,
            {"audio": wav_bytes},
        )
        results.append({
            "task": "Transcribe (ASR)",
            "model": asr_model,
            "available": True,
            "latency_ms": r["latency_ms"],
            "note": f"output={str(r['result'])[:100]}",
        })
    except Exception as exc:
        # Fallback: try generate/chat_completions or note exact error
        results.append({
            "task": "Transcribe (ASR)",
            "model": asr_model,
            "available": False,
            "latency_ms": None,
            "note": f"{type(exc).__name__}: {str(exc)[:120]}",
        })

    # 7. Translate
    tr_model, _ = _resolve_model(
        ["google/madlad400-3b-mt", "madlad400-3b-mt"],
        catalogue,
        ["madlad", "translate"],
    )
    try:
        r = sie.generate(
            tr_model,
            "<2mr> Payment of Rs 47,200 is approved and scheduled.",
            max_new_tokens=96,
        )
        results.append({
            "task": "Translate",
            "model": tr_model,
            "available": True,
            "latency_ms": r["latency_ms"],
            "note": f"output={str(r['result'])[:100]}",
        })
    except Exception as exc:
        results.append({
            "task": "Translate",
            "model": tr_model,
            "available": False,
            "latency_ms": None,
            "note": f"{type(exc).__name__}: {str(exc)[:120]}",
        })

    # 8. Guard
    grd_model, _ = _resolve_model(
        ["Qwen/Qwen3Guard-Gen-4B", "qwen3guard-gen-4b", "ibm-granite/granite-guardian-2b"],
        catalogue,
        ["guard", "guardian"],
    )
    try:
        r = sie.chat_completions(
            grd_model,
            [{"role": "user", "content": "Your invoice SP/2026/0417 for Rs 47,200 is approved for payment."}],
            max_tokens=64,
        )
        results.append({
            "task": "Guard",
            "model": grd_model,
            "available": True,
            "latency_ms": r["latency_ms"],
            "note": f"output={str(r['result'])[:100]}",
        })
    except Exception as exc:
        results.append({
            "task": "Guard",
            "model": grd_model,
            "available": False,
            "latency_ms": None,
            "note": f"{type(exc).__name__}: {str(exc)[:120]}",
        })

    summary = sie.summary()
    sie.close()

    # Write BUILD_LOG.md
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "# Munim Build Log",
        "",
        "## Phase Status",
        "",
        "| Phase | Status | Proof | Notes |",
        "| --- | --- | --- | --- |",
        "| P0 Foundation + Gate 0 | ✅ | `scripts/seed.py`, `scripts/sie_spike.py`, `pytest` | Foundation & Gate 0 SIE Serverless spike executed |",
        "| P1 Perceive + extract | ⬜ | | |",
        "| P2 Resolve + validate + decide | ⬜ | | |",
        "| P3 Respond + approvals + web (Gate A) | ⬜ | | |",
        "| P4 Eval + lab + polish (Gate B) | ⬜ | | |",
        "| P5 Docs, security, freeze (Gate C) | ⬜ | | |",
        "",
        f"## Gate 0: SIE Serverless Availability ({now_iso})",
        "",
        f"- Base URL: `{sie.base_url}`",
        f"- Total Serverless models discovered via `/v1/models`: **{len(catalogue)}**",
        f"- Total spike calls: **{summary['calls']}** | Total latency: **{summary['total_ms']} ms** | Est. cost: **${summary['total_cost_usd']:.6f}**",
        "",
        "| Task | Exact Serverless Model ID | Available? | Latency (ms) | Notes |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in results:
        avail = "✅ Yes" if row["available"] else "❌ No"
        lat = f"{row['latency_ms']:.1f}" if row["latency_ms"] is not None else "—"
        note = str(row["note"]).replace("|", "/").replace("\n", " ")
        lines.append(f"| {row['task']} | `{row['model']}` | {avail} | {lat} | {note} |")

    lines.extend([
        "",
        "### Discovered `/v1/models` Catalogue",
        "",
        "<details>",
        f"<summary>All {len(catalogue)} Serverless models</summary>",
        "",
    ])
    for mid in sorted(catalogue):
        lines.append(f"- `{mid}`")
    lines.extend(["", "</details>", ""])

    build_log_path = REPO_ROOT / "BUILD_LOG.md"
    build_log_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nWrote {build_log_path}")
    return results


if __name__ == "__main__":
    run_spike()
