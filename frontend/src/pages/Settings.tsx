import { useEffect, useState } from "react";
import { Save, Check, Key, Sliders } from "lucide-react";
import { settings as api, system } from "@/lib/api";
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
    placeholder: "0.18",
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
    description: "Auto-discard below threshold",
    placeholder: "0",
  },
];

export default function SettingsPage() {
  const [values, setValues] = useState<Record<string, string>>({});
  const [env, setEnv] = useState<Record<string, boolean>>({});
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get().then(setValues).catch(() => {});
    system.env().then(setEnv).catch(() => {});
  }, []);

  async function handleSave() {
    setBusy(true);
    try {
      await api.update(values);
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
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">
          Settings
        </h1>
        <p className="text-[13px] text-zinc-500 mt-1">
          Configure your pipeline and API connections
        </p>
      </div>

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
                <div className="text-[12.5px] font-medium text-zinc-200">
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
            onClick={handleSave}
          >
            {saved ? "Saved" : "Save settings"}
          </Button>
        </div>
      </Card>
    </div>
  );
}
