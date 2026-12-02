"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import {
  CheckCircle2,
  Copy,
  Download,
  Edit3,
  PhoneCall,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { DecisionBadge } from "@/components/DecisionBadge";
import { API_BASE, apiFetch, formatINR } from "@/lib/api";

const TABS = ["Source", "Fields", "Matches", "Rules", "Reply", "JSON"] as const;
type TabKey = (typeof TABS)[number];

export default function CaseDetailPage() {
  const params = useParams<{ id: string }>();
  const caseId = params?.id;

  const [data, setData] = useState<any>(null);
  const [tab, setTab] = useState<TabKey>("Fields");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const [approverId, setApproverId] = useState("owner");
  const [pin, setPin] = useState("1234");
  const [editingField, setEditingField] = useState<string | null>(null);
  const [editVal, setEditVal] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadCase() {
    if (!caseId) return;
    try {
      const res = await apiFetch(`/v1/cases/${caseId}`);
      setData(res);
    } catch (err: any) {
      setError(err.message || "Failed to load case");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadCase();
  }, [caseId]);

  function notify(msg: string) {
    setToast(msg);
    setTimeout(() => setToast(null), 4000);
  }

  async function handleApprove() {
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch(`/v1/cases/${caseId}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ approver_id: approverId, pin }),
      });
      notify(
        res.fully_approved
          ? "Payment approved & guarded vendor reply sent."
          : `Approval recorded (${res.approvals_count}/${res.approvers_needed}). Second approver needed.`
      );
      await loadCase();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleReject() {
    const reason = window.prompt("Rejection reason (min 5 chars):", "Rate mismatch with PO");
    if (!reason || reason.trim().length < 5) return;
    setBusy(true);
    try {
      await apiFetch(`/v1/cases/${caseId}/reject`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ approver_id: approverId, reason }),
      });
      notify("Case rejected and placed on HOLD.");
      await loadCase();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleClearHold() {
    setBusy(true);
    try {
      await apiFetch(`/v1/cases/${caseId}/hold/clear`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cleared_by: "owner", note: "Callback verified on registered number." }),
      });
      notify("Hold cleared after callback verification.");
      await loadCase();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleReadback(confirm: boolean) {
    setBusy(true);
    try {
      await apiFetch(`/v1/cases/${caseId}/readback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ confirm }),
      });
      notify(confirm ? "Read-back confirmed." : "Asked vendor to resend exact amount.");
      await loadCase();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveFieldEdit(name: string) {
    setBusy(true);
    try {
      await apiFetch(`/v1/cases/${caseId}/fields/${name}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ value: editVal, edited_by: "Sunita (clerk)" }),
      });
      setEditingField(null);
      notify(`Updated '${name}' and re-ran policy checks.`);
      await loadCase();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return <div className="text-sm text-[#8d8d96] p-8">Loading case {caseId}...</div>;
  }
  if (!data) {
    return <div className="text-sm text-red-300 p-8">{error || "Case not found."}</div>;
  }

  const r = data.result || {};
  const dec = r.decision || {};
  const vendor = r.vendor || {};
  const inv = r.invoice || {};
  const checks = r.checks || [];
  const reply = (r.replies || [])[0];
  const p2Fail = checks.some((c: any) => c.rule === "P-2" && c.result === "fail");
  const approvalsCount = (data.approvals || []).filter((a: any) => a.action === "approve").length;
  const approversNeeded = dec.approvers_needed || 1;

  return (
    <div className="space-y-5">
      {toast && (
        <div className="rounded-lg border border-[#3fb27f]/40 bg-[#3fb27f]/10 px-4 py-2.5 text-sm text-[#3fb27f]">
          {toast}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-sm text-red-200">
          {error}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#26262b] pb-4">
        <div>
          <div className="text-xs font-mono text-[#8d8d96]">Case {caseId}</div>
          <h1 className="text-2xl font-semibold mt-0.5">
            {vendor.name || "Unresolved Vendor"} ·{" "}
            <span className="tabular-nums">{formatINR(dec.payable_inr)}</span>
          </h1>
        </div>
        <DecisionBadge outcome={dec.outcome} />
      </div>

      <div className="grid lg:grid-cols-12 gap-6">
        {/* Left 5 cols: Decision, Reasons, Readback, ApprovalSheet */}
        <div className="lg:col-span-5 space-y-4">
          <div className="rounded-xl border border-[#26262b] bg-[#111113] p-5 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono text-[#8d8d96]">DECISION</span>
              {dec.floor_applied && (
                <span className="rounded-md bg-[#f5b83d]/15 px-2 py-0.5 text-xs font-mono text-[#f5b83d]">
                  Floor: {dec.floor_applied}
                </span>
              )}
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-lg bg-[#17171a] p-3 border border-[#26262b]">
                <div className="text-[#8d8d96]">Payable</div>
                <div className="text-base font-semibold tabular-nums mt-0.5">
                  {formatINR(dec.payable_inr)}
                </div>
              </div>
              <div className="rounded-lg bg-[#17171a] p-3 border border-[#26262b]">
                <div className="text-[#8d8d96]">Due date (MSME)</div>
                <div className="text-base font-mono mt-0.5">{dec.due_date || "—"}</div>
              </div>
            </div>
            <div className="space-y-1.5 pt-1">
              <div className="text-xs text-[#8d8d96]">Ranked reasons</div>
              <ul className="text-sm text-[#f2f2f3] list-disc pl-4 space-y-1">
                {(dec.reasons || []).map((reason: string, idx: number) => (
                  <li key={idx}>{reason}</li>
                ))}
              </ul>
            </div>
          </div>

          {p2Fail && (
            <div className="rounded-xl border border-[#a78bfa]/40 bg-[#a78bfa]/10 p-4 space-y-2.5">
              <div className="text-sm font-medium text-[#a78bfa]">
                Spoken amount read-back required (Policy P-2)
              </div>
              <p className="text-xs text-[#a1a1aa]">
                Voice note numbers are never committed without confirmation.
              </p>
              <div className="flex gap-2">
                <button
                  onClick={() => handleReadback(true)}
                  disabled={busy}
                  className="rounded-lg bg-[#3fb27f] px-3 py-1.5 text-xs font-medium text-[#0a0a0b] cursor-pointer"
                >
                  Confirm amount
                </button>
                <button
                  onClick={() => handleReadback(false)}
                  disabled={busy}
                  className="rounded-lg border border-[#34343b] px-3 py-1.5 text-xs text-[#f2f2f3] cursor-pointer"
                >
                  Ask vendor to resend
                </button>
              </div>
            </div>
          )}

          {/* Approval Sheet */}
          <div className="rounded-xl border border-[#26262b] bg-[#111113] p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-medium">Human Approval Gate (P-7)</h2>
              <span className="text-xs font-mono text-[#8d8d96]">
                {approvalsCount} / {approversNeeded} approved
              </span>
            </div>

            {data.payment_instruction ? (
              <div className="rounded-lg border border-[#3fb27f]/35 bg-[#3fb27f]/10 p-3.5 text-xs space-y-1">
                <div className="font-medium text-[#3fb27f]">Payment instruction generated</div>
                <div className="font-mono text-[#a1a1aa] break-all">
                  {data.payment_instruction.file_path}
                </div>
                <div className="text-[#a1a1aa]">
                  Mode: {data.payment_instruction.mode} · Amount:{" "}
                  {formatINR(data.payment_instruction.amount_inr)}
                </div>
              </div>
            ) : dec.outcome === "HOLD" ? (
              <button
                onClick={handleClearHold}
                disabled={busy}
                className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-[#f5b83d] px-4 py-2.5 text-sm font-medium text-[#0a0a0b] hover:opacity-90 cursor-pointer disabled:opacity-40"
              >
                <PhoneCall className="h-4 w-4" />
                <span>Callback done — Clear hold</span>
              </button>
            ) : dec.outcome === "APPROVE_FOR_PAYMENT" || dec.outcome === "PART_PAY" ? (
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="text-[11px] text-[#8d8d96]">Approver role</label>
                    <select
                      value={approverId}
                      onChange={(e) => setApproverId(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-[#34343b] bg-[#17171a] px-2.5 py-2 text-xs"
                    >
                      <option value="clerk">Sunita (clerk ≤ ₹50k)</option>
                      <option value="owner">Mr Bhosale (owner)</option>
                      <option value="second_approver">Anjali (second approver)</option>
                    </select>
                  </div>
                  <div>
                    <label className="text-[11px] text-[#8d8d96]">PIN</label>
                    <input
                      type="password"
                      value={pin}
                      onChange={(e) => setPin(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-[#34343b] bg-[#17171a] px-2.5 py-2 text-xs font-mono"
                    />
                  </div>
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={handleApprove}
                    disabled={busy}
                    className="flex-1 rounded-lg bg-[#3fb27f] px-4 py-2 text-sm font-medium text-[#0a0a0b] hover:opacity-90 cursor-pointer disabled:opacity-40"
                  >
                    {busy ? "Processing..." : "Approve payment"}
                  </button>
                  <button
                    onClick={handleReject}
                    disabled={busy}
                    className="rounded-lg border border-[#34343b] bg-[#17171a] px-3 py-2 text-sm text-[#a1a1aa] hover:text-[#f2f2f3] cursor-pointer"
                  >
                    Reject
                  </button>
                </div>
              </div>
            ) : (
              <div className="text-xs text-[#8d8d96]">
                Awaiting vendor response before payment approval can proceed.
              </div>
            )}
          </div>
        </div>

        {/* Right 7 cols: Evidence Tabs */}
        <div className="lg:col-span-7 rounded-xl border border-[#26262b] bg-[#111113] flex flex-col overflow-hidden">
          <div className="flex border-b border-[#26262b] bg-[#17171a] overflow-x-auto">
            {TABS.map((t) => (
              <button
                key={t}
                onClick={() => setTab(t)}
                className={`px-4 py-3 text-xs font-medium border-b-2 transition-colors cursor-pointer ${
                  tab === t
                    ? "border-[#5b9dff] text-[#f2f2f3]"
                    : "border-transparent text-[#8d8d96] hover:text-[#f2f2f3]"
                }`}
              >
                {t}
              </button>
            ))}
          </div>

          <div className="p-5 flex-1 overflow-auto">
            {tab === "Source" && (
              <div className="space-y-4">
                <div className="text-xs text-[#8d8d96]">
                  Inputs: {(r.inputs || []).map((i: any) => i.kind).join(", ") || "none"}
                </div>
                {(data.attachments || []).map((att: any) => (
                  <div
                    key={att.id}
                    className="rounded-lg border border-[#26262b] bg-[#17171a] p-3 space-y-2"
                  >
                    <div className="text-xs font-mono text-[#a1a1aa]">
                      {att.kind} · {att.mime} · {att.sha256?.slice(0, 12)}
                    </div>
                    {att.kind === "image" && (
                      <img
                        src={`${API_BASE}${att.url}`}
                        alt="Uploaded challan"
                        className="max-h-72 rounded border border-[#26262b]"
                      />
                    )}
                    {att.kind === "audio" && (
                      <audio controls src={`${API_BASE}${att.url}`} className="w-full" />
                    )}
                    {att.kind === "pdf" && (
                      <a
                        href={`${API_BASE}${att.url}`}
                        target="_blank"
                        rel="noreferrer"
                        className="text-xs font-mono text-[#5b9dff] hover:underline"
                      >
                        Open PDF in new tab →
                      </a>
                    )}
                  </div>
                ))}
              </div>
            )}

            {tab === "Fields" && (
              <table className="w-full text-xs">
                <thead className="text-[#8d8d96] border-b border-[#26262b]">
                  <tr>
                    <th className="text-left py-2">Field</th>
                    <th className="text-left py-2">Value</th>
                    <th className="text-left py-2">Conf</th>
                    <th className="text-left py-2">Source</th>
                    <th className="text-right py-2">Edit</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#26262b]">
                  {Object.entries(inv)
                    .filter(([k]) => k !== "lines")
                    .map(([k, f]: [string, any]) => (
                      <tr key={k}>
                        <td className="py-2.5 font-mono text-[#a1a1aa]">{k}</td>
                        <td className="py-2.5">
                          {editingField === k ? (
                            <div className="flex gap-1.5">
                              <input
                                value={editVal}
                                onChange={(e) => setEditVal(e.target.value)}
                                className="rounded border border-[#34343b] bg-[#0a0a0b] px-2 py-1 text-xs font-mono"
                              />
                              <button
                                onClick={() => saveFieldEdit(k)}
                                className="rounded bg-[#3fb27f] px-2 py-1 text-[#0a0a0b] font-medium cursor-pointer"
                              >
                                Save
                              </button>
                            </div>
                          ) : (
                            <span className="font-mono">
                              {f?.value ?? <span className="text-[#8d8d96]">null ({f?.reason || "missing"})</span>}
                            </span>
                          )}
                        </td>
                        <td className="py-2.5 tabular-nums">
                          {Math.round((f?.confidence || 0) * 100)}%
                        </td>
                        <td className="py-2.5 font-mono text-[#8d8d96]">{f?.source || "—"}</td>
                        <td className="py-2.5 text-right">
                          <button
                            onClick={() => {
                              setEditingField(k);
                              setEditVal(f?.value || "");
                            }}
                            className="text-[#8d8d96] hover:text-[#f2f2f3] cursor-pointer"
                          >
                            <Edit3 className="h-3.5 w-3.5 inline" />
                          </button>
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            )}

            {tab === "Matches" && (
              <div className="space-y-3">
                <div className="text-xs text-[#a1a1aa]">
                  Top-1 score: <span className="font-mono">{vendor.score}</span> · Margin:{" "}
                  <span className="font-mono">{vendor.margin}</span> · Abstained:{" "}
                  <span className="font-mono">{String(vendor.abstained)}</span>
                </div>
                {(vendor.candidates || []).map((c: any) => (
                  <div
                    key={c.id}
                    className="rounded-lg border border-[#26262b] bg-[#17171a] p-3 flex items-center justify-between text-xs"
                  >
                    <div>
                      <div className="font-medium text-sm">{c.name}</div>
                      <div className="font-mono text-[#8d8d96] mt-0.5">
                        {c.id} · {JSON.stringify(c.why || {})}
                      </div>
                    </div>
                    <div className="font-mono text-sm tabular-nums text-[#5b9dff]">
                      {(c.score * 100).toFixed(1)}%
                    </div>
                  </div>
                ))}
              </div>
            )}

            {tab === "Rules" && (
              <div className="space-y-5">
                <div className="space-y-2">
                  {checks.map((chk: any) => (
                    <div
                      key={chk.rule}
                      className="rounded-lg border border-[#26262b] bg-[#17171a] p-3 flex items-start justify-between gap-3 text-xs"
                    >
                      <div className="flex items-start gap-2.5">
                        {chk.result === "pass" ? (
                          <CheckCircle2 className="h-4 w-4 text-[#3fb27f] shrink-0 mt-0.5" />
                        ) : chk.result === "fail" ? (
                          <XCircle className="h-4 w-4 text-[#f5b83d] shrink-0 mt-0.5" />
                        ) : (
                          <span className="h-4 w-4 rounded-full bg-[#26262b] shrink-0 mt-0.5" />
                        )}
                        <div>
                          <div className="font-mono font-medium">
                            {chk.rule} · {chk.result.toUpperCase()}
                          </div>
                          <div className="font-mono text-[#8d8d96] mt-0.5 break-all">
                            {JSON.stringify(chk.evidence)}
                          </div>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>

                {(inv.lines || []).length > 0 && (
                  <div>
                    <div className="text-xs font-medium mb-2">Three-way line match</div>
                    <table className="w-full text-xs">
                      <thead className="text-[#8d8d96] border-b border-[#26262b]">
                        <tr>
                          <th className="text-left py-1.5">Item</th>
                          <th className="text-right py-1.5">PO Qty</th>
                          <th className="text-right py-1.5">GRN Qty</th>
                          <th className="text-right py-1.5">Inv Qty</th>
                          <th className="text-right py-1.5">Rate</th>
                          <th className="text-right py-1.5">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#26262b]">
                        {inv.lines.map((ln: any, i: number) => (
                          <tr key={i}>
                            <td className="py-2">{ln.description || ln.item_id}</td>
                            <td className="py-2 text-right font-mono">{ln.po_qty ?? "—"}</td>
                            <td className="py-2 text-right font-mono">{ln.grn_qty ?? "—"}</td>
                            <td className="py-2 text-right font-mono">{ln.qty}</td>
                            <td className="py-2 text-right font-mono">{ln.rate}</td>
                            <td className="py-2 text-right font-mono text-[#5b9dff]">
                              {ln.match_status || "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {tab === "Reply" && (
              <div className="space-y-4">
                {reply ? (
                  <div className="rounded-xl border border-[#34343b] bg-[#17171a] p-4 space-y-3">
                    <div className="flex flex-wrap items-center gap-2 text-xs font-mono">
                      <span className="rounded bg-[#1f1f23] px-2 py-0.5">lang: {reply.lang}</span>
                      <span className="rounded bg-[#1f1f23] px-2 py-0.5">class: {reply.class}</span>
                      <span className="rounded bg-[#1f1f23] px-2 py-0.5">status: {reply.status}</span>
                      <span className="inline-flex items-center gap-1 rounded bg-[#3fb27f]/15 text-[#3fb27f] px-2 py-0.5">
                        <ShieldCheck className="h-3.5 w-3.5" />
                        {reply.guard?.model}: {reply.guard?.verdict}
                      </span>
                    </div>
                    <div className="text-base leading-relaxed">{reply.text}</div>
                  </div>
                ) : (
                  <div className="text-xs text-[#8d8d96]">No reply drafted.</div>
                )}
              </div>
            )}

            {tab === "JSON" && (
              <div className="space-y-3">
                <div className="flex gap-2">
                  <button
                    onClick={() => {
                      navigator.clipboard.writeText(JSON.stringify(r, null, 2));
                      notify("Copied CaseResult JSON.");
                    }}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[#34343b] bg-[#17171a] px-3 py-1.5 text-xs cursor-pointer"
                  >
                    <Copy className="h-3.5 w-3.5" /> Copy JSON
                  </button>
                  <a
                    href={`data:application/json;charset=utf-8,${encodeURIComponent(
                      JSON.stringify(r, null, 2)
                    )}`}
                    download={`${caseId}.json`}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[#34343b] bg-[#17171a] px-3 py-1.5 text-xs"
                  >
                    <Download className="h-3.5 w-3.5" /> Download JSON
                  </a>
                </div>
                <pre className="rounded-lg bg-[#0a0a0b] border border-[#26262b] p-4 text-xs font-mono overflow-auto max-h-[480px]">
                  {JSON.stringify(r, null, 2)}
                </pre>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
