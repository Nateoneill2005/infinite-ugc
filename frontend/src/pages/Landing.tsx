import { useState } from "react";
import { motion } from "motion/react";
import {
  Play, Sparkles, Film, Users, BarChart3, Globe, ArrowRight,
  Check, Star, DollarSign, Wand2, Layers,
  MousePointerClick, Rocket, X, Menu,
} from "lucide-react";

/* ── tokens ─────────────────────────────────────────────────── */

const BRAND = "BlazeProps";
const FD = "'Bricolage Grotesque', serif";
const FB = "'DM Sans', sans-serif";

const GRAIN = `url("data:image/svg+xml,%3Csvg viewBox='0 0 256 256' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.35'/%3E%3C/svg%3E")`;

/* ── data ───────────────────────────────────────────────────── */

const BENTO = [
  { icon: Wand2, label: "Script AI", title: "One concept in.\nFull storyboard out.", desc: "Dialogue, camera directions, scene descriptions — generated in seconds.", span: "md:col-span-2", accent: "#667eea" },
  { icon: Film, label: "Video Pipeline", title: "Characters that actually talk.", desc: "Kling 3.0 native audio: lip-sync, emotions, SFX — zero TTS.", span: "", accent: "#10b981" },
  { icon: Users, label: "AI Actors", title: "1,000+ faces.\nYour product in their hands.", desc: "Generate custom clones. They hold, wear, and demo your product.", span: "", accent: "#f59e0b" },
  { icon: Layers, label: "Hook Factory", title: "50 variants per product.", desc: "Test at scale. Let the algorithm pick the winner.", span: "", accent: "#ef4444" },
  { icon: Globe, label: "Localization", title: "30+ languages.\nOne script.", desc: "AI voice cloning preserves tone across every market.", span: "", accent: "#8b5cf6" },
  { icon: BarChart3, label: "Analytics", title: "See what converts.\nKill what doesn't.", desc: "CTR, ROAS, CPA per creative — in real time.", span: "md:col-span-2", accent: "#06b6d4" },
];

const STEPS = [
  { num: "01", title: "Paste your product URL", desc: "We scrape it, extract selling points, and generate angles automatically.", icon: MousePointerClick },
  { num: "02", title: "AI builds your creatives", desc: "Scripts, images, videos, captions, music — all generated in parallel. 50 variants in under 10 minutes.", icon: Sparkles },
  { num: "03", title: "Launch & double down", desc: "Push to Meta, TikTok, YouTube. Track performance live and scale winners.", icon: Rocket },
];

const COMPARE = [
  { f: "Cost per video", us: "$2", them: "$200 – 2,000" },
  { f: "Turnaround", us: "2 min", them: "3 – 5 days" },
  { f: "Hook variants", us: "50+ / product", them: "3 – 5 max" },
  { f: "Languages", us: "30+ auto-dub", them: "1 (reshoot)" },
  { f: "Product demos", us: "AI holds it", them: "Ship to creator" },
  { f: "Consistency", us: "Pixel-perfect", them: "Varies" },
];

const QUOTES = [
  { q: "We replaced our entire creator roster. 50 hook variants for the cost of one creator video.", who: "Sarah K.", role: "Head of Growth, DTC Brand", metric: "3.2× ROAS" },
  { q: "The AI drama episodes got us 2M views in the first week. Nothing else comes close for organic reach.", who: "Marcus T.", role: "Content Lead, Gaming Studio", metric: "2M views / 7d" },
  { q: "From URL to 50 ad variants in 10 minutes. Creative testing velocity went through the roof.", who: "Lisa W.", role: "Performance Marketer", metric: "−45% CPA" },
];

const PLANS = [
  { name: "Starter", price: 49, desc: "For solo creators", features: ["20 AI videos / mo", "5 AI actors", "Auto-captions", "720p export", "Email support"], pop: false },
  { name: "Growth", price: 149, desc: "For performance teams", features: ["100 AI videos / mo", "50 actors + custom clones", "Hook variant generator", "1080p export", "30+ language dubbing", "Performance analytics", "Priority support"], pop: true },
  { name: "Scale", price: 499, desc: "For brands at volume", features: ["Unlimited videos", "All actors + unlimited clones", "Batch gen (50+ at once)", "4K export", "API access", "White-label option", "Dedicated CSM", "Custom model training"], pop: false },
];

