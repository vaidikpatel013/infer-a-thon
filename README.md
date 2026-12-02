# Munim

**Workflow:** The accounts desk of a small Indian manufacturer or trader (MSME). Today the owner or one clerk reads supplier bills on WhatsApp, listens to voice notes, squints at handwritten challans, retypes into Tally, checks the PO and the stores register from memory, and pays by UPI or NEFT, hoping nothing is a duplicate or a fraud.

**Input:** WhatsApp voice notes (Marathi, Hindi/Hinglish) · photos of printed or handwritten invoices and delivery challans (Devanagari and English) · PDF purchase orders and GST invoices · text messages · UPI/bank statement CSV.

**Action:** For every case Munim produces a structured payables record (JSON), a decision (approve for payment, part-pay, hold by rule, ask, or no match) with reasons, a payment instruction that waits for a human, and a reply in the vendor’s language that a guard model has checked.

**Proof:** A replay benchmark of 40 gold cases with field-level extraction accuracy, match accuracy and abstention, decision agreement, hold recall on fraud-type cases, guard block rate, latency and cost against an LLM-only baseline; plus the five-case live demo.

Superlinked has permission to republish this project as an example.

## Setup (Phase 0)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
python scripts/seed.py
python scripts/sie_spike.py
```
