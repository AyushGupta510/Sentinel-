"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Activity, ArrowRight, Plus, ShieldCheck, Sparkles } from "lucide-react";
import { apiFetch, clearTokens, getToken, setTokens } from "@/lib/api";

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
    return <div className="flex min-h-screen items-center justify-center text-slate-400">Loading Sentinel…</div>;
  }

  if (!user) {
    return (
      <div className="flex min-h-screen items-center justify-center px-4">
        <div className="grid w-full max-w-4xl gap-8 md:grid-cols-2">
          <div className="flex flex-col justify-center space-y-5">
            <div className="inline-flex w-fit items-center gap-2 rounded-full border border-sky-500/30 bg-sky-500/10 px-3 py-1 text-xs font-medium text-sky-300">
              <Activity className="h-3.5 w-3.5" /> Project Sentinel
            </div>
            <h1 className="text-3xl font-semibold tracking-tight text-white">
              AI Reliability, Cost Intelligence & Model Optimization
            </h1>
            <p className="text-sm leading-relaxed text-slate-400">
              Connect your AI application to Sentinel. Understand its health, discover what is making it expensive or
              unreliable, investigate incidents with LangGraph + RAG, and find better models for your actual workload.
            </p>
            <div className="space-y-2 text-xs text-slate-400">
              <div className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-emerald-400" /> Human-approved remediation & strict tenant isolation</div>
              <div className="flex items-center gap-2"><Sparkles className="h-4 w-4 text-sky-400" /> Cost per successful task & 3-tier model recommendations</div>
            </div>
          </div>

          <form onSubmit={handleAuth} className="card space-y-4">
            <div className="flex gap-2 rounded-lg bg-[#0b0e14] p-1">
              <button
                type="button"
                className={`flex-1 rounded-md py-1.5 text-sm ${mode === "login" ? "bg-[#1a2232] text-white" : "text-slate-400"}`}
                onClick={() => setMode("login")}
              >
                Sign in
              </button>
              <button
                type="button"
                className={`flex-1 rounded-md py-1.5 text-sm ${mode === "register" ? "bg-[#1a2232] text-white" : "text-slate-400"}`}
                onClick={() => setMode("register")}
              >
                Create account
              </button>
            </div>

            {mode === "register" && (
              <>
                <input className="input" placeholder="Full name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
                <input className="input" placeholder="Workspace / Organization name" value={orgName} onChange={(e) => setOrgName(e.target.value)} />
              </>
            )}
            <input className="input" type="email" required placeholder="Email address" value={email} onChange={(e) => setEmail(e.target.value)} />
            <input className="input" type="password" required minLength={8} placeholder="Password (min 8 chars)" value={password} onChange={(e) => setPassword(e.target.value)} />

            {error && <div className="rounded-lg bg-rose-500/10 px-3 py-2 text-xs text-rose-300">{error}</div>}
            <button type="submit" className="btn-primary w-full">
              {mode === "login" ? "Sign in to Sentinel" : "Create workspace"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl px-6 py-10">
      <div className="mb-8 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-white">Your Projects</h1>
          <p className="text-sm text-slate-400">Signed in as {user.email}</p>
        </div>
        <button
          className="btn-secondary"
          onClick={() => {
            clearTokens();
            setUser(null);
          }}
        >
          Sign out
        </button>
      </div>

      <form onSubmit={handleCreateProject} className="card mb-8 grid gap-3 md:grid-cols-[1fr_1fr_auto]">
        <input className="input" placeholder="New project name (e.g. Support Chatbot)" value={newProjName} onChange={(e) => setNewProjName(e.target.value)} />
        <input className="input" placeholder="GitHub repo URL (optional)" value={newProjRepo} onChange={(e) => setNewProjRepo(e.target.value)} />
        <button className="btn-primary" type="submit">
          <Plus className="h-4 w-4" /> Connect project
        </button>
      </form>

      {error && <div className="mb-4 rounded-lg bg-rose-500/10 px-3 py-2 text-xs text-rose-300">{error}</div>}

      <div className="grid gap-4 md:grid-cols-2">
        {projects.map((p) => (
          <Link key={p.id} href={`/projects/${p.id}`} className="card group transition hover:border-sky-500/50">
            <div className="mb-2 flex items-start justify-between">
              <div>
                <h2 className="text-base font-semibold text-white">{p.name}</h2>
                <p className="text-xs text-slate-400">{p.primary_framework || "Framework pending analysis"} · {p.retention_days}d retention</p>
              </div>
              <ArrowRight className="h-4 w-4 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-sky-400" />
            </div>
            <div className="mt-3 flex items-center gap-2 text-xs">
              <span className={`badge ${p.first_telemetry_at ? "bg-emerald-500/15 text-emerald-300" : "bg-amber-500/15 text-amber-300"}`}>
                {p.first_telemetry_at ? "Monitoring active" : "Awaiting first telemetry"}
              </span>
              {p.repo_url && <span className="truncate text-slate-500">{p.repo_url}</span>}
            </div>
          </Link>
        ))}
        {projects.length === 0 && (
          <div className="card col-span-full py-12 text-center text-sm text-slate-400">
            No projects connected yet. Create one above to run repository analysis and generate your Sentinel SDK key.
          </div>
        )}
      </div>
    </div>
  );
}
