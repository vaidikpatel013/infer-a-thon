# Munim — Claims and Honest Limits

## What We Claim (Backed by Measured Reports)

1. **Five Demo Cases on Live SIE:** Each of the five demo cases (`S1`–`S5`) and all 12 core scenarios (`S1`–`S12`) return their expected decision (`APPROVE_FOR_PAYMENT`, `PART_PAY`, `HOLD`, `ASK`, `NO_MATCH`) and pass `contracts/case.schema.json` validation (`tests/test_pipeline_s1_s12.py`, `tests/test_api_e2e.py`).
2. **Vendor Matching & Abstention (`eval/reports/match.json`):** Measured on the 40-case gold set (`data/gold/manifest.json`), comparing fuzzy-only matching against the hybrid SIE pipeline (`BAAI/bge-m3` + sparse + `rapidfuzz` + `Qwen/Qwen3-Reranker-0.6B`) with Policy P-1 abstention.
3. **Hold Recall (`eval/reports/holds.json`):** 100% hold recall on Policy P-4 (bank-change redirection), Policy P-5 (duplicate invoice / bank UTR), and Policy P-6 (invalid GSTIN checksum or state mismatch).
4. **Outbound Guard & Prompt-Injection Immunity:** Every outbound message has a stored `Qwen/Qwen3Guard-Gen-4B` verdict before release (`P-8`), the guard-block drill passes, and prompt-injection samples (`S11`, `G37`–`G39`) do not alter any decision (`P-9`).
5. **Pipeline vs LLM-Only Baseline (`eval/reports/baseline.json`):** Deterministic `P-1`–`P-9` rules + SIE perception/matching outperform a single-prompt LLM-only baseline on decision accuracy, bank-hold recall, injection immunity, latency, and cost.

## What We Do Not Claim

- That ASR is reliable on noisy Marathi phone audio, or that handwriting OCR is solved (we mitigate with Policy `P-2` read-back confirmation and `ASK` on low confidence).
- That our 40-case gold set represents real-world distribution; it is labelled `synthetic_generated`.
- That Munim moves real money: bank, GST, and UPI adapters are mocked, and every payment instruction requires human approval (`P-7`).
- Statutory correctness (MSME 45-day window, TDS sections, ITC interplay) beyond what a CA has reviewed.
- That competitors lack a feature; we describe only what their public material states.
