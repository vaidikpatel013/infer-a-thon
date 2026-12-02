"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  BarChart3,
  BookOpen,
  CheckSquare,
  Compass,
  FlaskConical,
  Inbox,
  Landmark,
  MessageSquare,
  Users,
} from "lucide-react";
import { apiFetch } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/desk", label: "Desk", Icon: Inbox },
  { href: "/sim", label: "Simulator", Icon: MessageSquare },
  { href: "/approvals", label: "Approvals", Icon: CheckSquare },
  { href: "/vendors", label: "Vendors", Icon: Users },
  { href: "/ledger", label: "Ledger", Icon: Landmark },
  { href: "/lab", label: "Lab", Icon: FlaskConical },
  { href: "/results", label: "Results", Icon: BarChart3 },
  { href: "/method", label: "Method", Icon: BookOpen },
  { href: "/guide", label: "Start here", Icon: Compass },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [health, setHealth] = useState<{ warm: boolean; mode: string } | null>(null);

  useEffect(() => {
    apiFetch<{ warm: boolean; mode: string }>("/v1/health")
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-[#0a0a0b] text-[#f2f2f3]">
      <aside className="w-full md:w-60 shrink-0 border-b md:border-b-0 md:border-r border-[#26262b] bg-[#111113] flex flex-col">
        <div className="p-4 border-b border-[#26262b] flex items-center justify-between">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="h-7 w-7 rounded-lg bg-[#1f1f23] border border-[#34343b] flex items-center justify-center font-mono text-sm font-semibold text-[#3fb27f]">
              M
            </span>
            <div>
              <div className="text-sm font-semibold tracking-tight">Munim</div>
              <div className="text-[11px] text-[#8d8d96]">MSME Payables Desk</div>
            </div>
          </Link>
          <div className="flex items-center gap-1.5 text-[11px] font-mono text-[#a1a1aa]">
            <span
              className="h-2 w-2 rounded-full"
              style={{ backgroundColor: health?.warm ? "#3fb27f" : "#f5b83d" }}
              title={health ? `SIE ${health.mode}` : "Backend offline"}
            />
            <span>{health?.mode ?? "offline"}</span>
          </div>
        </div>

        <nav className="p-2 flex md:flex-col gap-1 overflow-x-auto">
          {NAV_ITEMS.map(({ href, label, Icon }) => {
            const active = pathname === href || (href !== "/" && pathname?.startsWith(href + "/"));
            return (
              <Link
                key={href}
                href={href}
                className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition-colors whitespace-nowrap ${
                  active
                    ? "bg-[#1f1f23] text-[#f2f2f3] border border-[#34343b]"
                    : "text-[#a1a1aa] hover:bg-[#17171a] hover:text-[#f2f2f3]"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="mt-auto hidden md:block p-4 border-t border-[#26262b] text-[11px] text-[#8d8d96]">
          <div>Bhosale Polymers Pvt Ltd</div>
          <div className="font-mono mt-0.5">P-1…P-9 deterministic · SIE</div>
        </div>
      </aside>

      <main className="flex-1 min-w-0">
        <div className="max-w-[1240px] mx-auto px-5 py-6">{children}</div>
      </main>
    </div>
  );
}
