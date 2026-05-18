import { useState } from "react";
import { motion } from "motion/react";
import {
  Play, ArrowRight, Check, Star, Menu, X,
  Film, Users, BarChart3, Globe, Wand2, Layers,
  MousePointerClick, Sparkles, Rocket, ChevronDown, Coins, Building2, Zap,
} from "lucide-react";

/* ────────────────────────────────────────────────────────────
   UGCMaxxing – Enterprise AI Ad Platform
   Design: Dark SaaS / editorial. Bricolage Grotesque display,
   DM Sans body. PAS copy framework. De-AI-ified.
   ──────────────────────────────────────────────────────────── */

const BRAND = "UGCMaxxing";
const FD = "'Bricolage Grotesque', serif";
const FB = "'DM Sans', sans-serif";

/* ── bento features ─────────────────────────────────────────── */

const BENTO = [
  {
    icon: Wand2, label: "Script engine", accent: "#667eea",
    title: "Drop in a concept.\nGet a shooting script.",
    desc: "Storyboards with dialogue, camera cues, and scene breakdowns — not ChatGPT slop. Runs on fine-tuned models trained on 10k+ winning ads.",
    wide: true,
  },
  {
    icon: Film, label: "Native audio video", accent: "#10b981",
    title: "Actors that talk. For real.",
    desc: "Kling 3.0 renders lip-sync, voice, and SFX in one pass. No splicing TTS onto stock footage.",
    wide: false,
  },
  {
    icon: Users, label: "Actor library", accent: "#f59e0b",
    title: "1,000+ faces. Or clone yours.",
    desc: "Product in their hands, your brand on their back. Upload a 10-second clip to create a custom avatar.",
    wide: false,
  },
  {
    icon: Layers, label: "Variant engine", accent: "#ef4444",
    title: "50 hooks from one brief.",
    desc: "Different openers, CTAs, and angles generated in batch. Spend your budget testing, not producing.",
    wide: false,
  },
  {
    icon: Globe, label: "Localization", accent: "#8b5cf6",
    title: "One script, 30 markets.",
    desc: "Voice cloning keeps tone and cadence across languages. No re-shoots, no dubbing studios.",
    wide: false,
  },
  {
    icon: BarChart3, label: "Creative analytics", accent: "#06b6d4",
    title: "Know which hook won\nbefore lunch.",
    desc: "CTR, thumb-stop rate, and ROAS per variant. Kill losers fast, scale winners faster.",
    wide: true,
  },
];

/* ── how it works ───────────────────────────────────────────── */

const STEPS = [
  { num: "01", icon: MousePointerClick, title: "Paste a product URL", body: "We scrape the page, pull out selling points, and draft positioning angles. You approve or edit." },
  { num: "02", icon: Sparkles, title: "AI builds 50 variants", body: "Scripts, start frames, video clips, captions, music — generated in parallel. Takes about 8 minutes." },
  { num: "03", icon: Rocket, title: "Ship to ad accounts", body: "Push to Meta, TikTok, or YouTube with one click. Analytics feed back into the next round of creatives." },
];

/* ── comparison ─────────────────────────────────────────────── */

const ROWS = [
  ["Cost per video",     "$3.75 avg",          "$200 \u2013 $2,000"],
  ["Turnaround",         "Under 10 min",      "3 – 7 business days"],
  ["Variants per brief", "50+",               "2 – 3 if you're lucky"],
  ["Languages",          "30+ (auto-dub)",    "1 per re-shoot"],
  ["Product in hand",    "AI composites it",  "Ship sample + wait"],
  ["Revisions",          "Instant re-gen",    "$50 – $150 each"],
];

/* ── testimonials ───────────────────────────────────────────── */

const PROOF = [
  { q: "Cut our creative production cost by 87%. We test 40 hooks a week now — used to be 4 a month.", who: "Sarah K.", title: "VP Growth, DTC skincare brand", stat: "87% cost reduction" },
  { q: "Dropped CPA 38% in the first two weeks. The variant engine found angles our team never would have tried.", who: "Marcus T.", title: "Performance Lead, mobile gaming", stat: "−38% CPA" },
  { q: "We cancelled three creator contracts. Not because they were bad — because this is faster and cheaper at scale.", who: "Lisa W.", title: "Head of Paid Social, agency (40+ clients)", stat: "3× creative output" },
];

/* ── pricing config ─────────────────────────────────────────── */

const SLIDER_STEPS = [0, 250, 500, 1000, 2000, 3000, 5000, 8000, 12000] as const;

function crPerExtra(tier: "growth" | "scale", extra: number): number {
  if (tier === "growth") {
    if (extra <= 500) return 0.50;
    if (extra <= 2000) return 0.45;
    return 0.40;
  }
  if (extra <= 1000) return 0.40;
  if (extra <= 5000) return 0.35;
  return 0.30;
}

