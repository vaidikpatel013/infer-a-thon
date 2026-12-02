# Munim — 4-Minute Live Demo Script

**Opening line:**
> "Bills reach small Indian businesses as voice notes, photos and PDFs. Munim reads them, decides what to do with the payment and why, replies in the vendor's language, and never moves money without a person."

## Off-Stage Setup
1. Run `.\scripts\munim.ps1 reset-demo` and `.\scripts\munim.ps1 demo` (or `just demo`).
2. Confirm `/v1/health` shows the green ready dot on `http://localhost:3000`.
3. Keep tabs ready: `/` (Landing), `/sim` (Simulator), `/approvals` (Approvals), `/lab` (Lab), `/results` (Results).

## Run of Show (4:00)

| Time | Screen / Action | Say |
| --- | --- | --- |
| **0:00–0:25** | **Landing (`/`)** | "Bills arrive on WhatsApp as Marathi/Hindi voice notes, handwritten challans, and PDFs. We picked supplier payments—three-way match of PO, GRN, and GST invoice." |
| **0:25–1:25** | **Click `S1` card → `/case/[id]`** → Inspect Fields, Rules, Reply → Click **Approve payment** | "Marathi voice note plus a PDF. Every field has a value, confidence, and source. Three-way match is green. Marathi reply is drafted and checked by Qwen3Guard; it waits because it commits a date. I approve and the payment CSV appears." |
| **1:25–2:00** | **`/sim` → Run `S2`** | "A handwritten challan and 'Patil Engg'. Here is the hybrid vendor match with its score and runner-up. That is the messy reference." |
| **2:00–2:25** | **`/sim` → Run `S3`** | "'Sharma' matches two vendors. Munim does not guess; it abstains under Policy P-1 and asks one clear question in Hinglish." |
| **2:25–3:00** | **`/sim` → Run `S4`**, then **`/lab` → perturb `S1` with `bank_edit`** | "New bank details: held by Policy P-4 with a callback to the number on file. Same clean S1 invoice, one edited account number: APPROVE flips to HOLD." |
| **3:00–3:20** | **`/sim` → Run `S5`** | "Short delivery: 1,000 cartons billed vs 940 received. Part-pay for 940, query on the 60, Marathi reply." |
| **3:20–3:50** | **`/results`** | "40-case gold benchmark: vendor top-1 and abstention, 100% P-4 bank-hold recall, guard drill, prompt-injection immunity, and pipeline vs LLM-only baseline." |
| **3:50–4:00** | **`/method`** | "Munim prepares and explains; people approve every rupee. Honest limits are documented on the Method page." |

## 60-Second Fallback Plan (If Anything Breaks)
- **SIE slow or offline:** Switch to `MUNIM_MODE=replay` (`.\scripts\munim.ps1 demo`)—all `S1`–`S12` fixtures replay deterministically at `$0` cost.
- **Voice fails:** Use the typed Hinglish sample (`S2` or `S3`) in `/sim`.
- **Network down:** `/results` and `/method` still render cached `eval/reports/*.json` locally.
