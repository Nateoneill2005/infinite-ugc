/** First-time onboarding — company KB + path picker. */
import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  Sparkles,
  Wand2,
  Film,
  Palette,
  Building2,
  ArrowRight,
  X,
  Loader2,
  Globe,
  ChevronLeft,
  ExternalLink,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { BlurFade } from "@/components/ui/blur-fade";
import { cn } from "@/lib/utils";
import { STUDIO_BUILD_PATH } from "@/lib/studioHandoff";
import {
  keysApi,
  onboarding,
  type CompanyKb,
  type KeysResponse,
  type ProviderKeyStatus,
} from "@/lib/api";

const STORAGE_KEY = "drama_onboarded";

const PATHS = [
  {
    id: "studio",
    icon: Wand2,
    label: "Make a UGC ad",
    desc: "Recommended — yapper-style talking head in ~15s",
    route: STUDIO_BUILD_PATH,
    featured: true,
  },
  {
    id: "drama",
    icon: Sparkles,
    label: "AI Drama",
    desc: "Episodic shorts — hood cartoons, brainrot, series",
    route: "/drama",
  },
  {
    id: "episodes",
    icon: Film,
    label: "Browse My Videos",
    desc: "See example outputs and start from templates",
    route: "/episodes",
  },
  {
    id: "brand",
    icon: Palette,
    label: "My Brand",
    desc: "Set up your company brand kit — no workspace required",
    route: "/brand",
  },
  {
    id: "brands",
    icon: Building2,
    label: "Multiple Brands",
    desc: "Agencies: separate workspaces per client brand",
    route: "/clients",
  },
] as const;

type Step = "keys" | "company" | "analyzing" | "review" | "paths";

const ANALYZE_MESSAGES = [
  "Fetching your website…",
  "Reading product pages…",
  "Building company knowledge…",
  "Extracting brand voice…",
];

const emptyKb = (): CompanyKb => ({});

