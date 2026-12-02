"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DecisionBadge } from "@/components/DecisionBadge";
import { apiFetch, formatINR } from "@/lib/api";

export default function ApprovalsPage() {
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch("/v1/approvals")
      .then((d) => setItems(d.approvals || []))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Approvals Queue</h1>
        <p className="text-sm text-[#a1a1aa] mt-1">
          Every payment instruction and commit-class reply waits for human approval under Policy P-7.
        </p>
      </div>

      {loading ? (
        <div className="rounded-xl border border-[#26262b] bg-[#111113] p-8 text-sm text-[#8d8d96]">
          Loading approvals...
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-[#26262b] bg-[#111113] p-8 text-sm text-[#8d8d96]">
          No cases in the approval queue yet. Run S1 or S12 from Simulator or Landing.
        </div>
      ) : (
        <div className="rounded-xl border border-[#26262b] bg-[#111113] overflow-hidden">
          <table className="w-full text-sm">
            <thead className="border-b border-[#26262b] bg-[#17171a] text-xs text-[#8d8d96]">
              <tr>
                <th className="text-left px-4 py-3 font-medium">Case</th>
                <th className="text-left px-4 py-3 font-medium">Vendor</th>
                <th className="text-right px-4 py-3 font-medium">Amount</th>
                <th className="text-left px-4 py-3 font-medium">Decision</th>
                <th className="text-center px-4 py-3 font-medium">Approvers (P-7)</th>
                <th className="text-left px-4 py-3 font-medium">Status / Payment CSV</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#26262b]">
              {items.map((it) => (
                <tr key={it.case_id} className="hover:bg-[#17171a]">
                  <td className="px-4 py-3 font-mono text-xs">
                    <Link href={`/case/${it.case_id}`} className="text-[#5b9dff] hover:underline">
                      {it.case_id}
                    </Link>
                  </td>
                  <td className="px-4 py-3">{it.vendor_name}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{formatINR(it.amount_inr)}</td>
                  <td className="px-4 py-3">
                    <DecisionBadge outcome={it.decision} />
                  </td>
                  <td className="px-4 py-3 text-center font-mono text-xs">
                    {it.approvals_count} / {it.approvers_needed}
                  </td>
                  <td className="px-4 py-3 text-xs font-mono text-[#a1a1aa]">
                    {it.payment_file ? (
                      <span className="text-[#3fb27f]">{it.payment_file}</span>
                    ) : (
                      <span>{it.status}</span>
                    )}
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
