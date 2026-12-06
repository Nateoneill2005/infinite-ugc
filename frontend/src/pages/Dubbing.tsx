/** Dubbing — multilingual ad translation and voice dubbing. */
import { useState, useEffect, useCallback } from "react";
import {
  Plus, Trash2, Languages, Check, Clock, RefreshCw, Copy,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  dubbing, creatives,
  type DubbingJob, type AdCreative,
} from "@/lib/api";
import { Button, Card, SectionHeader, toast } from "@/components/ui";
import { trackProductEvent } from "@/hooks/useAnalytics";

export default function DubbingPage() {
  const [languages, setLanguages] = useState<Record<string, string>>({});
  const [jobs, setJobs] = useState<DubbingJob[]>([]);
  const [creativeList, setCreativeList] = useState<AdCreative[]>([]);
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState<DubbingJob | null>(null);
  const [translating, setTranslating] = useState(false);
  const [form, setForm] = useState({
    creative_id: undefined as number | undefined,
    target_lang: "es",
    source_lang: "en",
    transcript: "",
  });

  const load = useCallback(async () => {
    try {
      const [l, j, c] = await Promise.all([
        dubbing.languages(),
        dubbing.list(),
        creatives.list(),
      ]);
      setLanguages(l);
      setJobs(j);
      setCreativeList(c);
    } catch {
      // Silent fail
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function handleCreate() {
    if (!form.target_lang) return;
    trackProductEvent("dubbing_start", {
      feature: "dubbing",
      metadata: {
        source_lang: form.source_lang,
        target_lang: form.target_lang,
        has_creative: Boolean(form.creative_id),
      },
    });
    const job = await dubbing.create({
      creative_id: form.creative_id,
      target_lang: form.target_lang,
      source_lang: form.source_lang,
    });
    if (form.transcript.trim()) {
      await dubbing.update(job.id, { transcript: form.transcript });
    }
    setForm({ creative_id: undefined, target_lang: "es", source_lang: "en", transcript: "" });
    setCreating(false);
    toast({ title: "Dubbing job created", tone: "emerald" });
    load();
  }

  async function handleTranslate(id: number) {
    setTranslating(true);
    const translateStartedAt = Date.now();
    try {
      const updated = await dubbing.translate(id);
      trackProductEvent("dubbing_done", {
        feature: "dubbing",
        duration_ms: Date.now() - translateStartedAt,
        metadata: { job_id: id, target_lang: updated.target_lang },
      });
      setSelected(updated);
      toast({ title: "Translation complete", tone: "emerald" });
      load();
    } catch {
      toast({ title: "Translation failed — set transcript first", tone: "amber" });
    } finally {
      setTranslating(false);
    }
  }

  async function handleSetTranscript(id: number, text: string) {
    const updated = await dubbing.update(id, { transcript: text });
    setSelected(updated);
    toast({ title: "Transcript saved", tone: "emerald" });
  }

  async function handleDelete(id: number) {
    await dubbing.delete(id);
    setSelected(null);
    toast({ title: "Deleted", tone: "amber" });
    load();
  }

  function copyText(text: string) {
    navigator.clipboard.writeText(text);
    toast({ title: "Copied", tone: "emerald" });
  }

  const statusIcons: Record<string, React.ReactNode> = {
    pending: <Clock className="h-3.5 w-3.5 text-zinc-500" />,
    translated: <Check className="h-3.5 w-3.5 text-emerald-400" />,
    processing: <RefreshCw className="h-3.5 w-3.5 text-blue-400 animate-spin" />,
    done: <Check className="h-3.5 w-3.5 text-emerald-400" />,
    error: <Trash2 className="h-3.5 w-3.5 text-red-400" />,
  };

  return (
    <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Multilingual Dubbing
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Translate ad scripts &rarr; {Object.keys(languages).length} languages supported
          </p>
        </div>
        <Button onClick={() => setCreating(true)}>
          <Plus className="h-3.5 w-3.5 mr-1" /> New Dub
        </Button>
      </div>
      </BlurFade>

      {/* Language grid */}
      <div className="flex flex-wrap gap-1.5">
        {Object.entries(languages).map(([code, name]) => (
          <span
            key={code}
            className="text-[10px] px-2 py-1 rounded-lg bg-zinc-100 text-zinc-500 font-medium"
          >
            {name} ({code})
          </span>
        ))}
      </div>

      {creating && (
        <Card className="p-4 space-y-3">
          <SectionHeader
            title="New Dubbing Job"
            description="Select source language, target language, and link a creative"
          />
          <div className="grid grid-cols-3 gap-3">
            <select
              className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              value={form.source_lang}
              onChange={(e) => setForm({ ...form, source_lang: e.target.value })}
            >
              {Object.entries(languages).map(([code, name]) => (
                <option key={code} value={code}>{name}</option>
              ))}
            </select>
            <select
              className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              value={form.target_lang}
              onChange={(e) => setForm({ ...form, target_lang: e.target.value })}
            >
              {Object.entries(languages)
                .filter(([code]) => code !== form.source_lang)
                .map(([code, name]) => (
                  <option key={code} value={code}>{name}</option>
                ))}
            </select>
            <select
              className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              value={form.creative_id ?? ""}
              onChange={(e) =>
                setForm({ ...form, creative_id: e.target.value ? Number(e.target.value) : undefined })
              }
            >
              <option value="">No creative linked</option>
              {creativeList.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
          </div>
          <textarea
            className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] h-24"
            placeholder="Paste the original transcript / ad script here..."
            value={form.transcript}
            onChange={(e) => setForm({ ...form, transcript: e.target.value })}
          />
          <div className="flex gap-2">
            <Button onClick={handleCreate}>Create</Button>
            <Button variant="ghost" onClick={() => setCreating(false)}>Cancel</Button>
          </div>
        </Card>
      )}

      {/* Job list */}
      <div className="space-y-2">
        {jobs.map((job) => {
          const creative = creativeList.find((c) => c.id === job.creative_id);
          const isSelected = selected?.id === job.id;
          return (
            <Card
              key={job.id}
              className={isSelected ? "ring-2 ring-violet-500" : ""}
            >
              <div
                role="button"
                tabIndex={0}
                className="flex items-center gap-4 p-4 cursor-pointer hover:bg-zinc-50 transition"
                onClick={() => setSelected(isSelected ? null : job)}
                onKeyDown={(e) => e.key === "Enter" && setSelected(isSelected ? null : job)}
              >
                {statusIcons[job.status] || statusIcons.pending}
                <Languages className="h-4 w-4 text-[#1e40af]" />
                <div className="flex-1">
                  <div className="text-[13px] font-semibold text-zinc-900">
                    {languages[job.source_lang] || job.source_lang} &rarr;{" "}
                    {languages[job.target_lang] || job.target_lang}
                  </div>
                  <div className="text-[10px] text-zinc-500">
                    {creative ? creative.name : "No creative"} ·{" "}
                    {job.status} · {new Date(job.created_at * 1000).toLocaleDateString()}
                  </div>
                </div>
                <button
                  onClick={(e) => { e.stopPropagation(); handleDelete(job.id); }}
                  className="p-1 text-zinc-600 hover:text-red-400 transition"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>

              {isSelected && (
                <div className="border-t border-white/[0.04] p-4 space-y-3">
                  <div>
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] text-zinc-500 font-semibold uppercase">
                        Original Transcript ({languages[job.source_lang]})
                      </span>
                    </div>
                    {job.transcript ? (
                      <p className="text-[12px] text-zinc-700 mt-1 whitespace-pre-wrap">
                        {job.transcript}
                      </p>
                    ) : (
                      <div className="mt-1">
                        <textarea
                          className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[12px] h-20"
                          placeholder="Paste original transcript..."
                          onBlur={(e) => {
                            if (e.target.value.trim()) {
                              handleSetTranscript(job.id, e.target.value);
                            }
                          }}
                        />
                      </div>
                    )}
                  </div>

                  {job.transcript && !job.translated_text && (
                    <Button
                      size="sm"
                      onClick={() => handleTranslate(job.id)}
                      disabled={translating}
                    >
                      <Languages className="h-3.5 w-3.5 mr-1" />
                      {translating ? "Translating..." : `Translate to ${languages[job.target_lang]}`}
                    </Button>
                  )}

                  {job.translated_text && (
                    <div>
                      <div className="flex items-center justify-between">
                        <span className="text-[10px] text-zinc-500 font-semibold uppercase">
                          Translated ({languages[job.target_lang]})
                        </span>
                        <button
                          onClick={() => copyText(job.translated_text || "")}
                          className="p-1 text-zinc-600 hover:text-zinc-700 transition"
                        >
                          <Copy className="h-3 w-3" />
                        </button>
                      </div>
                      <p className="text-[12px] text-zinc-800 mt-1 whitespace-pre-wrap p-3 rounded-lg bg-zinc-50 border border-white/[0.04]">
                        {job.translated_text}
                      </p>
                    </div>
                  )}
                </div>
              )}
            </Card>
          );
        })}
      </div>
    </div>
  );
}