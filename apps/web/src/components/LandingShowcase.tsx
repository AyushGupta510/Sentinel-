"use client";

import React, { useRef, useState } from "react";
import { motion, useReducedMotion, useScroll, useTransform } from "motion/react";
import { ArrowRight, CheckCircle2, Lock, Menu, Play, ShieldCheck, X } from "lucide-react";
import {
  COMPANION_STATES,
  type CompanionState,
  FloatingCompanion,
  PixelCompanion,
} from "@/components/PixelCompanion";
import {
  FolderSection,
  HighlightMark,
  MonoLabel,
  PixelLogoMark,
  PixelSparkle,
  StatusBadge,
  TactileButton,
} from "@/components/ui/SentinelUI";
import { ASTRONAUT_CATS, CAT_LIST, type CatId } from "@/lib/universe";
import {
  SENTINEL_EASE,
  SENTINEL_VIEWPORT,
  fadeUpVariant,
  staggerContainerVariant,
  staggerItemVariant,
} from "@/lib/motion";

const NAV_ITEMS = [
  { href: "#bento", label: "Platform", color: "#0F8E62" },
  { href: "#workflow", label: "Workflow", color: "#C85625" },
  { href: "#companions", label: "Companions", color: "#1E78A3" },
  { href: "#access", label: "Access", color: "#CA4468" },
];

const INTEGRATIONS = [
  "Python SDK",
  "TypeScript SDK",
  "LangGraph",
  "LangSmith",
  "pgvector RAG",
  "GitHub Analyzer",
  "Vercel",
  "Sentry",
  "Langfuse",
  "PySide6 Cat",
];

const LANGGRAPH_STEPS = [
  { id: "collect", label: "Collect", detail: "Gathers traces, logs & deploy diffs in parallel" },
  { id: "rag", label: "Runbook RAG", detail: "Retrieves project runbooks with prompt isolation" },
  { id: "policy", label: "Policy", detail: "Deterministic guardrails check allowed actions" },
  { id: "gate", label: "Human Gate", detail: "Interrupts execution until operator approves" },
  { id: "verify", label: "Verify", detail: "Confirms post-action error & latency recovery" },
];

interface LandingShowcaseProps {
  mode: "login" | "register";
  setMode: (m: "login" | "register") => void;
  email: string;
  setEmail: (v: string) => void;
  password: string;
  setPassword: (v: string) => void;
  fullName: string;
  setFullName: (v: string) => void;
  orgName: string;
  setOrgName: (v: string) => void;
  error: string;
  onSubmit: (e: React.FormEvent) => void;
}

