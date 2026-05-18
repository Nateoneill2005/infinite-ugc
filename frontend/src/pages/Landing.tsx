import { useState, useEffect, useRef } from "react";
import { motion, useInView, useScroll, useTransform } from "motion/react";
import {
  Play, Sparkles, Zap, Film, Users, BarChart3, Globe, ArrowRight,
  Check, Star, TrendingUp, Clock, DollarSign, Layers, Wand2, Video,
  ChevronRight, MousePointerClick, Target, Rocket, Shield, X
} from "lucide-react";

/* ── constants ──────────────────────────────────────────────── */

const BRAND = "BlazeProps";

const STATS = [
  { value: "50x", label: "Faster than real creators" },
  { value: "$2", label: "Average cost per video" },
  { value: "10M+", label: "Views generated" },
  { value: "90%", label: "Lower production cost" },
];

const FEATURES = [
  {
    icon: Wand2,
    title: "AI Script Generator",
    desc: "One-line concept → full storyboard with dialogue, scenes, and camera directions. Powered by GPT-4o.",
    gradient: "from-violet-500 to-purple-600",
  },
  {
    icon: Film,
    title: "AI Video Pipeline",
    desc: "Image-to-video with Kling 3.0 native audio. Characters talk, lip-sync, and emote — no TTS needed.",
    gradient: "from-blue-500 to-cyan-500",
  },
  {
    icon: Users,
    title: "1000+ AI Actors",
    desc: "Realistic avatars that hold your product, wear your clothes, and demo your app. Create your own clone.",
    gradient: "from-emerald-500 to-teal-500",
  },
  {
    icon: Layers,
    title: "50 Hook Variants",
    desc: "Generate 50+ creative variants per product in minutes. Let the algorithm find the winner.",
    gradient: "from-amber-500 to-orange-500",
  },
  {
    icon: Globe,
    title: "30+ Languages",
    desc: "Auto-dub and translate to any language with AI voice cloning. Reach the world from one script.",
    gradient: "from-rose-500 to-pink-500",
  },
  {
    icon: BarChart3,
    title: "Performance Analytics",
    desc: "Track CTR, ROAS, and CPA per creative. Know exactly which hooks convert and kill what doesn't.",
    gradient: "from-indigo-500 to-violet-500",
  },
];

const STEPS = [
  {
    num: "01",
    title: "Paste your product URL",
    desc: "We analyze your product page, extract key selling points, and generate positioning angles automatically.",
    icon: MousePointerClick,
  },
  {
    num: "02",
    title: "AI generates your creatives",
    desc: "Scripts, images, videos, captions, and music — all generated in parallel. 50 variants in under 10 minutes.",
    icon: Sparkles,
  },
  {
    num: "03",
    title: "Launch & optimize",
    desc: "Push directly to Meta, TikTok, and YouTube. Track performance in real-time and double down on winners.",
    icon: Rocket,
  },
];

const COMPARISONS = [
  { feature: "Cost per video", us: "$2", them: "$200-2,000" },
  { feature: "Production time", us: "2 minutes", them: "3-5 days" },
  { feature: "Hook variants", us: "50+ per product", them: "3-5 max" },
  { feature: "Languages", us: "30+ auto-dub", them: "1 (reshoot each)" },
  { feature: "Product demos", us: "AI holds your product", them: "Ship product to creator" },
  { feature: "Consistency", us: "Pixel-perfect every time", them: "Varies by creator" },
];

const TESTIMONIALS = [
  {
    quote: "We replaced our entire UGC creator roster. 50 hook variants for the cost of one creator video.",
    author: "Sarah K.",
    role: "Head of Growth, DTC Brand",
    metric: "3.2x ROAS improvement",
  },
  {
    quote: "The AI drama episodes got us 2M views in the first week. Nothing else comes close for organic reach.",
    author: "Marcus T.",
    role: "Content Lead, Gaming Studio",
    metric: "2M+ views in 7 days",
  },
  {
    quote: "From product URL to 50 ad variants in 10 minutes. Our creative testing velocity went through the roof.",
    author: "Lisa W.",
    role: "Performance Marketer",
    metric: "45% CPA reduction",
  },
];