/* ── stagger helper ─────────────────────────────────────────── */

const fade = (delay = 0) => ({
  initial: { opacity: 0, y: 24 } as const,
  whileInView: { opacity: 1, y: 0 } as const,
  viewport: { once: true, margin: "-80px" } as const,
  transition: { duration: 0.6, ease: [0.22, 1, 0.36, 1], delay } as const,
});

/* ── component ──────────────────────────────────────────────── */

export default function LandingPage() {
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <div
      className="relative min-h-screen text-white antialiased selection:bg-violet-500/30"
      style={{ fontFamily: FB, background: "#06060a" }}
    >
      {/* grain */}
      <div
        className="pointer-events-none fixed inset-0 z-[60] opacity-[0.035] mix-blend-overlay"
        style={{ backgroundImage: GRAIN, backgroundRepeat: "repeat" }}
      />

      {/* ─── NAV ─── */}
      <nav className="fixed top-0 z-50 w-full" style={{ backdropFilter: "blur(16px) saturate(1.6)", background: "rgba(6,6,10,0.7)" }}>
        <div className="mx-auto flex h-[72px] max-w-[1240px] items-center justify-between px-6">
          <a href="/" className="flex items-center gap-2.5">
            <div className="relative flex h-9 w-9 items-center justify-center rounded-[10px] bg-gradient-to-br from-[#667eea] to-[#764ba2]">
              <Play className="h-4 w-4 fill-white text-white" />
            </div>
            <span className="text-[17px] font-semibold tracking-[-0.02em]" style={{ fontFamily: FD }}>{BRAND}</span>
          </a>

          <div className="hidden items-center gap-10 text-[13px] font-medium tracking-wide text-zinc-400 md:flex">
            {["Features", "How it works", "Pricing"].map((t) => (
              <a key={t} href={`#${t.toLowerCase().replace(/ /g, "-")}`} className="transition-colors hover:text-white">{t}</a>
            ))}
          </div>

          <div className="flex items-center gap-3">
            <a href="/login" className="hidden text-[13px] font-medium text-zinc-400 transition-colors hover:text-white sm:block">Log in</a>
            <a
              href="/login"
              className="rounded-[10px] bg-white px-5 py-2.5 text-[13px] font-semibold text-zinc-950 transition-transform hover:scale-[1.03] active:scale-[0.98]"
            >
              Get started
            </a>
            <button className="p-2 md:hidden" onClick={() => setMenuOpen(!menuOpen)} aria-label="Toggle menu">
              {menuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </div>
        {menuOpen && (
          <div className="border-t border-white/5 px-6 py-5 md:hidden" style={{ background: "rgba(6,6,10,0.95)" }}>
            {["Features", "How it works", "Pricing"].map((t) => (
              <a key={t} href={`#${t.toLowerCase().replace(/ /g, "-")}`} onClick={() => setMenuOpen(false)}
                className="block py-3 text-sm text-zinc-400 transition-colors hover:text-white">{t}</a>
            ))}
          </div>
        )}
      </nav>

      {/* ─── HERO ─── */}
      <section className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden px-6 pt-[72px]">
        {/* ambient blobs */}
        <div className="pointer-events-none absolute inset-0 overflow-hidden">
          <div className="absolute left-1/2 top-[-10%] h-[700px] w-[1100px] -translate-x-1/2 rounded-full opacity-30"
            style={{ background: "radial-gradient(ellipse, #667eea 0%, transparent 70%)", filter: "blur(100px)" }} />
          <div className="absolute right-[-5%] top-[30%] h-[400px] w-[500px] rounded-full opacity-20"
            style={{ background: "radial-gradient(circle, #10b981 0%, transparent 70%)", filter: "blur(90px)" }} />
        </div>

        {/* grid lines */}
        <div className="pointer-events-none absolute inset-0 opacity-[0.04]"
          style={{
            backgroundImage: "linear-gradient(rgba(255,255,255,.15) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.15) 1px, transparent 1px)",
            backgroundSize: "80px 80px",
          }}
        />

        <motion.div {...fade()} className="relative z-10 flex max-w-[820px] flex-col items-center text-center">
          {/* pill */}
          <div className="mb-8 flex items-center gap-2 rounded-full border border-white/[0.08] bg-white/[0.04] px-4 py-2 text-[12px] font-medium uppercase tracking-[0.15em] text-zinc-500">
            <span className="relative flex h-2 w-2"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" /><span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" /></span>
            Now in public beta
          </div>

          <h1
            className="text-[clamp(2.8rem,7vw,5.5rem)] font-extrabold leading-[1.05] tracking-[-0.035em]"
            style={{ fontFamily: FD }}
          >
            <span className="text-white">Create viral ads</span>
            <br />
            <span style={{ background: "linear-gradient(135deg, #667eea 0%, #a78bfa 50%, #764ba2 100%)", WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>
              before your coffee&nbsp;cools
            </span>
          </h1>

          <p className="mt-7 max-w-[540px] text-[17px] leading-[1.7] text-zinc-400">
            Paste a product URL. Get 50 scroll-stopping video ads — scripts, actors, captions, music — in under 10 minutes. No creators. No delays.
          </p>

          <div className="mt-10 flex flex-col items-center gap-4 sm:flex-row">
            <a
              href="/login"
              className="group flex items-center gap-2.5 rounded-[12px] px-8 py-4 text-[15px] font-semibold text-white shadow-[0_0_40px_-8px_rgba(102,126,234,0.5)] transition-all duration-300 hover:scale-[1.04] hover:shadow-[0_0_60px_-8px_rgba(102,126,234,0.6)]"
              style={{ background: "linear-gradient(135deg, #667eea, #764ba2)" }}
            >
              Start creating free
              <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
            </a>
            <button className="flex items-center gap-3 rounded-[12px] border border-white/[0.08] bg-white/[0.03] px-7 py-4 text-[15px] font-medium text-zinc-300 transition-all hover:border-white/[0.15] hover:bg-white/[0.06]">
              <span className="flex h-9 w-9 items-center justify-center rounded-full bg-white/[0.08]"><Play className="h-4 w-4 fill-white" /></span>
              Watch demo
            </button>
          </div>
          <p className="mt-5 text-[12px] tracking-wide text-zinc-600">No credit card · 5 free videos on signup</p>
        </motion.div>

        {/* stat ticker */}
        <motion.div {...fade(0.35)} className="relative z-10 mt-24 flex flex-wrap justify-center gap-x-16 gap-y-6">
          {[
            ["50×", "faster than creators"],
            ["$2", "avg cost / video"],
            ["10M+", "views generated"],
            ["90%", "lower production cost"],
          ].map(([val, lbl]) => (
            <div key={lbl} className="flex items-baseline gap-3">
              <span className="text-[28px] font-bold tracking-tight" style={{ fontFamily: FD, color: "#667eea" }}>{val}</span>
              <span className="text-[13px] text-zinc-500">{lbl}</span>
            </div>
          ))}
        </motion.div>

        {/* platform logos marquee */}
        <motion.div {...fade(0.5)} className="relative z-10 mt-20 w-full max-w-[700px]">
          <p className="mb-4 text-center text-[11px] font-medium uppercase tracking-[0.2em] text-zinc-600">Integrates with</p>
          <div className="flex flex-wrap items-center justify-center gap-3">
            {["TikTok Shop", "Meta Ads", "YouTube", "Instagram", "Shopify", "Amazon", "Google Ads"].map((n) => (
              <span key={n} className="rounded-full border border-white/[0.06] bg-white/[0.02] px-4 py-1.5 text-[12px] font-medium text-zinc-500">{n}</span>
            ))}
          </div>
        </motion.div>
      </section>

      {/* ─── BENTO FEATURES ─── */}
      <section id="features" className="relative py-32 sm:py-40">
        <div className="mx-auto max-w-[1240px] px-6">
          <motion.div {...fade()} className="mb-16 max-w-[520px]">
            <p className="text-[12px] font-semibold uppercase tracking-[0.2em] text-[#667eea]">Capabilities</p>
            <h2 className="mt-3 text-[clamp(2rem,4.5vw,3.2rem)] font-bold leading-[1.1] tracking-[-0.03em]" style={{ fontFamily: FD }}>
              The full creative<br />pipeline. Automated.
            </h2>
          </motion.div>

          <div className="grid gap-4 sm:grid-cols-2 md:grid-cols-3">
            {BENTO.map((b, i) => (
              <motion.div
                key={b.label}
                {...fade(i * 0.07)}
                className={`group relative overflow-hidden rounded-[20px] border border-white/[0.06] p-8 transition-colors duration-500 hover:border-white/[0.12] ${b.span}`}
                style={{ background: "rgba(255,255,255,0.015)" }}
              >
                {/* accent glow */}
                <div
                  className="pointer-events-none absolute -right-20 -top-20 h-40 w-40 rounded-full opacity-0 blur-[80px] transition-opacity duration-700 group-hover:opacity-30"
                  style={{ background: b.accent }}
                />
                <div className="relative z-10">
                  <div
                    className="mb-5 inline-flex h-10 w-10 items-center justify-center rounded-[10px]"
                    style={{ background: `${b.accent}18`, border: `1px solid ${b.accent}25` }}
                  >
                    <b.icon className="h-[18px] w-[18px]" style={{ color: b.accent }} />
                  </div>
                  <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.15em] text-zinc-500">{b.label}</p>
                  <h3 className="text-[20px] font-semibold leading-[1.3] tracking-[-0.01em] text-white whitespace-pre-line" style={{ fontFamily: FD }}>{b.title}</h3>
                  <p className="mt-3 text-[14px] leading-[1.7] text-zinc-400">{b.desc}</p>
                </div>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* ─── HOW IT WORKS ─── */}
      <section id="how-it-works" className="relative py-32 sm:py-40">
        {/* subtle divider gradient */}
        <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/[0.06] to-transparent" />

        <div className="mx-auto max-w-[1240px] px-6">
          <motion.div {...fade()} className="mb-20 text-center">
            <p className="text-[12px] font-semibold uppercase tracking-[0.2em] text-emerald-400">Workflow</p>
            <h2 className="mt-3 text-[clamp(2rem,4.5vw,3.2rem)] font-bold leading-[1.1] tracking-[-0.03em]" style={{ fontFamily: FD }}>
              URL → 50 ads.<br />
              <span className="text-zinc-500">Three steps. Ten minutes.</span>
            </h2>
          </motion.div>

          <div className="grid gap-6 md:grid-cols-3">
            {STEPS.map((s, i) => (
              <motion.div key={s.num} {...fade(i * 0.12)} className="relative">
                {/* connector line */}
                {i < STEPS.length - 1 && (
                  <div className="pointer-events-none absolute right-0 top-12 hidden h-px w-6 bg-gradient-to-r from-white/10 to-transparent md:block" style={{ right: "-12px" }} />
                )}
                <div className="rounded-[20px] border border-white/[0.06] p-8" style={{ background: "rgba(255,255,255,0.015)" }}>
                  <span className="text-[48px] font-extrabold leading-none tracking-tighter text-white/[0.06]" style={{ fontFamily: FD }}>{s.num}</span>
                  <div className="mt-2 mb-3 inline-flex h-10 w-10 items-center justify-center rounded-[10px] bg-white/[0.06]">
                    <s.icon className="h-[18px] w-[18px] text-zinc-300" />
                  </div>
                  <h3 className="text-[18px] font-semibold tracking-[-0.01em]" style={{ fontFamily: FD }}>{s.title}</h3>
                  <p className="mt-2 text-[14px] leading-[1.7] text-zinc-400">{s.desc}</p>
                </div>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* ─── COMPARISON ─── */}
      <section className="relative py-32 sm:py-40">
        <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/[0.06] to-transparent" />
        <div className="mx-auto max-w-[800px] px-6">
          <motion.div {...fade()} className="mb-12 text-center">
            <p className="text-[12px] font-semibold uppercase tracking-[0.2em] text-amber-400">Why switch</p>
            <h2 className="mt-3 text-[clamp(2rem,4.5vw,3rem)] font-bold tracking-[-0.03em]" style={{ fontFamily: FD }}>
              {BRAND} <span className="text-zinc-600">vs real creators</span>
            </h2>
          </motion.div>

          <motion.div {...fade(0.1)} className="overflow-hidden rounded-[20px] border border-white/[0.06]" style={{ background: "rgba(255,255,255,0.015)" }}>
            {/* header */}
            <div className="grid grid-cols-3 border-b border-white/[0.06] px-6 py-4 text-[12px] font-semibold uppercase tracking-[0.12em] text-zinc-500">
              <span />
              <span className="text-center text-[#667eea]">{BRAND}</span>
              <span className="text-center text-zinc-600">Creators</span>
            </div>
            {COMPARE.map((c, i) => (
              <div key={c.f} className={`grid grid-cols-3 items-center px-6 py-4 text-[14px] ${i < COMPARE.length - 1 ? "border-b border-white/[0.04]" : ""}`}>
                <span className="text-zinc-400">{c.f}</span>
                <span className="text-center font-semibold text-emerald-400">{c.us}</span>
                <span className="text-center text-zinc-600">{c.them}</span>
              </div>
            ))}
          </motion.div>
        </div>
      </section>

      {/* ─── TESTIMONIALS ─── */}
      <section className="relative py-32 sm:py-40">
        <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/[0.06] to-transparent" />
        <div className="mx-auto max-w-[1240px] px-6">
          <motion.div {...fade()} className="mb-16 text-center">
            <p className="text-[12px] font-semibold uppercase tracking-[0.2em] text-amber-400">Wall of love</p>
            <h2 className="mt-3 text-[clamp(2rem,4.5vw,3rem)] font-bold tracking-[-0.03em]" style={{ fontFamily: FD }}>
              What our users say
            </h2>
          </motion.div>

          <div className="grid gap-5 sm:grid-cols-3">
            {QUOTES.map((t, i) => (
              <motion.div
                key={t.who}
                {...fade(i * 0.1)}
                className="relative rounded-[20px] border border-white/[0.06] p-8"
                style={{ background: "rgba(255,255,255,0.015)" }}
              >
                <div className="flex gap-0.5 text-amber-400/80">
                  {Array.from({ length: 5 }).map((_, j) => <Star key={j} className="h-3.5 w-3.5 fill-current" />)}
                </div>
                <p className="mt-5 text-[15px] leading-[1.7] text-zinc-300 italic">"{t.q}"</p>
                <div className="mt-6 flex items-center gap-3">
                  <div
                    className="flex h-10 w-10 items-center justify-center rounded-full text-[12px] font-bold text-white"
                    style={{ background: "linear-gradient(135deg, #667eea, #764ba2)" }}
                  >
                    {t.who.split(" ").map((n) => n[0]).join("")}
                  </div>
                  <div>
                    <p className="text-[14px] font-semibold">{t.who}</p>
                    <p className="text-[12px] text-zinc-500">{t.role}</p>
                  </div>
                </div>
                <span className="mt-4 inline-block rounded-full bg-emerald-500/[0.08] px-3 py-1 text-[12px] font-semibold text-emerald-400 ring-1 ring-emerald-500/20">
                  {t.metric}
                </span>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* ─── PRICING ─── */}
      <section id="pricing" className="relative py-32 sm:py-40">
        <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/[0.06] to-transparent" />

        {/* background glow behind popular */}
        <div className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 h-[600px] w-[600px] rounded-full opacity-[0.08]"
          style={{ background: "radial-gradient(circle, #667eea, transparent 70%)", filter: "blur(80px)" }} />

        <div className="relative mx-auto max-w-[1100px] px-6">
          <motion.div {...fade()} className="mb-16 text-center">
            <p className="text-[12px] font-semibold uppercase tracking-[0.2em] text-[#667eea]">Pricing</p>
            <h2 className="mt-3 text-[clamp(2rem,4.5vw,3rem)] font-bold tracking-[-0.03em]" style={{ fontFamily: FD }}>
              Simple. Transparent. No&nbsp;gotchas.
            </h2>
            <p className="mx-auto mt-3 max-w-[400px] text-[15px] text-zinc-400">Start free. Upgrade when you need more. Cancel anytime.</p>
          </motion.div>

          <div className="grid gap-5 sm:grid-cols-3">
            {PLANS.map((p, i) => (
              <motion.div
                key={p.name}
                {...fade(i * 0.1)}
                className={`relative rounded-[20px] border p-8 ${
                  p.pop
                    ? "border-[#667eea]/40 shadow-[0_0_60px_-20px_rgba(102,126,234,0.3)]"
                    : "border-white/[0.06]"
                }`}
                style={{ background: p.pop ? "rgba(102,126,234,0.04)" : "rgba(255,255,255,0.015)" }}
              >
                {p.pop && (
                  <span className="absolute -top-3 left-1/2 -translate-x-1/2 rounded-full px-4 py-1 text-[11px] font-bold uppercase tracking-[0.1em] text-white"
                    style={{ background: "linear-gradient(135deg, #667eea, #764ba2)" }}>
                    Most popular
                  </span>
                )}
                <p className="text-[12px] font-semibold uppercase tracking-[0.12em] text-zinc-500">{p.name}</p>
                <p className="mt-1 text-[13px] text-zinc-500">{p.desc}</p>
                <div className="mt-5 flex items-baseline gap-1">
                  <span className="text-[42px] font-bold tracking-tight" style={{ fontFamily: FD }}>${p.price}</span>
                  <span className="text-[14px] text-zinc-500">/mo</span>
                </div>
                <a
                  href="/login"
                  className={`mt-6 block w-full rounded-[10px] py-3 text-center text-[14px] font-semibold transition-all duration-300 hover:scale-[1.02] ${
                    p.pop
                      ? "text-white shadow-md shadow-violet-500/20"
                      : "border border-white/[0.1] bg-white/[0.04] text-white hover:bg-white/[0.08]"
                  }`}
                  style={p.pop ? { background: "linear-gradient(135deg, #667eea, #764ba2)" } : undefined}
                >
                  {p.price >= 499 ? "Book a demo" : "Start free trial"}
                </a>
                <ul className="mt-6 space-y-3">
                  {p.features.map((f) => (
                    <li key={f} className="flex items-start gap-2.5 text-[13px] text-zinc-400">
                      <Check className="mt-[3px] h-4 w-4 flex-shrink-0 text-emerald-400/70" />
                      {f}
                    </li>
                  ))}
                </ul>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* ─── FINAL CTA ─── */}
      <section className="relative py-32 sm:py-40">
        <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/[0.06] to-transparent" />
        <div className="pointer-events-none absolute inset-0 opacity-20"
          style={{ background: "radial-gradient(ellipse at 50% 100%, #667eea, transparent 60%)", filter: "blur(60px)" }} />
        <motion.div {...fade()} className="relative mx-auto max-w-[600px] px-6 text-center">
          <h2
            className="text-[clamp(2.2rem,5vw,3.5rem)] font-bold leading-[1.1] tracking-[-0.03em]"
            style={{ fontFamily: FD }}
          >
            Your competitors are<br />already using AI ads.
          </h2>
          <p className="mx-auto mt-5 max-w-[420px] text-[16px] leading-[1.7] text-zinc-400">
            Stop paying $200 per UGC video. Start generating 50 variants for less than a coffee.
          </p>
          <a
            href="/login"
            className="group mt-8 inline-flex items-center gap-2.5 rounded-[12px] px-8 py-4 text-[15px] font-semibold text-white shadow-[0_0_50px_-10px_rgba(102,126,234,0.5)] transition-all duration-300 hover:scale-[1.04]"
            style={{ background: "linear-gradient(135deg, #667eea, #764ba2)" }}
          >
            Start creating free
            <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
          </a>
          <p className="mt-4 text-[12px] text-zinc-600">No credit card · Cancel anytime</p>
        </motion.div>
      </section>

      {/* ─── FOOTER ─── */}
      <footer className="border-t border-white/[0.05] py-10">
        <div className="mx-auto flex max-w-[1240px] flex-col items-center justify-between gap-5 px-6 sm:flex-row">
          <div className="flex items-center gap-2">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-[#667eea] to-[#764ba2]">
              <Play className="h-3 w-3 fill-white text-white" />
            </div>
            <span className="text-[14px] font-semibold" style={{ fontFamily: FD }}>{BRAND}</span>
          </div>
          <div className="flex gap-8 text-[12px] text-zinc-600">
            {["Privacy", "Terms", "Support", "Blog"].map((l) => (
              <a key={l} href="#" className="transition-colors hover:text-zinc-400">{l}</a>
            ))}
          </div>
          <p className="text-[12px] text-zinc-700">&copy; {new Date().getFullYear()} {BRAND}</p>
        </div>
      </footer>
    </div>
  );
}
