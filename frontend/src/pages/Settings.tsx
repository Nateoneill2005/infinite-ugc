import { useEffect, useState } from "react";
import {
  Save,
  Check,
  Key,
  Sliders,
  Settings as SettingsIcon,
  Gift,
  Share2,
  Copy,
  ExternalLink,
  Upload,
  X,
  DollarSign,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  settings as api,
  system,
  billing,
  growth,
  legalApi,
  type BillingUsage,
  type ReferralInfo,
  type SocialRefundSubmission,
  type LegalConfig,
  type PlanDef,
  type PolicyConsentPayload,
  type UserCostsSummary,
  type CostItem,
} from "@/lib/api";
import { Button, Card, SectionHeader, toast } from "@/components/ui";

interface SelectField {
  key: string;
  label: string;
  description?: string;
  options: readonly string[];
}
interface TextField {
  key: string;
  label: string;
  description?: string;
  placeholder?: string;
}
type Field = SelectField | TextField;

const AUTONOMY_LABELS: Record<string, string> = {
  manual: "Manual — workflows/studio require explicit auto-generate",
  hitl: "Guided — score/render/publish checkpoints; opt-in auto-generate",
  autonomous: "Autopilot — auto-generate and optional auto-publish when score passes",
};

const AUTONOMY: Field[] = [
  {
    key: "autonomy_mode",
    label: "Production Autonomy",
    description:
      "Workflows, studio build, episode pipeline, and publish queue — operator stays fully autonomous",
    options: ["manual", "hitl", "autonomous"],
  },
  {
    key: "auto_publish",
    label: "Auto Publish",
    description: "Autopilot only: after render + score pass, auto-approve for publish",
    options: ["0", "1"],
  },
  {
    key: "hitl_checkpoints",
    label: "HITL Checkpoints (JSON)",
    description: 'Guided mode gates, e.g. ["render","publish"]',
    placeholder: '["render","publish"]',
  },
];

const PIPELINE: Field[] = [
  {
    key: "video_mode",
    label: "Pipeline Mode",
    description: "How videos are constructed end-to-end",
    options: ["lipsync", "hybrid", "montage", "flashloop", "comic_grid"],
  },
  {
    key: "tts_provider",
    label: "TTS Provider",
    description: "Used for voiceover narration",
    options: ["elevenlabs", "fish_audio"],
  },
  {
    key: "music_volume",
    label: "Music Volume",
    description: "Background music level (0–1)",
    placeholder: "0.20",
  },
  {
    key: "variants_per_clip",
    label: "Variants per Clip",
    description: "A/B variants generated per scene",
    placeholder: "1",
  },
  {
    key: "daily_cost_cap_usd",
    label: "Daily Cost Cap ($)",
    description: "Pipeline halts if exceeded",
    placeholder: "10.00",
  },
  {
    key: "burn_subtitles",
    label: "Burn Subtitles",
    description: "Hardcode word-by-word captions",
    options: ["1", "0"],
  },
  {
    key: "platforms",
    label: "Export Platforms",
    description: "Comma-separated list",
    placeholder: "tiktok,reels,shorts",
  },
  {
    key: "virality_min_score",
    label: "Min Virality Score",
    description: "LLM pre-score threshold before render (HITL mode). Post-render Higgsfield QA uses pipeline settings.",
    placeholder: "0",
  },
];