const PRICING = [
  {
    name: "Starter",
    price: 49,
    period: "/mo",
    desc: "For creators getting started",
    features: [
      "20 AI videos/month",
      "5 AI actors",
      "Auto-captions",
      "720p export",
      "Email support",
    ],
    cta: "Start Free Trial",
    popular: false,
  },
  {
    name: "Growth",
    price: 149,
    period: "/mo",
    desc: "For teams testing many creatives",
    features: [
      "100 AI videos/month",
      "50 AI actors + custom clones",
      "Hook variant generator",
      "1080p export",
      "30+ language dubbing",
      "Performance analytics",
      "Priority support",
    ],
    cta: "Start Free Trial",
    popular: true,
  },
  {
    name: "Scale",
    price: 499,
    period: "/mo",
    desc: "For brands that need volume",
    features: [
      "Unlimited AI videos",
      "All AI actors + unlimited clones",
      "Batch generation (50+ at once)",
      "4K export",
      "API access",
      "White-label option",
      "Dedicated account manager",
      "Custom model training",
    ],
    cta: "Book a Demo",
    popular: false,
  },
];

const LOGOS = [
  "TikTok Shop", "Meta Ads", "YouTube", "Instagram",
  "Shopify", "Amazon", "Google Ads", "Snapchat",
];

/* ── sub-components ─────────────────────────────────────────── */

function AnimatedCounter({ value, suffix = "" }: { value: string; suffix?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true });
  return (
    <span ref={ref} className="tabular-nums">
      {inView ? value : "0"}{suffix}
    </span>
  );
}

function SectionBadge({ children }: { children: React.ReactNode }) {
  return (
    <div className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-4 py-1.5 text-sm text-zinc-400 backdrop-blur-sm">
      {children}
    </div>
  );
}

function GradientButton({
  children,
  size = "lg",
  onClick,
  className = "",
}: {
  children: React.ReactNode;
  size?: "sm" | "lg";
  onClick?: () => void;
  className?: string;
}) {
  const sizeClasses = size === "lg"
    ? "px-8 py-4 text-lg"
    : "px-6 py-3 text-sm";
  return (
    <button
      onClick={onClick}
      className={`group relative inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#667eea] to-[#764ba2] font-semibold text-white shadow-lg shadow-violet-500/25 transition-all duration-300 hover:scale-105 hover:shadow-xl hover:shadow-violet-500/30 ${sizeClasses} ${className}`}
    >
      {children}
      <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
    </button>
  );
}

/* ── main landing page ──────────────────────────────────────── */