export function OnboardingModal() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [visible, setVisible] = useState(false);
  const [step, setStep] = useState<Step>("company");
  const [selected, setSelected] = useState<string | null>("studio");
  const [website, setWebsite] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [sells, setSells] = useState("");
  const [customer, setCustomer] = useState("");
  const [kb, setKb] = useState<CompanyKb>(emptyKb());
  const [analyzeMsg, setAnalyzeMsg] = useState(ANALYZE_MESSAGES[0]);
  const [analyzeError, setAnalyzeError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [keysStatus, setKeysStatus] = useState<KeysResponse | null>(null);
  const [keyDrafts, setKeyDrafts] = useState<Record<string, string>>({});
  const [keyBusy, setKeyBusy] = useState<string | null>(null);
  const [keyMsgs, setKeyMsgs] = useState<Record<string, { ok: boolean; text: string }>>({});

  useEffect(() => {
    let cancelled = false;
    async function check() {
      if (pathname === "/settings" || pathname.startsWith("/settings/")) return;
      if (localStorage.getItem(STORAGE_KEY)) return;
      try {
        const st = await onboarding.status();
        if (cancelled || st.completed) return;
        const keys = await keysApi.list();
        if (cancelled) return;
        setKeysStatus(keys);
        setVisible(true);
        // First run: ask for provider keys before anything else, if generation
        // is still blocked. Every other step is unchanged.
        if (Object.values(keys.generation).some((miss) => miss.length > 0)) {
          setStep("keys");
        }
      } catch {
        if (!cancelled) setVisible(true);
      }
    }
    check();
    return () => {
      cancelled = true;
    };
  }, [pathname]);

  useEffect(() => {
    if (step !== "analyzing") return;
    let i = 0;
    const id = window.setInterval(() => {
      i = (i + 1) % ANALYZE_MESSAGES.length;
      setAnalyzeMsg(ANALYZE_MESSAGES[i]);
    }, 2200);
    return () => window.clearInterval(id);
  }, [step]);

  if (!visible) return null;

  function dismiss() {
    localStorage.setItem(STORAGE_KEY, "1");
    setVisible(false);
    onboarding.complete({ skip_kb: true }).catch(() => {});
  }

  async function finish(pathId: string | null) {
    const path = PATHS.find((p) => p.id === pathId);
    setSubmitting(true);
    try {
      await onboarding.complete({
        kb: Object.keys(kb).length ? kb : undefined,
        skip_kb: Object.keys(kb).length === 0,
        selected_path: pathId ?? undefined,
        website: website.trim() || undefined,
      });
      localStorage.setItem(STORAGE_KEY, "1");
      setVisible(false);
      if (path) navigate(path.route);
    } catch {
      localStorage.setItem(STORAGE_KEY, "1");
      setVisible(false);
      if (path) navigate(path.route);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleAnalyze() {
    const url = website.trim();
    if (!url) return;
    setAnalyzeError(null);
    setStep("analyzing");
    try {
      const result = await onboarding.analyzeWebsite({
        url,
        company_name: companyName.trim() || undefined,
        sells: sells.trim() || undefined,
        customer: customer.trim() || undefined,
      });
      setKb(result.kb ?? emptyKb());
      setStep("review");
    } catch (err) {
      setAnalyzeError(
        err instanceof Error ? err.message : "Could not analyze website. Check URL or try again.",
      );
      setStep("company");
    }
  }

  async function refreshKeys() {
    try {
      setKeysStatus(await keysApi.list());
    } catch {
      /* server not reachable */
    }
  }

  async function saveKey(name: string) {
    const value = (keyDrafts[name] ?? "").trim();
    if (!value) return;
    setKeyBusy(name);
    try {
      await keysApi.save(name, value);
      setKeyDrafts((d) => ({ ...d, [name]: "" }));
      setKeyMsgs((m) => ({ ...m, [name]: { ok: true, text: "Saved" } }));
      await refreshKeys();
    } catch (e) {
      setKeyMsgs((m) => ({
        ...m,
        [name]: { ok: false, text: e instanceof Error ? e.message : "Save failed" },
      }));
    } finally {
      setKeyBusy(null);
    }
  }

  async function saveKeysAndContinue() {
    setKeyBusy("__all");
    for (const name of Object.keys(keyDrafts)) {
      const value = (keyDrafts[name] ?? "").trim();
      if (!value) continue;
      try {
        await keysApi.save(name, value);
      } catch {
        /* reported by the per-row Save path if retried */
      }
    }
    setKeyDrafts({});
    await refreshKeys();
    setKeyBusy(null);
    setStep("company");
  }

  function skipToPaths() {
    setKb(emptyKb());
    setStep("paths");
  }

  const stepTitles: Record<Step, { title: string; subtitle: string }> = {
    keys: {
      title: "Add your provider keys",
      subtitle:
        "Paste your own keys. They are saved on this machine and sent only to the provider they belong to.",
    },
    company: {
      title: "Tell us about your company",
      subtitle: "We'll build a knowledge base so Operator and Studio know your brand.",
    },
    analyzing: {
      title: "Analyzing your website",
      subtitle: "This usually takes 10–20 seconds.",
    },
    review: {
      title: "Review your company profile",
      subtitle: "Edit anything before we save it to your brand kit.",
    },
    paths: {
      title: "Welcome to Infinite UGC",
      subtitle: "Most teams start with a quick UGC ad in Studio Build.",
    },
  };

  const { title, subtitle } = stepTitles[step];

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4">
      <div
        className="absolute inset-0 bg-zinc-900/40 backdrop-blur-sm"
        onClick={step === "paths" ? dismiss : undefined}
        aria-hidden
      />
      <BlurFade
        delay={0.05}
        className="relative w-full max-w-xl rounded-2xl border border-zinc-200 bg-white shadow-xl"
      >
        <div role="dialog" aria-modal="true" aria-labelledby="onboard-title">
          <button
            type="button"
            onClick={dismiss}
            className="absolute top-4 right-4 rounded-lg p-1 text-zinc-400 transition hover:bg-zinc-100 hover:text-zinc-700"
            aria-label="Dismiss"
          >
            <X className="h-4 w-4" />
          </button>

          <div className="px-8 pt-8 pb-2 text-center">
            <h2 id="onboard-title" className="text-xl font-semibold tracking-tight text-zinc-900">
              {title}
            </h2>
            <p className="mt-1.5 text-[13px] text-zinc-600">{subtitle}</p>
          </div>

          {step === "keys" && (
            <div className="px-6 py-5">
              <div className="max-h-[46vh] space-y-2.5 overflow-y-auto pr-1">
                {(keysStatus?.generation_keys ?? []).map((name) => {
                  const k = keysStatus?.keys.find((x) => x.name === name);
                  if (!k) return null;
                  const msg = keyMsgs[name];
                  return (
                    <div
                      key={name}
                      className="rounded-lg border border-zinc-200 px-3 py-2.5"
                    >
                      <div className="flex items-baseline justify-between gap-2">
                        <div className="flex items-center gap-1.5 text-[12.5px] font-medium text-zinc-800">
                          <span
                            className={`h-1.5 w-1.5 rounded-full ${
                              k.configured ? "bg-emerald-500" : "bg-zinc-300"
                            }`}
                          />
                          {k.label}
                        </div>
                        <a
                          href={k.docs}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex shrink-0 items-center gap-1 text-[11px] text-[#1e40af] hover:underline"
                        >
                          Get a key <ExternalLink className="h-3 w-3" />
                        </a>
                      </div>
                      <div className="mt-0.5 text-[11px] leading-snug text-zinc-500">
                        {k.used_for}
                      </div>
                      <div className="mt-2 flex items-center gap-2">
                        <Input
                          type="password"
                          autoComplete="off"
                          spellCheck={false}
                          aria-label={`${k.label} API key`}
                          value={keyDrafts[name] ?? ""}
                          onChange={(e) =>
                            setKeyDrafts((d) => ({ ...d, [name]: e.target.value }))
                          }
                          placeholder={k.configured ? `Saved: ${k.masked}` : "Paste key"}
                          className="h-8 flex-1 font-mono text-[12px]"
                        />
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={!keyDrafts[name]?.trim() || keyBusy !== null}
                          onClick={() => saveKey(name)}
                        >
                          Save
                        </Button>
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-x-2 text-[10.5px]">
                        <span
                          className={k.configured ? "text-emerald-700" : "text-zinc-400"}
                        >
                          {k.configured ? "Configured" : "Not set"}
                        </span>
                        {msg && (
                          <span className={msg.ok ? "text-emerald-700" : "text-rose-600"}>
                            {msg.text}
                          </span>
                        )}
                      </div>
                    </div>
                  );
                })}
                <p className="pt-1 text-[11px] leading-relaxed text-zinc-500">
                  Only the keys a generation needs are listed. The full set, with
                  optional providers, lives in Settings and can be changed any time.
                </p>
              </div>
              <div className="mt-4 flex items-center justify-between border-t border-zinc-100 pt-4">
                <button
                  type="button"
                  onClick={dismiss}
                  className="text-[12px] text-zinc-500 transition hover:text-zinc-800"
                >
                  Skip for now
                </button>
                <Button
                  variant="brand"
                  size="lg"
                  className="gap-1.5 rounded-full"
                  disabled={keyBusy !== null}
                  onClick={saveKeysAndContinue}
                >
                  Continue <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          )}

          {step === "company" && (
            <div className="space-y-4 px-6 py-5">
              {analyzeError && (
                <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-[12px] text-rose-700">
                  {analyzeError}
                </div>
              )}
              <div className="space-y-1.5">
                <Label htmlFor="onboard-website" className="text-[12px] text-zinc-700">
                  Company website <span className="text-rose-500">*</span>
                </Label>
                <div className="relative">
                  <Globe className="absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-400" />
                  <Input
                    id="onboard-website"
                    value={website}
                    onChange={(e) => setWebsite(e.target.value)}
                    placeholder="https://yourcompany.com"
                    className="pl-9"
                  />
                </div>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="onboard-name" className="text-[12px] text-zinc-700">
                  Company name <span className="text-zinc-400">(optional)</span>
                </Label>
                <Input
                  id="onboard-name"
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                  placeholder="Acme Co"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="onboard-sells" className="text-[12px] text-zinc-700">
                  What do you sell? <span className="text-zinc-400">(optional)</span>
                </Label>
                <Input
                  id="onboard-sells"
                  value={sells}
                  onChange={(e) => setSells(e.target.value)}
                  placeholder="Organic skincare for sensitive skin"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="onboard-customer" className="text-[12px] text-zinc-700">
                  Who is your customer? <span className="text-zinc-400">(optional)</span>
                </Label>
                <Input
                  id="onboard-customer"
                  value={customer}
                  onChange={(e) => setCustomer(e.target.value)}
                  placeholder="Women 25–40 who care about clean ingredients"
                />
              </div>
              <div className="flex items-center justify-between pt-1">
                <button
                  type="button"
                  onClick={skipToPaths}
                  className="text-[12px] text-zinc-500 transition hover:text-zinc-800"
                >
                  Skip for now
                </button>
                <Button
                  variant="brand"
                  size="lg"
                  onClick={handleAnalyze}
                  disabled={!website.trim()}
                  className="rounded-full gap-1.5"
                >
                  Analyze website
                  <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          )}

          {step === "analyzing" && (
            <div className="flex flex-col items-center gap-4 px-6 py-10">
              <Loader2 className="h-8 w-8 animate-spin text-[#1e40af]" />
              <p className="text-[13px] text-zinc-600">{analyzeMsg}</p>
            </div>
          )}

          {step === "review" && (
            <div className="space-y-3 px-6 py-5 max-h-[50vh] overflow-y-auto">
              <ReviewField
                label="Company name"
                value={kb.company_name ?? ""}
                onChange={(v) => setKb({ ...kb, company_name: v })}
              />
              <ReviewField
                label="Product summary"
                value={kb.product_summary ?? ""}
                onChange={(v) => setKb({ ...kb, product_summary: v })}
                multiline
              />
              <ReviewField
                label="Target audience"
                value={kb.target_audience ?? ""}
                onChange={(v) => setKb({ ...kb, target_audience: v })}
                multiline
              />
              <ReviewField
                label="Tone of voice"
                value={kb.tone_of_voice ?? ""}
                onChange={(v) => setKb({ ...kb, tone_of_voice: v })}
              />
              <ReviewField
                label="Do say"
                value={kb.do_say ?? ""}
                onChange={(v) => setKb({ ...kb, do_say: v })}
                multiline
              />
              <ReviewField
                label="Don't say"
                value={kb.dont_say ?? ""}
                onChange={(v) => setKb({ ...kb, dont_say: v })}
                multiline
              />
              <div className="flex items-center justify-between pt-2">
                <button
                  type="button"
                  onClick={() => setStep("company")}
                  className="flex items-center gap-1 text-[12px] text-zinc-500 transition hover:text-zinc-800"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  Back
                </button>
                <Button
                  variant="brand"
                  size="lg"
                  onClick={() => setStep("paths")}
                  className="rounded-full gap-1.5"
                >
                  Continue
                  <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          )}

          {step === "paths" && (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 px-6 py-5">
                {PATHS.map((p) => {
                  const Icon = p.icon;
                  const isSelected = selected === p.id;
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => setSelected(p.id)}
                      className={cn(
                        "flex flex-col items-start gap-2 rounded-xl border p-4 text-left transition-all",
                        "featured" in p && p.featured && !isSelected && "border-[#1e40af]/30 bg-[#eff6ff]/50",
                        isSelected
                          ? "border-zinc-900 bg-zinc-50 ring-1 ring-zinc-900"
                          : "border-zinc-200 bg-white hover:border-zinc-300 hover:bg-zinc-50",
                      )}
                    >
                      {"featured" in p && p.featured && (
                        <span className="text-[9px] font-bold uppercase tracking-wider text-[#1e40af]">
                          Recommended
                        </span>
                      )}
                      <Icon
                        className={cn("h-5 w-5", isSelected ? "text-zinc-900" : "text-zinc-500")}
                      />
                      <div>
                        <div
                          className={cn(
                            "text-[13px] font-semibold",
                            isSelected ? "text-zinc-900" : "text-zinc-800",
                          )}
                        >
                          {p.label}
                        </div>
                        <div className="mt-0.5 text-[11px] leading-relaxed text-zinc-600">
                          {p.desc}
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>

              <div className="flex items-center justify-between px-6 pb-6">
                <button
                  type="button"
                  onClick={dismiss}
                  className="text-[12px] text-zinc-500 transition hover:text-zinc-800"
                >
                  Skip for now
                </button>
                <Button
                  variant="brand"
                  size="lg"
                  onClick={() => finish(selected)}
                  disabled={!selected || submitting}
                  className="rounded-full gap-1.5"
                >
                  {submitting ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : selected === "studio" ? (
                    "Make my first ad"
                  ) : (
                    "Get started"
                  )}
                  {!submitting && <ArrowRight className="h-3.5 w-3.5" />}
                </Button>
              </div>
            </>
          )}
        </div>
      </BlurFade>
    </div>
  );
}

function ReviewField({
  label,
  value,
  onChange,
  multiline,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  multiline?: boolean;
}) {
  return (
    <div className="space-y-1">
      <Label className="text-[11px] font-medium text-zinc-600">{label}</Label>
      {multiline ? (
        <textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          rows={2}
          className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-[12px] text-zinc-900 placeholder:text-zinc-400 focus:outline-none focus:ring-2 focus:ring-zinc-900/10"
        />
      ) : (
        <Input value={value} onChange={(e) => onChange(e.target.value)} className="text-[12px]" />
      )}
    </div>
  );
}
