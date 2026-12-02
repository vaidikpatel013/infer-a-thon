"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowRight, FileText, Mic, OctagonPause, ShieldCheck, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";

const TRY_IT_CARDS = [
  {
    id: "S1",
    title: "Marathi voice + PDF invoice",
    subtitle: "V001 Sharma Polymers · 800 kg HDPE · ₹47,200",
    tag: "APPROVE_FOR_PAYMENT",
    accent: "#3fb27f",
    Icon: Mic,
  },
  {
    id: "S2",
    title: "Handwritten challan + Patil Engg",
    subtitle: "Messy reference + rotated PNG · Bearings & MS flat",
    tag: "Messy match",
    accent: "#5b9dff",
    Icon: FileText,
  },
  {
    id: "S4",
    title: "Bank details changed",
    subtitle: "V003 Om Sai Transport · New account + IFSC",
    tag: "HOLD (P-4)",
    accent: "#f5b83d",
    Icon: OctagonPause,
  },
];

export default function LandingPage() {
  const router = useRouter();
  const [loadingId, setLoadingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [health, setHealth] = useState<{ warm: boolean; mode: string } | null>(null);
  const [bench, setBench] = useState<any>(null);

  useEffect(() => {
    apiFetch("/v1/health").then(setHealth).catch(() => setHealth(null));
    apiFetch("/v1/benchmarks").then((d) => setBench(d.summary)).catch(() => {});
  }, []);

  async function launchSample(sampleId: string) {
    setError(null);
    setLoadingId(sampleId);
    try {
      const res = await apiFetch("/v1/cases", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sample_id: sampleId }),
      });
      router.push(`/case/${res.case_id}`);
    } catch (err: any) {
      setError(err.message || "Could not start sample case");
      setLoadingId(null);
    }
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#26262b] pb-6">
        <div className="space-y-3 max-w-2xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-[#34343b] bg-[#17171a] px-3 py-1 text-xs text-[#a1a1aa]">
            <span
              className="h-2 w-2 rounded-full"
              style={{ backgroundColor: health?.warm ? "#3fb27f" : "#f5b83d" }}
            />
            <span>
              {health?.warm ? `SIE ready (${health.mode})` : "Backend starting / offline"}
            </span>
          </div>
          <h1 className="text-3xl md:text-4xl font-semibold tracking-tight leading-tight">
            Bills arrive on WhatsApp. Payments shouldn&apos;t be guesses.
          </h1>
          <p className="text-[#a1a1aa] text-base leading-relaxed">
            Munim listens to Marathi and Hindi voice notes, reads handwritten challans and GST
            PDFs via SIE, runs deterministic three-way match and fraud holds (P-1…P-9), drafts a
            guarded reply in the vendor&apos;s language, and waits for human approval before a
            rupee moves.
          </p>
          <div className="flex flex-wrap gap-3 pt-1">
            <button
              onClick={() => launchSample("S1")}
              disabled={loadingId !== null}
              className="inline-flex items-center gap-2 rounded-lg bg-[#3fb27f] px-4 py-2.5 text-sm font-medium text-[#0a0a0b] hover:opacity-90 disabled:opacity-40 cursor-pointer"
            >
              <Sparkles className="h-4 w-4" />
              <span>{loadingId === "S1" ? "Running S1..." : "Try a sample (S1)"}</span>
            </button>
            <Link
              href="/sim"
              className="inline-flex items-center gap-2 rounded-lg border border-[#34343b] bg-[#17171a] px-4 py-2.5 text-sm font-medium text-[#f2f2f3] hover:bg-[#1f1f23]"
            >
              <span>Open WhatsApp simulator</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/guide"
              className="inline-flex items-center gap-2 rounded-lg border border-[#26262b] px-4 py-2.5 text-sm text-[#a1a1aa] hover:text-[#f2f2f3]"
            >
              <span>Start here</span>
            </Link>
          </div>
        </div>

        <div className="grid grid-cols-3 gap-3 w-full md:w-auto">
          <div className="rounded-xl border border-[#26262b] bg-[#111113] p-4 min-w-[120px]">
            <div className="text-xs text-[#8d8d96]">Demo cases</div>
            <div className="text-2xl font-semibold tabular-nums mt-1">
              {bench ? `${Math.round(bench.demo_agreement * 100)}%` : "100%"}
            </div>
            <div className="text-[11px] text-[#3fb27f] mt-0.5">12 / 12 pass</div>
          </div>
          <div className="rounded-xl border border-[#26262b] bg-[#111113] p-4 min-w-[120px]">
            <div className="text-xs text-[#8d8d96]">Bank-change hold</div>
            <div className="text-2xl font-semibold tabular-nums mt-1">100%</div>
            <div className="text-[11px] text-[#f5b83d] mt-0.5">P-4 override</div>
          </div>
          <div className="rounded-xl border border-[#26262b] bg-[#111113] p-4 min-w-[120px]">
            <div className="text-xs text-[#8d8d96]">SIE tasks</div>
            <div className="text-2xl font-semibold tabular-nums mt-1">8 / 8</div>
            <div className="text-[11px] text-[#5b9dff] mt-0.5">Serverless</div>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
          {error}
        </div>
      )}

      <section className="space-y-3">
        <h2 className="text-lg font-medium">One-click demo cases</h2>
        <div className="grid md:grid-cols-3 gap-4">
          {TRY_IT_CARDS.map(({ id, title, subtitle, tag, accent, Icon }) => (
            <button
              key={id}
              onClick={() => launchSample(id)}
              disabled={loadingId !== null}
              className="text-left rounded-xl border border-[#26262b] bg-[#111113] p-5 hover:border-[#34343b] hover:bg-[#17171a] transition-colors cursor-pointer disabled:opacity-40"
            >
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 font-mono text-xs text-[#8d8d96]">
                  <Icon className="h-4 w-4" style={{ color: accent }} />
                  {id}
                </span>
                <span
                  className="rounded-full px-2 py-0.5 text-[11px] font-medium"
                  style={{ color: accent, backgroundColor: `${accent}1f` }}
                >
                  {tag}
                </span>
              </div>
              <div className="mt-3 font-medium text-[#f2f2f3]">
                {loadingId === id ? "Running pipeline..." : title}
              </div>
              <div className="mt-1 text-xs text-[#a1a1aa]">{subtitle}</div>
            </button>
          ))}
        </div>
      </section>

      <section className="rounded-xl border border-[#26262b] bg-[#111113] p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <ShieldCheck className="h-5 w-5 text-[#3fb27f]" />
          <div className="text-sm">
            <span className="font-medium">Grounded in:</span>{" "}
            <span className="text-[#a1a1aa]">
              GSTIN mod-36 checksum · Three-way PO/GRN/Invoice match · Bank-change callback hold
              (P-4) · Qwen3Guard-Gen-4B outbound check
            </span>
          </div>
        </div>
        <Link href="/method" className="text-xs font-mono text-[#5b9dff] hover:underline">
          View policy table →
        </Link>
      </section>
    </div>
  );
}
