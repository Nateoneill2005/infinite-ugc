import { useEffect, useState } from "react";
import {
  Save,
  Check,
  Key,
  Sliders,
  Settings as SettingsIcon,
  ExternalLink,
  Upload,
  X,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  settings as api,
  keysApi,
  type KeysResponse,
  type ProviderKeyStatus,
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
    description:
      "Pre-render concept/script gate in HITL mode and UGC Studio builds (pass force_build to override). Post-render publish uses the final Gemini video score after QA completes.",
    placeholder: "75",
  },
];

export default function SettingsPage() {
  const [values, setValues] = useState<Record<string, string>>({});
  const [keys, setKeys] = useState<KeysResponse | null>(null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [keyBusy, setKeyBusy] = useState<string | null>(null);
  const [keyMsg, setKeyMsg] = useState<Record<string, { ok: boolean; text: string }>>({});
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get().then(setValues).catch(() => {});
    loadKeys();
  }, []);

  async function loadKeys() {
    try {
      setKeys(await keysApi.list());
    } catch {
      /* server not reachable yet */
    }
  }

  async function saveKey(name: string) {
    const value = (drafts[name] ?? "").trim();
    if (!value) return;
    setKeyBusy(name);
    try {
      await keysApi.save(name, value);
      setDrafts((d) => ({ ...d, [name]: "" }));
      setKeyMsg((m) => ({ ...m, [name]: { ok: true, text: "Saved" } }));
      await loadKeys();
    } catch (e) {
      setKeyMsg((m) => ({
        ...m,
        [name]: { ok: false, text: e instanceof Error ? e.message : "Save failed" },
      }));
    } finally {
      setKeyBusy(null);
    }
  }

  async function testKey(name: string) {
    setKeyBusy(`test:${name}`);
    try {
      const res = await keysApi.test(name);
      setKeyMsg((m) => ({ ...m, [name]: { ok: res.ok, text: res.message } }));
    } catch (e) {
      setKeyMsg((m) => ({
        ...m,
        [name]: { ok: false, text: e instanceof Error ? e.message : "Check failed" },
      }));
    } finally {
      setKeyBusy(null);
    }
  }

  async function removeKey(name: string) {
    setKeyBusy(`clear:${name}`);
    try {
      await keysApi.clear(name);
      setKeyMsg((m) => ({ ...m, [name]: { ok: true, text: "Removed" } }));
      await loadKeys();
    } finally {
      setKeyBusy(null);
    }
  }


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
          description="Bring your own provider keys. A saved key is used on the next request, with no restart."
        />
        {keys && Object.values(keys.generation).some((miss) => miss.length > 0) && (
          <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[11.5px] leading-relaxed text-amber-900">
            Generation is blocked until every capability has a key:{" "}
            {Object.entries(keys.generation)
              .filter(([, miss]) => miss.length > 0)
              .map(([kind, miss]) => `${kind} needs ${miss.join(" + ")}`)
              .join("; ")}
            .
          </div>
        )}
        <div className="divide-y divide-zinc-100">
          {(keys?.keys ?? []).map((k: ProviderKeyStatus) => {
            const msg = keyMsg[k.name];
            return (
              <div
                key={k.name}
                className="grid grid-cols-1 gap-3 py-4 first:pt-0 last:pb-0 sm:grid-cols-[200px_1fr] sm:gap-4"
              >
                <div>
                  <div className="flex items-center gap-2 text-[12.5px] font-medium text-zinc-800">
                    <span
                      className={`h-1.5 w-1.5 rounded-full ${
                        k.configured ? "bg-emerald-500" : "bg-zinc-300"
                      }`}
                    />
                    {k.label}
                  </div>
                  <div className="mt-0.5 text-[11px] leading-snug text-zinc-500">
                    {k.used_for}
                  </div>
                  <a
                    href={k.docs}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-1 inline-flex items-center gap-1 text-[11px] text-[#1e40af] hover:underline"
                  >
                    Get a key <ExternalLink className="h-3 w-3" />
                  </a>
                </div>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="password"
                      autoComplete="off"
                      spellCheck={false}
                      aria-label={`${k.label} API key`}
                      value={drafts[k.name] ?? ""}
                      onChange={(e) =>
                        setDrafts((d) => ({ ...d, [k.name]: e.target.value }))
                      }
                      placeholder={k.configured ? `Saved: ${k.masked}` : "Paste key"}
                      className="input min-w-[180px] flex-1 font-mono text-[12px]"
                    />
                    <Button
                      variant="primary"
                      disabled={!drafts[k.name]?.trim()}
                      loading={keyBusy === k.name}
                      onClick={() => saveKey(k.name)}
                    >
                      Save
                    </Button>
                    <Button
                      variant="ghost"
                      disabled={!k.configured}
                      loading={keyBusy === `test:${k.name}`}
                      onClick={() => testKey(k.name)}
                    >
                      Test
                    </Button>
                    {k.configured && (
                      <button
                        type="button"
                        onClick={() => removeKey(k.name)}
                        disabled={keyBusy === `clear:${k.name}`}
                        className="text-[11px] text-zinc-500 transition hover:text-rose-600"
                      >
                        Remove
                      </button>
                    )}
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[10.5px]">
                    <span className={k.configured ? "text-emerald-700" : "text-zinc-400"}>
                      {k.configured
                        ? k.source
                          ? `Configured (${k.source})`
                          : "Configured"
                        : "Not set"}
                    </span>
                    {k.configured && !k.validated && (
                      <span className="text-zinc-400">no free check endpoint; format validated only</span>
                    )}
                    {msg && (
                      <span className={msg.ok ? "text-emerald-700" : "text-rose-600"}>
                        {msg.text}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
          {!keys && <p className="text-[12px] text-zinc-500">Loading keys…</p>}
        </div>
      </Card>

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
                    value={values[f.key] ?? (f.key === "autonomy_mode" ? "autonomous" : "")}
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