export function LandingShowcase({
  mode,
  setMode,
  email,
  setEmail,
  password,
  setPassword,
  fullName,
  setFullName,
  orgName,
  setOrgName,
  error,
  onSubmit,
}: LandingShowcaseProps) {
  const reduced = useReducedMotion();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [selectedCat, setSelectedCat] = useState<CatId>("sentinel");
  const [selectedState, setSelectedState] = useState<CompanionState>("monitoring");
  const [activeGraphStep, setActiveGraphStep] = useState(1);

  // Subtle parallax on hero floating composition
  const heroRef = useRef<HTMLDivElement>(null);
  const { scrollYProgress: heroProgress } = useScroll({
    target: heroRef,
    offset: ["start start", "end start"],
  });
  const cardDriftSlow = useTransform(heroProgress, [0, 1], [0, reduced ? 0 : -26]);
  const cardDriftFast = useTransform(heroProgress, [0, 1], [0, reduced ? 0 : -46]);

  // Scroll-linked walking Luna companion along architectural divider
  const railRef = useRef<HTMLDivElement>(null);
  const { scrollYProgress: railProgress } = useScroll({
    target: railRef,
    offset: ["start end", "end start"],
  });
  const walkerX = useTransform(railProgress, [0.1, 0.9], reduced ? ["38%", "38%"] : ["4%", "82%"]);

  const scrollTo = (id: string) => {
    setMobileNavOpen(false);
    document.getElementById(id)?.scrollIntoView({ behavior: reduced ? "auto" : "smooth" });
  };

  const openAuth = (targetMode: "login" | "register") => {
    setMode(targetMode);
    scrollTo("access");
  };

  const activeCatSpec = ASTRONAUT_CATS[selectedCat];
  const activeStateSpec = COMPANION_STATES.find((s) => s.id === selectedState) || COMPANION_STATES[0];

  return (
    <div className="relative min-h-screen bg-[#F8FAF7] text-[#211C1D]">
      {/* Fixed Minimal Floating Navigation */}
      <header className="sticky top-0 z-30 border-b border-[#DEDCD6]/60 bg-[#F8FAF7]/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-[1220px] items-center justify-between gap-4 px-5 lg:px-8">
          <a
            href="#top"
            className="flex items-center gap-2.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#211C1D] rounded-md"
          >
            <PixelLogoMark className="h-7 w-7" />
            <span className="font-display text-xl font-bold tracking-tight text-[#211C1D]">
              sentinel
            </span>
          </a>

          <nav
            aria-label="Primary"
            className="hidden items-center gap-1 rounded-full border border-[#DEDCD6] bg-white/90 px-2 py-1.5 backdrop-blur-md md:flex"
          >
            {NAV_ITEMS.map((item) => (
              <a
                key={item.href}
                href={item.href}
                className="mono-label inline-flex items-center gap-2 rounded-full px-3 py-1 text-[11px] font-medium text-[#564F51] transition hover:bg-[#F0F2ED] hover:text-[#211C1D]"
              >
                <span
                  className="inline-block h-[6px] w-[6px] rounded-[1px]"
                  style={{ backgroundColor: item.color }}
                  aria-hidden="true"
                />
                {item.label}
              </a>
            ))}
          </nav>

          <div className="hidden items-center gap-3 md:flex">
            <button
              type="button"
              onClick={() => openAuth("login")}
              className="mono-label text-[11px] font-medium text-[#564F51] transition hover:text-[#211C1D]"
            >
              Sign in
            </button>
            <TactileButton variant="dark" size="sm" onClick={() => openAuth("register")}>
              Get started <Play className="h-2.5 w-2.5 fill-current" />
            </TactileButton>
          </div>

          <button
            type="button"
            onClick={() => setMobileNavOpen((v) => !v)}
            className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-[#DEDCD6] bg-white text-[#211C1D] md:hidden"
            aria-label="Toggle navigation menu"
            aria-expanded={mobileNavOpen}
          >
            {mobileNavOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>

        {/* Mobile dropdown */}
        {mobileNavOpen && (
          <div className="border-t border-[#DEDCD6] bg-white px-5 py-4 md:hidden">
            <div className="flex flex-col gap-2">
              {NAV_ITEMS.map((item) => (
                <a
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileNavOpen(false)}
                  className="mono-label flex items-center gap-2 rounded-lg px-2 py-2 text-xs text-[#211C1D] hover:bg-[#F0F2ED]"
                >
                  <span
                    className="inline-block h-2 w-2 rounded-[1px]"
                    style={{ backgroundColor: item.color }}
                  />
                  {item.label}
                </a>
              ))}
              <div className="mt-2 flex gap-2 border-t border-[#DEDCD6] pt-3">
                <TactileButton variant="outline" size="sm" className="flex-1" onClick={() => openAuth("login")}>
                  Sign in
                </TactileButton>
                <TactileButton variant="yellow" size="sm" className="flex-1" onClick={() => openAuth("register")}>
                  Get started
                </TactileButton>
              </div>
            </div>
          </div>
        )}
      </header>

      {/* HERO SECTION */}
      <section
        id="top"
        ref={heroRef}
        className="relative overflow-hidden pb-16 pt-12 md:pb-24 md:pt-16"
      >
        {/* Subtle masked graph-paper canvas */}
        <div
          className="graph-grid graph-mask-hero pointer-events-none absolute inset-0"
          aria-hidden="true"
        />

        <div className="relative mx-auto grid max-w-[1220px] items-center gap-12 px-5 lg:grid-cols-[1.04fr_0.96fr] lg:gap-10 lg:px-8">
          {/* Left Hero Copy */}
          <div className="relative">
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45, ease: SENTINEL_EASE }}
              className="mb-5 inline-flex items-center gap-2 rounded-full border border-[#DEDCD6] bg-white px-3 py-1"
            >
              <MonoLabel tone="mint">AI Production Guardian</MonoLabel>
            </motion.div>

            <motion.h1
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.55, delay: 0.06, ease: SENTINEL_EASE }}
              className="font-display text-[42px] font-semibold leading-[1.02] tracking-[-0.03em] text-[#211C1D] sm:text-[56px] lg:text-[64px]"
            >
              Your AI apps,
              <br />
              <HighlightMark tone="yellow" delay={0.28}>
                guarded
              </HighlightMark>{" "}
              before
              <br />
              they break.
            </motion.h1>

            <motion.p
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.14, ease: SENTINEL_EASE }}
              className="mt-6 max-w-lg text-[16px] leading-[1.6] text-[#564F51] sm:text-[17px]"
            >
              Sentinel monitors reliability, attributes token spend, benchmarks better models,
              and runs human-approved LangGraph investigations—all with a sharp little crew watching
              your stack.
            </motion.p>

            <motion.div
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.22, ease: SENTINEL_EASE }}
              className="mt-8 flex flex-wrap items-center gap-3.5"
            >
              <TactileButton variant="yellow" size="lg" onClick={() => scrollTo("bento")}>
                Explore Sentinel <Play className="h-3 w-3 fill-current" />
              </TactileButton>
              <TactileButton variant="outline" size="lg" onClick={() => scrollTo("workflow")}>
                See how it works
              </TactileButton>
            </motion.div>

            {/* Honest architectural highlights (zero fabricated metrics) */}
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ duration: 0.6, delay: 0.34 }}
              className="mt-10 grid max-w-lg grid-cols-3 gap-5 border-t border-[#DEDCD6] pt-6"
            >
              {[
                { val: "05", cap: "Intelligence engines" },
                { val: "03", cap: "Tiered model evals" },
                { val: "HITL", cap: "Human-gated fixes" },
              ].map((item) => (
                <div key={item.cap}>
                  <div className="font-mono text-xl font-semibold tracking-tight text-[#211C1D]">
                    {item.val}
                  </div>
                  <div className="mt-1 font-mono text-[10px] uppercase tracking-[0.04em] text-[#746D70]">
                    {item.cap}
                  </div>
                </div>
              ))}
            </motion.div>
          </div>

          {/* Right Floating Product Composition + Single Strategic Hero Companion */}
          <div className="relative mx-auto w-full max-w-[540px] pt-10 lg:pt-8">
            {/* Decorative tiny pixel sparkles */}
            <PixelSparkle color="#FAE261" size={14} className="absolute -left-3 top-20 hidden sm:block" />
            <PixelSparkle color="#B9E7D5" size={12} className="absolute -right-2 top-8 hidden sm:block" />
            <PixelSparkle color="#F2A8B8" size={10} className="absolute bottom-6 -left-4 hidden sm:block" />

            {/* Main floating board (parallax separated from entrance to prevent transform conflict) */}
            <motion.div style={{ y: cardDriftSlow }}>
              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.55, delay: 0.14, ease: SENTINEL_EASE }}
                className="relative rounded-[16px] border border-[#211C1D] bg-white p-5 shadow-float"
              >
              {/* Sentinel hero companion perched right atop the main card */}
              <div className="absolute -top-[70px] right-8 z-20 flex items-end gap-2">
                <span className="mb-3 hidden rounded-full border border-[#DEDCD6] bg-white px-2.5 py-1 font-mono text-[10px] text-[#564F51] shadow-sm sm:inline-block">
                  watching production…
                </span>
                <PixelCompanion
                  catId="sentinel"
                  state="monitoring"
                  size={68}
                  showProp
                  interactive
                />
              </div>

              {/* Card header */}
              <div className="mb-4 flex items-center justify-between gap-2 border-b border-[#DEDCD6] pb-3">
                <div className="flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-[2px] bg-[#0F8E62]" />
                  <span className="font-mono text-[11px] font-medium text-[#211C1D]">
                    support-agent / production
                  </span>
                </div>
                <span className="rounded-full border border-[#DEDCD6] bg-[#F0F2ED] px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider text-[#746D70]">
                  Illustrative snapshot
                </span>
              </div>

              {/* Health metrics row */}
              <div className="mb-4 grid grid-cols-3 gap-2.5">
                <div className="rounded-[10px] border border-[#DEDCD6] bg-[#E3F6EE]/70 p-3">
                  <div className="font-mono text-[10px] uppercase text-[#0A583D]">Health</div>
                  <div className="mt-1 font-mono text-lg font-semibold text-[#211C1D]">99.6%</div>
                </div>
                <div className="rounded-[10px] border border-[#DEDCD6] bg-[#F8FAF7] p-3">
                  <div className="font-mono text-[10px] uppercase text-[#746D70]">p95 Latency</div>
                  <div className="mt-1 font-mono text-lg font-semibold text-[#211C1D]">142ms</div>
                </div>
                <div className="rounded-[10px] border border-[#DEDCD6] bg-[#FDF3B6]/70 p-3">
                  <div className="font-mono text-[10px] uppercase text-[#6E5200]">Spend / task</div>
                  <div className="mt-1 font-mono text-lg font-semibold text-[#211C1D]">$0.0024</div>
                </div>
              </div>

              {/* Animated mini latency & token chart */}
              <div className="rounded-[10px] border border-[#DEDCD6] bg-[#F8FAF7] p-3.5">
                <div className="mb-2 flex items-center justify-between">
                  <span className="font-mono text-[10px] uppercase tracking-wider text-[#746D70]">
                    Latency & Token Pulse (24h)
                  </span>
                  <span className="font-mono text-[10px] text-[#0F8E62]">● within SLO</span>
                </div>
                <svg viewBox="0 0 360 88" className="h-[88px] w-full overflow-visible" aria-hidden="true">
                  <line x1="0" y1="22" x2="360" y2="22" stroke="#DEDCD6" strokeDasharray="3 3" />
                  <line x1="0" y1="54" x2="360" y2="54" stroke="#DEDCD6" strokeDasharray="3 3" />
                  <motion.path
                    d="M0 64 Q40 58 70 46 T140 50 T210 28 T280 40 T360 32 L360 86 L0 86 Z"
                    fill="#B9E7D5"
                    fillOpacity="0.45"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    transition={{ duration: 0.7, delay: 0.35 }}
                  />
                  <motion.path
                    d="M0 64 Q40 58 70 46 T140 50 T210 28 T280 40 T360 32"
                    fill="none"
                    stroke="#0F8E62"
                    strokeWidth="2"
                    initial={{ pathLength: 0 }}
                    animate={{ pathLength: 1 }}
                    transition={{ duration: 1.1, delay: 0.3, ease: SENTINEL_EASE }}
                  />
                  <motion.path
                    d="M0 72 Q45 68 85 60 T165 64 T245 48 T360 52"
                    fill="none"
                    stroke="#1E78A3"
                    strokeWidth="1.75"
                    strokeDasharray="4 3"
                    initial={{ pathLength: 0 }}
                    animate={{ pathLength: 1 }}
                    transition={{ duration: 1.2, delay: 0.45, ease: SENTINEL_EASE }}
                  />
                  <circle cx="210" cy="28" r="4" fill="#FAE261" stroke="#211C1D" strokeWidth="1.5" />
                </svg>
              </div>

              {/* Token bar row */}
              <div className="mt-3 flex items-center justify-between gap-3 rounded-[10px] border border-[#DEDCD6] bg-white px-3 py-2.5">
                <div className="min-w-0">
                  <div className="font-mono text-[10px] uppercase text-[#746D70]">Model mix · 32.4k tokens</div>
                  <div className="mt-1.5 flex h-2 w-44 overflow-hidden rounded-full bg-[#F0F2ED] sm:w-56">
                    <div className="h-full w-[58%] bg-[#0F8E62]" />
                    <div className="h-full w-[26%] bg-[#FAE261]" />
                    <div className="h-full w-[16%] bg-[#F2A8B8]" />
                  </div>
                </div>
                <div className="font-mono text-[11px] font-medium text-[#211C1D]">
                  $18.40<span className="text-[#746D70]">/d</span>
                </div>
              </div>
              </motion.div>
            </motion.div>

            {/* Floating Fragment 1: Dark Anomaly Notification Toast */}
            <motion.div
              style={{ y: cardDriftFast }}
              className="mt-3 sm:absolute sm:-left-10 sm:bottom-16 sm:mt-0 sm:w-64"
            >
              <motion.div
                initial={{ opacity: 0, x: 14, y: 8 }}
                animate={{ opacity: 1, x: 0, y: 0 }}
                transition={{ duration: 0.45, delay: 0.36, ease: SENTINEL_EASE }}
                className="flex items-center justify-between gap-3 rounded-[10px] border border-[#211C1D] bg-[#211C1D] px-3.5 py-2.5 text-[#F8FAF7] shadow-tactile"
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-[5px] bg-[#F2A8B8] font-mono text-[11px] font-bold text-[#211C1D]">
                    !
                  </span>
                  <div className="min-w-0">
                    <div className="truncate font-mono text-[10px] uppercase tracking-wider text-[#F2A8B8]">
                      Anomaly detected
                    </div>
                    <div className="truncate text-xs text-[#F8FAF7]">
                      Retry spike on /rag-qa (+2.4×)
                    </div>
                  </div>
                </div>
              </motion.div>
            </motion.div>

            {/* Floating Fragment 2: Model Recommendation Pill */}
            <motion.div
              style={{ y: cardDriftFast }}
              className="mt-2 inline-flex sm:absolute sm:-bottom-5 sm:right-6 sm:mt-0"
            >
              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, delay: 0.44, ease: SENTINEL_EASE }}
                className="inline-flex items-center gap-2 rounded-full border border-[#211C1D] bg-[#C5E7F5] px-3.5 py-1.5 font-mono text-[11px] font-medium text-[#0D415A] shadow-tactile-sm"
              >
                <span className="h-2 w-2 rounded-[1px] bg-[#1E78A3]" />
                Best balance · haiku-3.5 (−38% cost)
              </motion.div>
            </motion.div>

            {/* Floating Fragment 3: Agent Activity Chip */}
            <motion.div
              initial={{ opacity: 0, x: -12 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.55, delay: 0.58, ease: SENTINEL_EASE }}
              className="mt-2 inline-flex items-center gap-2 rounded-full border border-[#DEDCD6] bg-[#F1ECFE] px-3 py-1 font-mono text-[10px] font-medium text-[#311C6E] sm:absolute sm:-left-6 sm:top-4 sm:mt-0"
            >
              <span className="h-1.5 w-1.5 rounded-full bg-[#6242C4]" />
              LangGraph · 4 nodes verified
            </motion.div>
          </div>
        </div>
      </section>

      {/* FOLDER-TABBED INTEGRATION STRIP + MINT BANNER */}
      <div className="mx-auto max-w-[1220px] px-5 lg:px-8">
        <FolderSection tab="Built for modern AI stacks" tabTone="sky" bodyClassName="px-5 py-6 sm:px-8">
          <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-4">
            {INTEGRATIONS.map((name) => (
              <span
                key={name}
                className="mono-label text-[12px] font-medium text-[#564F51] transition hover:text-[#211C1D]"
              >
                {name}
              </span>
            ))}
          </div>
        </FolderSection>

        <motion.div
          variants={fadeUpVariant}
          initial="hidden"
          whileInView="visible"
          viewport={SENTINEL_VIEWPORT}
          className="mt-4 flex flex-wrap items-center justify-between gap-4 rounded-[12px] border border-[#211C1D] bg-[#B9E7D5] px-6 py-5 sm:px-8"
        >
          <div className="flex items-center gap-3">
            <PixelSparkle color="#FAE261" size={16} />
            <div>
              <div className="font-display text-lg font-semibold tracking-tight text-[#211C1D]">
                From first SDK event to verified remediation.
              </div>
              <div className="font-mono text-[11px] text-[#0A583D]">
                Deterministic policy checks · versioned cost snapshots · read-only repo analysis
              </div>
            </div>
          </div>
          <TactileButton variant="dark" size="sm" onClick={() => openAuth("register")}>
            Connect your app <ArrowRight className="h-3 w-3" />
          </TactileButton>
        </motion.div>
      </div>

      {/* SCROLL TRANSITION RAIL WITH WALKING LUNA COMPANION */}
      <div ref={railRef} className="relative mx-auto my-12 max-w-[1220px] px-5 lg:my-16 lg:px-8">
        <div className="relative flex items-center justify-between border-b border-dashed border-[#C8C5BE] pb-1 pt-12">
          <MonoLabel tone="peach">01 · Ingest</MonoLabel>
          <MonoLabel tone="lavender">02 · Investigate</MonoLabel>
          <MonoLabel tone="mint">03 · Verify</MonoLabel>

          <motion.div
            style={{ left: walkerX }}
            className="pointer-events-none absolute -top-2 flex items-end gap-1.5"
          >
            <PixelCompanion catId="luna" state="walking" size={48} showProp={false} interactive={false} />
          </motion.div>
        </div>
      </div>

      {/* ASYMMETRIC BENTO GRID */}
      <section id="bento" className="mx-auto max-w-[1220px] px-5 pb-20 lg:px-8">
        <motion.div
          variants={fadeUpVariant}
          initial="hidden"
          whileInView="visible"
          viewport={SENTINEL_VIEWPORT}
          className="mb-10 grid gap-6 lg:grid-cols-[1.2fr_0.8fr] lg:items-end"
        >
          <div>
            <MonoLabel tone="yellow" className="mb-3">
              Platform architecture · Illustrative preview
            </MonoLabel>
            <h2 className="font-display text-3xl font-semibold leading-[1.08] tracking-[-0.025em] text-[#211C1D] sm:text-[46px]">
              Six angles on{" "}
              <HighlightMark tone="mint" inView delay={0.1}>
                every AI call.
              </HighlightMark>
            </h2>
          </div>
          <div className="space-y-4">
            <p className="text-[15px] leading-relaxed text-[#564F51]">
              Each engine answers one concrete production question—from error spikes and hidden
              retry spend to model trade-offs and post-fix verification.
            </p>
            <TactileButton variant="yellow" size="sm" onClick={() => openAuth("register")}>
              Launch dashboard <Play className="h-2.5 w-2.5 fill-current" />
            </TactileButton>
          </div>
        </motion.div>

        {/* Zero-gap hairline-bordered asymmetric bento grid */}
        <motion.div
          variants={staggerContainerVariant}
          initial="hidden"
          whileInView="visible"
          viewport={SENTINEL_VIEWPORT}
          className="grid overflow-hidden rounded-[14px] border border-[#DEDCD6] bg-[#DEDCD6] gap-px lg:grid-cols-12"
        >
          {/* 1. System Health (Wide) */}
          <motion.article
            variants={staggerItemVariant}
            className="group flex flex-col justify-between bg-white p-6 transition-colors hover:bg-[#FCFDFB] sm:p-8 lg:col-span-7"
          >
            <div>
              <div className="mb-4 flex items-center justify-between gap-3">
                <MonoLabel tone="mint">Engine A · System Health</MonoLabel>
                <StatusBadge status="healthy" label="SLO met" pulse />
              </div>
              <h3 className="font-display text-2xl font-semibold tracking-tight text-[#211C1D]">
                Catch silent degradation before users file tickets.
              </h3>
              <p className="mt-2 max-w-lg text-sm leading-relaxed text-[#564F51]">
                Deterministic threshold detection tracks error rates, p50/p95 latency, timeouts,
                retries, and release correlations in real time.
              </p>
            </div>

            <div className="mt-7 rounded-[10px] border border-[#DEDCD6] bg-[#F8FAF7] p-4">
              <div className="mb-3 flex flex-wrap gap-2">
                {[
                  { k: "err_rate", v: "0.4%", bg: "#E3F6EE" },
                  { k: "p50 / p95", v: "68 / 142ms", bg: "#E8F6FC" },
                  { k: "timeout", v: "0.1%", bg: "#FDF3B6" },
                  { k: "retries", v: "14", bg: "#FCE6EB" },
                ].map((m) => (
                  <span
                    key={m.k}
                    className="inline-flex items-center gap-1.5 rounded-full border border-[#DEDCD6] px-2.5 py-1 font-mono text-[10px]"
                    style={{ backgroundColor: m.bg }}
                  >
                    <span className="text-[#564F51]">{m.k}</span>
                    <span className="font-semibold text-[#211C1D]">{m.v}</span>
                  </span>
                ))}
              </div>
              <svg viewBox="0 0 420 72" className="h-[72px] w-full" aria-hidden="true">
                {[20, 40, 60].map((y) => (
                  <line key={y} x1="0" y1={y} x2="420" y2={y} stroke="#DEDCD6" strokeDasharray="3 3" />
                ))}
                <path
                  d="M0 54 L42 50 L84 44 L126 48 L168 32 L210 38 L252 24 L294 34 L336 29 L378 31 L420 26"
                  fill="none"
                  stroke="#C85625"
                  strokeWidth="2"
                />
                <path
                  d="M0 62 L42 60 L84 56 L126 58 L168 48 L210 52 L252 44 L294 50 L336 47 L378 48 L420 45"
                  fill="none"
                  stroke="#1E78A3"
                  strokeWidth="2"
                />
              </svg>
            </div>
          </motion.article>

          {/* 2. Cost Intelligence + Pixel Working Companion */}
          <motion.article
            variants={staggerItemVariant}
            className="flex flex-col justify-between bg-[#FDF9EE] p-6 transition-colors hover:bg-[#FCF5E1] sm:p-8 lg:col-span-5"
          >
            <div>
              <div className="mb-4 flex items-center justify-between gap-2">
                <MonoLabel tone="peach">Engine B · Cost Intelligence</MonoLabel>
                <PixelCompanion catId="pixel" state="working" size={48} showProp />
              </div>
              <h3 className="font-display text-2xl font-semibold tracking-tight text-[#211C1D]">
                Separate estimates from real bills.
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-[#564F51]">
                Versioned pricing snapshots isolate retry waste and keep estimated, billed, and
                reconciled USD explicitly distinct.
              </p>
            </div>

            <div className="mt-6 space-y-2.5">
              {[
                { label: "Estimated API", val: "$18.42", pct: "w-[82%]", color: "#FAE261" },
                { label: "Provider-billed", val: "$17.90", pct: "w-[74%]", color: "#F9C9B2" },
                { label: "Invoice-reconciled", val: "$17.85", pct: "w-[72%]", color: "#B9E7D5" },
              ].map((row) => (
                <div key={row.label} className="rounded-[8px] border border-[#DEDCD6] bg-white px-3 py-2">
                  <div className="mb-1 flex items-center justify-between font-mono text-[11px]">
                    <span className="text-[#564F51]">{row.label}</span>
                    <span className="font-semibold text-[#211C1D]">{row.val}</span>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-[#F0F2ED]">
                    <div
                      className={`h-full rounded-full border border-[#211C1D]/20 ${row.pct}`}
                      style={{ backgroundColor: row.color }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </motion.article>

          {/* 3. Model Intelligence + Byte Thinking Companion */}
          <motion.article
            variants={staggerItemVariant}
            className="flex flex-col justify-between bg-[#F3FAFD] p-6 transition-colors hover:bg-[#EAF5FA] sm:p-8 lg:col-span-5"
          >
            <div>
              <div className="mb-4 flex items-center justify-between gap-2">
                <MonoLabel tone="sky">Engine C · Model Advisor</MonoLabel>
                <PixelCompanion catId="byte" state="thinking" size={48} showProp />
              </div>
              <h3 className="font-display text-2xl font-semibold tracking-tight text-[#211C1D]">
                Pick models on Cost per Successful Task.
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-[#564F51]">
                Score candidate models across quality, latency, reliability, and spend before
                staging a rollout.
              </p>
            </div>

            <div className="mt-6 grid gap-2">
              {[
                { tier: "Lowest cost", model: "gemini-2.0-flash", cost: "$0.0008", bg: "#E3F6EE" },
                { tier: "Best balance", model: "haiku-3.5", cost: "$0.0019", bg: "#FDF3B6" },
                { tier: "Best quality", model: "sonnet-4", cost: "$0.0074", bg: "#F1ECFE" },
              ].map((rec) => (
                <div
                  key={rec.tier}
                  className="flex items-center justify-between rounded-[8px] border border-[#DEDCD6] bg-white px-3.5 py-2.5"
                >
                  <div>
                    <span
                      className="inline-block rounded-full border border-[#DEDCD6] px-2 py-0.5 font-mono text-[9px] uppercase text-[#211C1D]"
                      style={{ backgroundColor: rec.bg }}
                    >
                      {rec.tier}
                    </span>
                    <div className="mt-1 font-mono text-xs font-medium text-[#211C1D]">
                      {rec.model}
                    </div>
                  </div>
                  <div className="text-right font-mono">
                    <div className="text-xs font-semibold text-[#211C1D]">{rec.cost}</div>
                    <div className="text-[9px] text-[#746D70]">/ success</div>
                  </div>
                </div>
              ))}
            </div>
          </motion.article>

          {/* 4. Anomaly Detection + Nova Alert Companion */}
          <motion.article
            variants={staggerItemVariant}
            className="flex flex-col justify-between bg-white p-6 transition-colors hover:bg-[#FCFDFB] sm:p-8 lg:col-span-7"
          >
            <div>
              <div className="mb-4 flex items-center justify-between gap-2">
                <MonoLabel tone="pink">Anomaly Detection</MonoLabel>
                <PixelCompanion catId="nova" state="alert" size={48} showProp />
              </div>
              <h3 className="font-display text-2xl font-semibold tracking-tight text-[#211C1D]">
                Flag cost & retry spikes with plain-English cause notes.
              </h3>
              <p className="mt-2 max-w-lg text-sm leading-relaxed text-[#564F51]">
                Sentinel pinpoints which feature, model, or deployment drove a jump—and routes
                structured alerts straight to your dashboard and desktop companion.
              </p>
            </div>

            <div className="mt-7 grid gap-3 sm:grid-cols-[1.1fr_0.9fr]">
              <div className="rounded-[10px] border border-[#211C1D] bg-[#211C1D] p-4 text-[#F8FAF7] shadow-tactile-sm">
                <div className="mb-2 flex items-center justify-between">
                  <span className="font-mono text-[10px] uppercase tracking-wider text-[#F2A8B8]">
                    Critical alert
                  </span>
                  <span className="rounded bg-[#F2A8B8] px-1.5 py-0.5 font-mono text-[10px] font-bold text-[#211C1D]">
                    +48%
                  </span>
                </div>
                <div className="text-sm font-medium">feature: billing_rag_qa</div>
                <p className="mt-1 font-mono text-[11px] leading-relaxed text-[#DEDCD6]">
                  Retries climbed after v1.5.0 increased tool timeout threshold.
                </p>
              </div>
              <div className="flex flex-col justify-between gap-2 rounded-[10px] border border-[#DEDCD6] bg-[#FCE6EB]/55 p-4">
                <div className="font-mono text-[10px] uppercase tracking-wider text-[#6C1630]">
                  Active rules
                </div>
                <div className="space-y-1.5 font-mono text-[11px] text-[#211C1D]">
                  <div className="flex items-center justify-between">
                    <span>error_rate &gt; 2%</span>
                    <span className="text-[#0F8E62]">armed</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>spend_delta &gt; 35%</span>
                    <span className="text-[#CA4468]">tripped</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>p95_latency &gt; 2s</span>
                    <span className="text-[#0F8E62]">armed</span>
                  </div>
                </div>
              </div>
            </div>
          </motion.article>

          {/* 5. Agent Monitoring (Interactive LangGraph Flow) */}
          <motion.article
            variants={staggerItemVariant}
            className="flex flex-col justify-between bg-[#F7F4FE] p-6 transition-colors hover:bg-[#F1ECFE] sm:p-8 lg:col-span-6"
          >
            <div>
              <MonoLabel tone="lavender" className="mb-3">
                Agent Monitoring · LangGraph + RAG
              </MonoLabel>
              <h3 className="font-display text-2xl font-semibold tracking-tight text-[#211C1D]">
                Trace every node, interrupt before risk.
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-[#564F51]">
                Click a stage below to inspect how Sentinel’s bounded investigation graph turns
                alerts into safe, auditable actions.
              </p>
            </div>

            <div className="mt-6 space-y-3">
              <div className="flex flex-wrap gap-1.5">
                {LANGGRAPH_STEPS.map((step, i) => (
                  <button
                    key={step.id}
                    type="button"
                    onClick={() => setActiveGraphStep(i)}
                    className={`mono-label rounded-full border px-3 py-1.5 text-[11px] transition ${
                      activeGraphStep === i
                        ? "border-[#211C1D] bg-[#211C1D] text-[#F8FAF7]"
                        : "border-[#DEDCD6] bg-white text-[#564F51] hover:border-[#211C1D]"
                    }`}
                  >
                    0{i + 1} {step.label}
                  </button>
                ))}
              </div>
              <div className="rounded-[10px] border border-[#DEDCD6] bg-white px-4 py-3">
                <div className="font-mono text-[10px] uppercase tracking-wider text-[#6242C4]">
                  node: {LANGGRAPH_STEPS[activeGraphStep].id}
                </div>
                <div className="mt-1 text-sm text-[#211C1D]">
                  {LANGGRAPH_STEPS[activeGraphStep].detail}
                </div>
              </div>
            </div>
          </motion.article>

          {/* 6. AI Observability (Redacted Terminal + Deploy Correlation) */}
          <motion.article
            variants={staggerItemVariant}
            className="flex flex-col justify-between bg-[#F2FBF7] p-6 transition-colors hover:bg-[#E7F7F0] sm:p-8 lg:col-span-6"
          >
            <div>
              <MonoLabel tone="mint" className="mb-3">
                AI Observability · SDK & Redaction
              </MonoLabel>
              <h3 className="font-display text-2xl font-semibold tracking-tight text-[#211C1D]">
                Correlate every deploy with redacted logs.
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-[#564F51]">
                Secrets are stripped before storage. Link trace spikes directly to release versions
                across staging and production.
              </p>
            </div>

            <div className="mt-6 overflow-hidden rounded-[10px] border border-[#211C1D] bg-[#211C1D] text-[11px] font-mono text-[#F8FAF7]">
              <div className="flex items-center justify-between border-b border-white/10 px-3.5 py-2 text-[10px] text-[#B9E7D5]">
                <span>sdk/events · redacted stream</span>
                <span>deploy: v1.5.0</span>
              </div>
              <div className="space-y-1.5 p-3.5 leading-relaxed">
                <div>
                  <span className="text-[#B9E7D5]">14:21:08</span>{" "}
                  <span className="text-[#FAE261]">[TRACE]</span> /rag-qa gpt-4o-mini 412 tok · 138ms
                </div>
                <div>
                  <span className="text-[#B9E7D5]">14:21:09</span>{" "}
                  <span className="text-[#F2A8B8]">[MASKED]</span> api_key=sk-[REDACTED]
                </div>
                <div>
                  <span className="text-[#B9E7D5]">14:21:11</span>{" "}
                  <span className="text-[#C5E7F5]">[DEPLOY]</span> v1.5.0 → production (succeeded)
                </div>
              </div>
            </div>
          </motion.article>
        </motion.div>
      </section>

      {/* 3-STEP WORKFLOW SPLIT GRID (Teak-inspired asymmetric frame) */}
      <section id="workflow" className="mx-auto max-w-[1220px] px-5 pb-20 lg:px-8">
        <FolderSection tab="How Sentinel works" tabTone="peach" bodyClassName="overflow-hidden">
          <div className="grid lg:grid-cols-[0.95fr_1.05fr]">
            <div className="flex flex-col justify-between border-b border-[#DEDCD6] bg-[#F8FAF7] p-8 lg:border-b-0 lg:border-r lg:p-10">
              <div>
                <MonoLabel tone="peach" className="mb-3">
                  Three steps to calm ops
                </MonoLabel>
                <h2 className="font-display text-3xl font-semibold leading-[1.08] tracking-[-0.025em] text-[#211C1D] sm:text-[40px]">
                  From repo scan to verified fix.
                </h2>
                <p className="mt-4 text-sm leading-relaxed text-[#564F51]">
                  Drop in the Python or TypeScript SDK to stream redacted telemetry straight to Sentinel.
                  Repository scanning is strictly read-only and never touches <code>.env</code>.
                </p>
              </div>
              <div className="mt-8 flex flex-wrap gap-3">
                <TactileButton variant="yellow" onClick={() => openAuth("register")}>
                  Create workspace <Play className="h-2.5 w-2.5 fill-current" />
                </TactileButton>
                <TactileButton variant="outline" onClick={() => openAuth("login")}>
                  Sign in
                </TactileButton>
              </div>
            </div>

            <div className="divide-y divide-[#DEDCD6]">
              {[
                {
                  num: "01",
                  word: "connect",
                  tone: "peach" as const,
                  desc: "Generate a scoped SDK key, wrap LLM calls with the Python or TypeScript SDK, and pair your optional desktop cat companion.",
                },
                {
                  num: "02",
                  word: "diagnose",
                  tone: "pink" as const,
                  desc: "Spot latency, retry, and spend regressions automatically, then run LangGraph + RAG investigations grounded in your runbooks.",
                },
                {
                  num: "03",
                  word: "verify",
                  tone: "mint" as const,
                  desc: "Approve high-risk actions at a human gate and verify that post-action error rates and latency actually recovered.",
                },
              ].map((step) => (
                <div
                  key={step.num}
                  className="flex flex-col gap-2 bg-white p-7 transition-colors hover:bg-[#FCFDFB] sm:flex-row sm:items-start sm:gap-6 sm:p-8"
                >
                  <span className="font-mono text-xs text-[#746D70] sm:pt-2">{step.num}</span>
                  <div>
                    <div className="font-display text-3xl font-semibold tracking-tight text-[#211C1D]">
                      <HighlightMark tone={step.tone} inView>
                        {step.word}
                      </HighlightMark>
                    </div>
                    <p className="mt-3 max-w-md text-sm leading-relaxed text-[#564F51]">
                      {step.desc}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </FolderSection>
      </section>

      {/* INTERACTIVE PIXEL-ART COMPANION LAB */}
      <section id="companions" className="mx-auto max-w-[1220px] px-5 pb-20 lg:px-8">
        <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
          <div>
            <MonoLabel tone="lavender" className="mb-2">
              Crisp 32×32 pixel sprites · Interactive preview
            </MonoLabel>
            <h2 className="font-display text-3xl font-semibold tracking-[-0.025em] text-[#211C1D] sm:text-[40px]">
              Meet your{" "}
              <HighlightMark tone="lavender" inView>
                production crew.
              </HighlightMark>
            </h2>
          </div>
          <p className="max-w-sm text-sm text-[#564F51]">
            Handcrafted pixel-art astronaut cats react to real Sentinel health states in both the
            web dashboard and the PySide6 desktop companion.
          </p>
        </div>

        <div className="grid gap-6 rounded-[14px] border border-[#DEDCD6] bg-white p-6 lg:grid-cols-[0.85fr_1.15fr] lg:p-8">
          {/* Interactive stage */}
          <div className="graph-grid-soft flex flex-col items-center justify-center rounded-[12px] border border-[#DEDCD6] bg-[#F8FAF7] px-6 py-10 text-center">
            <PixelCompanion
              catId={selectedCat}
              state={selectedState}
              size={128}
              showProp
              showCaption
              interactive
            />
            <div className="mt-5">
              <div className="font-display text-xl font-semibold text-[#211C1D]">
                {activeCatSpec.name}{" "}
                <span className="font-normal text-[#746D70]">— {activeCatSpec.title}</span>
              </div>
              <p className="mt-1 text-xs text-[#564F51]">{activeStateSpec.caption}</p>
            </div>
          </div>

          {/* Controls: character selector + all 7 state buttons */}
          <div className="flex flex-col justify-between gap-6">
            <div>
              <div className="mono-label mb-3 text-[10px] uppercase tracking-wider text-[#746D70]">
                1. Pick a companion
              </div>
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5">
                {CAT_LIST.map((cat) => {
                  const active = cat.id === selectedCat;
                  return (
                    <button
                      key={cat.id}
                      type="button"
                      onClick={() => setSelectedCat(cat.id)}
                      className={`flex flex-col items-center rounded-[10px] border p-2.5 text-center transition ${
                        active
                          ? "border-[#211C1D] bg-[#FDF3B6] shadow-tactile-sm"
                          : "border-[#DEDCD6] bg-[#F8FAF7] hover:border-[#211C1D]"
                      }`}
                    >
                      <div
                        className="pixelated h-11 w-11 bg-contain bg-center bg-no-repeat"
                        style={{ backgroundImage: `url(${cat.portrait})` }}
                        aria-hidden="true"
                      />
                      <span className="mt-1.5 font-mono text-[11px] font-medium text-[#211C1D]">
                        {cat.name}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <div className="mono-label mb-3 text-[10px] uppercase tracking-wider text-[#746D70]">
                2. Trigger an animation state (7 states)
              </div>
              <div className="flex flex-wrap gap-2">
                {COMPANION_STATES.map((st) => {
                  const active = st.id === selectedState;
                  return (
                    <button
                      key={st.id}
                      type="button"
                      onClick={() => setSelectedState(st.id)}
                      className={`mono-label inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-[11px] font-medium transition ${
                        active
                          ? "border-[#211C1D] bg-[#211C1D] text-[#F8FAF7]"
                          : "border-[#DEDCD6] bg-white text-[#211C1D] hover:border-[#211C1D]"
                      }`}
                    >
                      <span
                        className="inline-block h-1.5 w-1.5 rounded-[1px]"
                        style={{ backgroundColor: active ? "#FAE261" : st.dot }}
                      />
                      {st.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="flex items-center gap-2 rounded-[8px] border border-[#DEDCD6] bg-[#F8FAF7] px-3.5 py-2.5 text-xs text-[#564F51]">
              <Lock className="h-3.5 w-3.5 shrink-0 text-[#0F8E62]" />
              <span>
                Real backend health events drive companion moods over WebSocket—preview buttons
                here never overwrite live system state.
              </span>
            </div>
          </div>
        </div>
      </section>

      {/* REAL AUTH / WORKSPACE ENTRY SECTION */}
      <section id="access" className="mx-auto max-w-[1220px] px-5 pb-20 lg:px-8">
        <FolderSection tab="Workspace access" tabTone="mint" bodyClassName="bg-[#F0F2ED] p-6 sm:p-10">
          <div className="grid items-center gap-10 lg:grid-cols-[1fr_420px]">
            <div className="space-y-5">
              <h2 className="font-display text-3xl font-semibold leading-[1.08] tracking-[-0.025em] text-[#211C1D] sm:text-[42px]">
                Ready to guard your{" "}
                <HighlightMark tone="yellow" inView>
                  AI stack?
                </HighlightMark>
              </h2>
              <p className="max-w-md text-[15px] leading-relaxed text-[#564F51]">
                Sign in to your existing Sentinel workspace or create a new organization to connect
                your repo, generate scoped API keys, and stream live telemetry.
              </p>
              <div className="space-y-2.5 text-sm text-[#211C1D]">
                <div className="flex items-center gap-2.5">
                  <ShieldCheck className="h-4 w-4 text-[#0F8E62]" />
                  <span>Human-approved remediation & strict tenant isolation</span>
                </div>
                <div className="flex items-center gap-2.5">
                  <CheckCircle2 className="h-4 w-4 text-[#1E78A3]" />
                  <span>Cost per successful task & 3-tier model evaluations</span>
                </div>
              </div>
            </div>

            <form
              onSubmit={onSubmit}
              className="space-y-4 rounded-[12px] border border-[#211C1D] bg-white p-6 shadow-tactile"
            >
              <div className="flex gap-1.5 rounded-full border border-[#DEDCD6] bg-[#F0F2ED] p-1">
                <button
                  type="button"
                  className={`mono-label flex-1 rounded-full py-1.5 text-[11px] font-medium transition ${
                    mode === "login"
                      ? "border border-[#211C1D] bg-white text-[#211C1D]"
                      : "text-[#746D70] hover:text-[#211C1D]"
                  }`}
                  onClick={() => setMode("login")}
                >
                  Sign in
                </button>
                <button
                  type="button"
                  className={`mono-label flex-1 rounded-full py-1.5 text-[11px] font-medium transition ${
                    mode === "register"
                      ? "border border-[#211C1D] bg-white text-[#211C1D]"
                      : "text-[#746D70] hover:text-[#211C1D]"
                  }`}
                  onClick={() => setMode("register")}
                >
                  Create account
                </button>
              </div>

              {mode === "register" && (
                <div className="space-y-3">
                  <input
                    className="input"
                    placeholder="Full name"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                  />
                  <input
                    className="input"
                    placeholder="Workspace / Organization name"
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                  />
                </div>
              )}

              <input
                className="input"
                type="email"
                required
                placeholder="Email address"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
              <input
                className="input"
                type="password"
                required
                minLength={8}
                placeholder="Password (min 8 chars)"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />

              {error && (
                <div className="rounded-[8px] border border-[#EB97AB] bg-[#FCE6EB] px-3 py-2 text-xs text-[#6C1630]">
                  {error}
                </div>
              )}

              <TactileButton type="submit" variant="yellow" size="lg" className="w-full">
                {mode === "login" ? "Sign in to Sentinel" : "Create workspace"}
                <ArrowRight className="h-3.5 w-3.5" />
              </TactileButton>
            </form>
          </div>
        </FolderSection>
      </section>

      {/* EDITORIAL FOOTER */}
      <footer className="border-t border-[#DEDCD6] bg-white">
        <div className="mx-auto grid max-w-[1220px] gap-px bg-[#DEDCD6] lg:grid-cols-[0.85fr_1.15fr]">
          <div className="flex flex-col justify-between bg-white px-6 py-10 lg:px-10">
            <div className="flex items-center gap-3">
              <PixelLogoMark className="h-10 w-10" />
              <span className="font-display text-4xl font-bold tracking-tight text-[#211C1D]">
                sentinel
              </span>
            </div>
            <p className="mt-6 max-w-xs font-mono text-[11px] leading-relaxed text-[#746D70]">
              AI reliability, cost intelligence, model optimization, and human-approved incident
              investigations.
            </p>
          </div>

          <div className="bg-white">
            <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#DEDCD6] bg-[#FDF3B6] px-6 py-5 lg:px-8">
              <span className="font-display text-base font-semibold text-[#211C1D]">
                Connect your AI application in minutes.
              </span>
              <TactileButton variant="dark" size="sm" onClick={() => openAuth("register")}>
                Get started <Play className="h-2.5 w-2.5 fill-current" />
              </TactileButton>
            </div>
            <div className="grid grid-cols-2 gap-6 px-6 py-8 sm:grid-cols-3 lg:px-8">
              <div>
                <div className="mono-label mb-3 text-[10px] uppercase text-[#746D70]">Platform</div>
                <ul className="space-y-2 text-sm text-[#564F51]">
                  <li><a href="#bento" className="hover:text-[#211C1D]">System Health</a></li>
                  <li><a href="#bento" className="hover:text-[#211C1D]">Cost Intelligence</a></li>
                  <li><a href="#bento" className="hover:text-[#211C1D]">Model Advisor</a></li>
                </ul>
              </div>
              <div>
                <div className="mono-label mb-3 text-[10px] uppercase text-[#746D70]">Workflow</div>
                <ul className="space-y-2 text-sm text-[#564F51]">
                  <li><a href="#workflow" className="hover:text-[#211C1D]">How it works</a></li>
                  <li><a href="#companions" className="hover:text-[#211C1D]">Pixel Crew</a></li>
                  <li><a href="#access" className="hover:text-[#211C1D]">Sign in</a></li>
                </ul>
              </div>
              <div>
                <div className="mono-label mb-3 text-[10px] uppercase text-[#746D70]">Safety</div>
                <ul className="space-y-2 text-sm text-[#564F51]">
                  <li><span>Redacted telemetry</span></li>
                  <li><span>Read-only repo scan</span></li>
                  <li><span>Human approval gates</span></li>
                </ul>
              </div>
            </div>
          </div>
        </div>
        <div className="border-t border-[#DEDCD6] px-5 pb-20 pt-5 text-center font-mono text-[10px] text-[#746D70] sm:pb-16">
          Project Sentinel · Built with warmth, crisp pixels & disciplined telemetry
        </div>
      </footer>

      {/* Discreet Floating Corner Companion */}
      <FloatingCompanion
        catId="sentinel"
        systemState="monitoring"
        label="I monitor latency, token spend, and anomalies across every connected AI project."
      />
    </div>
  );
}
