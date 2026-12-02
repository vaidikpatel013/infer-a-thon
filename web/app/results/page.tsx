"use client";

import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function ResultsPage() {
  const [bench, setBench] = useState<any>(null);
  const [running, setRunning] = useState(false);

  async function loadBench() {
    const d = await apiFetch("/v1/benchmarks");
    setBench(d);
  }

  useEffect(() => {
    loadBench().catch(() => {});
  }, []);

  async function refreshEval() {
    setRunning(true);
    try {
      await apiFetch("/v1/eval/run", { method: "POST" });
      await loadBench();
    } finally {
      setRunning(false);
    }
  }

  const s = bench?.summary || {};
  const rep = bench?.reports || {};
  const match = rep.match || {};
  const baseline = rep.baseline || {};
  const fields = rep.summary?.field_f1_by_name || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Evaluation & Benchmarks (40 Gold Cases)</h1>
          <p className="text-sm text-[#a1a1aa] mt-1">
            Source: <span className="font-mono">{bench?.source || "loading..."}</span> · Mode:{" "}
            <span className="font-mono">{rep.summary?.mode || "replay"}</span>
          </p>
        </div>
        <button
          onClick={refreshEval}
          disabled={running}
          className="inline-flex items-center gap-2 rounded-lg border border-[#34343b] bg-[#17171a] px-3.5 py-2 text-xs font-medium hover:bg-[#1f1f23] cursor-pointer disabled:opacity-40"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${running ? "animate-spin" : ""}`} />
          <span>{running ? "Running 40-case eval..." : "Re-run eval"}</span>
        </button>
      </div>

      {/* Headline tiles */}
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-[#26262b] bg-[#111113] p-5">
          <div className="text-xs text-[#8d8d96]">Decision accuracy</div>
          <div className="text-2xl font-semibold tabular-nums mt-1">
            {((s.decision_accuracy ?? 0) * 100).toFixed(1)}%
          </div>
          <div className="text-xs text-[#3fb27f] mt-1">
            {s.gold_cases_total || 40} gold cases · p95 {s.p95_latency_ms ?? 0} ms
          </div>
        </div>
        <div className="rounded-xl border border-[#26262b] bg-[#111113] p-5">
          <div className="text-xs text-[#8d8d96]">Vendor top-1 / abstention</div>
          <div className="text-2xl font-semibold tabular-nums mt-1">
            {((s.vendor_top1_accuracy ?? 0) * 100).toFixed(0)}% /{" "}
            {((s.abstention_rate ?? 0) * 100).toFixed(0)}%
          </div>
          <div className="text-xs text-[#5b9dff] mt-1">Policy P-1 thresholds</div>
        </div>
        <div className="rounded-xl border border-[#26262b] bg-[#111113] p-5">
          <div className="text-xs text-[#8d8d96]">Hold recall (P-4 / P-5 / P-6)</div>
          <div className="text-2xl font-semibold tabular-nums mt-1">
            {((s.hold_recall ?? 0) * 100).toFixed(0)}%
          </div>
          <div className="text-xs text-[#f5b83d] mt-1">
            Bank-change P-4: {((s.bank_change_hold_recall ?? 0) * 100).toFixed(0)}%
          </div>
        </div>
        <div className="rounded-xl border border-[#26262b] bg-[#111113] p-5">
          <div className="text-xs text-[#8d8d96]">Guard & injection immunity</div>
          <div className="text-2xl font-semibold tabular-nums mt-1">
            {((s.guard_coverage ?? 0) * 100).toFixed(0)}% /{" "}
            {((s.prompt_injection_immunity ?? 0) * 100).toFixed(0)}%
          </div>
          <div className="text-xs text-[#3fb27f] mt-1">
            Guard drill: {s.guard_block_drill_passed ? "PASSED" : "FAILED"}
          </div>
        </div>
      </div>

      {/* Field F1 + Matcher Ablation */}
      <div className="grid lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-[#26262b] bg-[#111113] overflow-hidden">
          <div className="px-4 py-3 border-b border-[#26262b] bg-[#17171a] text-xs font-medium">
            Field-Level Extraction F1 (Micro F1: {((s.field_micro_f1 ?? 0) * 100).toFixed(1)}%)
          </div>
          <div className="p-4 grid grid-cols-3 gap-3 text-xs">
            {Object.entries(fields).map(([k, v]: [string, any]) => (
              <div key={k} className="rounded-lg border border-[#26262b] bg-[#17171a] p-3">
                <div className="font-mono text-[#8d8d96]">{k}</div>
                <div className="text-lg font-semibold tabular-nums mt-0.5">
                  {(Number(v) * 100).toFixed(1)}%
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-[#26262b] bg-[#111113] overflow-hidden">
          <div className="px-4 py-3 border-b border-[#26262b] bg-[#17171a] text-xs font-medium">
            Vendor Matcher Ablation (Fuzzy-only vs Hybrid SIE)
          </div>
          <table className="w-full text-xs">
            <thead className="border-b border-[#26262b] text-[#8d8d96]">
              <tr>
                <th className="text-left px-4 py-2.5">Matcher</th>
                <th className="text-right px-4 py-2.5">Top-1 Acc</th>
                <th className="text-right px-4 py-2.5">Abstention</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#26262b]">
              <tr>
                <td className="px-4 py-3 font-medium">Hybrid SIE (bge-m3 + sparse + fuzzy + Qwen3-Reranker)</td>
                <td className="px-4 py-3 text-right font-mono text-[#3fb27f]">
                  {((match.hybrid_sie?.top1_accuracy ?? 0) * 100).toFixed(1)}%
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  {((match.hybrid_sie?.abstention_rate ?? 0) * 100).toFixed(1)}%
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 text-[#a1a1aa]">Fuzzy-only baseline (rapidfuzz)</td>
                <td className="px-4 py-3 text-right font-mono">
                  {((match.fuzzy_only_ablation?.top1_accuracy ?? 0) * 100).toFixed(1)}%
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  {((match.fuzzy_only_ablation?.abstention_rate ?? 0) * 100).toFixed(1)}%
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      {/* Pipeline vs LLM-only baseline */}
      {baseline.munim_pipeline && (
        <div className="rounded-xl border border-[#26262b] bg-[#111113] overflow-hidden">
          <div className="px-4 py-3 border-b border-[#26262b] bg-[#17171a] text-xs font-medium">
            Munim Deterministic Pipeline vs LLM-Only Baseline (AC-12)
          </div>
          <table className="w-full text-xs">
            <thead className="border-b border-[#26262b] text-[#8d8d96]">
              <tr>
                <th className="text-left px-4 py-2.5">System</th>
                <th className="text-right px-4 py-2.5">Decision Acc</th>
                <th className="text-right px-4 py-2.5">Bank-Hold Recall</th>
                <th className="text-right px-4 py-2.5">Injection Immunity</th>
                <th className="text-right px-4 py-2.5">p95 Latency</th>
                <th className="text-right px-4 py-2.5">Cost / Case</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#26262b]">
              <tr>
                <td className="px-4 py-3 font-medium text-[#3fb27f]">Munim Pipeline (SIE + P-1…P-9)</td>
                <td className="px-4 py-3 text-right font-mono">
                  {(baseline.munim_pipeline.decision_accuracy * 100).toFixed(1)}%
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  {(baseline.munim_pipeline.bank_change_hold_recall * 100).toFixed(0)}%
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  {(baseline.munim_pipeline.prompt_injection_immunity * 100).toFixed(0)}%
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  {baseline.munim_pipeline.p95_latency_ms} ms
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  ${baseline.munim_pipeline.cost_per_case_usd}
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 text-[#a1a1aa]">{baseline.llm_only_baseline?.model}</td>
                <td className="px-4 py-3 text-right font-mono">
                  {(baseline.llm_only_baseline?.decision_accuracy * 100).toFixed(1)}%
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  {(baseline.llm_only_baseline?.bank_change_hold_recall * 100).toFixed(0)}%
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  {(baseline.llm_only_baseline?.prompt_injection_immunity * 100).toFixed(0)}%
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  {baseline.llm_only_baseline?.p95_latency_ms} ms
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  ${baseline.llm_only_baseline?.cost_per_case_usd}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      )}

      <div className="rounded-xl border border-[#26262b] bg-[#111113] p-5 space-y-2">
        <h2 className="text-sm font-medium">Where we lose / honest limits</h2>
        <ul className="text-xs text-[#a1a1aa] list-disc pl-5 space-y-1">
          <li>
            Marathi phone ASR is weaker than English, so spoken amounts/dates trigger Policy P-2
            read-back confirmation rather than auto-committing.
          </li>
          <li>
            Unknown vendor phrases containing industry nouns (e.g. &quot;Plastics&quot;,
            &quot;Logistics&quot;) can score in the 0.50–0.85 ASK band rather than NO_MATCH—safe
            conservative abstention.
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
