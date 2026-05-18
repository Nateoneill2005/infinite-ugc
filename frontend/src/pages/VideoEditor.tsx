/** Video Editor — timeline-based editor for assembling ad creatives. */
import { useState, useEffect, useCallback } from "react";
import {
  Plus, Trash2, Play, Pause, Film, Music, Type as TypeIcon, Image,
  GripVertical, Settings2,
} from "lucide-react";
import {
  editor, type EditorProject, type TimelineClip,
} from "@/lib/api";
import { Button, Card, SectionHeader, toast } from "@/components/ui";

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

  const load = useCallback(async () => {
    const data = await editor.list();
    setProjects(data);
  }, []);

  useEffect(() => { load(); }, [load]);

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

  async function handleDelete(id: number) {
    await editor.delete(id);
    if (active?.id === id) setActive(null);
    toast({ title: "Deleted", tone: "amber" });
    load();
  }

  const totalDuration = active
    ? Math.max(1, ...active.timeline.map((c) => c.end_s))
    : 10;

  return (
    <div className="px-6 py-6 max-w-[1400px] mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">
            Video Editor
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Timeline editor — assemble clips, B-roll, music, text overlays
          </p>
        </div>
        <Button onClick={() => setCreating(true)}>
          <Plus className="h-3.5 w-3.5 mr-1" /> New Project
        </Button>
      </div>

      {creating && (
        <Card className="p-4 flex gap-2 items-end">
          <input
            className="flex-1 px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
            placeholder="Project name"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleCreate()}
          />
          <Button onClick={handleCreate}>Create</Button>
          <Button variant="ghost" onClick={() => setCreating(false)}>Cancel</Button>
        </Card>
      )}

      {/* Project selector */}
      <div className="flex gap-2 overflow-x-auto pb-1">
        {projects.map((p) => (
          <button
            key={p.id}
            onClick={() => setActive(p)}
            className={`px-3 py-2 rounded-lg text-[12px] font-medium whitespace-nowrap transition ${
              active?.id === p.id
                ? "bg-violet-500/20 text-violet-300 ring-1 ring-violet-500/40"
                : "bg-white/[0.04] text-zinc-400 hover:text-zinc-200"
            }`}
          >
            {p.name}
            <span className="ml-2 text-zinc-600">{p.duration_s.toFixed(1)}s</span>
          </button>
        ))}
      </div>

      {active && (
        <>
          {/* Toolbar */}
          <Card className="p-3 flex items-center gap-2">
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setPlaying(!playing)}
            >
              {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
            </Button>
            <span className="text-[12px] text-zinc-400 font-mono min-w-[60px]">
              {playhead.toFixed(1)}s / {totalDuration.toFixed(1)}s
            </span>
            <div className="h-4 w-px bg-white/[0.06] mx-1" />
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
            <div className="flex items-center gap-2 text-[11px] text-zinc-500">
              <Settings2 className="h-3.5 w-3.5" />
              {active.resolution_w}×{active.resolution_h} @ {active.fps}fps
            </div>
            <button
              onClick={() => handleDelete(active.id)}
              className="p-1.5 text-zinc-600 hover:text-red-400 transition"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </Card>

          {/* Timeline */}
          <Card className="p-4 space-y-2">
            <SectionHeader title="Timeline" description={`${active.timeline.length} clips`} />

            {/* Time ruler */}
            <div className="relative h-6 bg-white/[0.02] rounded overflow-hidden">
              {Array.from({ length: Math.ceil(totalDuration) + 1 }, (_, i) => (
                <div
                  key={i}
                  className="absolute top-0 h-full border-l border-white/[0.06]"
                  style={{ left: `${(i / totalDuration) * 100}%` }}
                >
                  <span className="text-[8px] text-zinc-600 ml-1">{i}s</span>
                </div>
              ))}
              {/* Playhead */}
              <div
                className="absolute top-0 w-0.5 h-full bg-violet-500 z-10"
                style={{ left: `${(playhead / totalDuration) * 100}%` }}
              />
            </div>

            {/* Tracks */}
            <div className="space-y-1">
              {[0, 1, 2].map((track) => {
                const trackClips = active.timeline.filter(
                  (c) => c.track === track,
                );
                if (trackClips.length === 0 && track > 0) return null;
                return (
                  <div
                    key={track}
                    className="relative h-12 bg-white/[0.02] rounded overflow-hidden"
                  >
                    <span className="absolute left-1 top-1 text-[8px] text-zinc-600 z-10">
                      Track {track + 1}
                    </span>
                    {trackClips.map((clip) => {
                      const Icon = CLIP_TYPE_ICONS[clip.type] || Film;
                      const left = (clip.start_s / totalDuration) * 100;
                      const width =
                        ((clip.end_s - clip.start_s) / totalDuration) * 100;
                      return (
                        <div
                          key={clip.id}
                          className={`absolute top-1 bottom-1 rounded flex items-center gap-1 px-2 cursor-pointer group ${
                            TRACK_COLORS[track % TRACK_COLORS.length]
                          } border border-white/[0.08] hover:border-white/[0.2] transition`}
                          style={{
                            left: `${left}%`,
                            width: `${Math.max(width, 2)}%`,
                          }}
                          title={`${clip.label || clip.type} (${clip.start_s.toFixed(1)}s–${clip.end_s.toFixed(1)}s)`}
                        >
                          <Icon className="h-3 w-3 text-zinc-300 shrink-0" />
                          <span className="text-[9px] text-zinc-300 truncate">
                            {clip.label || clip.type}
                          </span>
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              removeClip(clip.id);
                            }}
                            className="hidden group-hover:block ml-auto"
                          >
                            <Trash2 className="h-2.5 w-2.5 text-zinc-500 hover:text-red-400" />
                          </button>
                        </div>
                      );
                    })}
                  </div>
                );
              })}
            </div>

            {/* Clip list */}
            <div className="space-y-1 mt-3">
              {active.timeline.map((clip, i) => (
                <div
                  key={clip.id}
                  className="flex items-center gap-2 p-2 rounded-lg bg-white/[0.02] border border-white/[0.04] text-[11px]"
                >
                  <GripVertical className="h-3 w-3 text-zinc-600" />
                  <span className="text-zinc-500 w-5">#{i + 1}</span>
                  <input
                    className="flex-1 px-2 py-1 rounded bg-white/[0.04] border border-white/[0.06] text-zinc-200 text-[11px]"
                    value={clip.label || ""}
                    onChange={(e) =>
                      updateClip(clip.id, { label: e.target.value })
                    }
                    placeholder="Label"
                  />
                  <input
                    className="w-16 px-2 py-1 rounded bg-white/[0.04] border border-white/[0.06] text-zinc-200 text-[11px] text-right"
                    type="number"
                    step="0.1"
                    value={clip.start_s}
                    onChange={(e) =>
                      updateClip(clip.id, {
                        start_s: Number(e.target.value),
                      })
                    }
                  />
                  <span className="text-zinc-600">→</span>
                  <input
                    className="w-16 px-2 py-1 rounded bg-white/[0.04] border border-white/[0.06] text-zinc-200 text-[11px] text-right"
                    type="number"
                    step="0.1"
                    value={clip.end_s}
                    onChange={(e) =>
                      updateClip(clip.id, { end_s: Number(e.target.value) })
                    }
                  />
                  <select
                    className="px-2 py-1 rounded bg-white/[0.04] border border-white/[0.06] text-zinc-200 text-[11px]"
                    value={clip.track}
                    onChange={(e) =>
                      updateClip(clip.id, { track: Number(e.target.value) })
                    }
                  >
                    <option value={0}>T1</option>
                    <option value={1}>T2</option>
                    <option value={2}>T3</option>
                  </select>
                  <button
                    onClick={() => removeClip(clip.id)}
                    className="p-1 text-zinc-600 hover:text-red-400"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