function calcExtra(tier: "growth" | "scale", extra: number): number {
  if (extra <= 0) return 0;
  let cost = 0;
  const bands = tier === "growth"
    ? [[500, 0.50], [2000, 0.45], [Infinity, 0.40]] as const
    : [[1000, 0.40], [5000, 0.35], [Infinity, 0.30]] as const;
  let remaining = extra;
  let prev = 0;
  for (const [cap, rate] of bands) {
    const band = Math.min(remaining, cap - prev);
    if (band <= 0) break;
    cost += band * rate;
    remaining -= band;
    prev = cap;
  }
  return Math.round(cost);
}

/* ── credit cost table ─────────────────────────────────────── */

const CREDIT_ROWS = [
  ["Start-frame image", "Flux Kontext / GPT Image 2", "1 credit"],
  ["AI video (per second)", "Kling 3.0 — lip-sync + audio", "1 credit / sec"],
  ["AI video (per second)", "Seedance 2.0 — fast + cheap", "0.5 credits / sec"],
  ["Voice-over (per 1k chars)", "ElevenLabs multilingual", "2 credits"],
  ["Voice-over (per 1k chars)", "Fish Audio S2 — budget", "0.5 credits"],
  ["Script generation", "GPT-4o storyboard", "1 credit"],
  ["Avatar generation", "Custom AI actor clone", "1 credit"],
  ["Lip-sync pass", "Kling post-process", "1 credit / scene"],
];

/* ── FAQ ────────────────────────────────────────────────────── */

const FAQS = [
  { q: "What's a credit?", a: "Credits are how you pay for AI generations. A typical 8-second ad clip uses ~5 credits. A full 40-second video with lip-sync uses ~50 credits. Unused credits roll over for one billing cycle." },
  { q: "How does volume pricing work?", a: "Growth and Scale plans let you add extra credits with a slider. The more you add, the cheaper each credit gets — down to $0.30/credit on Scale. Need 15,000+ credits? Enterprise pricing starts even lower." },
  { q: "How is this different from MakeUGC or Arcads?", a: "Those platforms do talking-head UGC only. We run the full pipeline — script generation, AI video with native lip-sync, 50 hook variants per brief, auto-dubbing, and creative analytics. One platform replaces your copywriter, creator roster, and video editor." },
  { q: "Can I use my own product photos or brand kit?", a: "Yes. Upload product images, brand colors, fonts, and tone-of-voice docs. The AI references them for every generation so output looks on-brand without manual editing." },
  { q: "Do you offer an API?", a: "Scale plan includes full REST API access. Programmatically generate creatives, poll for status, and download outputs. Rate-limited to 20 concurrent jobs." },
  { q: "Is there a free trial?", a: "Every new account gets 50 free credits — enough for about 10 ad clips. No credit card needed to start." },
];

/* ── trusted-by logos (text placeholders) ───────────────────── */

const LOGOS = ["Shopify", "Meta Ads", "TikTok Shop", "YouTube", "Google Ads", "Amazon", "Snapchat"];

/* ── animation helper ───────────────────────────────────────── */

const fade = (d = 0) => ({
  initial: { opacity: 0, y: 20 } as const,
  whileInView: { opacity: 1, y: 0 } as const,
  viewport: { once: true, margin: "-60px" } as const,
  transition: { duration: 0.55, ease: [0.25, 1, 0.5, 1], delay: d } as const,
});

/* ── shared section divider ─────────────────────────────────── */

function Divider() {
  return <div className="mx-auto h-px max-w-[1200px] bg-gradient-to-r from-transparent via-white/[0.06] to-transparent" />;
}

/* ── FAQ accordion item ──────────────────────────────────────── */

