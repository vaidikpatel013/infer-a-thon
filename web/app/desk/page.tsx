"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DecisionBadge } from "@/components/DecisionBadge";
import { apiFetch, formatINR } from "@/lib/api";

const FILTERS = ["ALL", "APPROVE_FOR_PAYMENT", "PART_PAY", "HOLD", "ASK", "NO_MATCH"];

export default function DeskPage() {
  const [cases, setCases] = useState<any[]>([]);
  const [filter, setFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch("/v1/cases")
      .then((d) => setCases(d.cases || []))
      .finally(() => setLoading(false));
  }, []);

  const filtered = filter === "ALL" ? cases : cases.filter((c) => c.decision === filter);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Accounts Desk Inbox</h1>
          <p className="text-sm text-[#a1a1aa]">All processed vendor threads and payables cases.</p>
        </div>
        <Link
          href="/sim"
          className="rounded-lg bg-[#3fb27f] px-3.5 py-2 text-sm font-medium text-[#0a0a0b]"
        >
          New thread in Simulator
        </Link>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {FILTERS.map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`px-3 py-1.5 rounded-lg text-xs font-mono cursor-pointer ${
              filter === f
                ? "bg-[#1f1f23] text-[#f2f2f3] border border-[#34343b]"
                : "bg-[#111113] text-[#8d8d96] border border-[#26262b] hover:text-[#f2f2f3]"
            }`}
          >
            {f}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="rounded-xl border border-[#26262b] bg-[#111113] p-8 text-center text-sm text-[#8d8d96]">
          Loading cases...
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-xl border border-[#26262b] bg-[#111113] p-8 text-center space-y-2">
          <div className="text-sm text-[#a1a1aa]">No cases yet. Run your first sample!</div>
          <Link href="/" className="inline-block text-xs font-mono text-[#5b9dff] hover:underline">
            Go to Landing →
          </Link>
        </div>
      ) : (
        <div className="rounded-xl border border-[#26262b] bg-[#111113] overflow-hidden">
          <table className="w-full text-sm">
            <thead className="border-b border-[#26262b] bg-[#17171a] text-xs text-[#8d8d96]">
              <tr>
                <th className="text-left px-4 py-3 font-medium">Case ID</th>
                <th className="text-left px-4 py-3 font-medium">Vendor</th>
                <th className="text-left px-4 py-3 font-medium">Invoice</th>
                <th className="text-right px-4 py-3 font-medium">Amount</th>
                <th className="text-left px-4 py-3 font-medium">Decision</th>
                <th className="text-right px-4 py-3 font-medium">Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#26262b]">
              {filtered.map((c) => (
                <tr key={c.id} className="hover:bg-[#17171a]">
                  <td className="px-4 py-3 font-mono text-xs">
                    <Link href={`/case/${c.id}`} className="text-[#5b9dff] hover:underline">
                      {c.id}
                    </Link>
                  </td>
                  <td className="px-4 py-3">{c.vendor_name || "Unresolved"}</td>
                  <td className="px-4 py-3 font-mono text-xs text-[#a1a1aa]">
                    {c.invoice_number || "—"}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    {formatINR(c.amount_inr)}
                  </td>
                  <td className="px-4 py-3">
                    <DecisionBadge outcome={c.decision} />
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-xs text-[#8d8d96]">
                    {Math.round(c.total_ms || 0)} ms
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
