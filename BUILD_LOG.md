# Munim Build Log

## Phase Status

| Phase | Status | Proof | Notes |
| --- | --- | --- | --- |
| P0 Foundation + Gate 0 | ✅ | `scripts/seed.py`, `scripts/sie_spike.py`, `pytest` | Foundation & Gate 0 SIE Serverless spike executed |
| P1 Perceive + extract | ✅ | `munim/perceive/`, `munim/extract.py`, `munim/normalize.py` | 49 normalizer/validator tests + live Whisper/LightOnOCR/GLiNER2.5/GLiNER-multi |
| P2 Resolve + validate + decide | ✅ | `munim/resolve.py`, `munim/validate.py`, `munim/rules/engine.py`, `tests/test_pipeline_s1_s12.py` | S1–S12 + NO_MATCH pass on live SIE & $0 replay cache |
| P3 Respond + approvals + web (Gate A) | ✅ | `munim/respond.py`, `server/`, `web/`, `tests/test_api_e2e.py`, `scripts/run_demo.py` | FastAPI SSE + Next.js 10-screen UI + P-7/P-8 E2E verified |
| P4 Eval + lab + polish (Gate B) | ⬜ | | |
| P5 Docs, security, freeze (Gate C) | ⬜ | | |

## Gate 0: SIE Serverless Availability (2026-12-02 10:24:00 UTC)

- Base URL: `https://api.superlinked.com`
- Total Serverless models discovered via `/v1/models`: **54**
- Total spike calls: **9** | Total latency: **8950.93 ms** | Est. cost: **$0.000888**

| Task | Exact Serverless Model ID | Available? | Latency (ms) | Notes |
| --- | --- | --- | --- | --- |
| Encode (dense + sparse) | `BAAI/bge-m3` | ✅ Yes | 1744.0 | dense_dim=1024, cosine=0.6174, sparse_present=True |
| Score / Rerank | `Qwen/Qwen3-Reranker-0.6B` | ✅ Yes | 632.0 | scores=[{'item_id': 'item-0', 'score': 0.9992580413818359, 'rank': 0}, {'item_id': 'item-1', 'score': 0.0010468740947544575, 'rank': 1}, {'item_id': 'item-2', 'score': 0.0003909188380930573, 'rank': 2}] |
| Extract (entities) | `urchade/gliner_multi-v2.1` | ✅ Yes | 473.6 | output={'entities': [{'text': 'Invoice SP/2026/0417', 'label': 'invoice_number', 'score': 0.701171875, 'sta |
| Decide / Classify | `fastino/GLiNER2.5-Decide` | ✅ Yes | 504.4 | output={'model': 'fastino/GLiNER2.5-Decide', 'answers': {'bank_change': {'type': 'noul', 'noul': 0.50995504 |
| OCR / Doc-to-Markdown | `lightonai/LightOnOCR-3-4B` | ✅ Yes | 1662.6 | output={'entities': [{'text': '# SHARMA POLYMERS - TAX INVOICE\n\n**Invoice No** SP/2026/0417  **Date:** 20 |
| Transcribe (ASR) | `openai/whisper-large-v3-turbo` | ✅ Yes | 866.7 | output={'entities': [], 'relations': [], 'classifications': [], 'objects': [], 'id': 'item-0', 'data': {'te |
| Translate | `google/madlad400-3b-mt` | ✅ Yes | 850.4 | output={'model': 'google/madlad400-3b-mt', 'text': '47,200 रुपयांची रक्कम मंजूर करण्यात आली आहे आणि त्याची  |
| Guard | `Qwen/Qwen3Guard-Gen-4B` | ✅ Yes | 440.2 | output={'id': 'chatcmpl-01a23648-361a-7fb2-919b-cbc3557fa3a9', 'object': 'chat.completion', 'created': 1796 |

### Discovered `/v1/models` Catalogue

<details>
<summary>All 54 Serverless models</summary>

- `BAAI/bge-m3`
- `BAAI/bge-m3:multivector`
- `BAAI/bge-m3:sparse`
- `IDEA-Research/grounding-dino-base`
- `Ihor/gliner-biomed-large-v1.0`
- `MoritzLaurer/deberta-v3-large-zeroshot-v2.0`
- `Qwen/Qwen3-Embedding-4B`
- `Qwen/Qwen3-Reranker-0.6B`
- `Qwen/Qwen3-Reranker-4B`
- `Qwen/Qwen3-VL-Reranker-2B`
- `Qwen/Qwen3.5-4B`
- `Qwen/Qwen3.8-27B-FP8`
- `Qwen/Qwen3.8-27B-FP8:h100-256k-batch-no-spec`
- `Qwen/Qwen3Guard-Gen-4B`
- `Snowflake/snowflake-arctic-embed-l-v2.0`
- `TomoroAI/tomoro-colqwen3-embed-4b:compact`
- `deepseek-ai/DeepSeek-V4.1-Flash-1017`
- `docling`
- `docling:ocr`
- `facebook/sam3`
- `fastino/GLiNER2.5-Decide`
- `fastino/gliguard-LLMGuardrails-300M`
- `fastino/gliner2-base-v1`
- `fastino/gliner2-large-v1`
- `google/gemma-4-31B-it:h100-96k-hires-out8k-no-spec`
- `google/gemma-4-31B-it:h100-96k-hires-thinking-budget512-no-spec`
- `google/gemma-4-31B-it:h100-96k-hires-thinking-no-spec`
- `google/madlad400-3b-mt`
- `google/owlv2-base-patch16-ensemble`
- `google/siglip-so400m-patch14-384`
- `google/siglip2-base-patch16-224`
- `ibm-granite/granite-guardian-3.0-2b`
- `knowledgator/gliclass-instruct-large-v1.0`
- `knowledgator/gliner-relex-large-v1.0`
- `lightonai/GTE-ModernColBERT-v1`
- `lightonai/GTE-ModernColBERT-v1:long_context`
- `lightonai/LightOnOCR-2-1B`
- `lightonai/LightOnOCR-3-4B`
- `lightonai/LightOnOCR-3-4B:markdown`
- `numind/NuNER_Zero`
- `numind/NuNER_Zero-span`
- `nvidia/parakeet-tdt-0.6b-v3`
- `openai/whisper-large-v3-turbo`
- `opensearch-project/opensearch-neural-sparse-encoding-doc-v3-gte`
- `prithivida/Splade_PP_en_v2`
- `superlinked/pii-redact`
- `tencent/Hy-MT2-1.8B`
- `tencent/R3-embedding-0.6b`
- `tencent/R3-rerank-0.6b`
- `urchade/gliner_multi-v2.1`
- `urchade/gliner_multi_pii-v1`
- `vllm-sr/d3-ultra`
- `zai-org/GLM-5.3-Flash:relay`
- `zai-org/GLM-OCR`

</details>
