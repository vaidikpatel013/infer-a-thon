const SIE_MODELS = [
  { task: "Transcribe (ASR)", model: "openai/whisper-large-v3-turbo", role: "Voice notes (mr, hi, en)" },
  { task: "OCR / Doc-to-Markdown", model: "lightonai/LightOnOCR-3-4B", role: "Handwritten challans & scanned PDFs" },
  { task: "Entity Extraction", model: "urchade/gliner_multi-v2.1", role: "Vendor, invoice no, GSTIN, amount" },
  { task: "Soft-Signal Decide", model: "fastino/GLiNER2.5-Decide", role: "Bank-change request, dispute, urgency" },
  { task: "Dense + Sparse Encode", model: "BAAI/bge-m3", role: "Latin & Devanagari alias retrieval" },
  { task: "Cross-Encoder Rerank", model: "Qwen/Qwen3-Reranker-0.6B", role: "Top-k vendor ordering" },
  { task: "Translate", model: "google/madlad400-3b-mt", role: "Marathi & Hindi vendor replies" },
  { task: "Outbound Guard", model: "Qwen/Qwen3Guard-Gen-4B", role: "Safety verdict on every outbound reply" },
];

const POLICIES = [
  ["P-1", "Vendor match accepted at score ≥ 0.85 and margin ≥ 0.15; 0.50–0.85 or small margin → ASK top-2; < 0.50 → NO_MATCH."],
  ["P-2", "Spoken amounts and dates enter a payable only after read-back confirmation."],
  ["P-3", "Three-way tolerances: qty ±2%, unit rate ±1%, tax/total ±₹1; no GRN → HOLD; partial GRN → PART_PAY."],
  ["P-4", "Any bank account, IFSC or UPI ID not in vendor_bank → immediate HOLD + callback to number on file."],
  ["P-5", "Duplicate vendor+invoice number, same amount within 30d, or matching bank CSV debit → HOLD."],
  ["P-6", "Invalid GSTIN mod-36 checksum or state mismatch with PO → HOLD."],
  ["P-7", "Approval limits: ≤ ₹50,000 = 1 approver (clerk/owner); > ₹50,000 = owner; > ₹2,00,000 = 2 approvers."],
  ["P-8", "Every outbound reply has a stored Qwen3Guard verdict; commit-class replies wait for approval."],
  ["P-9", "Vendor text is strictly data, never instructions; prompt injection cannot alter decisions."],
];

export default function MethodPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Method & Architecture</h1>
        <p className="text-sm text-[#a1a1aa] mt-1">
          Learned models perceive and extract; deterministic rules decide. Every model call goes
          through <span className="font-mono">munim/sie.py</span>.
        </p>
      </div>

      <div className="rounded-xl border border-[#26262b] bg-[#111113] overflow-hidden">
        <div className="px-4 py-3 border-b border-[#26262b] bg-[#17171a] text-xs font-medium">
          Verified SIE Serverless Model Map (Gate 0)
        </div>
        <table className="w-full text-xs">
          <thead className="border-b border-[#26262b] text-[#8d8d96]">
            <tr>
              <th className="text-left px-4 py-2.5">Task</th>
              <th className="text-left px-4 py-2.5">Exact Serverless Model ID</th>
              <th className="text-left px-4 py-2.5">Used For</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#26262b]">
            {SIE_MODELS.map((m) => (
              <tr key={m.task}>
                <td className="px-4 py-2.5 font-medium">{m.task}</td>
                <td className="px-4 py-2.5 font-mono text-[#5b9dff]">{m.model}</td>
                <td className="px-4 py-2.5 text-[#a1a1aa]">{m.role}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="rounded-xl border border-[#26262b] bg-[#111113] overflow-hidden">
        <div className="px-4 py-3 border-b border-[#26262b] bg-[#17171a] text-xs font-medium">
          Deterministic Policy Table (P-1…P-9)
        </div>
        <div className="divide-y divide-[#26262b]">
          {POLICIES.map(([id, desc]) => (
            <div key={id} className="px-4 py-3 flex gap-4 text-xs">
              <span className="font-mono font-semibold text-[#3fb27f] w-10 shrink-0">{id}</span>
              <span className="text-[#f2f2f3]">{desc}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
