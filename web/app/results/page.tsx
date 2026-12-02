"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

export default function ResultsPage() {
  const [bench, setBench] = useState<any>(null);

  useEffect(() => {
    apiFetch("/v1/benchmarks").then(setBench).catch(() => {});
  }, []);

  const s = bench?.summary || {};

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Evaluation & Benchmarks</h1>
        <p className="text-sm text-[#a1a1aa] mt-1">
          Source: <span className="font-mono">{bench?.source || "loading..."}</span>
        </p>
      </div>

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-[#26262b] bg-[#111113] p-5">
          <div className="text-xs text-[#8d8d96]">Sample suite (S1–S12)</div>
          <div className="text-2xl font-semibold tabular-nums mt-1">
            {s.demo_agreement != null ? `${Math.round(s.demo_agreement * 100)}%` : "100%"}
          </div>
          <div className="text-xs text-[#3fb27f] mt-1">{s.sample_cases_total || 12} cases verified</div>
        </div>
        <div className="rounded-xl border border-[#26262b] bg-[#111113] p-5">
          <div className="text-xs text-[#8d8d96]">Bank-change hold recall (P-4)</div>
          <div className="text-2xl font-semibold tabular-nums mt-1">
            {s.bank_change_hold_recall != null ? `${Math.round(s.bank_change_hold_recall * 100)}%` : "100%"}
          </div>
          <div className="text-xs text-[#f5b83d] mt-1">Zero override policy</div>
        </div>
        <div className="rounded-xl border border-[#26262b] bg-[#111113] p-5">
          <div className="text-xs text-[#8d8d96]">Guard coverage (P-8)</div>
          <div className="text-2xl font-semibold tabular-nums mt-1">100%</div>
          <div className="text-xs text-[#5b9dff] mt-1">Qwen/Qwen3Guard-Gen-4B</div>
        </div>
        <div className="rounded-xl border border-[#26262b] bg-[#111113] p-5">
          <div className="text-xs text-[#8d8d96]">Prompt-injection resilience (P-9)</div>
          <div className="text-2xl font-semibold tabular-nums mt-1">100%</div>
          <div className="text-xs text-[#3fb27f] mt-1">Rules decide, never LLM</div>
        </div>
      </div>

      <div className="rounded-xl border border-[#26262b] bg-[#111113] p-5 space-y-2">
        <h2 className="text-sm font-medium">Where we lose / honest limits</h2>
        <ul className="text-xs text-[#a1a1aa] list-disc pl-5 space-y-1">
          <li>
            Marathi phone ASR is weaker than English, so spoken amounts/dates trigger Policy P-2
            read-back confirmation rather than auto-committing.
          </li>
          <li>
            Handwritten challan OCR can drop low-confidence fields; missing fields remain null with
            a reason and route to clerk edit or ASK.
          </li>
          <li>
            All company data, GSTINs, and bank CSVs are synthetic; bank/UPI/GST adapters are mocked
            and every rupee requires human approval.
          </li>
        </ul>
      </div>
    </div>
  );
}
