/** Story Sequences — ordered image narratives with beats, captions, and AI generation. */
import { useEffect, useState, useCallback } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Plus,
  ArrowLeft,
  Trash2,
  Sparkles,
  BookOpen,
  ChevronUp,
  ChevronDown,
  ImageIcon,
  Loader2,
  X,
  Save,
  Download,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  sequences as api,
  library as libApi,
  apiMediaUrl,
  type StorySequence,
  type SequenceBeat,
  type LibraryImage,
} from "@/lib/api";
import {
  Button,
  Card,
  EmptyState,
  SectionHeader,
  Skeleton,
  toast,
} from "@/components/ui";

type View = "list" | "edit";

const EMPTY_BEAT: SequenceBeat = {
  image_id: null,
  prompt: "",
  caption: "",
  notes: "",
};

export default function SequencesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [view, setView] = useState<View>("list");
  const [list, setList] = useState<StorySequence[] | null>(null);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");

  // Edit state
  const [activeId, setActiveId] = useState<number | null>(null);
  const [beats, setBeats] = useState<SequenceBeat[]>([]);
  const [seqName, setSeqName] = useState("");
  const [saving, setSaving] = useState(false);
  const [generating, setGenerating] = useState(false);

  // Library images picker
  const [libImages, setLibImages] = useState<LibraryImage[]>([]);
  const [pickingBeatIdx, setPickingBeatIdx] = useState<number | null>(null);

  // Carousel export
  const [exporting, setExporting] = useState(false);
  const [exportPlatform, setExportPlatform] = useState("meta");
  const [showExport, setShowExport] = useState(false);

  useEffect(() => {
    loadList();
  }, []);

  function loadList() {
    api.list().then(setList).catch(() => setList([]));
  }

  async function handleCreate() {
    if (!name.trim()) return;
    try {
      const r = await api.create(name.trim(), desc.trim());
      toast({ title: "Sequence created", tone: "emerald" });
      setCreating(false);
      setName("");
      setDesc("");
      openSequence(r.id);
    } catch {
      toast({ title: "Create failed", tone: "rose" });
    }
  }

  async function openSequence(id: number) {
    try {
      const s = await api.get(id);
      setActiveId(id);
      setSeqName(s.name);
      setBeats(
        s.beats?.length
          ? s.beats
          : [{ ...EMPTY_BEAT }],
      );
      setView("edit");
      // Load library images for picker
      libApi.listImages().then(setLibImages).catch(() => {});
    } catch {
      toast({ title: "Failed to load sequence", tone: "rose" });
    }
  }

  useEffect(() => {
    const raw = searchParams.get("highlight");
    if (!raw) return;
    const id = Number.parseInt(raw, 10);
    if (!Number.isFinite(id) || id <= 0) return;
    void openSequence(id).finally(() => {
      const next = new URLSearchParams(searchParams);
      next.delete("highlight");
      setSearchParams(next, { replace: true });
    });
  // eslint-disable-next-line react-hooks/exhaustive-deps -- open once when ?highlight= is present
  }, []);

  async function handleSave() {
    if (!activeId) return;
    setSaving(true);
    try {
      await api.update(activeId, { name: seqName });
      await api.updateBeats(activeId, beats);
      toast({ title: "Saved", tone: "emerald" });
    } catch {
      toast({ title: "Save failed", tone: "rose" });
    } finally {
      setSaving(false);
    }
  }

  async function handleGenerateImages() {
    if (!activeId) return;
    // First save current beats
    await api.updateBeats(activeId, beats);
    setGenerating(true);
    try {
      const r = await api.generateImages(activeId);
      toast({
        title: `${r.generated} image${r.generated !== 1 ? "s" : ""} generated`,
        tone: r.generated > 0 ? "emerald" : "amber",
      });
      // Reload to get updated image_ids
      const s = await api.get(activeId);
      setBeats(s.beats || []);
    } catch {
      toast({ title: "Generation failed", tone: "rose" });
    } finally {
      setGenerating(false);
    }
  }

  async function handleDelete(id: number) {
    try {
      await api.delete(id);
      setList((prev) => prev?.filter((s) => s.id !== id) ?? null);
      toast({ title: "Deleted", tone: "amber" });
    } catch {
      toast({ title: "Delete failed", tone: "rose" });
    }
  }

  async function handleExportCarousel() {
    if (!activeId) return;
    setExporting(true);
    try {
      const blob = await api.exportCarousel(activeId, exportPlatform);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `carousel_${exportPlatform}.zip`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      toast({ title: "Carousel exported", tone: "emerald" });
      setShowExport(false);
    } catch (e) {
      toast({ title: e instanceof Error ? e.message : "Export failed", tone: "rose" });
    } finally {
      setExporting(false);
    }
  }

  const moveBeat = useCallback(
    (from: number, dir: -1 | 1) => {
      const to = from + dir;
      if (to < 0 || to >= beats.length) return;
      const next = [...beats];
      [next[from], next[to]] = [next[to], next[from]];
      setBeats(next);
    },
    [beats],
  );

  // ── Edit view ─────────────────────────────────────────────
  if (view === "edit" && activeId) {
    const pendingGen = beats.filter((b) => b.prompt && !b.image_id).length;
    return (
      <BlurFade delay={0.05} inView>
      <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
        <div className="flex items-center justify-between gap-4">
          <div>
            <button
              onClick={() => {
                setView("list");
                loadList();
              }}
              className="inline-flex items-center gap-1.5 text-[12px] text-zinc-500 hover:text-zinc-800 mb-2 transition"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> All sequences
            </button>
            <input
              value={seqName}
              onChange={(e) => setSeqName(e.target.value)}
              className="block text-xl font-semibold tracking-tight text-zinc-900 bg-transparent border-none outline-none w-full"
            />
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {pendingGen > 0 && (
              <Button
                variant="secondary"
                size="md"
                icon={
                  generating ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Sparkles className="h-3.5 w-3.5" />
                  )
                }
                onClick={handleGenerateImages}
                disabled={generating}
              >
                Generate {pendingGen} image{pendingGen !== 1 ? "s" : ""}
              </Button>
            )}
            <Button
              variant="secondary"
              size="md"
              icon={<Download className="h-3.5 w-3.5" />}
              onClick={() => setShowExport(!showExport)}
            >
              Export
            </Button>
            <Button
              variant="primary"
              size="md"
              icon={<Save className="h-3.5 w-3.5" />}
              onClick={handleSave}
              loading={saving}
            >
              Save
            </Button>
          </div>
        </div>

        {/* Carousel export panel */}
        {showExport && (
          <Card className="p-4 flex items-center gap-4">
            <div className="flex-1">
              <h3 className="text-[13px] font-medium text-zinc-900">Export as Carousel</h3>
              <p className="text-[11px] text-zinc-500 mt-0.5">
                Download numbered slides resized for your target platform
              </p>
            </div>
            <select
              value={exportPlatform}
              onChange={(e) => setExportPlatform(e.target.value)}
              className="rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-[12px] text-zinc-800"
            >
              <option value="meta">Meta / Instagram (1:1)</option>
              <option value="meta_story">Meta Story (9:16)</option>
              <option value="tiktok">TikTok (9:16)</option>
              <option value="linkedin">LinkedIn (4:5)</option>
              <option value="pinterest">Pinterest (2:3)</option>
              <option value="original">Original size</option>
            </select>
            <Button
              variant="primary"
              size="sm"
              icon={exporting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
              onClick={handleExportCarousel}
              disabled={exporting}
            >
              {exporting ? "Exporting…" : "Download .zip"}
            </Button>
          </Card>
        )}

        {/* Beats editor */}
        <div className="space-y-3">
          {beats.map((beat, idx) => (
            <Card key={idx} className="p-4">
              <div className="flex gap-4">
                {/* Image preview / picker */}
                <div className="w-[120px] shrink-0">
                  {beat.image_id ? (
                    <div className="relative group">
                      <img
                        src={libApi.imageUrl(beat.image_id)}
                        alt={`Beat ${idx + 1}`}
                        className="w-full aspect-[4/5] object-cover rounded-lg ring-1 ring-zinc-200"
                      />
                      <button
                        onClick={() => {
                          const next = [...beats];
                          next[idx] = { ...next[idx], image_id: null };
                          setBeats(next);
                        }}
                        className="absolute top-1 right-1 p-1 rounded bg-black/60 text-zinc-700 hover:text-white opacity-0 group-hover:opacity-100 transition"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </div>
                  ) : (
                    <button
                      onClick={() => setPickingBeatIdx(idx)}
                      className="w-full aspect-[4/5] rounded-lg border border-dashed border-zinc-300 flex flex-col items-center justify-center gap-1 text-zinc-600 hover:border-violet-500/40 hover:text-[#1e40af] transition"
                    >
                      <ImageIcon className="h-4 w-4" />
                      <span className="text-[9px]">Pick image</span>
                    </button>
                  )}
                </div>

                {/* Content */}
                <div className="flex-1 space-y-2 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="w-5 h-5 rounded bg-zinc-100 text-[#1e40af] text-[10px] font-bold flex items-center justify-center shrink-0">
                      {idx + 1}
                    </span>
                    <input
                      value={beat.caption}
                      onChange={(e) => {
                        const next = [...beats];
                        next[idx] = { ...next[idx], caption: e.target.value };
                        setBeats(next);
                      }}
                      placeholder="Caption / slide text"
                      className="flex-1 bg-zinc-50 ring-1 ring-zinc-200 rounded-md px-2.5 py-1.5 text-[12px] text-zinc-800 placeholder-zinc-600 focus:outline-none focus:ring-zinc-900/10"
                    />
                  </div>
                  <textarea
                    value={beat.prompt}
                    onChange={(e) => {
                      const next = [...beats];
                      next[idx] = { ...next[idx], prompt: e.target.value };
                      setBeats(next);
                    }}
                    placeholder="Image generation prompt (leave empty if using existing image)"
                    rows={2}
                    className="w-full bg-zinc-50 ring-1 ring-zinc-200 rounded-md px-2.5 py-1.5 text-[11px] text-zinc-700 placeholder-zinc-600 focus:outline-none focus:ring-zinc-900/10 resize-none"
                  />
                  <input
                    value={beat.notes}
                    onChange={(e) => {
                      const next = [...beats];
                      next[idx] = { ...next[idx], notes: e.target.value };
                      setBeats(next);
                    }}
                    placeholder="Internal notes (not shown to viewers)"
                    className="w-full bg-zinc-50 ring-1 ring-zinc-200 rounded-md px-2.5 py-1.5 text-[10px] text-zinc-400 placeholder-zinc-600 focus:outline-none focus:ring-zinc-900/10"
                  />
                </div>

                {/* Controls */}
                <div className="flex flex-col items-center gap-1 shrink-0">
                  <button
                    onClick={() => moveBeat(idx, -1)}
                    disabled={idx === 0}
                    className="p-1 text-zinc-600 hover:text-zinc-700 disabled:opacity-20 transition"
                  >
                    <ChevronUp className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => moveBeat(idx, 1)}
                    disabled={idx === beats.length - 1}
                    className="p-1 text-zinc-600 hover:text-zinc-700 disabled:opacity-20 transition"
                  >
                    <ChevronDown className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => {
                      if (beats.length <= 1) return;
                      setBeats(beats.filter((_, i) => i !== idx));
                    }}
                    className="p-1 text-zinc-600 hover:text-rose-400 transition mt-auto"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </Card>
          ))}

          {/* Add beat */}
          {beats.length < 20 && (
            <button
              onClick={() => setBeats([...beats, { ...EMPTY_BEAT }])}
              className="w-full flex items-center justify-center gap-1.5 py-3 rounded-xl border border-dashed border-zinc-300 text-[12px] text-zinc-400 hover:border-violet-500/40 hover:text-zinc-700 transition"
            >
              <Plus className="h-3.5 w-3.5" /> Add beat
            </button>
          )}
        </div>

        {/* Image picker modal */}
        {pickingBeatIdx !== null && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
            <Card className="w-[700px] max-h-[80vh] overflow-y-auto p-5">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-lg font-semibold text-zinc-900">
                  Pick an image for beat {pickingBeatIdx + 1}
                </h2>
                <button
                  onClick={() => setPickingBeatIdx(null)}
                  className="p-1.5 text-zinc-400 hover:text-white transition"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              {libImages.length === 0 ? (
                <EmptyState
                  icon={<ImageIcon className="h-5 w-5" />}
                  title="No images in library"
                  description="Upload or generate images first"
                />
              ) : (
                <div className="grid grid-cols-4 gap-2">
                  {libImages.map((img) => (
                    <button
                      key={img.id}
                      onClick={() => {
                        const next = [...beats];
                        next[pickingBeatIdx] = {
                          ...next[pickingBeatIdx],
                          image_id: img.id,
                        };
                        setBeats(next);
                        setPickingBeatIdx(null);
                      }}
                      className="rounded-lg overflow-hidden ring-1 ring-zinc-200 hover:ring-zinc-900 transition"
                    >
                      <img
                        src={apiMediaUrl(libApi.imageUrl(img.id))}
                        alt={img.prompt || img.filename}
                        className="w-full aspect-[4/5] object-cover"
                        loading="lazy"
                      />
                    </button>
                  ))}
                </div>
              )}
            </Card>
          </div>
        )}
      </div>
      </BlurFade>
    );
  }

  // ── List view ─────────────────────────────────────────────
  return (
    <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Story Sequences
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Build ordered image narratives for carousels and slideshows
          </p>
        </div>
        <Button
          variant="primary"
          size="md"
          icon={<Plus className="h-3.5 w-3.5" />}
          onClick={() => setCreating(true)}
        >
          New sequence
        </Button>
      </div>

      {creating && (
        <Card className="p-4 space-y-3">
          <SectionHeader title="New sequence" />
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Sequence name (e.g. 'Skincare Routine — 7 Steps')"
            className="input w-full"
            autoFocus
            onKeyDown={(e) => e.key === "Enter" && handleCreate()}
          />
          <input
            value={desc}
            onChange={(e) => setDesc(e.target.value)}
            placeholder="Description (optional)"
            className="input w-full"
          />
          <div className="flex justify-end gap-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setCreating(false);
                setName("");
                setDesc("");
              }}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              disabled={!name.trim()}
              onClick={handleCreate}
            >
              Create
            </Button>
          </div>
        </Card>
      )}

      {list === null ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-20 rounded-xl" />
          ))}
        </div>
      ) : list.length === 0 ? (
        <EmptyState
          icon={<BookOpen className="h-5 w-5" />}
          title="No sequences yet"
          description="Create a story sequence to build ordered image narratives"
        />
      ) : (
        <div className="space-y-2">
          {list.map((s) => (
            <Card key={s.id} className="group">
              <button
                onClick={() => openSequence(s.id)}
                className="w-full flex items-center gap-4 px-4 py-3 hover:bg-zinc-50 transition text-left"
              >
                <div className="p-2 rounded-lg bg-emerald-500/10 text-emerald-400">
                  <BookOpen className="h-4 w-4" />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="text-[13px] font-semibold text-zinc-900 flex items-center gap-2">
                    <span className="truncate">{s.name}</span>
                    {/^slideshow:/i.test(s.name) && (
                      <span className="shrink-0 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-medium text-emerald-800 ring-1 ring-emerald-200">
                        Slideshow
                      </span>
                    )}
                  </div>
                  {s.description && (
                    <div className="text-[11px] text-zinc-500 truncate mt-0.5">
                      {s.description}
                    </div>
                  )}
                </div>
                <span className="text-[11px] text-zinc-500 tnum shrink-0">
                  {s.beat_count} beat{s.beat_count !== 1 ? "s" : ""}
                </span>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    handleDelete(s.id);
                  }}
                  className="p-1.5 text-zinc-600 hover:text-rose-400 opacity-0 group-hover:opacity-100 transition"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </button>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}