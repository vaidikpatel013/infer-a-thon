"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

export default function VendorsPage() {
  const [vendors, setVendors] = useState<any[]>([]);

  useEffect(() => {
    apiFetch("/v1/vendors").then((d) => setVendors(d.vendors || [])).catch(() => {});
  }, []);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Vendor Master (Bhosale Polymers)</h1>
        <p className="text-sm text-[#a1a1aa] mt-1">
          Seeded suppliers with Latin + Devanagari aliases, masked bank details, and P-4 callback
          numbers.
        </p>
      </div>

      <div className="grid md:grid-cols-2 gap-4">
        {vendors.map((v) => (
          <div
            key={v.id}
            className="rounded-xl border border-[#26262b] bg-[#111113] p-5 space-y-3"
          >
            <div className="flex items-start justify-between">
              <div>
                <div className="font-mono text-xs text-[#8d8d96]">
                  {v.id} · {v.msme_class} · {v.terms_days}d terms · lang={v.language}
                </div>
                <div className="text-base font-semibold mt-0.5">{v.name}</div>
              </div>
              <span className="rounded bg-[#17171a] border border-[#26262b] px-2 py-0.5 text-xs font-mono">
                {v.gstin}
              </span>
            </div>

            <div className="text-xs text-[#a1a1aa] space-y-1">
              <div>
                <span className="text-[#8d8d96]">Callback (P-4):</span>{" "}
                <span className="font-mono">{v.callback_phone}</span>
              </div>
              {v.banks?.map((b: any) => (
                <div key={b.id}>
                  <span className="text-[#8d8d96]">Bank on file:</span>{" "}
                  <span className="font-mono">
                    {b.account_masked} · {b.ifsc} · {b.upi}
                  </span>
                </div>
              ))}
            </div>

            <div className="flex flex-wrap gap-1.5 pt-1">
              {(v.aliases || []).map((al: any, i: number) => (
                <span
                  key={i}
                  className="rounded-md border border-[#26262b] bg-[#17171a] px-2 py-0.5 text-xs text-[#a1a1aa]"
                >
                  {al.alias}
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
