import Link from "next/link";

const STEPS = [
  {
    num: "01",
    title: "Send a Marathi voice + PDF invoice (S1)",
    desc: "Click 'Try a sample (S1)' on Landing or open Simulator to watch Whisper, pdfplumber, GLiNER, bge-m3, and P-1…P-9 run.",
    href: "/sim",
    cta: "Open Simulator",
  },
  {
    num: "02",
    title: "Inspect evidence & approve with 1 tap",
    desc: "On the Case page, review Fields, Matches, Rules, and the Qwen3Guard-verified Marathi reply, then approve to generate the payment CSV.",
    href: "/desk",
    cta: "Open Desk",
  },
  {
    num: "03",
    title: "Test bank-change fraud hold (P-4)",
    desc: "Run S4 or perturb S1 with 'bank_edit' in the Lab to see APPROVE_FOR_PAYMENT flip immediately to HOLD with a callback task.",
    href: "/lab",
    cta: "Open Lab",
  },
  {
    num: "04",
    title: "Check 2-approver limits & ledger",
    desc: "Submit S12 (₹3,40,017) to verify Policy P-7 requires both owner and second approver before releasing payment.",
    href: "/approvals",
    cta: "Open Approvals",
  },
];

export default function GuidePage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Start here — 4-step tour</h1>
        <p className="text-sm text-[#a1a1aa] mt-1">
          A 4-minute walkthrough of Munim for accounts clerks, owners, and judges.
        </p>
      </div>

      <div className="grid md:grid-cols-2 gap-4">
        {STEPS.map((s) => (
          <div
            key={s.num}
            className="rounded-xl border border-[#26262b] bg-[#111113] p-5 flex flex-col justify-between space-y-4"
          >
            <div className="space-y-2">
              <div className="font-mono text-xs text-[#5b9dff]">STEP {s.num}</div>
              <div className="text-base font-semibold">{s.title}</div>
              <p className="text-xs text-[#a1a1aa] leading-relaxed">{s.desc}</p>
            </div>
            <div>
              <Link
                href={s.href}
                className="inline-block rounded-lg border border-[#34343b] bg-[#17171a] px-3 py-1.5 text-xs font-medium hover:bg-[#1f1f23]"
              >
                {s.cta} →
              </Link>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
