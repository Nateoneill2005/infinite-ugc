/** Video Editor — timeline assembly with FFmpeg export. */
import { useState, useEffect, useCallback, useRef } from "react";
import {
  Plus, Trash2, Play, Pause, Film, Music, Type as TypeIcon, Image,
  GripVertical, Settings2, Download, Upload, Loader2, ExternalLink,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import { AppPage } from "@/components/layout/AppPage";
import {
  editor, type EditorProject, type TimelineClip, apiMediaUrl,
} from "@/lib/api";
import { Button, Card, SectionHeader, toast } from "@/components/ui";
import {
  WorkflowMusicSection,
  musicSelectionAudioPath,
  type MusicSelection,
} from "@/components/ugc-studio";

const TRACK_COLORS = [
  "bg-blue-500/30", "bg-emerald-500/30", "bg-purple-500/30",
  "bg-amber-500/30", "bg-pink-500/30",
];

const CLIP_TYPE_ICONS: Record<string, typeof Film> = {
  video: Film, image: Image, audio: Music, text: TypeIcon, broll: Film,
};

function generateId(): string {
  return Math.random().toString(36).slice(2, 10);
}

export default function VideoEditorPage() {
  const [projects, setProjects] = useState<EditorProject[]>([]);
  const [active, setActive] = useState<EditorProject | null>(null);
  const [playing, setPlaying] = useState(false);
  const [playhead, setPlayhead] = useState(0);
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState("");
  const [exporting, setExporting] = useState(false);
  const [exportJobId, setExportJobId] = useState<string | null>(null);
  const [uploadingClipId, setUploadingClipId] = useState<string | null>(null);
  const [musicSelection, setMusicSelection] = useState<MusicSelection | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const pendingUploadClipId = useRef<string | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await editor.list();
      setProjects(data);
    } catch {
      // Silent fail
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!playing || !active) return;
    const dur = Math.max(1, ...active.timeline.map((c) => c.end_s), active.duration_s || 1);
    const t0 = Date.now();
    const start = playhead;
    const id = window.setInterval(() => {
      const elapsed = (Date.now() - t0) / 1000 + start;
      if (elapsed >= dur) {
        setPlaying(false);
        setPlayhead(0);
      } else {
        setPlayhead(elapsed);
      }
    }, 50);
    return () => clearInterval(id);
  }, [playing, active?.id]);

  async function handleCreate() {
    if (!newName.trim()) return;
    const p = await editor.create({ name: newName.trim() });
    setNewName("");
    setCreating(false);
    setActive(p);
    toast({ title: "Project created", tone: "emerald" });
    load();
  }

  async function saveTimeline(timeline: TimelineClip[]) {
    if (!active) return;
    const maxEnd = Math.max(0, ...timeline.map((c) => c.end_s));
    const updated = await editor.update(active.id, {
      timeline,
      duration_s: maxEnd,
    });
    setActive(updated);
  }

  function addClip(type: TimelineClip["type"]) {
    if (!active) return;
    const timeline = [...active.timeline];
    const lastEnd = Math.max(0, ...timeline.map((c) => c.end_s));
    timeline.push({
      id: generateId(),
      type,
      src: "",
      start_s: lastEnd,
      end_s: lastEnd + 3,
      track: type === "audio" ? 1 : 0,
      label: `${type} clip`,
    });
    saveTimeline(timeline);
  }

  function removeClip(clipId: string) {
    if (!active) return;
    saveTimeline(active.timeline.filter((c) => c.id !== clipId));
  }

  function updateClip(clipId: string, updates: Partial<TimelineClip>) {
    if (!active) return;
    saveTimeline(
      active.timeline.map((c) =>
        c.id === clipId ? { ...c, ...updates } : c,
      ),
    );
  }

  function applyMusicToTimeline(sel: MusicSelection | null) {
    if (!active || !sel) return;
    const src = musicSelectionAudioPath(sel);
    if (!src) {
      toast({
        title: "No downloadable audio for this track",
        description: "Use “Retry full download” in the music picker, then try again.",
        tone: "amber",
      });
      return;
    }
    const segDur =
      sel.segment_duration_s ||
      Math.max(1, (sel.segment_end_s || 0) - (sel.segment_start_s || 0));
    const visualEnd = Math.max(
      0,
      ...active.timeline.filter((c) => c.type !== "audio").map((c) => c.end_s),
      active.duration_s || 0,
    );
    const endS = Math.max(visualEnd, segDur);
    const timeline = active.timeline.filter(
      (c) => c.label !== "Background music",
    );
    timeline.push({
      id: generateId(),
      type: "audio",
      src,
      start_s: 0,
      end_s: endS,
      track: 1,
      label: "Background music",
      effects: { src_in_s: sel.segment_start_s || 0 },
    });
    void saveTimeline(timeline);
    toast({ title: `${sel.title} added to timeline`, tone: "emerald" });
  }

  function handleMusicSelect(sel: MusicSelection | null) {
    setMusicSelection(sel);
    if (sel) applyMusicToTimeline(sel);
  }

  async function handleDelete(id: number) {
    await editor.delete(id);
    if (active?.id === id) setActive(null);
    toast({ title: "Deleted", tone: "amber" });
    load();
  }

  function triggerUpload(clipId: string) {
    pendingUploadClipId.current = clipId;
    fileInputRef.current?.click();
  }

  async function handleFileSelected(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    const clipId = pendingUploadClipId.current;
    e.target.value = "";
    pendingUploadClipId.current = null;
    if (!file || !clipId || !active) return;
    setUploadingClipId(clipId);
    try {
      const { url, filename } = await editor.uploadMedia(active.id, file);
      updateClip(clipId, { src: url, label: filename });
      toast({ title: "Media uploaded", tone: "emerald" });
    } catch (err) {
      toast({
        title: "Upload failed",
        description: err instanceof Error ? err.message : "Unknown error",
        tone: "amber",
      });
    } finally {
      setUploadingClipId(null);
    }
  }

  async function handleExport() {
    if (!active) return;
    const visual = active.timeline.filter(
      (c) => c.type !== "audio" && c.track === 0,
    );
    if (visual.length === 0) {
      toast({ title: "Add at least one clip on track 1", tone: "amber" });
      return;
    }
    setExporting(true);
    try {
      const { job_id } = await editor.export(active.id);
      setExportJobId(job_id);
      for (let i = 0; i < 120; i++) {
        await new Promise((r) => setTimeout(r, 1000));
        const st = await editor.exportStatus(job_id);
        if (st.status === "done") {
          const refreshed = await editor.get(active.id);
          setActive(refreshed);
          toast({ title: "Export ready — download below", tone: "emerald" });
          setExporting(false);
          return;
        }
        if (st.status === "error") {
          throw new Error(st.error || "Export failed");
        }
      }
      throw new Error("Export timed out");
    } catch (err) {
      toast({
        title: "Export failed",
        description: err instanceof Error ? err.message : "Unknown error",
        tone: "amber",
      });
      setExporting(false);
    }
  }

  const totalDuration = active
    ? Math.max(1, ...active.timeline.map((c) => c.end_s), active.duration_s || 0)
    : 10;

  const downloadHref = active?.output_path
    ? editor.downloadUrl(active.id, exportJobId || undefined)
    : null;

  return (
    <AppPage className="max-w-[1400px] space-y-6">
      <input
        ref={fileInputRef}
        type="file"
        accept="video/*,image/*,audio/*"
        className="hidden"
        onChange={handleFileSelected}
      />

      <BlurFade delay={0.05} inView>
        <div className="flex items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
              Video Editor
            </h1>
            <p className="text-[13px] text-zinc-500 mt-1">
              Assemble clips on a timeline, upload media, and export a finished MP4
            </p>
          </div>
          <Button onClick={() => setCreating(true)}>
            <Plus className="h-3.5 w-3.5 mr-1" /> New Project
          </Button>
        </div>
      </BlurFade>

      {creating && (
        <Card className="p-4 flex gap-2 items-end">
          <input
            className="flex-1 px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
            placeholder="Project name"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleCreate()}
          />
          <Button onClick={handleCreate}>Create</Button>
          <Button variant="ghost" onClick={() => setCreating(false)}>Cancel</Button>
        </Card>
      )}

      <div className="flex gap-2 overflow-x-auto pb-1">
        {projects.map((p) => (
          <button
            key={p.id}
            onClick={() => { setActive(p); setExportJobId(null); }}
            className={`px-3 py-2 rounded-lg text-[12px] font-medium whitespace-nowrap transition ${
              active?.id === p.id
                ? "bg-zinc-100 text-zinc-700 ring-1 ring-zinc-400"
                : "bg-zinc-100 text-zinc-400 hover:text-zinc-800"
            }`}
          >
            {p.name}
            <span className="ml-2 text-zinc-600">{p.duration_s.toFixed(1)}s</span>
            {p.status === "done" && (
              <span className="ml-1 text-emerald-600">✓</span>
            )}
          </button>
        ))}
      </div>

      {active && (
        <>
          <Card className="p-3 flex flex-wrap items-center gap-2">
            <Button size="sm" variant="ghost" onClick={() => setPlaying(!playing)}>
              {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
            </Button>
            <span className="text-[12px] text-zinc-400 font-mono min-w-[80px]">
              {playhead.toFixed(1)}s / {totalDuration.toFixed(1)}s
            </span>
            <div className="h-4 w-px bg-zinc-200 mx-1" />
            <Button size="sm" variant="ghost" onClick={() => addClip("video")}>
              <Film className="h-3.5 w-3.5 mr-1" /> Video
            </Button>
            <Button size="sm" variant="ghost" onClick={() => addClip("broll")}>
              <Film className="h-3.5 w-3.5 mr-1" /> B-Roll
            </Button>
            <Button size="sm" variant="ghost" onClick={() => addClip("image")}>
              <Image className="h-3.5 w-3.5 mr-1" /> Image
            </Button>
            <Button size="sm" variant="ghost" onClick={() => addClip("audio")}>
              <Music className="h-3.5 w-3.5 mr-1" /> Audio
            </Button>
            <Button size="sm" variant="ghost" onClick={() => addClip("text")}>
              <TypeIcon className="h-3.5 w-3.5 mr-1" /> Text
            </Button>
            <div className="flex-1" />
            <Button
              size="sm"
              onClick={handleExport}
              disabled={exporting || active.timeline.length === 0}
            >
              {exporting ? (
                <Loader2 className="h-3.5 w-3.5 mr-1 animate-spin" />
              ) : (
                <Download className="h-3.5 w-3.5 mr-1" />
              )}
              {exporting ? "Exporting…" : "Export MP4"}
            </Button>
            {downloadHref && (
              <a
                href={downloadHref}
                className="inline-flex items-center text-[12px] text-emerald-700 hover:underline"
              >
                <ExternalLink className="h-3 w-3 mr-1" /> Download
              </a>
            )}
            <div className="flex items-center gap-2 text-[11px] text-zinc-500">
              <Settings2 className="h-3.5 w-3.5" />
              {active.resolution_w}×{active.resolution_h} @ {active.fps}fps
            </div>
            <button
              onClick={() => handleDelete(active.id)}
              className="p-1.5 text-zinc-600 hover:text-red-500 transition"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </Card>

          <WorkflowMusicSection
            compact
            durationS={Math.max(15, Math.round(totalDuration) || 30)}
            selection={musicSelection}
            onSelect={handleMusicSelect}
            description="Find a trending track — it is added as a background audio clip on the timeline."
          />

          {active.output_path && (
            <Card className="p-4">
              <SectionHeader title="Preview" description="Latest export" />
              <video
                src={apiMediaUrl(editor.downloadUrl(active.id, exportJobId || undefined))}
                controls
                className="mt-2 max-h-[420px] w-full rounded-lg bg-black"
              />
            </Card>
          )}

          <Card className="p-4 space-y-2">
            <SectionHeader title="Timeline" description={`${active.timeline.length} clips — track 1 exports in order`} />

            <div className="relative h-6 bg-zinc-50 rounded overflow-hidden border border-zinc-100">
              {Array.from({ length: Math.ceil(totalDuration) + 1 }, (_, i) => (
                <div
                  key={i}
                  className="absolute top-0 h-full border-l border-zinc-200"
                  style={{ left: `${(i / totalDuration) * 100}%` }}
                >
                  <span className="text-[8px] text-zinc-500 ml-1">{i}s</span>
                </div>
              ))}
              <div
                className="absolute top-0 w-0.5 h-full bg-zinc-900 z-10"
                style={{ left: `${(playhead / totalDuration) * 100}%` }}
              />
            </div>

            <div className="space-y-1">
              {[0, 1].map((track) => {
                const trackClips = active.timeline.filter((c) => c.track === track);
                if (trackClips.length === 0 && track > 0) return null;
                return (
                  <div
                    key={track}
                    className="relative h-12 bg-zinc-50 rounded overflow-hidden border border-zinc-100"
                  >
                    <span className="absolute left-1 top-1 text-[8px] text-zinc-500 z-10">
                      {track === 0 ? "Video" : "Audio"}
                    </span>
                    {trackClips.map((clip) => {
                      const Icon = CLIP_TYPE_ICONS[clip.type] || Film;
                      const left = (clip.start_s / totalDuration) * 100;
                      const width = ((clip.end_s - clip.start_s) / totalDuration) * 100;
                      return (
                        <div
                          key={clip.id}
                          className={`absolute top-1 bottom-1 rounded flex items-center gap-1 px-2 cursor-pointer group ${
                            TRACK_COLORS[track % TRACK_COLORS.length]
                          } border border-zinc-200 hover:border-zinc-400 transition`}
                          style={{
                            left: `${left}%`,
                            width: `${Math.max(width, 2)}%`,
                          }}
                          title={`${clip.label || clip.type}`}
                        >
                          <Icon className="h-3 w-3 text-zinc-700 shrink-0" />
                          <span className="text-[9px] text-zinc-700 truncate">
                            {clip.label || clip.type}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                );
              })}
            </div>

            <div className="space-y-1 mt-3">
              {active.timeline.map((clip, i) => (
                <div
                  key={clip.id}
                  className="flex flex-wrap items-center gap-2 p-2 rounded-lg bg-zinc-50 border border-zinc-100 text-[11px]"
                >
                  <GripVertical className="h-3 w-3 text-zinc-400" />
                  <span className="text-zinc-500 w-5">#{i + 1}</span>
                  <span className="text-zinc-600 uppercase w-12">{clip.type}</span>
                  <input
                    className="flex-1 min-w-[120px] px-2 py-1 rounded bg-white border border-zinc-200 text-zinc-800 text-[11px]"
                    value={clip.label || ""}
                    onChange={(e) => updateClip(clip.id, { label: e.target.value })}
                    placeholder="Label / text overlay"
                  />
                  {clip.type !== "text" && (
                    <>
                      <input
                        className="flex-1 min-w-[140px] px-2 py-1 rounded bg-white border border-zinc-200 text-zinc-800 text-[11px]"
                        value={clip.src || ""}
                        onChange={(e) => updateClip(clip.id, { src: e.target.value })}
                        placeholder="Media URL or upload"
                      />
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={uploadingClipId === clip.id}
                        onClick={() => triggerUpload(clip.id)}
                      >
                        {uploadingClipId === clip.id ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : (
                          <Upload className="h-3 w-3" />
                        )}
                      </Button>
                    </>
                  )}
                  <input
                    className="w-14 px-2 py-1 rounded bg-white border border-zinc-200 text-zinc-800 text-[11px] text-right"
                    type="number"
                    step="0.1"
                    value={clip.start_s}
                    onChange={(e) => updateClip(clip.id, { start_s: Number(e.target.value) })}
                  />
                  <span className="text-zinc-400">→</span>
                  <input
                    className="w-14 px-2 py-1 rounded bg-white border border-zinc-200 text-zinc-800 text-[11px] text-right"
                    type="number"
                    step="0.1"
                    value={clip.end_s}
                    onChange={(e) => updateClip(clip.id, { end_s: Number(e.target.value) })}
                  />
                  <select
                    className="px-2 py-1 rounded bg-white border border-zinc-200 text-zinc-800 text-[11px]"
                    value={clip.track}
                    onChange={(e) => updateClip(clip.id, { track: Number(e.target.value) })}
                  >
                    <option value={0}>Video</option>
                    <option value={1}>Audio</option>
                  </select>
                  <button
                    onClick={() => removeClip(clip.id)}
                    className="p-1 text-zinc-500 hover:text-red-500"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
          </Card>
        </>
      )}
    </AppPage>
  );
}
