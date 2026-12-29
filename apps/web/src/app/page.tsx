"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { motion } from "motion/react";
import { ArrowRight, LogOut, Plus } from "lucide-react";
import { apiFetch, clearTokens, getToken, setTokens } from "@/lib/api";
import { LandingShowcase } from "@/components/LandingShowcase";
import { FloatingCompanion, PixelCompanion } from "@/components/PixelCompanion";
import {
  FolderSection,
  HighlightMark,
  MonoLabel,
  PixelLogoMark,
  StatusBadge,
  TactileButton,
} from "@/components/ui/SentinelUI";
import { SENTINEL_EASE, staggerContainerVariant, staggerItemVariant } from "@/lib/motion";

export default function HomePage() {
  const [user, setUser] = useState<any>(null);
  const [projects, setProjects] = useState<any[]>([]);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("My AI Workspace");
  const [newProjName, setNewProjName] = useState("");
  const [newProjRepo, setNewProjRepo] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function loadDashboard() {
    try {
      const me = await apiFetch("/api/v1/auth/me");
      setUser(me);
      const list = await apiFetch("/api/v1/projects");
      setProjects(list);
    } catch {
      clearTokens();
      setUser(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (getToken()) {
      loadDashboard();
    } else {
      setLoading(false);
    }
  }, []);

  async function handleAuth(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const res =
        mode === "register"
          ? await apiFetch("/api/v1/auth/register", {
              method: "POST",
              body: JSON.stringify({ email, password, full_name: fullName, org_name: orgName }),
            })
          : await apiFetch("/api/v1/auth/login", {
              method: "POST",
              body: JSON.stringify({ email, password }),
            });
      setTokens(res.access_token, res.refresh_token);
      await loadDashboard();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleCreateProject(e: React.FormEvent) {
    e.preventDefault();
    if (!newProjName.trim()) return;
    setError("");
    try {
      await apiFetch("/api/v1/projects", {
        method: "POST",
        body: JSON.stringify({ name: newProjName, repo_url: newProjRepo }),
      });
      setNewProjName("");
      setNewProjRepo("");
      await loadDashboard();
    } catch (err: any) {
      setError(err.message);
    }
  }

  if (loading) {
    return (
      <div className="graph-grid-soft flex min-h-screen flex-col items-center justify-center gap-3 bg-[#F8FAF7]">
        <PixelCompanion catId="sentinel" state="thinking" size={64} showProp />
        <div className="mono-label text-xs text-[#746D70]">Loading Sentinel…</div>
      </div>
    );
  }

  if (!user) {
    return (
      <LandingShowcase
        mode={mode}
        setMode={setMode}
        email={email}
        setEmail={setEmail}
        password={password}
        setPassword={setPassword}
        fullName={fullName}
        setFullName={setFullName}
        orgName={orgName}
        setOrgName={setOrgName}
        error={error}
        onSubmit={handleAuth}
      />
    );
  }

  return (
    <div className="min-h-screen bg-[#F8FAF7] text-[#211C1D]">
      <header className="sticky top-0 z-20 border-b border-[#DEDCD6] bg-[#F8FAF7]/90 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between gap-4 px-5">
          <div className="flex items-center gap-2.5">
            <PixelLogoMark className="h-7 w-7" />
            <span className="font-display text-xl font-bold tracking-tight text-[#211C1D]">
              sentinel
            </span>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden font-mono text-[11px] text-[#746D70] sm:inline">
              {user.email}
            </span>
            <TactileButton
              variant="outline"
              size="sm"
              onClick={() => {
                clearTokens();
                setUser(null);
              }}
            >
              <LogOut className="h-3 w-3" /> Sign out
            </TactileButton>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-5 py-10">
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45, ease: SENTINEL_EASE }}
          className="mb-8 flex flex-wrap items-end justify-between gap-4"
        >
          <div>
            <MonoLabel tone="mint" className="mb-2">
              Workspace · {projects.length} connected
            </MonoLabel>
            <h1 className="font-display text-3xl font-semibold tracking-tight text-[#211C1D] sm:text-[38px]">
              Your{" "}
              <HighlightMark tone="yellow" delay={0.14}>
                projects
              </HighlightMark>
            </h1>
            <p className="mt-1.5 text-sm text-[#564F51]">
              Select an application to inspect health, token spend, model evals, and incidents.
            </p>
          </div>
          <PixelCompanion
            catId="sentinel"
            state={projects.length > 0 ? "monitoring" : "idle"}
            size={64}
            showProp
          />
        </motion.div>

        <FolderSection tab="Connect a project" tabTone="yellow" className="mb-8" bodyClassName="p-5">
          <form onSubmit={handleCreateProject} className="grid gap-3 md:grid-cols-[1fr_1fr_auto]">
            <input
              className="input"
              placeholder="New project name (e.g. Support Chatbot)"
              value={newProjName}
              onChange={(e) => setNewProjName(e.target.value)}
            />
            <input
              className="input"
              placeholder="GitHub repo URL (optional)"
              value={newProjRepo}
              onChange={(e) => setNewProjRepo(e.target.value)}
            />
            <TactileButton type="submit" variant="yellow" size="md">
              <Plus className="h-3.5 w-3.5" /> Connect project
            </TactileButton>
          </form>
        </FolderSection>

        {error && (
          <div className="mb-4 rounded-[8px] border border-[#EB97AB] bg-[#FCE6EB] px-3.5 py-2.5 text-xs text-[#6C1630]">
            {error}
          </div>
        )}

        <motion.div
          variants={staggerContainerVariant}
          initial="hidden"
          animate="visible"
          className="grid gap-4 md:grid-cols-2"
        >
          {projects.map((p) => (
            <motion.div key={p.id} variants={staggerItemVariant}>
              <Link
                href={`/projects/${p.id}`}
                className="group block rounded-[12px] border border-[#DEDCD6] bg-white p-5 transition-all hover:border-[#211C1D] hover:shadow-tactile-sm"
              >
                <div className="mb-3 flex items-start justify-between gap-3">
                  <div>
                    <h2 className="font-display text-lg font-semibold text-[#211C1D]">{p.name}</h2>
                    <p className="mt-0.5 font-mono text-[11px] text-[#746D70]">
                      {p.primary_framework || "Framework pending analysis"} · {p.retention_days}d retention
                    </p>
                  </div>
                  <ArrowRight className="h-4 w-4 text-[#746D70] transition group-hover:translate-x-0.5 group-hover:text-[#211C1D]" />
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <StatusBadge
                    status={p.first_telemetry_at ? "healthy" : "warning"}
                    label={p.first_telemetry_at ? "Monitoring active" : "Awaiting telemetry"}
                  />
                  {p.repo_url && (
                    <span className="truncate font-mono text-[11px] text-[#746D70]">{p.repo_url}</span>
                  )}
                </div>
              </Link>
            </motion.div>
          ))}

          {projects.length === 0 && (
            <div className="col-span-full flex flex-col items-center rounded-[12px] border border-dashed border-[#C8C5BE] bg-white px-6 py-14 text-center">
              <PixelCompanion catId="nova" state="thinking" size={72} showProp />
              <h3 className="mt-4 font-display text-lg font-semibold text-[#211C1D]">
                No projects connected yet
              </h3>
              <p className="mt-1 max-w-md text-sm text-[#564F51]">
                Create one above to run read-only repository analysis and generate your Sentinel SDK
                key.
              </p>
            </div>
          )}
        </motion.div>
      </main>

      <FloatingCompanion
        catId="sentinel"
        systemState={projects.length > 0 ? "monitoring" : "idle"}
        label="Signed in and standing by across your workspace."
      />
    </div>
  );
}
