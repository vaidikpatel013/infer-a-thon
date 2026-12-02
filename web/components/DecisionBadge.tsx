"use client";

import {
  CheckCircle2,
  HelpCircle,
  OctagonPause,
  SearchX,
  Split,
} from "lucide-react";

export type DecisionOutcome =
  | "APPROVE_FOR_PAYMENT"
  | "PART_PAY"
  | "HOLD"
  | "ASK"
  | "NO_MATCH";

const CONFIG: Record<
  DecisionOutcome,
  { label: string; color: string; bg: string; border: string; Icon: any }
> = {
  APPROVE_FOR_PAYMENT: {
    label: "Ready to pay",
    color: "#3fb27f",
    bg: "rgba(63, 178, 127, 0.12)",
    border: "rgba(63, 178, 127, 0.35)",
    Icon: CheckCircle2,
  },
  PART_PAY: {
    label: "Part-pay",
    color: "#5b9dff",
    bg: "rgba(91, 157, 255, 0.12)",
    border: "rgba(91, 157, 255, 0.35)",
    Icon: Split,
  },
  HOLD: {
    label: "Held by rule",
    color: "#f5b83d",
    bg: "rgba(245, 184, 61, 0.12)",
    border: "rgba(245, 184, 61, 0.35)",
    Icon: OctagonPause,
  },
  ASK: {
    label: "Needs clarification",
    color: "#a78bfa",
    bg: "rgba(167, 139, 250, 0.12)",
    border: "rgba(167, 139, 250, 0.35)",
    Icon: HelpCircle,
  },
  NO_MATCH: {
    label: "No match",
    color: "#8d8d96",
    bg: "rgba(141, 141, 150, 0.12)",
    border: "rgba(141, 141, 150, 0.35)",
    Icon: SearchX,
  },
};

export function DecisionBadge({ outcome }: { outcome?: string | null }) {
  const key = (outcome || "NO_MATCH") as DecisionOutcome;
  const cfg = CONFIG[key] || CONFIG.NO_MATCH;
  const Icon = cfg.Icon;
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium"
      style={{
        color: cfg.color,
        backgroundColor: cfg.bg,
        border: `1px solid ${cfg.border}`,
      }}
    >
      <Icon className="h-3.5 w-3.5" />
      <span>{cfg.label}</span>
    </span>
  );
}
