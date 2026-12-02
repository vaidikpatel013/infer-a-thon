"use client";

import { useEffect, useState } from "react";
import { apiFetch, formatINR } from "@/lib/api";

export default function LedgerPage() {
  const [ledger, setLedger] = useState<any>(null);
  const [tab, setTab] = useState<"pos" | "grns" | "invoices" | "bank_txns">("pos");

  useEffect(() => {
    apiFetch("/v1/ledger").then(setLedger).catch(() => {});
  }, []);

  if (!ledger) {
    return <div className="text-sm text-[#8d8d96] p-8">Loading ledger...</div>;
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Seeded ERP & Bank Ledger</h1>
        <p className="text-sm text-[#a1a1aa] mt-1">
          {ledger.pos.length} POs · {ledger.grns.length} GRNs · {ledger.invoices.length} historical
          invoices · {ledger.bank_txns.length} bank CSV rows.
        </p>
      </div>

      <div className="flex gap-2">
        {(
          [
            ["pos", `POs (${ledger.pos.length})`],
            ["grns", `GRNs (${ledger.grns.length})`],
            ["invoices", `Invoices (${ledger.invoices.length})`],
            ["bank_txns", `Bank CSV (${ledger.bank_txns.length})`],
          ] as const
        ).map(([k, label]) => (
          <button
            key={k}
            onClick={() => setTab(k)}
            className={`px-3 py-1.5 rounded-lg text-xs font-mono cursor-pointer ${
              tab === k
                ? "bg-[#1f1f23] text-[#f2f2f3] border border-[#34343b]"
                : "bg-[#111113] text-[#8d8d96] border border-[#26262b]"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="rounded-xl border border-[#26262b] bg-[#111113] overflow-hidden">
        {tab === "pos" && (
          <table className="w-full text-xs">
            <thead className="border-b border-[#26262b] bg-[#17171a] text-[#8d8d96]">
              <tr>
                <th className="text-left px-4 py-3">PO ID</th>
                <th className="text-left px-4 py-3">Vendor</th>
                <th className="text-left px-4 py-3">Date</th>
                <th className="text-left px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#26262b]">
              {ledger.pos.map((p: any) => (
                <tr key={p.id}>
                  <td className="px-4 py-2.5 font-mono">{p.id}</td>
                  <td className="px-4 py-2.5 font-mono">{p.vendor_id}</td>
                  <td className="px-4 py-2.5 font-mono text-[#a1a1aa]">{p.date}</td>
                  <td className="px-4 py-2.5">{p.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === "grns" && (
          <table className="w-full text-xs">
            <thead className="border-b border-[#26262b] bg-[#17171a] text-[#8d8d96]">
              <tr>
                <th className="text-left px-4 py-3">GRN ID</th>
                <th className="text-left px-4 py-3">PO ID</th>
                <th className="text-left px-4 py-3">Date</th>
                <th className="text-left px-4 py-3">Received By</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#26262b]">
              {ledger.grns.map((g: any) => (
                <tr key={g.id}>
                  <td className="px-4 py-2.5 font-mono">{g.id}</td>
                  <td className="px-4 py-2.5 font-mono">{g.po_id}</td>
                  <td className="px-4 py-2.5 font-mono text-[#a1a1aa]">{g.date}</td>
                  <td className="px-4 py-2.5">{g.received_by}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === "invoices" && (
          <table className="w-full text-xs">
            <thead className="border-b border-[#26262b] bg-[#17171a] text-[#8d8d96]">
              <tr>
                <th className="text-left px-4 py-3">ID</th>
                <th className="text-left px-4 py-3">Vendor</th>
                <th className="text-left px-4 py-3">Number</th>
                <th className="text-left px-4 py-3">Date</th>
                <th className="text-right px-4 py-3">Total</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#26262b]">
              {ledger.invoices.map((inv: any) => (
                <tr key={inv.id}>
                  <td className="px-4 py-2.5 font-mono">{inv.id}</td>
                  <td className="px-4 py-2.5 font-mono">{inv.vendor_id}</td>
                  <td className="px-4 py-2.5 font-mono">{inv.number}</td>
                  <td className="px-4 py-2.5 font-mono text-[#a1a1aa]">{inv.date}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums">{formatINR(inv.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === "bank_txns" && (
          <table className="w-full text-xs">
            <thead className="border-b border-[#26262b] bg-[#17171a] text-[#8d8d96]">
              <tr>
                <th className="text-left px-4 py-3">Date</th>
                <th className="text-left px-4 py-3">Counterparty</th>
                <th className="text-left px-4 py-3">Narration</th>
                <th className="text-left px-4 py-3">UTR</th>
                <th className="text-right px-4 py-3">Amount</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#26262b]">
              {ledger.bank_txns.map((b: any) => (
                <tr key={b.id}>
                  <td className="px-4 py-2.5 font-mono text-[#a1a1aa]">{b.date}</td>
                  <td className="px-4 py-2.5">{b.counterparty}</td>
                  <td className="px-4 py-2.5 font-mono text-[#8d8d96]">{b.narration}</td>
                  <td className="px-4 py-2.5 font-mono">{b.utr}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums">{formatINR(b.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
