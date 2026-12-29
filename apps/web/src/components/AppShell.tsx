"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Home, LogOut, Menu, X } from "lucide-react";
import { WS_URL, apiFetch, clearTokens, getToken } from "@/lib/api";
import { FloatingCompanion, PixelCompanion } from "@/components/PixelCompanion";
import { PixelLogoMark, StatusBadge } from "@/components/ui/SentinelUI";
import type { CatId } from "@/lib/universe";
import { SENTINEL_EASE } from "@/lib/motion";

interface Props {
  projectId: string;
  children: React.ReactNode;
}

const ROUTE_META: {
  suffix: string;
  label: string;
  dot: string;
  cat: CatId;
}[] = [
  { suffix: "", label: "Health Overview", dot: "#0F8E62", cat: "sentinel" },
  { suffix: "/costs", label: "Cost Intelligence", dot: "#C85625", cat: "pixel" },
  { suffix: "/advisor", label: "Model Advisor", dot: "#1E78A3", cat: "byte" },
  { suffix: "/incidents", label: "Incidents", dot: "#CA4468", cat: "nova" },
  { suffix: "/deployments", label: "Deployments & Traces", dot: "#6242C4", cat: "luna" },
  { suffix: "/settings", label: "Security & Integrations", dot: "#C79C08", cat: "sentinel" },
];

export function AppShell({ projectId, children }: Props) {
  const pathname = usePathname();
  const router = useRouter();
  const [projectName, setProjectName] = useState("Loading...");
  const [catState, setCatState] = useState<string>("healthy");
  const [lastAlert, setLastAlert] = useState<string>("");
  const [mobileOpen, setMobileOpen] = useState(false);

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

  const nav = ROUTE_META.map((item) => ({
    ...item,
    href: `/projects/${projectId}${item.suffix}`,
  }));
  const activeNav = nav.find((n) => n.href === pathname) || nav[0];

  const SidebarBody = (
    <>
      <Link href="/" className="mb-6 flex items-center gap-2.5 px-2">
        <PixelLogoMark className="h-7 w-7" />
        <div>
          <div className="font-display text-lg font-bold leading-none tracking-tight text-[#211C1D]">
            sentinel
          </div>
          <div className="mt-0.5 font-mono text-[9px] uppercase tracking-[0.06em] text-[#746D70]">
            AI Guardian
          </div>
        </div>
      </Link>

      {/* Folder-style active project card */}
      <div className="mb-5">
        <div className="inline-block rounded-t-[6px] border border-b-0 border-[#DEDCD6] bg-[#F8FAF7] px-2.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-[#746D70]">
          Project
        </div>
        <div className="rounded-b-[10px] rounded-tr-[10px] border border-[#DEDCD6] bg-[#F8FAF7] px-3 py-2.5">
          <div className="truncate font-display text-sm font-semibold text-[#211C1D]">
            {projectName}
          </div>
        </div>
      </div>

      {/* Navigation with animated shared layoutId active pill */}
      <nav aria-label="Project navigation" className="flex-1 space-y-1">
        {nav.map((item) => {
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              className={`relative isolate flex items-center gap-2.5 rounded-[8px] px-3 py-2 text-[13px] font-medium transition-colors ${
                active ? "text-[#211C1D]" : "text-[#564F51] hover:bg-[#F0F2ED] hover:text-[#211C1D]"
              }`}
            >
              {active && (
                <motion.span
                  layoutId="sentinelActiveNav"
                  transition={{ type: "spring", stiffness: 420, damping: 34 }}
                  className="absolute inset-0 z-0 rounded-[8px] border border-[#211C1D] bg-[#FAE261] shadow-tactile-sm"
                />
              )}
              <span
                className="relative z-10 inline-block h-[7px] w-[7px] shrink-0 rounded-[1px]"
                style={{ backgroundColor: active ? "#211C1D" : item.dot }}
                aria-hidden="true"
              />
              <span className="relative z-10 truncate">{item.label}</span>
            </Link>
          );
        })}
      </nav>

      {/* Live Companion Card */}
      <div className="mt-5 space-y-3 border-t border-[#DEDCD6] pt-4">
        <div className="rounded-[10px] border border-[#DEDCD6] bg-[#F8FAF7] p-3">
          <div className="flex items-center gap-2.5">
            <PixelCompanion
              catId={activeNav.cat}
              systemState={catState}
              size={44}
              showProp={false}
            />
            <div className="min-w-0">
              <div className="mb-1">
                <StatusBadge status={catState} label={catState} />
              </div>
              <div className="truncate font-mono text-[10px] text-[#746D70]">
                {lastAlert || "Companion watching live"}
              </div>
            </div>
          </div>
        </div>

        <div className="flex gap-2">
          <Link href="/" className="btn-secondary flex-1 py-1.5 text-[11px]">
            <Home className="h-3.5 w-3.5" /> Projects
          </Link>
          <button
            type="button"
            className="btn-secondary px-2.5 py-1.5 text-[11px]"
            onClick={() => {
              clearTokens();
              router.push("/");
            }}
            title="Sign out"
            aria-label="Sign out"
          >
            <LogOut className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </>
  );

  return (
    <div className="flex min-h-screen bg-[#F8FAF7] text-[#211C1D]">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-[#DEDCD6] bg-white p-4 lg:flex">
        {SidebarBody}
      </aside>

      {/* Mobile Drawer */}
      <AnimatePresence>
        {mobileOpen && (
          <>
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="fixed inset-0 z-40 bg-[#211C1D]/30 lg:hidden"
              onClick={() => setMobileOpen(false)}
            />
            <motion.aside
              initial={{ x: -260 }}
              animate={{ x: 0 }}
              exit={{ x: -260 }}
              transition={{ duration: 0.25, ease: SENTINEL_EASE }}
              className="fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-[#DEDCD6] bg-white p-4 lg:hidden"
            >
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="absolute right-3 top-3 rounded-full border border-[#DEDCD6] p-1 text-[#211C1D]"
                aria-label="Close navigation menu"
              >
                <X className="h-4 w-4" />
              </button>
              {SidebarBody}
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile Top Bar */}
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-[#DEDCD6] bg-white/95 px-4 backdrop-blur-md lg:hidden">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-[#DEDCD6] bg-[#F8FAF7]"
              aria-label="Open navigation menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <PixelLogoMark className="h-6 w-6" />
            <span className="truncate font-display text-sm font-semibold">{projectName}</span>
          </div>
          <StatusBadge status={catState} label={catState} />
        </header>

        <main className="flex-1 overflow-y-auto px-5 py-7 sm:px-7 lg:px-10 lg:py-9">
          <div className="mx-auto max-w-[1220px]">{children}</div>
        </main>
      </div>

      <FloatingCompanion
        catId={activeNav.cat}
        systemState={catState}
        label={lastAlert || `Live status for ${projectName}`}
        href={`/projects/${projectId}/incidents`}
      />
    </div>
  );
}