export default function LandingPage() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const heroRef = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll();
  const heroOpacity = useTransform(scrollYProgress, [0, 0.15], [1, 0]);
  const heroScale = useTransform(scrollYProgress, [0, 0.15], [1, 0.95]);

  return (
    <div className="min-h-screen bg-zinc-950 text-white antialiased selection:bg-violet-500/30">
      {/* ── NAV ── */}
      <nav className="fixed top-0 z-50 w-full border-b border-white/5 bg-zinc-950/80 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-6">
          <div className="flex items-center gap-2">
            <div className="h-8 w-8 rounded-lg bg-gradient-to-br from-[#667eea] to-[#764ba2] flex items-center justify-center">
              <Play className="h-4 w-4 text-white fill-white" />
            </div>
            <span className="text-lg font-bold tracking-tight">{BRAND}</span>
          </div>

          <div className="hidden md:flex items-center gap-8 text-sm text-zinc-400">
            <a href="#features" className="transition-colors hover:text-white">Features</a>
            <a href="#how-it-works" className="transition-colors hover:text-white">How it works</a>
            <a href="#pricing" className="transition-colors hover:text-white">Pricing</a>
            <a href="#compare" className="transition-colors hover:text-white">Compare</a>
          </div>

          <div className="flex items-center gap-3">
            <a href="/login" className="hidden sm:block text-sm text-zinc-400 transition-colors hover:text-white">
              Log in
            </a>
            <a
              href="/login"
              className="rounded-lg bg-white/10 px-4 py-2 text-sm font-medium transition-all hover:bg-white/20"
            >
              Get Started Free
            </a>
            <button
              className="md:hidden p-2"
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            >
              {mobileMenuOpen ? <X className="h-5 w-5" /> : <ChevronRight className="h-5 w-5" />}
            </button>
          </div>
        </div>

        {mobileMenuOpen && (
          <motion.div
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            className="border-t border-white/5 bg-zinc-950 px-6 py-4 md:hidden"
          >
            <div className="flex flex-col gap-4 text-sm text-zinc-400">
              <a href="#features" onClick={() => setMobileMenuOpen(false)}>Features</a>
              <a href="#how-it-works" onClick={() => setMobileMenuOpen(false)}>How it works</a>
              <a href="#pricing" onClick={() => setMobileMenuOpen(false)}>Pricing</a>
              <a href="#compare" onClick={() => setMobileMenuOpen(false)}>Compare</a>
            </div>
          </motion.div>
        )}
      </nav>

      {/* ── HERO ── */}
      <motion.section
        ref={heroRef}
        style={{ opacity: heroOpacity, scale: heroScale }}
        className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden px-6 pt-16"
      >
        {/* bg effects */}
        <div className="pointer-events-none absolute inset-0">
          <div className="absolute left-1/2 top-0 -translate-x-1/2 h-[600px] w-[900px] rounded-full bg-gradient-to-b from-violet-600/20 via-purple-600/10 to-transparent blur-3xl" />
          <div className="absolute right-0 top-1/3 h-[400px] w-[400px] rounded-full bg-blue-600/10 blur-3xl" />
          <div className="absolute left-0 bottom-1/4 h-[300px] w-[300px] rounded-full bg-emerald-600/10 blur-3xl" />
          {/* grid */}
          <div
            className="absolute inset-0 opacity-[0.03]"
            style={{
              backgroundImage: `linear-gradient(rgba(255,255,255,0.1) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.1) 1px, transparent 1px)`,
              backgroundSize: "60px 60px",
            }}
          />
        </div>

        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
          className="relative z-10 flex max-w-4xl flex-col items-center text-center"
        >
          <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-violet-500/20 bg-violet-500/10 px-4 py-1.5 text-sm text-violet-300">
            <Sparkles className="h-3.5 w-3.5" />
            AI-powered content factory
          </div>

          <h1 className="text-5xl font-bold leading-[1.1] tracking-tight sm:text-6xl lg:text-7xl">
            <span className="bg-gradient-to-r from-white via-white to-zinc-400 bg-clip-text text-transparent">
              Create viral content
            </span>
            <br />
            <span className="bg-gradient-to-r from-[#667eea] via-[#8b5cf6] to-[#764ba2] bg-clip-text text-transparent">
              at the speed of AI
            </span>
          </h1>

          <p className="mt-6 max-w-2xl text-lg leading-relaxed text-zinc-400 sm:text-xl">
            From product URL to 50 high-converting video ads in minutes.
            AI actors, AI scripts, AI editing — no creators, no delays, no excuses.
          </p>

          <div className="mt-10 flex flex-col items-center gap-4 sm:flex-row">
            <GradientButton onClick={() => window.location.href = "/login"}>
              Start Creating Free
            </GradientButton>
            <button className="group flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-6 py-4 text-sm font-medium transition-all hover:border-white/20 hover:bg-white/10">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-white/10">
                <Play className="h-3.5 w-3.5 fill-white" />
              </div>
              Watch Demo
            </button>
          </div>

          <p className="mt-4 text-xs text-zinc-500">No credit card required. 5 free videos on signup.</p>
        </motion.div>

        {/* ── STAT BAR ── */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.4, duration: 0.6 }}
          className="relative z-10 mt-20 grid w-full max-w-4xl grid-cols-2 gap-4 sm:grid-cols-4"
        >
          {STATS.map((s) => (
            <div
              key={s.label}
              className="flex flex-col items-center rounded-2xl border border-white/5 bg-white/[0.02] p-6 backdrop-blur-sm"
            >
              <span className="text-3xl font-bold bg-gradient-to-r from-[#667eea] to-[#764ba2] bg-clip-text text-transparent">
                <AnimatedCounter value={s.value} />
              </span>
              <span className="mt-1 text-sm text-zinc-500">{s.label}</span>
            </div>
          ))}
        </motion.div>

        {/* ── LOGO BAR ── */}
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.8 }}
          className="relative z-10 mt-16 flex flex-col items-center gap-4"
        >
          <p className="text-xs font-medium uppercase tracking-widest text-zinc-600">
            Works with your ad platforms
          </p>
          <div className="flex flex-wrap items-center justify-center gap-6">
            {LOGOS.map((name) => (
              <div
                key={name}
                className="rounded-lg border border-white/5 bg-white/[0.02] px-4 py-2 text-xs font-medium text-zinc-500"
              >
                {name}
              </div>
            ))}
          </div>
        </motion.div>
      </motion.section>

      {/* ── FEATURES ── */}
      <section id="features" className="relative py-32">
        <div className="mx-auto max-w-7xl px-6">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-100px" }}
            className="text-center"
          >
            <SectionBadge>
              <Zap className="h-3.5 w-3.5 text-violet-400" />
              Features
            </SectionBadge>
            <h2 className="mt-4 text-4xl font-bold tracking-tight sm:text-5xl">
              Everything you need to{" "}
              <span className="bg-gradient-to-r from-[#667eea] to-[#764ba2] bg-clip-text text-transparent">
                dominate content
              </span>
            </h2>
            <p className="mx-auto mt-4 max-w-2xl text-lg text-zinc-400">
              One platform replaces your UGC creators, video editors, copywriters, and translators.
            </p>
          </motion.div>

          <div className="mt-16 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((f, i) => (
              <motion.div
                key={f.title}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ delay: i * 0.1 }}
                className="group relative rounded-2xl border border-white/5 bg-white/[0.02] p-8 transition-all duration-300 hover:border-white/10 hover:bg-white/[0.04]"
              >
                <div className={`mb-4 inline-flex rounded-xl bg-gradient-to-br ${f.gradient} p-3`}>
                  <f.icon className="h-6 w-6 text-white" />
                </div>
                <h3 className="text-lg font-semibold">{f.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-400">{f.desc}</p>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* ── HOW IT WORKS ── */}
      <section id="how-it-works" className="relative py-32">
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-transparent via-violet-950/10 to-transparent" />
        <div className="relative mx-auto max-w-5xl px-6">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-100px" }}
            className="text-center"
          >
            <SectionBadge>
              <Target className="h-3.5 w-3.5 text-emerald-400" />
              How it works
            </SectionBadge>
            <h2 className="mt-4 text-4xl font-bold tracking-tight sm:text-5xl">
              Three steps to{" "}
              <span className="bg-gradient-to-r from-emerald-400 to-teal-400 bg-clip-text text-transparent">
                unlimited content
              </span>
            </h2>
          </motion.div>

          <div className="mt-16 space-y-12">
            {STEPS.map((s, i) => (
              <motion.div
                key={s.num}
                initial={{ opacity: 0, x: i % 2 === 0 ? -30 : 30 }}
                whileInView={{ opacity: 1, x: 0 }}
                viewport={{ once: true }}
                transition={{ delay: 0.1 }}
                className="flex items-start gap-8"
              >
                <div className="flex-shrink-0 flex h-16 w-16 items-center justify-center rounded-2xl border border-white/10 bg-white/5 text-2xl font-bold text-violet-400">
                  {s.num}
                </div>
                <div>
                  <h3 className="text-xl font-semibold">{s.title}</h3>
                  <p className="mt-2 max-w-lg text-zinc-400">{s.desc}</p>
                </div>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* ── COMPARISON TABLE ── */}
      <section id="compare" className="relative py-32">
        <div className="mx-auto max-w-4xl px-6">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-100px" }}
            className="text-center"
          >
            <SectionBadge>
              <TrendingUp className="h-3.5 w-3.5 text-amber-400" />
              Why switch
            </SectionBadge>
            <h2 className="mt-4 text-4xl font-bold tracking-tight sm:text-5xl">
              {BRAND} vs{" "}
              <span className="text-zinc-500">traditional UGC</span>
            </h2>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            className="mt-12 overflow-hidden rounded-2xl border border-white/10"
          >
            <table className="w-full">
              <thead>
                <tr className="border-b border-white/10 bg-white/[0.03]">
                  <th className="px-6 py-4 text-left text-sm font-medium text-zinc-400">Feature</th>
                  <th className="px-6 py-4 text-center text-sm font-semibold text-violet-400">{BRAND}</th>
                  <th className="px-6 py-4 text-center text-sm font-medium text-zinc-500">Real Creators</th>
                </tr>
              </thead>
              <tbody>
                {COMPARISONS.map((c, i) => (
                  <tr key={c.feature} className={`border-b border-white/5 ${i % 2 === 0 ? "bg-white/[0.01]" : ""}`}>
                    <td className="px-6 py-4 text-sm text-zinc-300">{c.feature}</td>
                    <td className="px-6 py-4 text-center text-sm font-semibold text-emerald-400">{c.us}</td>
                    <td className="px-6 py-4 text-center text-sm text-zinc-500">{c.them}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </motion.div>
        </div>
      </section>

      {/* ── TESTIMONIALS ── */}
      <section className="relative py-32">
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-transparent via-violet-950/10 to-transparent" />
        <div className="relative mx-auto max-w-7xl px-6">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-100px" }}
            className="text-center"
          >
            <SectionBadge>
              <Star className="h-3.5 w-3.5 text-amber-400" />
              Testimonials
            </SectionBadge>
            <h2 className="mt-4 text-4xl font-bold tracking-tight sm:text-5xl">
              Loved by{" "}
              <span className="bg-gradient-to-r from-amber-400 to-orange-400 bg-clip-text text-transparent">
                performance marketers
              </span>
            </h2>
          </motion.div>

          <div className="mt-12 grid gap-6 sm:grid-cols-3">
            {TESTIMONIALS.map((t, i) => (
              <motion.div
                key={t.author}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ delay: i * 0.1 }}
                className="rounded-2xl border border-white/5 bg-white/[0.02] p-8"
              >
                <div className="flex gap-1 text-amber-400">
                  {[...Array(5)].map((_, j) => (
                    <Star key={j} className="h-4 w-4 fill-current" />
                  ))}
                </div>
                <p className="mt-4 text-sm leading-relaxed text-zinc-300">"{t.quote}"</p>
                <div className="mt-6 flex items-center gap-3">
                  <div className="h-10 w-10 rounded-full bg-gradient-to-br from-violet-500 to-purple-600 flex items-center justify-center text-xs font-bold">
                    {t.author.split(" ").map(n => n[0]).join("")}
                  </div>
                  <div>
                    <p className="text-sm font-medium">{t.author}</p>
                    <p className="text-xs text-zinc-500">{t.role}</p>
                  </div>
                </div>
                <div className="mt-4 rounded-lg bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-400 inline-block">
                  {t.metric}
                </div>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* ── PRICING ── */}
      <section id="pricing" className="relative py-32">
        <div className="mx-auto max-w-6xl px-6">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-100px" }}
            className="text-center"
          >
            <SectionBadge>
              <DollarSign className="h-3.5 w-3.5 text-emerald-400" />
              Pricing
            </SectionBadge>
            <h2 className="mt-4 text-4xl font-bold tracking-tight sm:text-5xl">
              Simple,{" "}
              <span className="bg-gradient-to-r from-emerald-400 to-teal-400 bg-clip-text text-transparent">
                transparent
              </span>{" "}
              pricing
            </h2>
            <p className="mx-auto mt-4 max-w-xl text-zinc-400">
              Start free, upgrade when you need more. Cancel anytime.
            </p>
          </motion.div>

          <div className="mt-12 grid gap-6 sm:grid-cols-3">
            {PRICING.map((p, i) => (
              <motion.div
                key={p.name}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ delay: i * 0.1 }}
                className={`relative rounded-2xl border p-8 ${
                  p.popular
                    ? "border-violet-500/50 bg-gradient-to-b from-violet-500/10 to-transparent shadow-lg shadow-violet-500/10"
                    : "border-white/5 bg-white/[0.02]"
                }`}
              >
                {p.popular && (
                  <div className="absolute -top-3 left-1/2 -translate-x-1/2 rounded-full bg-gradient-to-r from-[#667eea] to-[#764ba2] px-4 py-1 text-xs font-semibold">
                    Most Popular
                  </div>
                )}
                <h3 className="text-lg font-semibold">{p.name}</h3>
                <p className="mt-1 text-sm text-zinc-500">{p.desc}</p>
                <div className="mt-6">
                  <span className="text-4xl font-bold">${p.price}</span>
                  <span className="text-zinc-500">{p.period}</span>
                </div>
                <button
                  onClick={() => window.location.href = "/login"}
                  className={`mt-6 w-full rounded-xl py-3 text-sm font-semibold transition-all duration-300 hover:scale-[1.02] ${
                    p.popular
                      ? "bg-gradient-to-r from-[#667eea] to-[#764ba2] text-white shadow-md shadow-violet-500/25"
                      : "border border-white/10 bg-white/5 text-white hover:bg-white/10"
                  }`}
                >
                  {p.cta}
                </button>
                <ul className="mt-6 space-y-3">
                  {p.features.map((f) => (
                    <li key={f} className="flex items-start gap-2 text-sm text-zinc-400">
                      <Check className="mt-0.5 h-4 w-4 flex-shrink-0 text-emerald-400" />
                      {f}
                    </li>
                  ))}
                </ul>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* ── FINAL CTA ── */}
      <section className="relative py-32">
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-violet-950/20 to-transparent" />
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          className="relative mx-auto max-w-3xl px-6 text-center"
        >
          <h2 className="text-4xl font-bold tracking-tight sm:text-5xl">
            Ready to{" "}
            <span className="bg-gradient-to-r from-[#667eea] to-[#764ba2] bg-clip-text text-transparent">
              10x your content output
            </span>
            ?
          </h2>
          <p className="mx-auto mt-4 max-w-xl text-lg text-zinc-400">
            Join thousands of marketers using AI to create winning ads faster than ever.
          </p>
          <div className="mt-8">
            <GradientButton onClick={() => window.location.href = "/login"} size="lg">
              Start Creating Free
            </GradientButton>
          </div>
          <p className="mt-4 text-sm text-zinc-500">
            No credit card required · 5 free videos · Cancel anytime
          </p>
        </motion.div>
      </section>

      {/* ── FOOTER ── */}
      <footer className="border-t border-white/5 py-12">
        <div className="mx-auto max-w-7xl px-6">
          <div className="flex flex-col items-center justify-between gap-6 sm:flex-row">
            <div className="flex items-center gap-2">
              <div className="h-8 w-8 rounded-lg bg-gradient-to-br from-[#667eea] to-[#764ba2] flex items-center justify-center">
                <Play className="h-4 w-4 text-white fill-white" />
              </div>
              <span className="font-semibold">{BRAND}</span>
            </div>
            <div className="flex gap-8 text-sm text-zinc-500">
              <a href="#" className="transition-colors hover:text-zinc-300">Privacy</a>
              <a href="#" className="transition-colors hover:text-zinc-300">Terms</a>
              <a href="#" className="transition-colors hover:text-zinc-300">Support</a>
              <a href="#" className="transition-colors hover:text-zinc-300">Blog</a>
            </div>
            <p className="text-sm text-zinc-600">
              &copy; {new Date().getFullYear()} {BRAND}. All rights reserved.
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}