export default function SettingsPage() {
  const [values, setValues] = useState<Record<string, string>>({});
  const [env, setEnv] = useState<Record<string, boolean>>({});
  const [plans, setPlans] = useState<Record<string, PlanDef>>({});
  const [usage, setUsage] = useState<BillingUsage | null>(null);
  const [costSummary, setCostSummary] = useState<UserCostsSummary | null>(null);
  const [legal, setLegal] = useState<LegalConfig | null>(null);
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [acceptPrivacy, setAcceptPrivacy] = useState(false);
  const [acceptNoRefund, setAcceptNoRefund] = useState(false);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [checkoutBusy, setCheckoutBusy] = useState<string | null>(null);
  const [referral, setReferral] = useState<ReferralInfo | null>(null);
  const [socialRefunds, setSocialRefunds] = useState<SocialRefundSubmission[]>([]);
  const [socialForm, setSocialForm] = useState({
    platform: "tiktok" as "instagram" | "tiktok",
    post_url: "",
    claimed_views: "",
    screenshot_url: "",
    promotes_infinite_ugc: false,
    promotion_notes: "",
  });
  const [screenshotFile, setScreenshotFile] = useState<File | null>(null);
  const [screenshotPreview, setScreenshotPreview] = useState<string | null>(null);
  const [growthBusy, setGrowthBusy] = useState(false);

  useEffect(() => {
    api.get().then(setValues).catch(() => {});
    system.env().then(setEnv).catch(() => {});
    billing.plans().then(setPlans).catch(() => {});
    billing.usage().then(setUsage).catch(() => {});
    system.myCosts().then(setCostSummary).catch(() => {});
    legalApi.config().then(setLegal).catch(() => {});
    growth.referral().then(setReferral).catch(() => {});
    growth.mySocialRefunds().then(setSocialRefunds).catch(() => {});
  }, []);

  const legalConfig: LegalConfig = legal ?? {
    terms_url: "/terms",
    privacy_url: "/privacy",
    refund_url: "/refund-policy",
    terms_version: "2026-05-22",
    privacy_version: "2026-05-22",
    refund_version: "2026-05-22",
    require_no_refund_ack_signup: false,
    require_no_refund_ack_checkout: true,
  };

  const paidPlans = Object.entries(plans).filter(
    ([key]) => !["free", "vip", "enterprise", "disabled"].includes(key),
  );
  const isVip = usage?.plan === "vip" || usage?.has_free_access;

  async function handleSave(patch?: Record<string, string>) {
    setBusy(true);
    try {
      const payload = patch ?? values;
      const res = await api.update(payload);
      if (res.settings) setValues(res.settings);
      setSaved(true);
      toast({ title: "Settings saved", tone: "emerald" });
      setTimeout(() => setSaved(false), 2000);
    } catch (e) {
      toast({
        title: "Save failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  async function copyReferralLink() {
    if (!referral?.link) return;
    try {
      await navigator.clipboard.writeText(referral.link);
      toast({ title: "Referral link copied", tone: "emerald" });
    } catch {
      toast({ title: "Could not copy link", tone: "rose" });
    }
  }

  function handleScreenshotPick(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const ok = ["image/jpeg", "image/png", "image/webp"].includes(file.type);
    if (!ok || file.size > 5 * 1024 * 1024) {
      toast({
        title: "Invalid image",
        description: "Use JPEG, PNG, or WebP under 5MB",
        tone: "rose",
      });
      e.target.value = "";
      return;
    }
    if (screenshotPreview?.startsWith("blob:")) URL.revokeObjectURL(screenshotPreview);
    setScreenshotFile(file);
    setScreenshotPreview(URL.createObjectURL(file));
    setSocialForm((f) => ({ ...f, screenshot_url: "" }));
  }

  function clearScreenshot() {
    if (screenshotPreview?.startsWith("blob:")) URL.revokeObjectURL(screenshotPreview);
    setScreenshotFile(null);
    setScreenshotPreview(null);
  }

  async function handleSocialRefundSubmit(e: React.FormEvent) {
    e.preventDefault();
    const views = parseInt(socialForm.claimed_views, 10);
    if (!socialForm.post_url.trim() || !views) {
      toast({ title: "Post URL and view count required", tone: "rose" });
      return;
    }
    if (!socialForm.promotes_infinite_ugc) {
      toast({
        title: "Confirmation required",
        description: "Your post must promote Infinite UGC (infiniteugc.io / @infiniteugc).",
        tone: "rose",
      });
      return;
    }
    setGrowthBusy(true);
    try {
      await growth.submitSocialRefund({
        platform: socialForm.platform,
        post_url: socialForm.post_url.trim(),
        claimed_views: views,
        promotes_infinite_ugc: true,
        promotion_notes: socialForm.promotion_notes.trim() || undefined,
        screenshot_url: socialForm.screenshot_url.trim() || undefined,
        screenshot_file: screenshotFile ?? undefined,
      });
      const list = await growth.mySocialRefunds();
      setSocialRefunds(list);
      clearScreenshot();
      setSocialForm((f) => ({
        ...f,
        post_url: "",
        claimed_views: "",
        screenshot_url: "",
        promotes_infinite_ugc: false,
        promotion_notes: "",
      }));
      toast({ title: "Submission received — we'll review it", tone: "emerald" });
    } catch (err) {
      toast({
        title: "Submission failed",
        description: err instanceof Error ? err.message : "",
        tone: "rose",
      });
    } finally {
      setGrowthBusy(false);
    }
  }

  async function handleCheckout(plan: string) {
    if (!acceptTerms || !acceptPrivacy || !acceptNoRefund) {
      toast({
        title: "Consent required",
        description: "Accept Terms, Privacy, and no-refund acknowledgment before checkout.",
        tone: "rose",
      });
      return;
    }
    const consent: PolicyConsentPayload = {
      accepted_tos: acceptTerms,
      accepted_privacy: acceptPrivacy,
      accepted_no_refund: acceptNoRefund,
      tos_version: legalConfig.terms_version,
      privacy_version: legalConfig.privacy_version,
      refund_version: legalConfig.refund_version,
    };
    setCheckoutBusy(plan);
    try {
      const { url } = await billing.checkout(plan, consent);
      window.location.href = url;
    } catch (e) {
      toast({
        title: "Checkout failed",
        description: e instanceof Error ? e.message : "Unable to start checkout",
        tone: "rose",
      });
    } finally {
      setCheckoutBusy(null);
    }
  }

  return (
    <div className="px-6 py-6 max-w-3xl mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div className="flex items-start gap-3">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-zinc-100 to-zinc-50 ring-1 ring-zinc-200 text-[#1e40af] mt-0.5">
          <SettingsIcon className="h-4 w-4" />
        </div>
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">Settings</h1>
          <p className="text-[13px] text-zinc-500 mt-0.5">Configure your pipeline and API connections</p>
        </div>
      </div>
      </BlurFade>

      {/* API Keys */}
      <Card className="p-5">
        <SectionHeader
          title={
            <span className="inline-flex items-center gap-2">
              <Key className="h-3.5 w-3.5 text-zinc-500" /> API Keys
            </span>
          }
          description="Detected from environment variables"
        />
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {Object.entries(env).map(([key, ok]) => (
            <div
              key={key}
              className={`flex items-center gap-2 px-3 py-2 rounded-lg ring-1 ring-inset transition ${
                ok
                  ? "bg-emerald-500/[0.04] ring-emerald-500/15 text-emerald-300"
                  : "bg-rose-500/[0.04] ring-rose-500/15 text-rose-300"
              }`}
            >
              <span
                className={`relative flex h-2 w-2 ${ok ? "" : "opacity-50"}`}
              >
                {ok && (
                  <span className="absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75 animate-pulse-ring" />
                )}
                <span
                  className={`relative inline-flex rounded-full h-2 w-2 ${
                    ok ? "bg-emerald-400" : "bg-rose-400"
                  }`}
                />
              </span>
              <span className="text-[12px] font-mono uppercase tracking-tight flex-1">
                {key}
              </span>
              <span className="text-[10.5px] font-medium">
                {ok ? "OK" : "MISSING"}
              </span>
            </div>
          ))}
        </div>
      </Card>

      {/* Refer a friend */}
      <Card className="p-5">
        <SectionHeader
          title={
            <span className="inline-flex items-center gap-2">
              <Gift className="h-3.5 w-3.5 text-zinc-500" /> Refer a friend
            </span>
          }
          description="Share your link. Friends get a small signup bonus; when they subscribe to a paid plan, you both earn bonus credits."
        />
        {referral ? (
          <div className="space-y-3">
            <div className="rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2.5 text-[12px] text-zinc-700 break-all">
              {referral.link}
            </div>
            <div className="flex flex-wrap gap-2">
              <Button variant="primary" icon={<Copy className="h-3.5 w-3.5" />} onClick={copyReferralLink}>
                Copy link
              </Button>
              <span className="text-[11px] text-zinc-500 self-center">
                Code: <span className="font-mono text-zinc-700">{referral.code}</span>
                {" · "}
                {referral.signup_bonus_credits ?? 5} cr on signup for them ·{" "}
                {referral.bonus_credits} cr each when they subscribe
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center">
              <div className="rounded-lg bg-zinc-50 ring-1 ring-zinc-200 py-2">
                <div className="text-lg font-semibold text-zinc-900">{referral.friends_joined}</div>
                <div className="text-[10px] text-zinc-500 uppercase tracking-wide">Joined</div>
              </div>
              <div className="rounded-lg bg-zinc-50 ring-1 ring-zinc-200 py-2">
                <div className="text-lg font-semibold text-amber-700">{referral.pending}</div>
                <div className="text-[10px] text-zinc-500 uppercase tracking-wide">Awaiting signup</div>
              </div>
              <div className="rounded-lg bg-zinc-50 ring-1 ring-zinc-200 py-2">
                <div className="text-lg font-semibold text-zinc-900">
                  {referral.pending_paid ?? referral.qualified ?? 0}
                </div>
                <div className="text-[10px] text-zinc-500 uppercase tracking-wide">Awaiting paid</div>
              </div>
              <div className="rounded-lg bg-zinc-50 ring-1 ring-zinc-200 py-2">
                <div className="text-lg font-semibold text-emerald-700">{referral.rewards_earned}</div>
                <div className="text-[10px] text-zinc-500 uppercase tracking-wide">Paid referrals</div>
              </div>
            </div>
            {(referral.credits_earned ?? 0) > 0 && (
              <p className="text-[11px] text-zinc-600">
                Credits earned from referrals:{" "}
                <span className="font-semibold text-zinc-900">{referral.credits_earned}</span>
              </p>
            )}
          </div>
        ) : (
          <p className="text-[12px] text-zinc-500">Loading referral info…</p>
        )}
      </Card>

      {/* Post & Get Refunded */}
      <Card className="p-5">
        <SectionHeader
          title={
            <span className="inline-flex items-center gap-2">
              <Share2 className="h-3.5 w-3.5 text-zinc-500" /> Post about us
            </span>
          }
          description="Post on Instagram Reels or TikTok that features or promotes Infinite UGC — mention @infiniteugc, link infiniteugc.io, or show the product in use. Generic ads for other brands do not qualify. 50k+ real views → 50% of your plan bill in credits; 100k+ → 100%."
        />
        <form className="space-y-3" onSubmit={handleSocialRefundSubmit}>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-[11px] text-zinc-500">Platform</label>
              <select
                className="input mt-1"
                value={socialForm.platform}
                onChange={(e) =>
                  setSocialForm((f) => ({
                    ...f,
                    platform: e.target.value as "instagram" | "tiktok",
                  }))
                }
              >
                <option value="tiktok">TikTok</option>
                <option value="instagram">Instagram Reels</option>
              </select>
            </div>
            <div>
              <label className="text-[11px] text-zinc-500">Claimed views</label>
              <input
                className="input mt-1"
                type="number"
                min={50000}
                placeholder="50000"
                value={socialForm.claimed_views}
                onChange={(e) => setSocialForm((f) => ({ ...f, claimed_views: e.target.value }))}
              />
            </div>
          </div>
          <div>
            <label className="text-[11px] text-zinc-500">Post URL</label>
            <input
              className="input mt-1"
              placeholder="https://tiktok.com/@you/video/..."
              value={socialForm.post_url}
              onChange={(e) => setSocialForm((f) => ({ ...f, post_url: e.target.value }))}
            />
          </div>
          <div>
            <label className="text-[11px] text-zinc-500">Analytics screenshot (optional)</label>
            <p className="text-[10px] text-zinc-400 mt-0.5">JPEG, PNG, or WebP — max 5MB</p>
            {screenshotPreview ? (
              <div className="mt-2 relative inline-block">
                <img
                  src={screenshotPreview}
                  alt="Screenshot preview"
                  className="max-h-36 rounded-lg border border-zinc-200 object-contain"
                />
                <button
                  type="button"
                  onClick={clearScreenshot}
                  className="absolute -top-2 -right-2 rounded-full bg-zinc-900 text-white p-1 shadow"
                  aria-label="Remove screenshot"
                >
                  <X className="h-3 w-3" />
                </button>
              </div>
            ) : (
              <label className="mt-2 flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-zinc-300 bg-zinc-50 px-4 py-6 text-[12px] text-zinc-600 hover:bg-zinc-100 transition">
                <Upload className="h-4 w-4" />
                Upload screenshot
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  className="sr-only"
                  onChange={handleScreenshotPick}
                />
              </label>
            )}
            <details className="mt-2">
              <summary className="text-[10px] text-zinc-500 cursor-pointer hover:text-zinc-700">
                Or paste image URL
              </summary>
              <input
                className="input mt-1"
                placeholder="https://..."
                value={socialForm.screenshot_url}
                onChange={(e) => {
                  clearScreenshot();
                  setSocialForm((f) => ({ ...f, screenshot_url: e.target.value }));
                }}
              />
            </details>
          </div>
          <label className="flex items-start gap-2 rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2.5 text-[12px] text-zinc-700">
            <input
              type="checkbox"
              checked={socialForm.promotes_infinite_ugc}
              onChange={(e) =>
                setSocialForm((f) => ({ ...f, promotes_infinite_ugc: e.target.checked }))
              }
              className="mt-0.5 h-3.5 w-3.5 rounded border-white/30"
            />
            <span>
              I confirm this post promotes <strong>Infinite UGC</strong> (infiniteugc.io or
              @infiniteugc) — not a generic product-only ad for another brand.
            </span>
          </label>
          <div>
            <label className="text-[11px] text-zinc-500">How does the post promote us? (optional)</label>
            <input
              className="input mt-1"
              placeholder="e.g. CTA to infiniteugc.io, @infiniteugc tag, demo of the tool"
              value={socialForm.promotion_notes}
              onChange={(e) => setSocialForm((f) => ({ ...f, promotion_notes: e.target.value }))}
            />
          </div>
          <Button type="submit" variant="primary" loading={growthBusy}>
            Submit for review
          </Button>
        </form>
        {socialRefunds.length > 0 && (
          <div className="mt-4 border-t border-zinc-200 pt-4 space-y-2">
            <p className="text-[11px] font-medium text-zinc-600 uppercase tracking-wide">Your submissions</p>
            {socialRefunds.map((s) => (
              <div
                key={s.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-zinc-50 ring-1 ring-zinc-200 px-3 py-2 text-[12px]"
              >
                <span className="text-zinc-700 capitalize">{s.platform}</span>
                <a
                  href={s.post_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-[#1e40af] inline-flex items-center gap-1 hover:underline"
                >
                  View <ExternalLink className="h-3 w-3" />
                </a>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-medium ${
                    s.status === "paid"
                      ? "bg-emerald-500/15 text-emerald-700"
                      : s.status === "rejected"
                        ? "bg-rose-500/15 text-rose-600"
                        : "bg-amber-500/15 text-amber-700"
                  }`}
                >
                  {s.status}
                  {s.refund_credits_granted > 0 ? ` · ${s.refund_credits_granted} cr` : ""}
                </span>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Usage & spend */}
      <div id="usage" className="scroll-mt-20">
      <Card className="p-5">
        <SectionHeader
          title={
            <span className="inline-flex items-center gap-2">
              <DollarSign className="h-3.5 w-3.5 text-zinc-500" /> Usage &amp; spend
            </span>
          }
          description="AI generation costs attributed to your account"
        />
        {costSummary ? (
          <div className="space-y-4">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2.5">
                <div className="text-[10px] uppercase tracking-wide text-zinc-500">This period</div>
                <div className="tnum text-lg font-semibold text-zinc-900">
                  ${(costSummary.month_usd ?? 0).toFixed(2)}
                </div>
              </div>
              <div className="rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2.5">
                <div className="text-[10px] uppercase tracking-wide text-zinc-500">Lifetime</div>
                <div className="tnum text-lg font-semibold text-zinc-900">
                  ${costSummary.total_usd.toFixed(2)}
                </div>
              </div>
              <div className="rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2.5">
                <div className="text-[10px] uppercase tracking-wide text-zinc-500">Plan limit</div>
                <div className="tnum text-lg font-semibold text-zinc-900">
                  {costSummary.limit === -1
                    ? "Unlimited"
                    : `$${Number(costSummary.limit ?? 0).toFixed(2)}`}
                </div>
              </div>
              <div className="rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2.5">
                <div className="text-[10px] uppercase tracking-wide text-zinc-500">Plan</div>
                <div className="text-lg font-semibold capitalize text-zinc-900">
                  {costSummary.plan ?? "—"}
                </div>
              </div>
            </div>
            {costSummary.limit != null &&
              costSummary.limit !== -1 &&
              costSummary.limit > 0 && (
              <div>
                <div className="mb-1 flex justify-between text-[11px] text-zinc-500">
                  <span>Monthly AI budget</span>
                  <span className="tnum">
                    ${(costSummary.used ?? 0).toFixed(2)} / ${Number(costSummary.limit).toFixed(2)}
                  </span>
                </div>
                <div className="h-2 rounded-full bg-zinc-100 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[#1e40af] transition-all"
                    style={{
                      width: `${Math.min(
                        100,
                        ((costSummary.used ?? 0) / costSummary.limit) * 100,
                      )}%`,
                    }}
                  />
                </div>
              </div>
            )}
            {costSummary.by_provider.length > 0 && (
              <div>
                <div className="text-[11px] font-medium text-zinc-700 mb-2">By provider</div>
                <div className="flex flex-wrap gap-2">
                  {costSummary.by_provider.map((p: { provider: string; cost_usd: number }) => (
                    <span
                      key={p.provider}
                      className="inline-flex items-center gap-1.5 rounded-md border border-zinc-200 bg-zinc-50 px-2 py-1 text-[11px] text-zinc-700"
                    >
                      <span className="font-mono">{p.provider}</span>
                      <span className="tnum font-medium">${p.cost_usd.toFixed(2)}</span>
                    </span>
                  ))}
                </div>
              </div>
            )}
            {costSummary.recent.length > 0 && (
              <div>
                <div className="text-[11px] font-medium text-zinc-700 mb-2">Recent charges</div>
                <div className="max-h-48 overflow-y-auto rounded-lg border border-zinc-200 divide-y divide-zinc-100">
                  {costSummary.recent.slice(0, 20).map((row: CostItem) => (
                    <div
                      key={row.id}
                      className="flex items-center justify-between gap-2 px-3 py-2 text-[11px]"
                    >
                      <span className="text-zinc-600 truncate">
                        {row.provider} · {row.item}
                        {row.episode_id > 0 ? ` · ep ${row.episode_id}` : ""}
                      </span>
                      <span className="tnum shrink-0 font-medium text-zinc-800">
                        ${row.cost_usd.toFixed(4)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : (
          <p className="text-[12px] text-zinc-500">Loading usage…</p>
        )}
      </Card>
      </div>

      {/* Billing */}
      <div id="billing" className="scroll-mt-20">
      <Card className="p-5">
        <SectionHeader
          title={
            <span className="inline-flex items-center gap-2">
              Billing
              {isVip && (
                <span className="rounded-full bg-amber-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-800">
                  VIP
                </span>
              )}
            </span>
          }
          description={
            isVip
              ? "You have complimentary VIP access — unlimited generation."
              : usage?.requires_paid_subscription
                ? `Current plan: ${usage?.plan ?? "free"} — subscribe to generate videos.`
                : `Current plan: ${usage?.plan ?? "unknown"}`
          }
        />
        <div className="space-y-4">
          <div className="rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2.5 text-[12px] text-zinc-700">
            <label className="flex items-start gap-2">
              <input
                type="checkbox"
                checked={acceptTerms}
                onChange={(e) => setAcceptTerms(e.target.checked)}
                className="mt-0.5 h-3.5 w-3.5 rounded border-white/30 bg-zinc-900"
              />
              <span>
                I agree to the{" "}
                <a href={legalConfig.terms_url} target="_blank" rel="noreferrer" className="text-zinc-700 hover:text-zinc-800 underline">
                  Terms of Service
                </a>.
              </span>
            </label>
            <label className="mt-2 flex items-start gap-2">
              <input
                type="checkbox"
                checked={acceptPrivacy}
                onChange={(e) => setAcceptPrivacy(e.target.checked)}
                className="mt-0.5 h-3.5 w-3.5 rounded border-white/30 bg-zinc-900"
              />
              <span>
                I agree to the{" "}
                <a href={legalConfig.privacy_url} target="_blank" rel="noreferrer" className="text-zinc-700 hover:text-zinc-800 underline">
                  Privacy Policy
                </a>.
              </span>
            </label>
            <label className="mt-2 flex items-start gap-2">
              <input
                type="checkbox"
                checked={acceptNoRefund}
                onChange={(e) => setAcceptNoRefund(e.target.checked)}
                className="mt-0.5 h-3.5 w-3.5 rounded border-white/30 bg-zinc-900"
              />
              <span>
                I acknowledge purchases are non-refundable per the{" "}
                <a href={legalConfig.refund_url} target="_blank" rel="noreferrer" className="text-zinc-700 hover:text-zinc-800 underline">
                  Refund Policy
                </a>.
              </span>
            </label>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {paidPlans.map(([planId, plan]) => (
              <div key={planId} className="rounded-lg border border-zinc-200 bg-zinc-50 p-3">
                <div className="text-[13px] font-medium text-zinc-800">{plan.label}</div>
                <div className="text-[12px] text-zinc-500 mt-1">${plan.price_monthly}/mo</div>
                <Button
                  variant="primary"
                  className="mt-3 w-full"
                  loading={checkoutBusy === planId}
                  onClick={() => handleCheckout(planId)}
                >
                  Pay & Upgrade
                </Button>
              </div>
            ))}
          </div>
          <div className="rounded-lg border border-dashed border-zinc-300 bg-white px-3 py-3 text-[12px] text-zinc-600">
            Need custom in-house infrastructure at ~$0.01/s with no platform markup?{" "}
            <a
              href="https://localhost?utm_source=infiniteugc&utm_medium=settings&utm_campaign=custom_infra"
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-[#1e40af] hover:underline"
            >
              Book a call
            </a>
          </div>
        </div>
      </Card>
      </div>

      {/* Production Autonomy */}
      <Card className="p-5">
        <SectionHeader
          title={
            <span className="inline-flex items-center gap-2">
              <SettingsIcon className="h-3.5 w-3.5 text-zinc-500" /> Production Autonomy
            </span>
          }
          description="Control how the operator agent behaves in UGC Studio"
        />
        <div className="space-y-4">
          {AUTONOMY.map((f) => (
            <div
              key={f.key}
              className="grid grid-cols-1 sm:grid-cols-[200px_1fr] items-start gap-3 sm:gap-4"
            >
              <div className="pt-2">
                <div className="text-[12.5px] font-medium text-zinc-800">
                  {f.label}
                </div>
                {f.description && (
                  <div className="text-[11px] text-zinc-500 mt-0.5">
                    {f.description}
                  </div>
                )}
              </div>
              <div>
                {"options" in f ? (
                  <select
                    value={values[f.key] ?? (f.key === "autonomy_mode" ? "hitl" : "")}
                    onChange={(e) =>
                      setValues((p) => ({ ...p, [f.key]: e.target.value }))
                    }
                    className="input"
                  >
                    {f.options.map((o: string) => (
                      <option key={o} value={o}>
                        {AUTONOMY_LABELS[o] ?? o}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    value={values[f.key] ?? ""}
                    onChange={(e) =>
                      setValues((p) => ({ ...p, [f.key]: e.target.value }))
                    }
                    placeholder={"placeholder" in f ? f.placeholder : undefined}
                    className="input font-mono text-[12px]"
                  />
                )}
              </div>
            </div>
          ))}
        </div>

        <div className="flex items-center justify-end mt-6 pt-4 border-t border-zinc-200/80">
          <Button
            variant="primary"
            loading={busy}
            icon={
              !busy &&
              (saved ? (
                <Check className="h-3.5 w-3.5" />
              ) : (
                <Save className="h-3.5 w-3.5" />
              ))
            }
            onClick={() => handleSave()}
          >
            {saved ? "Saved" : "Save autonomy"}
          </Button>
        </div>
      </Card>

      {/* Pipeline */}
      <Card className="p-5">
        <SectionHeader
          title={
            <span className="inline-flex items-center gap-2">
              <Sliders className="h-3.5 w-3.5 text-zinc-500" /> Pipeline
            </span>
          }
          description="Defaults applied to new generations"
        />
        <div className="space-y-4">
          {PIPELINE.map((f) => (
            <div
              key={f.key}
              className="grid grid-cols-1 sm:grid-cols-[200px_1fr] items-start gap-3 sm:gap-4"
            >
              <div className="pt-2">
                <div className="text-[12.5px] font-medium text-zinc-800">
                  {f.label}
                </div>
                {f.description && (
                  <div className="text-[11px] text-zinc-500 mt-0.5">
                    {f.description}
                  </div>
                )}
              </div>
              <div>
                {"options" in f ? (
                  <select
                    value={values[f.key] ?? ""}
                    onChange={(e) =>
                      setValues((p) => ({ ...p, [f.key]: e.target.value }))
                    }
                    className="input"
                  >
                    <option value="">—</option>
                    {f.options.map((o) => (
                      <option key={o} value={o}>
                        {o}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    value={values[f.key] ?? ""}
                    onChange={(e) =>
                      setValues((p) => ({ ...p, [f.key]: e.target.value }))
                    }
                    placeholder={f.placeholder}
                    className="input"
                  />
                )}
              </div>
            </div>
          ))}
        </div>

        <div className="flex items-center justify-end mt-6 pt-4 border-t border-white/[0.04]">
          <Button
            variant="primary"
            loading={busy}
            icon={
              !busy &&
              (saved ? (
                <Check className="h-3.5 w-3.5" />
              ) : (
                <Save className="h-3.5 w-3.5" />
              ))
            }
            onClick={() => handleSave()}
          >
            {saved ? "Saved" : "Save settings"}
          </Button>
        </div>
      </Card>
    </div>
  );
}
