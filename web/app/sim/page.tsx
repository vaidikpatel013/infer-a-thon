"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CheckCircle2, Loader2, Paperclip, Send } from "lucide-react";
import { DecisionBadge } from "@/components/DecisionBadge";
import { apiFetch, formatINR } from "@/lib/api";

const STAGES = [
  { key: "receive", label: "Receive", color: "#8d8d96" },
  { key: "perceive", label: "Perceive (Whisper / LightOnOCR / PDF)", color: "#2dd4bf" },
  { key: "extract", label: "Extract (GLiNER2 + GLiNER2.5)", color: "#a78bfa" },
  { key: "match", label: "Match (bge-m3 + Qwen3-Reranker)", color: "#5b9dff" },
  { key: "decide", label: "Validate & Decide (P-1…P-9)", color: "#f472b6" },
  { key: "reply", label: "Translate & Guard (MADLAD + Qwen3Guard)", color: "#f5b83d" },
];

export default function SimulatorPage() {
  const [samples, setSamples] = useState<any[]>([]);
  const [selectedSample, setSelectedSample] = useState("S1");
  const [senderRole, setSenderRole] = useState<"vendor" | "staff">("vendor");
  const [lang, setLang] = useState("mr");
  const [text, setText] = useState("");
  const [files, setFiles] = useState<FileList | null>(null);
  const [running, setRunning] = useState(false);
  const [activeStage, setActiveStage] = useState<number>(-1);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch("/v1/samples").then((d) => setSamples(d.samples || [])).catch(() => {});
  }, []);

  async function runSample(sampleId: string) {
    setError(null);
    setRunning(true);
    setResult(null);
    setActiveStage(0);
    const timer = setInterval(() => {
      setActiveStage((s) => (s < STAGES.length - 1 ? s + 1 : s));
    }, 350);
    try {
      const res = await apiFetch("/v1/cases", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sample_id: sampleId }),
      });
      setActiveStage(STAGES.length);
      setResult(res);
    } catch (err: any) {
      setError(err.message || "Failed to run sample");
    } finally {
      clearInterval(timer);
      setRunning(false);
    }
  }

  async function sendCustom(e: React.FormEvent) {
    e.preventDefault();
    if (!text.trim() && (!files || files.length === 0)) return;
    setError(null);
    setRunning(true);
    setResult(null);
    setActiveStage(0);
    try {
      const fd = new FormData();
      if (text.trim()) fd.append("text", text.trim());
      fd.append("lang", lang);
      fd.append("sender_role", senderRole);
      if (files) {
        Array.from(files).forEach((f) => fd.append("files", f));
      }
      const res = await apiFetch("/v1/cases", { method: "POST", body: fd });
      setActiveStage(STAGES.length);
      setResult(res);
    } catch (err: any) {
      setError(err.message || "Upload failed");
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">WhatsApp Simulator</h1>
        <p className="text-sm text-[#a1a1aa] mt-1">
          Send a sample thread (S1–S12) or custom Marathi/Hindi message + invoice attachment and
          watch the DAG pipeline react.
        </p>
      </div>

      <div className="grid lg:grid-cols-12 gap-6">
        {/* Left: Phone frame */}
        <div className="lg:col-span-5 rounded-2xl border border-[#34343b] bg-[#111113] overflow-hidden flex flex-col">
          <div className="bg-[#17171a] border-b border-[#26262b] px-4 py-3 flex items-center justify-between">
            <div>
              <div className="text-sm font-medium">Bhosale Polymers Desk</div>
              <div className="text-[11px] text-[#3fb27f]">Munim Agent · online</div>
            </div>
            <div className="flex rounded-lg border border-[#26262b] bg-[#0a0a0b] p-0.5 text-xs">
              {(["vendor", "staff"] as const).map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={() => setSenderRole(r)}
                  className={`px-2.5 py-1 rounded-md capitalize cursor-pointer ${
                    senderRole === r ? "bg-[#1f1f23] text-[#f2f2f3]" : "text-[#8d8d96]"
                  }`}
                >
                  {r}
                </button>
              ))}
            </div>
          </div>

          <div className="p-4 space-y-4 flex-1 bg-[#0a0a0b]/60">
            <div className="space-y-2">
              <div className="text-xs text-[#8d8d96]">Quick sample runner (S1–S12)</div>
              <div className="flex gap-2">
                <select
                  value={selectedSample}
                  onChange={(e) => setSelectedSample(e.target.value)}
                  className="flex-1 rounded-lg border border-[#34343b] bg-[#17171a] px-3 py-2 text-sm text-[#f2f2f3]"
                >
                  {samples.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.id}: {s.slug} ({s.expected?.outcome})
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => runSample(selectedSample)}
                  disabled={running}
                  className="rounded-lg bg-[#3fb27f] px-4 py-2 text-sm font-medium text-[#0a0a0b] hover:opacity-90 disabled:opacity-40 cursor-pointer"
                >
                  {running ? "Running..." : "Send"}
                </button>
              </div>
            </div>

            {result && (
              <div className="space-y-3 pt-2 border-t border-[#26262b]">
                <div className="ml-auto max-w-[85%] rounded-xl bg-[#1f1f23] border border-[#34343b] p-3 text-xs space-y-1">
                  <div className="text-[#8d8d96] font-mono">
                    {senderRole} · {result.inputs?.map((i: any) => i.kind).join(" + ")}
                  </div>
                  <div>
                    Vendor: <span className="font-medium">{result.vendor?.name || "Unresolved"}</span>
                  </div>
                </div>
                {result.replies?.[0] && (
                  <div className="mr-auto max-w-[90%] rounded-xl bg-[#17171a] border border-[#34343b] p-3 text-sm space-y-1.5">
                    <div className="flex items-center justify-between text-[11px] font-mono text-[#8d8d96]">
                      <span>Munim ({result.replies[0].lang})</span>
                      <span className="text-[#3fb27f]">guard: {result.replies[0].guard?.verdict}</span>
                    </div>
                    <div className="leading-relaxed">{result.replies[0].text}</div>
                  </div>
                )}
              </div>
            )}
          </div>

          <form onSubmit={sendCustom} className="p-3 border-t border-[#26262b] bg-[#17171a] space-y-2">
            <div className="flex gap-2">
              <select
                value={lang}
                onChange={(e) => setLang(e.target.value)}
                className="rounded-lg border border-[#34343b] bg-[#111113] px-2 py-1.5 text-xs"
              >
                <option value="mr">Marathi</option>
                <option value="hi">Hindi</option>
                <option value="en">English</option>
              </select>
              <label className="inline-flex items-center gap-1.5 rounded-lg border border-[#34343b] bg-[#111113] px-2.5 py-1.5 text-xs text-[#a1a1aa] cursor-pointer hover:text-[#f2f2f3]">
                <Paperclip className="h-3.5 w-3.5" />
                <span>{files?.length ? `${files.length} file(s)` : "Attach PDF/Photo/Audio"}</span>
                <input
                  type="file"
                  multiple
                  className="hidden"
                  onChange={(e) => setFiles(e.target.files)}
                />
              </label>
            </div>
            <div className="flex gap-2">
              <input
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="Type message (e.g. Patil Engg ka bill, 18 hazaar)..."
                className="flex-1 rounded-lg border border-[#34343b] bg-[#0a0a0b] px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={running}
                className="rounded-lg bg-[#5b9dff] px-3 py-2 text-sm font-medium text-[#0a0a0b] hover:opacity-90 disabled:opacity-40 cursor-pointer"
              >
                <Send className="h-4 w-4" />
              </button>
            </div>
          </form>
        </div>

        {/* Right: Live StageRail & Result */}
        <div className="lg:col-span-7 space-y-4">
          <div className="rounded-xl border border-[#26262b] bg-[#111113] p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-medium">Live Pipeline Stage Rail</h2>
              {result && <DecisionBadge outcome={result.decision?.outcome} />}
            </div>
            <div className="space-y-2">
              {STAGES.map((st, idx) => {
                const done = activeStage > idx || (result && activeStage >= idx);
                const active = running && activeStage === idx;
                return (
                  <div
                    key={st.key}
                    className="flex items-center justify-between rounded-lg border border-[#26262b] bg-[#17171a] px-3.5 py-2.5 text-sm"
                  >
                    <div className="flex items-center gap-2.5">
                      <span
                        className="h-2.5 w-2.5 rounded-full"
                        style={{ backgroundColor: st.color }}
                      />
                      <span>{st.label}</span>
                    </div>
                    {done ? (
                      <CheckCircle2 className="h-4 w-4 text-[#3fb27f]" />
                    ) : active ? (
                      <Loader2 className="h-4 w-4 animate-spin text-[#5b9dff]" />
                    ) : (
                      <span className="text-xs font-mono text-[#8d8d96]">idle</span>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {error && (
            <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
              {error}
            </div>
          )}

          {result && (
            <div className="rounded-xl border border-[#34343b] bg-[#111113] p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-xs font-mono text-[#8d8d96]">Case {result.case_id}</div>
                  <div className="text-lg font-semibold mt-0.5">
                    {result.vendor?.name || "Vendor unresolved"} ·{" "}
                    <span className="tabular-nums">
                      {formatINR(result.decision?.payable_inr)}
                    </span>
                  </div>
                </div>
                <Link
                  href={`/case/${result.case_id}`}
                  className="rounded-lg bg-[#f2f2f3] px-4 py-2 text-sm font-medium text-[#0a0a0b] hover:opacity-90"
                >
                  Open full case view →
                </Link>
              </div>
              <ul className="text-sm text-[#a1a1aa] list-disc pl-5 space-y-1">
                {(result.decision?.reasons || []).map((r: string, i: number) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