function FaqItem({ q, a, delay = 0 }: { q: string; a: string; delay?: number }) {
  const [open, setOpen] = useState(false);
  return (
    <motion.div {...fade(delay)}>
      <button
        onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between rounded-xl border border-white/[0.05] px-5 py-4 text-left transition-colors hover:border-white/[0.1]"
        style={{ background: "rgba(255,255,255,.012)" }}
      >
        <span className="text-[14px] font-medium">{q}</span>
        <ChevronDown className={`h-4 w-4 flex-shrink-0 text-zinc-500 transition-transform duration-200 ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <div className="px-5 pb-4 pt-2 text-[13px] leading-[1.7] text-zinc-400">
          {a}
        </div>
      )}
    </motion.div>
  );
}

/* ── Pricing slider card ────────────────────────────────────── */

function PricingSlider({
  name, sub, basePrice, baseCredits, tier, pop, features, delay = 0,
}: {
  name: string; sub: string; basePrice: number; baseCredits: number;
  tier: "growth" | "scale"; pop?: boolean; features: string[]; delay?: number;
}) {
  const [idx, setIdx] = useState(0);
  const extra = SLIDER_STEPS[idx];
  const totalCredits = baseCredits + extra;
  const extraCost = calcExtra(tier, extra);
  const totalPrice = basePrice + extraCost;
  const effectivePerCr = totalCredits > 0 ? (totalPrice / totalCredits) : 0;
  const clips = Math.round(totalCredits / 5);

  return (
    <motion.div
      {...fade(delay)}
      className={`relative rounded-2xl border p-6 ${pop ? "border-[#667eea]/30 shadow-[0_0_50px_-16px_rgba(102,126,234,.25)]" : "border-white/[0.05]"}`}
      style={{ background: pop ? "rgba(102,126,234,.03)" : "rgba(255,255,255,.012)" }}
    >
      {pop && (
        <span className="absolute -top-2.5 left-1/2 -translate-x-1/2 rounded-full px-3 py-0.5 text-[10px] font-bold uppercase tracking-[0.1em] text-white" style={{ background: "linear-gradient(135deg,#667eea,#764ba2)" }}>
          Most popular
        </span>
      )}
      <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-zinc-500">{name}</p>
      <p className="mt-0.5 text-[12px] text-zinc-500">{sub}</p>

      {/* price */}
      <div className="mt-4 flex items-baseline gap-1">
        <span className="text-[36px] font-bold tracking-tight" style={{ fontFamily: FD }}>
          ${totalPrice.toLocaleString()}
        </span>
        <span className="text-[13px] text-zinc-500">/mo</span>
      </div>

      {/* credits + per-credit */}
      <div className="mt-1.5 flex items-center gap-1.5 text-[12px] text-zinc-400">
        <Coins className="h-3.5 w-3.5 text-[#667eea]" />
        <span><strong className="text-white">{totalCredits.toLocaleString()}</strong> credits</span>
        <span className="ml-auto text-[10px] text-zinc-600">${effectivePerCr.toFixed(2)}/cr</span>
      </div>

      {/* slider */}
      <div className="mt-4">
        <div className="mb-1.5 flex items-center justify-between text-[10px]">
          <span className="text-zinc-500">Extra credits</span>
          <span className="font-medium text-white">
            {extra === 0 ? "Base plan" : `+${extra.toLocaleString()}`}
            {extra > 0 && (
              <span className="ml-1 text-emerald-400">
                (${crPerExtra(tier, extra).toFixed(2)}/cr)
              </span>
            )}
          </span>
        </div>
        <input
          type="range"
          min={0}
          max={SLIDER_STEPS.length - 1}
          value={idx}
          onChange={(e) => setIdx(Number(e.target.value))}
          className="pricing-slider w-full"
          style={{ "--fill": `${(idx / (SLIDER_STEPS.length - 1)) * 100}%` } as React.CSSProperties}
        />
        <div className="mt-1 flex justify-between text-[9px] text-zinc-600">
          <span>+0</span>
          <span>+{SLIDER_STEPS[SLIDER_STEPS.length - 1].toLocaleString()}</span>
        </div>
      </div>

      {/* estimate */}
      <p className="mt-2 text-[11px] text-zinc-500">
        ~{clips.toLocaleString()} ad clips / mo
      </p>

      <a
        href="/login"
        className={`mt-4 block w-full rounded-[8px] py-2.5 text-center text-[13px] font-semibold transition-all hover:scale-[1.02] ${pop ? "text-white" : "border border-white/[0.08] bg-white/[0.03] text-white hover:bg-white/[0.06]"}`}
        style={pop ? { background: "linear-gradient(135deg,#667eea,#764ba2)" } : undefined}
      >
        Start free trial
      </a>

      <ul className="mt-5 space-y-2">
        {features.map((f) => (
          <li key={f} className="flex items-start gap-2 text-[12px] text-zinc-400">
            <Check className="mt-[2px] h-3.5 w-3.5 flex-shrink-0 text-emerald-400/60" />{f}
          </li>
        ))}
      </ul>

      <p className="mt-4 border-t border-white/[0.04] pt-3 text-[11px] text-zinc-600">
        Top-up: from ${tier === "growth" ? "0.50" : "0.35"} / credit
      </p>
    </motion.div>
  );
}

/* ════════════════════════════════════════════════════════════
   COMPONENT
   ════════════════════════════════════════════════════════════ */

export default function LandingPage() {
  const [open, setOpen] = useState(false);

  return (
    <div className="relative min-h-screen text-white antialiased selection:bg-violet-500/20" style={{ fontFamily: FB, background: "#050507" }}>

      {/* ──────── NAV ──────── */}
      <nav className="fixed top-0 z-50 w-full border-b border-white/[0.04]" style={{ backdropFilter: "blur(14px) saturate(1.5)", background: "rgba(5,5,7,.72)" }}>
        <div className="mx-auto flex h-16 max-w-[1200px] items-center justify-between px-6 lg:px-8">
          {/* logo */}
          <a href="/" className="flex items-center gap-2.5 text-[15px] font-semibold tracking-[-0.01em]" style={{ fontFamily: FD }}>
            <span className="flex h-8 w-8 items-center justify-center rounded-[8px]" style={{ background: "linear-gradient(135deg,#667eea,#764ba2)" }}>
              <Play className="h-3.5 w-3.5 fill-white text-white" />
            </span>
            {BRAND}
          </a>

          {/* links */}
          <div className="hidden items-center gap-9 text-[13px] text-zinc-500 md:flex">
            {["Features", "How it works", "Pricing"].map((l) => (
              <a key={l} href={`#${l.toLowerCase().replace(/ /g, "-")}`} className="transition-colors hover:text-white">{l}</a>
            ))}
          </div>

          {/* cta cluster */}
          <div className="flex items-center gap-3">
            <a href="/login" className="hidden text-[13px] text-zinc-500 transition-colors hover:text-white sm:block">Log in</a>
            <a href="/login" className="rounded-[8px] bg-white px-4 py-2 text-[13px] font-semibold text-zinc-950 transition-transform hover:scale-[1.02] active:scale-[0.98]">
              Get started
            </a>
            <button className="p-1.5 md:hidden" onClick={() => setOpen(!open)} aria-label="Menu">
              {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </div>
        {/* mobile menu */}
        {open && (
          <div className="border-t border-white/[0.04] px-6 py-4 md:hidden" style={{ background: "rgba(5,5,7,.95)" }}>
            {["Features", "How it works", "Pricing"].map((l) => (
              <a key={l} href={`#${l.toLowerCase().replace(/ /g, "-")}`} onClick={() => setOpen(false)} className="block py-2.5 text-sm text-zinc-400">{l}</a>
            ))}
          </div>
        )}
      </nav>

      {/* ──────── HERO ──────── */}
      <section className="relative flex min-h-[100svh] flex-col items-center justify-center overflow-hidden px-6 pt-16">
        {/* ambient */}
        <div className="pointer-events-none absolute inset-0 overflow-hidden">
          <div className="absolute left-1/2 top-[-8%] h-[640px] w-[900px] -translate-x-1/2 rounded-full opacity-25" style={{ background: "radial-gradient(ellipse,#667eea,transparent 70%)", filter: "blur(90px)" }} />
          <div className="absolute right-[-6%] top-[40%] h-[340px] w-[420px] rounded-full opacity-15" style={{ background: "radial-gradient(circle,#10b981,transparent 70%)", filter: "blur(80px)" }} />
        </div>
        {/* grid */}
        <div className="pointer-events-none absolute inset-0 opacity-[0.03]" style={{ backgroundImage: "linear-gradient(rgba(255,255,255,.12) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.12) 1px, transparent 1px)", backgroundSize: "72px 72px" }} />

        <motion.div {...fade()} className="relative z-10 flex max-w-[780px] flex-col items-center text-center">
          {/* pill */}
          <div className="mb-8 flex items-center gap-2 rounded-full border border-white/[0.06] bg-white/[0.03] px-4 py-2 text-[11px] font-medium uppercase tracking-[0.18em] text-zinc-500">
            <span className="relative flex h-1.5 w-1.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
              <span className="inline-flex h-1.5 w-1.5 rounded-full bg-emerald-400" />
            </span>
            Now in public beta
          </div>

          {/* headline — PAS: lead with the pain */}
          <h1 className="text-[clamp(2.6rem,6.5vw,4.8rem)] font-extrabold leading-[1.05] tracking-[-0.04em]" style={{ fontFamily: FD }}>
            Your UGC costs $200<br />
            <span className="text-zinc-500">a video.</span>{" "}
            <span style={{ background: "linear-gradient(135deg,#667eea,#a78bfa 50%,#764ba2)", WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>
              Ours costs $3.75.
            </span>
          </h1>

          {/* sub — agitate + solve */}
          <p className="mx-auto mt-6 max-w-[520px] text-[16px] leading-[1.75] text-zinc-400">
            Paste a product URL. Get 50 scroll-stopping video ads — with scripts, AI actors, captions, and music — in under 10 minutes. Ship to Meta and TikTok the same afternoon.
          </p>

          {/* CTA pair */}
          <div className="mt-10 flex flex-col items-center gap-3.5 sm:flex-row">
            <a
              href="/login"
              className="group flex items-center gap-2 rounded-[10px] px-7 py-3.5 text-[14px] font-semibold text-white transition-all duration-300 hover:scale-[1.03]"
              style={{ background: "linear-gradient(135deg,#667eea,#764ba2)", boxShadow: "0 0 32px -6px rgba(102,126,234,.45)" }}
            >
              Start free — 50 credits included
              <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            </a>
            <a href="#how-it-works" className="flex items-center gap-2.5 rounded-[10px] border border-white/[0.08] bg-white/[0.02] px-6 py-3.5 text-[14px] text-zinc-400 transition-colors hover:border-white/[0.14] hover:text-white">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-white/[0.06]"><Play className="h-3 w-3 fill-white text-white" /></span>
              See it work
            </a>
          </div>
          <p className="mt-4 text-[11px] tracking-wide text-zinc-600">No credit card required · ~10 ad clips free</p>
        </motion.div>

        {/* metrics — specific, not vague */}
        <motion.div {...fade(0.3)} className="relative z-10 mt-24 flex flex-wrap justify-center gap-x-14 gap-y-5">
          {([
            ["$3.75", "avg. cost per ad clip"],
            ["8 min", "avg. generation time"],
            ["50+", "hook variants per brief"],
            ["30", "languages, auto-dubbed"],
          ] as const).map(([v, l]) => (
            <div key={l} className="flex items-baseline gap-2.5">
              <span className="text-[26px] font-bold tracking-tight" style={{ fontFamily: FD, color: "#667eea" }}>{v}</span>
              <span className="text-[12px] text-zinc-500">{l}</span>
            </div>
          ))}
        </motion.div>

        {/* logo strip */}
        <motion.div {...fade(0.45)} className="relative z-10 mt-20 w-full max-w-[660px]">
          <p className="mb-3 text-center text-[10px] font-semibold uppercase tracking-[0.22em] text-zinc-600">Ships to</p>
          <div className="flex flex-wrap justify-center gap-2.5">
            {LOGOS.map((n) => (
              <span key={n} className="rounded-full border border-white/[0.05] px-3.5 py-1.5 text-[11px] font-medium text-zinc-500">{n}</span>
            ))}
          </div>
        </motion.div>
      </section>

      {/* ──────── BENTO FEATURES ──────── */}
      <Divider />
      <section id="features" className="py-28 sm:py-36">
        <div className="mx-auto max-w-[1200px] px-6 lg:px-8">
          <motion.div {...fade()} className="mb-14 max-w-[480px]">
            <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-[#667eea]">Platform</p>
            <h2 className="mt-3 text-[clamp(1.8rem,4vw,2.8rem)] font-bold leading-[1.12] tracking-[-0.03em]" style={{ fontFamily: FD }}>
              Every step of ad production.<br />
              <span className="text-zinc-500">Handled.</span>
            </h2>
          </motion.div>

          <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
            {BENTO.map((b, i) => (
              <motion.div
                key={b.label}
                {...fade(i * 0.06)}
                className={`group relative overflow-hidden rounded-2xl border border-white/[0.05] p-7 transition-colors duration-500 hover:border-white/[0.1] ${b.wide ? "lg:col-span-2" : ""}`}
                style={{ background: "rgba(255,255,255,.012)" }}
              >
                {/* hover glow */}
                <div className="pointer-events-none absolute -right-16 -top-16 h-32 w-32 rounded-full opacity-0 blur-[60px] transition-opacity duration-700 group-hover:opacity-25" style={{ background: b.accent }} />

                <div className="relative z-10">
                  <div className="mb-4 inline-flex h-9 w-9 items-center justify-center rounded-lg" style={{ background: `${b.accent}14`, border: `1px solid ${b.accent}20` }}>
                    <b.icon className="h-4 w-4" style={{ color: b.accent }} />
                  </div>
                  <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-zinc-500">{b.label}</p>
                  <h3 className="whitespace-pre-line text-[18px] font-semibold leading-snug tracking-[-0.01em]" style={{ fontFamily: FD }}>{b.title}</h3>
                  <p className="mt-2.5 text-[13px] leading-[1.65] text-zinc-400">{b.desc}</p>
                </div>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* ──────── HOW IT WORKS ──────── */}
      <Divider />
      <section id="how-it-works" className="py-28 sm:py-36">
        <div className="mx-auto max-w-[1200px] px-6 lg:px-8">
          <motion.div {...fade()} className="mb-16 text-center">
            <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-emerald-400">Workflow</p>
            <h2 className="mt-3 text-[clamp(1.8rem,4vw,2.8rem)] font-bold leading-[1.12] tracking-[-0.03em]" style={{ fontFamily: FD }}>
              URL in. Ads out.<br /><span className="text-zinc-500">That's the whole pitch.</span>
            </h2>
          </motion.div>

          <div className="grid gap-5 md:grid-cols-3">
            {STEPS.map((s, i) => (
              <motion.div key={s.num} {...fade(i * 0.1)} className="rounded-2xl border border-white/[0.05] p-7" style={{ background: "rgba(255,255,255,.012)" }}>
                <span className="block text-[42px] font-extrabold leading-none tracking-[-0.04em] text-white/[0.04]" style={{ fontFamily: FD }}>{s.num}</span>
                <div className="mt-1 mb-3 flex h-9 w-9 items-center justify-center rounded-lg bg-white/[0.05]">
                  <s.icon className="h-4 w-4 text-zinc-400" />
                </div>
                <h3 className="text-[17px] font-semibold tracking-[-0.01em]" style={{ fontFamily: FD }}>{s.title}</h3>
                <p className="mt-2 text-[13px] leading-[1.65] text-zinc-400">{s.body}</p>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* ──────── COMPARISON ──────── */}
      <Divider />
      <section className="py-28 sm:py-36">
        <div className="mx-auto max-w-[780px] px-6">
          <motion.div {...fade()} className="mb-10 text-center">
            <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-amber-400">ROI</p>
            <h2 className="mt-3 text-[clamp(1.8rem,4vw,2.6rem)] font-bold tracking-[-0.03em]" style={{ fontFamily: FD }}>
              {BRAND} <span className="text-zinc-600">vs hiring creators</span>
            </h2>
          </motion.div>

          <motion.div {...fade(0.08)} className="overflow-hidden rounded-2xl border border-white/[0.05]" style={{ background: "rgba(255,255,255,.012)" }}>
            <div className="grid grid-cols-[1fr,1fr,1fr] border-b border-white/[0.05] px-5 py-3.5 text-[11px] font-semibold uppercase tracking-[0.14em]">
              <span className="text-zinc-600" />
              <span className="text-center text-[#667eea]">{BRAND}</span>
              <span className="text-center text-zinc-600">Creators / Agencies</span>
            </div>
            {ROWS.map(([feat, us, them], i) => (
              <div key={feat} className={`grid grid-cols-[1fr,1fr,1fr] items-center px-5 py-3.5 text-[13px] ${i < ROWS.length - 1 ? "border-b border-white/[0.03]" : ""}`}>
                <span className="text-zinc-400">{feat}</span>
                <span className="text-center font-semibold text-emerald-400">{us}</span>
                <span className="text-center text-zinc-600">{them}</span>
              </div>
            ))}
          </motion.div>
        </div>
      </section>

      {/* ──────── TESTIMONIALS ──────── */}
      <Divider />
      <section className="py-28 sm:py-36">
        <div className="mx-auto max-w-[1200px] px-6 lg:px-8">
          <motion.div {...fade()} className="mb-14 text-center">
            <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-amber-400">Results</p>
            <h2 className="mt-3 text-[clamp(1.8rem,4vw,2.6rem)] font-bold tracking-[-0.03em]" style={{ fontFamily: FD }}>
              Teams shipping with {BRAND}
            </h2>
          </motion.div>

          <div className="grid gap-4 sm:grid-cols-3">
            {PROOF.map((t, i) => (
              <motion.div key={t.who} {...fade(i * 0.08)} className="flex flex-col justify-between rounded-2xl border border-white/[0.05] p-7" style={{ background: "rgba(255,255,255,.012)" }}>
                <div>
                  <div className="flex gap-0.5 text-amber-400/70">
                    {Array.from({ length: 5 }).map((_, j) => <Star key={j} className="h-3 w-3 fill-current" />)}
                  </div>
                  <p className="mt-4 text-[14px] leading-[1.7] text-zinc-300">"{t.q}"</p>
                </div>
                <div className="mt-6">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-9 w-9 items-center justify-center rounded-full text-[11px] font-bold text-white" style={{ background: "linear-gradient(135deg,#667eea,#764ba2)" }}>
                      {t.who.split(" ").map((n) => n[0]).join("")}
                    </div>
                    <div>
                      <p className="text-[13px] font-semibold">{t.who}</p>
                      <p className="text-[11px] text-zinc-500">{t.title}</p>
                    </div>
                  </div>
                  <span className="mt-3 inline-block rounded-md bg-emerald-500/[0.07] px-2.5 py-1 text-[11px] font-semibold text-emerald-400 ring-1 ring-emerald-500/15">
                    {t.stat}
                  </span>
                </div>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* ──────── PRICING ──────── */}
      <Divider />
      <section id="pricing" className="relative py-28 sm:py-36">
        <div className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 h-[500px] w-[500px] rounded-full opacity-[0.06]" style={{ background: "radial-gradient(circle,#667eea,transparent 70%)", filter: "blur(70px)" }} />

        <div className="relative mx-auto max-w-[1200px] px-6 lg:px-8">
          <motion.div {...fade()} className="mb-14 text-center">
            <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-[#667eea]">Pricing</p>
            <h2 className="mt-3 text-[clamp(1.8rem,4vw,2.6rem)] font-bold tracking-[-0.03em]" style={{ fontFamily: FD }}>
              Pay for what you generate.
            </h2>
            <p className="mx-auto mt-2 max-w-[440px] text-[14px] text-zinc-400">
              Drag the slider to add credits. The more you add, the less each one costs.
            </p>
          </motion.div>

          <div className="grid gap-4 lg:grid-cols-4">
            {/* ── STARTER ── */}
            <motion.div {...fade(0)} className="rounded-2xl border border-white/[0.05] p-6" style={{ background: "rgba(255,255,255,.012)" }}>
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-zinc-500">Starter</p>
              <p className="mt-0.5 text-[12px] text-zinc-500">For solo operators</p>
              <div className="mt-4 flex items-baseline gap-1">
                <span className="text-[36px] font-bold tracking-tight" style={{ fontFamily: FD }}>$99</span>
                <span className="text-[13px] text-zinc-500">/mo</span>
              </div>
              <div className="mt-1.5 flex items-center gap-1.5 text-[12px] text-zinc-400">
                <Coins className="h-3.5 w-3.5 text-[#667eea]" />
                <span><strong className="text-white">200</strong> credits</span>
                <span className="ml-auto text-[10px] text-zinc-600">$0.50/cr</span>
              </div>
              <a href="/login" className="mt-5 block w-full rounded-[8px] border border-white/[0.08] bg-white/[0.03] py-2.5 text-center text-[13px] font-semibold text-white transition-all hover:scale-[1.02] hover:bg-white/[0.06]">
                Start free trial
              </a>
              <ul className="mt-5 space-y-2">
                {["200 credits / mo (~40 clips)", "5 AI actors", "Auto-captions & music", "720p export", "Email support"].map((f) => (
                  <li key={f} className="flex items-start gap-2 text-[12px] text-zinc-400">
                    <Check className="mt-[2px] h-3.5 w-3.5 flex-shrink-0 text-emerald-400/60" />{f}
                  </li>
                ))}
              </ul>
              <p className="mt-4 border-t border-white/[0.04] pt-3 text-[11px] text-zinc-600">Top-up: $0.75 / credit</p>
            </motion.div>

            {/* ── GROWTH (slider) ── */}
            <PricingSlider
              name="Growth"
              sub="For performance teams"
              basePrice={299}
              baseCredits={750}
              tier="growth"
              pop
              features={["50 actors + custom clones", "Variant engine (50 hooks)", "1080p export", "30+ language auto-dub", "Creative analytics", "Slack + priority support"]}
              delay={0.06}
            />

            {/* ── SCALE (slider) ── */}
            <PricingSlider
              name="Scale"
              sub="For brands at volume"
              basePrice={999}
              baseCredits={3000}
              tier="scale"
              features={["Unlimited actors & clones", "Batch gen (50+ concurrent)", "4K export + API access", "White-label embed", "Dedicated CSM", "Custom model fine-tuning"]}
              delay={0.12}
            />

            {/* ── ENTERPRISE ── */}
            <motion.div {...fade(0.18)} className="flex flex-col justify-between rounded-2xl border border-white/[0.05] p-6" style={{ background: "rgba(255,255,255,.012)" }}>
              <div>
                <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-lg bg-white/[0.04]">
                  <Building2 className="h-4 w-4 text-zinc-400" />
                </div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-zinc-500">Enterprise</p>
                <p className="mt-0.5 text-[12px] text-zinc-500">For agencies & high-volume brands</p>
                <div className="mt-4 flex items-baseline gap-1">
                  <span className="text-[36px] font-bold tracking-tight" style={{ fontFamily: FD }}>Custom</span>
                </div>
                <p className="mt-2 text-[12px] leading-[1.6] text-zinc-400">
                  15,000+ credits/mo. Starts at <strong className="text-white">$0.25/credit</strong>. Volume discounts, SLA, and dedicated infrastructure.
                </p>
              </div>
              <div>
                <a href="/login" className="mt-5 block w-full rounded-[8px] border border-white/[0.08] bg-white/[0.03] py-2.5 text-center text-[13px] font-semibold text-white transition-all hover:scale-[1.02] hover:bg-white/[0.06]">
                  Talk to sales
                </a>
                <ul className="mt-5 space-y-2">
                  {["Everything in Scale", "15,000+ credits / mo", "SSO & team management", "99.9% uptime SLA", "Dedicated Slack channel", "Custom model training", "Invoice billing (NET 30)"].map((f) => (
                    <li key={f} className="flex items-start gap-2 text-[12px] text-zinc-400">
                      <Check className="mt-[2px] h-3.5 w-3.5 flex-shrink-0 text-emerald-400/60" />{f}
                    </li>
                  ))}
                </ul>
              </div>
            </motion.div>
          </div>

          {/* ── credit cost breakdown ── */}
          <motion.div {...fade(0.2)} className="mt-12">
            <p className="mb-4 text-center text-[11px] font-semibold uppercase tracking-[0.18em] text-zinc-500">What costs credits</p>
            <div className="overflow-hidden rounded-2xl border border-white/[0.05]" style={{ background: "rgba(255,255,255,.012)" }}>
              <div className="grid grid-cols-[1fr,1fr,auto] border-b border-white/[0.05] px-5 py-3 text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-600">
                <span>Operation</span>
                <span>Model</span>
                <span className="text-right">Cost</span>
              </div>
              {CREDIT_ROWS.map(([op, model, cost], i) => (
                <div key={`${op}-${model}`} className={`grid grid-cols-[1fr,1fr,auto] items-center px-5 py-2.5 text-[12px] ${i < CREDIT_ROWS.length - 1 ? "border-b border-white/[0.03]" : ""}`}>
                  <span className="text-zinc-400">{op}</span>
                  <span className="text-zinc-500">{model}</span>
                  <span className="text-right font-medium text-white">{cost}</span>
                </div>
              ))}
            </div>
            <p className="mt-3 text-center text-[11px] text-zinc-600">
              Captions, music mixing, and platform exports are free — no credits consumed.
            </p>
          </motion.div>
        </div>
      </section>

      {/* ──────── FAQ ──────── */}
      <Divider />
      <section className="py-28 sm:py-36">
        <div className="mx-auto max-w-[700px] px-6">
          <motion.div {...fade()} className="mb-12 text-center">
            <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-zinc-400">FAQ</p>
            <h2 className="mt-3 text-[clamp(1.8rem,4vw,2.4rem)] font-bold tracking-[-0.03em]" style={{ fontFamily: FD }}>
              Questions we get asked
            </h2>
          </motion.div>
          <div className="space-y-2">
            {FAQS.map((f, i) => (
              <FaqItem key={i} q={f.q} a={f.a} delay={i * 0.05} />
            ))}
          </div>
        </div>
      </section>

      {/* ──────── BOTTOM CTA ──────── */}
      <Divider />
      <section className="relative py-28 sm:py-36">
        <div className="pointer-events-none absolute inset-0 opacity-15" style={{ background: "radial-gradient(ellipse at 50% 100%,#667eea,transparent 55%)", filter: "blur(50px)" }} />
        <motion.div {...fade()} className="relative mx-auto max-w-[560px] px-6 text-center">
          <h2 className="text-[clamp(2rem,5vw,3rem)] font-bold leading-[1.1] tracking-[-0.03em]" style={{ fontFamily: FD }}>
            Your competitors already<br />test 50 hooks a week.
          </h2>
          <p className="mx-auto mt-4 max-w-[400px] text-[15px] leading-[1.7] text-zinc-400">
            They're not smarter. They just stopped paying creators $200 a video.
          </p>
          <a
            href="/login"
            className="group mt-8 inline-flex items-center gap-2 rounded-[10px] px-7 py-3.5 text-[14px] font-semibold text-white transition-all hover:scale-[1.03]"
            style={{ background: "linear-gradient(135deg,#667eea,#764ba2)", boxShadow: "0 0 40px -8px rgba(102,126,234,.4)" }}
          >
            Start free — 50 credits on us
            <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
          </a>
          <p className="mt-3 text-[11px] text-zinc-600">No credit card · Cancel anytime</p>
        </motion.div>
      </section>

      {/* ──────── FOOTER ──────── */}
      <footer className="border-t border-white/[0.04] py-8">
        <div className="mx-auto flex max-w-[1200px] flex-col items-center justify-between gap-4 px-6 sm:flex-row lg:px-8">
          <a href="/" className="flex items-center gap-2 text-[13px] font-semibold" style={{ fontFamily: FD }}>
            <span className="flex h-6 w-6 items-center justify-center rounded-md" style={{ background: "linear-gradient(135deg,#667eea,#764ba2)" }}>
              <Play className="h-2.5 w-2.5 fill-white text-white" />
            </span>
            {BRAND}
          </a>
          <div className="flex gap-7 text-[11px] text-zinc-600">
            {["Privacy", "Terms", "Support", "Blog"].map((l) => (
              <a key={l} href="#" className="transition-colors hover:text-zinc-400">{l}</a>
            ))}
          </div>
          <p className="text-[11px] text-zinc-700">&copy; {new Date().getFullYear()} {BRAND}</p>
        </div>
      </footer>
    </div>
  );
}
