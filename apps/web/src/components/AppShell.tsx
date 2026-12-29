"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Cat,
  DollarSign,
  LogOut,
  Rocket,
  ShieldCheck,
  Sparkles,
  Home,
} from "lucide-react";
import { WS_URL, apiFetch, clearTokens, getToken } from "@/lib/api";

interface Props {
  projectId: string;
  children: React.ReactNode;
}

export function AppShell({ projectId, children }: Props) {
  const pathname = usePathname();
  const router = useRouter();
  const [projectName, setProjectName] = useState("Loading...");
  const [catState, setCatState] = useState<string>("healthy");
  const [lastAlert, setLastAlert] = useState<string>("");

  useEffect(() => {
    const token = getToken();
    if (!token) {
      router.replace("/");
      return;
    }
    apiFetch(`/api/v1/projects/${projectId}`)
      .then((p) => setProjectName(p.name))
      .catch(() => setProjectName("Project"));

    const ws = new WebSocket(`${WS_URL}/ws/notifications?token=${encodeURIComponent(token)}`);
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.cat_state) setCatState(msg.cat_state);
        if (msg.title) setLastAlert(msg.title);
      } catch {
        // ignore malformed frames
      }
    };
    return () => ws.close();
  }, [projectId, router]);

  const nav = [
    { href: `/projects/${projectId}`, label: "Health Overview", icon: Activity },
    { href: `/projects/${projectId}/costs`, label: "Cost Intelligence", icon: DollarSign },
    { href: `/projects/${projectId}/advisor`, label: "Model Advisor", icon: Sparkles },
    { href: `/projects/${projectId}/incidents`, label: "Incidents", icon: AlertTriangle },
    { href: `/projects/${projectId}/deployments`, label: "Deployments & Traces", icon: Rocket },
    { href: `/projects/${projectId}/settings`, label: "Security & Integrations", icon: ShieldCheck },
  ];

  const catColor: Record<string, string> = {
    healthy: "text-emerald-400",
    warning: "text-amber-400",
    critical: "text-rose-400",
    working: "text-sky-400",
    success: "text-emerald-300",
    idle: "text-slate-400",
    offline: "text-slate-500",
  };

  return (
    <div className="flex min-h-screen bg-[#090b10] text-slate-100">
      <aside className="flex w-64 flex-col border-r border-[#222938] bg-[#0c1017] p-4">
        <Link href="/" className="mb-6 flex items-center gap-2.5 px-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/20 text-sky-400">
            <Activity className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-white">Sentinel</div>
            <div className="text-[11px] text-slate-400">AI Reliability Platform</div>
          </div>
        </Link>

        <div className="mb-4 rounded-lg border border-[#222938] bg-[#11151d] px-3 py-2">
          <div className="text-[11px] uppercase tracking-wider text-slate-500">Project</div>
          <div className="truncate text-sm font-medium text-slate-100">{projectName}</div>
        </div>

        <nav className="flex-1 space-y-1">
          {nav.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition ${
                  active
                    ? "bg-sky-500/15 font-medium text-sky-300"
                    : "text-slate-400 hover:bg-[#171c27] hover:text-slate-100"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="mt-4 space-y-2 border-t border-[#222938] pt-4">
          <div className="flex items-center gap-2 rounded-lg bg-[#11151d] px-3 py-2 text-xs">
            <Cat className={`h-4 w-4 ${catColor[catState] || "text-slate-400"}`} />
            <div className="min-w-0">
              <div className="font-medium capitalize text-slate-200">Companion: {catState}</div>
              {lastAlert && <div className="truncate text-slate-400">{lastAlert}</div>}
            </div>
          </div>
          <div className="flex gap-2">
            <Link href="/" className="btn-secondary flex-1 text-xs">
              <Home className="h-3.5 w-3.5" /> Projects
            </Link>
            <button
              className="btn-secondary text-xs"
              onClick={() => {
                clearTokens();
                router.push("/");
              }}
              title="Sign out"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </aside>

      <main className="flex-1 overflow-y-auto p-6 lg:p-8">{children}</main>
    </div>
  );
}
