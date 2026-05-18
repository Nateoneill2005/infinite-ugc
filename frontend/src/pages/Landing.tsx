import { useState, useEffect, useRef } from "react";
import { motion } from "motion/react";
import {
  Play, ArrowRight, Check, Star, Menu, X,
  Film, Users, BarChart3, Globe, Wand2, Layers,
  MousePointerClick, Sparkles, Rocket, ChevronDown, Coins, Building2, Zap,
  Shield, Calculator, ExternalLink, RefreshCw, Twitter, Youtube,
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

/* ── annual pricing (20% off) ──────────────────────────────── */

const ANNUAL_DISCOUNT = 0.20;
const ANNUAL_PRICES = { starter: 79, growth: 239, scale: 799 } as const;

/* ── competitor comparison ─────────────────────────────────── */

const COMP_ROWS = [
  ["Price per video",       "$3.75",           "$7.70 – $11",     "$5.95 – $9.80",    "$3.30 – $6.60"],
  ["Built-in editor",       "✓ Full pipeline", "✗ Need CapCut",   "✗ Need CapCut",    "Partial"],
  ["AI models available",   "Kling · Seedance · Flux", "1 (proprietary)", "1 (proprietary)", "1 (basic)"],
  ["Script generation",     "GPT-4o storyboard","Basic",           "Basic",             "URL-to-script"],
  ["Hook variants / brief", "50+",             "10",               "—",                 "Up to 50"],
  ["Native lip-sync",       "Kling 3.0",       "Proprietary",      "—",                "Partial"],
  ["Auto-captions + music", "✓ Included",      "✗",               "✗",                 "✗"],
  ["30+ language auto-dub", "✓",               "✗",               "35+ (no auto-dub)", "75+"],
  ["Creative analytics",    "✓ Dashboard",     "✗",               "✗",                 "Basic"],
  ["Free trial",            "50 credits free",  "No trial",        "$1 / 3 days",       "Watermarked"],
  ["Failed renders",        "Free (no charge)", "N/A",             "N/A",               "Credits consumed"],
  ["Transparent pricing",   "✓ Public",        "✗ Hidden",        "✓ Public",          "✓ Public"],
] as const;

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
  { q: "What if a render fails?", a: "Failed renders don't consume credits. Period. If the AI produces something unusable, you get the credits back automatically. No support ticket needed." },
  { q: "Do you offer annual billing?", a: "Yes — save 20% with annual plans. Starter drops to $79/mo, Growth to $239/mo, Scale to $799/mo. Same credits, same features, lower price." },
  { q: "Do you offer an API?", a: "Scale plan includes full REST API access. Programmatically generate creatives, poll for status, and download outputs. Rate-limited to 20 concurrent jobs." },
  { q: "Why not just use Arcads or MakeUGC?", a: "Those platforms generate raw talking-head clips — no captions, no music, no B-roll. You still need CapCut. We deliver a finished ad: script, AI video with native lip-sync, captions, music, and 50 hook variants. One platform, zero post-production." },
  { q: "Is there a free trial?", a: "Every new account gets 50 free credits — enough for about 10 ad clips. No credit card needed to start." },
  { q: "Can I get a refund?", a: "14-day money-back guarantee on all plans, no questions asked. If it doesn't work for you, we refund in full." },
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

/* ── Animated counter ──────────────────────────────────────── */

function AnimatedCounter({ value, prefix = "", suffix = "", decimals = 0 }: { value: number; prefix?: string; suffix?: string; decimals?: number }) {
  const [count, setCount] = useState(0);
  const ref = useRef<HTMLSpanElement>(null);
  const started = useRef(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const obs = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting && !started.current) {
        started.current = true;
        const duration = 1200;
        const start = performance.now();
        const tick = (now: number) => {
          const t = Math.min((now - start) / duration, 1);
          const ease = 1 - Math.pow(1 - t, 3);
          setCount(ease * value);
          if (t < 1) requestAnimationFrame(tick);
        };
        requestAnimationFrame(tick);
      }
    }, { threshold: 0.5 });
    obs.observe(el);
    return () => obs.disconnect();
  }, [value]);

  return (
    <span ref={ref}>
      {prefix}{decimals > 0 ? count.toFixed(decimals) : Math.round(count)}{suffix}
    </span>
  );
}

/* ── Pricing slider card ────────────────────────────────────── */

function PricingSlider({
  name, sub, bestFor, basePrice, annualPrice, baseCredits, tier, pop, features, delay = 0, annual = false,
}: {
  name: string; sub: string; bestFor: string; basePrice: number; annualPrice: number; baseCredits: number;
  tier: "growth" | "scale"; pop?: boolean; features: string[]; delay?: number; annual?: boolean;
}) {
  const [idx, setIdx] = useState(0);
  const extra = SLIDER_STEPS[idx];
  const totalCredits = baseCredits + extra;
  const extraCost = calcExtra(tier, extra);
  const price = annual ? annualPrice : basePrice;
  const totalPrice = price + extraCost;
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
      <p className="mt-0.5 text-[12px] text-emerald-400/60">{bestFor}</p>

      {/* price */}
      <div className="mt-4 flex items-baseline gap-1">
        <span className="text-[36px] font-bold tracking-tight" style={{ fontFamily: FD }}>
          ${totalPrice.toLocaleString()}
        </span>
        <span className="text-[13px] text-zinc-500">/mo</span>
        {annual && <span className="ml-1 text-[11px] text-zinc-600 line-through">${(basePrice + extraCost).toLocaleString()}</span>}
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
  const [annual, setAnnual] = useState(true);
  const [roiSpend, setRoiSpend] = useState(5000);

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
            { value: 3.75, prefix: "$", suffix: "", decimals: 2, label: "avg. cost per ad clip" },
            { value: 8, prefix: "", suffix: " min", decimals: 0, label: "avg. generation time" },
            { value: 50, prefix: "", suffix: "+", decimals: 0, label: "hook variants per brief" },
            { value: 30, prefix: "", suffix: "+", decimals: 0, label: "languages, auto-dubbed" },
          ]).map((s) => (
            <div key={s.label} className="flex items-baseline gap-2.5">
              <span className="text-[26px] font-bold tracking-tight" style={{ fontFamily: FD, color: "#667eea" }}>
                <AnimatedCounter value={s.value} prefix={s.prefix} suffix={s.suffix} decimals={s.decimals} />
              </span>
              <span className="text-[12px] text-zinc-500">{s.label}</span>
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

        {/* hero video placeholder */}
        <motion.div {...fade(0.55)} className="relative z-10 mt-20 w-full max-w-[900px]">
          <div className="group relative overflow-hidden rounded-2xl border border-white/[0.06]" style={{ background: "rgba(255,255,255,.02)", aspectRatio: "16/9" }}>
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-3">
              <div className="flex h-16 w-16 items-center justify-center rounded-full transition-transform group-hover:scale-110" style={{ background: "linear-gradient(135deg,#667eea,#764ba2)", boxShadow: "0 0 40px -6px rgba(102,126,234,.5)" }}>
                <Play className="h-6 w-6 fill-white text-white" />
              </div>
              <p className="text-[12px] text-zinc-500">See {BRAND} generate 50 ads from a single URL</p>
            </div>
            <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#050507] via-transparent to-transparent opacity-40" />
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

            {/* annual/monthly toggle */}
            <div className="mt-6 inline-flex items-center gap-3 rounded-full border border-white/[0.06] bg-white/[0.02] px-1.5 py-1.5">
              <button
                onClick={() => setAnnual(false)}
                className={`rounded-full px-4 py-1.5 text-[12px] font-medium transition-all ${!annual ? "bg-white/[0.1] text-white" : "text-zinc-500 hover:text-zinc-300"}`}
              >
                Monthly
              </button>
              <button
                onClick={() => setAnnual(true)}
                className={`rounded-full px-4 py-1.5 text-[12px] font-medium transition-all ${annual ? "bg-white/[0.1] text-white" : "text-zinc-500 hover:text-zinc-300"}`}
              >
                Annual
                <span className="ml-1.5 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-bold text-emerald-400">
                  Save 20%
                </span>
              </button>
            </div>
            {annual && (
              <p className="mt-2 text-[11px] text-emerald-400/70">
                Save up to <strong className="text-emerald-400">${(999 - 799) * 12}/year</strong> on Scale
              </p>
            )}
          </motion.div>

          <div className="grid gap-4 lg:grid-cols-4">
            {/* ── STARTER ── */}
            <motion.div {...fade(0)} className="rounded-2xl border border-white/[0.05] p-6" style={{ background: "rgba(255,255,255,.012)" }}>
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-zinc-500">Starter</p>
              <p className="mt-0.5 text-[12px] text-emerald-400/60">Best for testing & solo creators</p>
              <div className="mt-4 flex items-baseline gap-1">
                <span className="text-[36px] font-bold tracking-tight" style={{ fontFamily: FD }}>${annual ? ANNUAL_PRICES.starter : 99}</span>
                <span className="text-[13px] text-zinc-500">/mo</span>
                {annual && <span className="ml-1 text-[11px] text-zinc-600 line-through">$99</span>}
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
              bestFor="Best for weekly creative testing"
              basePrice={299}
              annualPrice={ANNUAL_PRICES.growth}
              baseCredits={750}
              tier="growth"
              pop
              annual={annual}
              features={["50 actors + custom clones", "Variant engine (50 hooks)", "1080p export", "30+ language auto-dub", "Creative analytics", "Slack + priority support"]}
              delay={0.06}
            />

            {/* ── SCALE (slider) ── */}
            <PricingSlider
              name="Scale"
              sub="For brands at volume"
              bestFor="Best for high-volume production"
              basePrice={999}
              annualPrice={ANNUAL_PRICES.scale}
              baseCredits={3000}
              tier="scale"
              annual={annual}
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

          {/* ── guarantee badges ── */}
          <motion.div {...fade(0.25)} className="mt-10 flex flex-wrap justify-center gap-4">
            {[
              { icon: Shield, text: "14-day money-back guarantee" },
              { icon: RefreshCw, text: "Failed renders are free" },
              { icon: Coins, text: "Unused credits roll over" },
            ].map(({ icon: Icon, text }) => (
              <div key={text} className="flex items-center gap-2 rounded-full border border-white/[0.06] bg-white/[0.02] px-4 py-2">
                <Icon className="h-3.5 w-3.5 text-emerald-400" />
                <span className="text-[11px] font-medium text-zinc-400">{text}</span>
              </div>
            ))}
          </motion.div>

          {/* ── social proof near pricing ── */}
          <motion.div {...fade(0.3)} className="mt-8 text-center">
            <p className="text-[11px] text-zinc-600">Trusted by performance teams at</p>
            <div className="mt-3 flex flex-wrap justify-center gap-6">
              {["DTC brands", "Gaming studios", "Agencies (40+ clients)", "E-com aggregators"].map((c) => (
                <span key={c} className="text-[12px] font-medium text-zinc-500">{c}</span>
              ))}
            </div>
          </motion.div>
        </div>
      </section>

      {/* ──────── COMPETITOR COMPARISON ──────── */}
      <Divider />
      <section className="py-28 sm:py-36">
        <div className="mx-auto max-w-[1200px] px-6 lg:px-8">
          <motion.div {...fade()} className="mb-12 text-center">
            <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-amber-400">Compare</p>
            <h2 className="mt-3 text-[clamp(1.8rem,4vw,2.6rem)] font-bold tracking-[-0.03em]" style={{ fontFamily: FD }}>
              {BRAND} vs the rest
            </h2>
            <p className="mx-auto mt-2 max-w-[420px] text-[14px] text-zinc-400">
              Side-by-side with the platforms you're probably evaluating right now.
            </p>
          </motion.div>

          <motion.div {...fade(0.1)} className="overflow-x-auto rounded-2xl border border-white/[0.05]" style={{ background: "rgba(255,255,255,.012)" }}>
            <table className="w-full min-w-[640px] text-[12px]">
              <thead>
                <tr className="border-b border-white/[0.05]">
                  <th className="px-5 py-3.5 text-left text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-600">Feature</th>
                  <th className="px-4 py-3.5 text-center text-[10px] font-semibold uppercase tracking-[0.14em] text-[#667eea]">{BRAND}</th>
                  <th className="px-4 py-3.5 text-center text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-600">Arcads</th>
                  <th className="px-4 py-3.5 text-center text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-600">MakeUGC</th>
                  <th className="px-4 py-3.5 text-center text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-600">Creatify</th>
                </tr>
              </thead>
              <tbody>
                {COMP_ROWS.map(([feat, us, arcads, makeugc, creatify], i) => (
                  <tr key={feat} className={i < COMP_ROWS.length - 1 ? "border-b border-white/[0.03]" : ""}>
                    <td className="px-5 py-3 text-zinc-400">{feat}</td>
                    <td className="px-4 py-3 text-center font-semibold text-emerald-400">{us}</td>
                    <td className="px-4 py-3 text-center text-zinc-600">{arcads}</td>
                    <td className="px-4 py-3 text-center text-zinc-600">{makeugc}</td>
                    <td className="px-4 py-3 text-center text-zinc-600">{creatify}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </motion.div>
        </div>
      </section>

      {/* ──────── ROI CALCULATOR ──────── */}
      <Divider />
      <section className="py-28 sm:py-36">
        <div className="mx-auto max-w-[640px] px-6">
          <motion.div {...fade()} className="mb-10 text-center">
            <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-emerald-400">Savings</p>
            <h2 className="mt-3 text-[clamp(1.8rem,4vw,2.4rem)] font-bold tracking-[-0.03em]" style={{ fontFamily: FD }}>
              How much would you save?
            </h2>
          </motion.div>

          <motion.div {...fade(0.1)} className="rounded-2xl border border-white/[0.05] p-8" style={{ background: "rgba(255,255,255,.012)" }}>
            <label className="block text-[12px] font-medium text-zinc-400 mb-3">
              Current monthly spend on UGC creators / agencies
            </label>
            <div className="flex items-center gap-4">
              <span className="text-[28px] font-bold" style={{ fontFamily: FD }}>${roiSpend.toLocaleString()}</span>
              <span className="text-[12px] text-zinc-500">/ month</span>
            </div>
            <input
              type="range"
              min={1000}
              max={50000}
              step={500}
              value={roiSpend}
              onChange={(e) => setRoiSpend(Number(e.target.value))}
              className="pricing-slider mt-4 w-full"
              style={{ "--fill": `${((roiSpend - 1000) / (50000 - 1000)) * 100}%` } as React.CSSProperties}
            />
            <div className="mt-1 flex justify-between text-[9px] text-zinc-600">
              <span>$1,000</span>
              <span>$50,000</span>
            </div>

            {/* results */}
            <div className="mt-8 grid grid-cols-3 gap-4 border-t border-white/[0.05] pt-6">
              <div className="text-center">
                <p className="text-[10px] text-zinc-500 uppercase tracking-wide">Current cost</p>
                <p className="mt-1 text-[20px] font-bold text-zinc-400" style={{ fontFamily: FD }}>
                  ${roiSpend.toLocaleString()}
                </p>
              </div>
              <div className="text-center">
                <p className="text-[10px] text-zinc-500 uppercase tracking-wide">With {BRAND}</p>
                <p className="mt-1 text-[20px] font-bold text-emerald-400" style={{ fontFamily: FD }}>
                  ${Math.round(roiSpend * 0.12).toLocaleString()}
                </p>
              </div>
              <div className="text-center">
                <p className="text-[10px] text-zinc-500 uppercase tracking-wide">You save</p>
                <p className="mt-1 text-[20px] font-bold" style={{ fontFamily: FD, color: "#667eea" }}>
                  ${Math.round(roiSpend * 0.88).toLocaleString()}/mo
                </p>
              </div>
            </div>
            <p className="mt-4 text-center text-[11px] text-zinc-600">
              Based on avg. {BRAND} cost of $3.75/clip vs $200/clip with human creators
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
      <footer className="border-t border-white/[0.04] py-12">
        <div className="mx-auto max-w-[1200px] px-6 lg:px-8">
          <div className="grid gap-8 sm:grid-cols-4">
            {/* brand col */}
            <div>
              <a href="/" className="flex items-center gap-2 text-[14px] font-semibold" style={{ fontFamily: FD }}>
                <span className="flex h-7 w-7 items-center justify-center rounded-md" style={{ background: "linear-gradient(135deg,#667eea,#764ba2)" }}>
                  <Play className="h-3 w-3 fill-white text-white" />
                </span>
                {BRAND}
              </a>
              <p className="mt-3 text-[11px] leading-[1.7] text-zinc-600">
                AI video ads at scale. From product URL to 50 scroll-stopping creatives in under 10 minutes.
              </p>
              <div className="mt-4 flex gap-3">
                <a href="#" aria-label="Twitter" className="flex h-7 w-7 items-center justify-center rounded-md border border-white/[0.06] text-zinc-600 transition-colors hover:text-white">
                  <Twitter className="h-3 w-3" />
                </a>
                <a href="#" aria-label="YouTube" className="flex h-7 w-7 items-center justify-center rounded-md border border-white/[0.06] text-zinc-600 transition-colors hover:text-white">
                  <Youtube className="h-3 w-3" />
                </a>
              </div>
            </div>

            {/* product */}
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-500">Product</p>
              <div className="mt-3 flex flex-col gap-2 text-[12px] text-zinc-600">
                {["Features", "Pricing", "API Docs", "Changelog"].map((l) => (
                  <a key={l} href="#" className="transition-colors hover:text-zinc-300">{l}</a>
                ))}
              </div>
            </div>

            {/* company */}
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-500">Company</p>
              <div className="mt-3 flex flex-col gap-2 text-[12px] text-zinc-600">
                {["About", "Blog", "Careers", "Contact"].map((l) => (
                  <a key={l} href="#" className="transition-colors hover:text-zinc-300">{l}</a>
                ))}
              </div>
            </div>

            {/* legal + trust */}
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-500">Legal</p>
              <div className="mt-3 flex flex-col gap-2 text-[12px] text-zinc-600">
                {["Privacy Policy", "Terms of Service", "Cookie Policy", "GDPR"].map((l) => (
                  <a key={l} href="#" className="transition-colors hover:text-zinc-300">{l}</a>
                ))}
              </div>
            </div>
          </div>

          <div className="mt-10 flex flex-col items-center justify-between gap-4 border-t border-white/[0.04] pt-6 sm:flex-row">
            <p className="text-[11px] text-zinc-700">&copy; {new Date().getFullYear()} {BRAND}. All rights reserved.</p>
            <div className="flex gap-4 text-[10px] text-zinc-600">
              <span>SOC 2 compliant</span>
              <span>·</span>
              <span>GDPR ready</span>
              <span>·</span>
              <span>99.9% uptime SLA</span>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
