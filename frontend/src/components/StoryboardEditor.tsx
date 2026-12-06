/** Storyboard editor — scene-by-scene review, edit, reorder, delete. */
import { useState, useCallback } from "react";
import {
  GripVertical,
  Trash2,
  Plus,
  ChevronDown,
  ChevronUp,
  Film,
  ImageIcon,
  Type,
  Clock,
  Pencil,
  Check,
  X,
} from "lucide-react";
import { Button, Card, SectionHeader, toast } from "@/components/ui";
import type { Scene } from "@/lib/api";

interface StoryboardEditorProps {
  scenes: Scene[];
  title: string;
  onChange: (scenes: Scene[], title: string) => void;
  readOnly?: boolean;
}

const DEFAULT_SCENE: Scene = {
  image_prompt: "",
  motion_prompt: "",
  duration: 5,
};

export function StoryboardEditor({
  scenes,
  title,
  onChange,
  readOnly = false,
}: StoryboardEditorProps) {
  const [editingTitle, setEditingTitle] = useState(false);
  const [titleDraft, setTitleDraft] = useState(title);
  const [expandedIdx, setExpandedIdx] = useState<number | null>(
    scenes.length > 0 ? 0 : null,
  );

  function updateScene(idx: number, patch: Partial<Scene>) {
    const next = scenes.map((s, i) =>
      i === idx ? { ...s, ...patch } : s,
    );
    onChange(next, title);
  }

  function removeScene(idx: number) {
    if (scenes.length <= 1) {
      toast({ title: "Need at least 1 scene", tone: "amber" });
      return;
    }
    onChange(
      scenes.filter((_, i) => i !== idx),
      title,
    );
    if (expandedIdx === idx) setExpandedIdx(null);
    else if (expandedIdx !== null && expandedIdx > idx)
      setExpandedIdx(expandedIdx - 1);
  }

  function addScene() {
    const next = [...scenes, { ...DEFAULT_SCENE }];
    onChange(next, title);
    setExpandedIdx(next.length - 1);
  }

  const moveScene = useCallback(
    (from: number, dir: -1 | 1) => {
      const to = from + dir;
      if (to < 0 || to >= scenes.length) return;
      const next = [...scenes];
      [next[from], next[to]] = [next[to], next[from]];
      onChange(next, title);
      setExpandedIdx(to);
    },
    [scenes, title, onChange],
  );

  function commitTitle() {
    if (titleDraft.trim()) {
      onChange(scenes, titleDraft.trim());
    }
    setEditingTitle(false);
  }

  const totalDuration = scenes.reduce((sum, s) => sum + (s.duration || 5), 0);

  return (
    <div className="space-y-4">
      {/* Title */}
      <div className="flex items-center gap-2">
        {editingTitle ? (
          <div className="flex items-center gap-2 flex-1">
            <input
              value={titleDraft}
              onChange={(e) => setTitleDraft(e.target.value)}
              className="input flex-1 text-lg font-semibold"
              autoFocus
              onKeyDown={(e) => {
                if (e.key === "Enter") commitTitle();
                if (e.key === "Escape") {
                  setTitleDraft(title);
                  setEditingTitle(false);
                }
              }}
            />
            <button onClick={commitTitle} className="p-1 text-emerald-400 hover:text-emerald-300">
              <Check className="h-4 w-4" />
            </button>
            <button
              onClick={() => {
                setTitleDraft(title);
                setEditingTitle(false);
              }}
              className="p-1 text-zinc-500 hover:text-zinc-700"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        ) : (
          <div className="flex items-center gap-2 group flex-1 min-w-0">
            <h2 className="text-lg font-semibold text-zinc-900 truncate">
              {title}
            </h2>
            {!readOnly && (
              <button
                onClick={() => {
                  setTitleDraft(title);
                  setEditingTitle(true);
                }}
                className="opacity-0 group-hover:opacity-100 p-1 text-zinc-500 hover:text-zinc-800 transition"
              >
                <Pencil className="h-3 w-3" />
              </button>
            )}
          </div>
        )}
        <div className="flex items-center gap-3 text-[11px] text-zinc-500 shrink-0 tnum">
          <span className="inline-flex items-center gap-1">
            <Film className="h-3 w-3" />
            {scenes.length} scene{scenes.length !== 1 ? "s" : ""}
          </span>
          <span className="inline-flex items-center gap-1">
            <Clock className="h-3 w-3" />
            ~{totalDuration}s
          </span>
        </div>
      </div>

      {/* Scene cards */}
      <div className="space-y-2">
        {scenes.map((scene, idx) => {
          const isExpanded = expandedIdx === idx;
          return (
            <Card
              key={idx}
              className={`overflow-hidden transition-all ${
                isExpanded ? "ring-1 ring-zinc-300" : ""
              }`}
            >
              {/* Header */}
              <button
                onClick={() => setExpandedIdx(isExpanded ? null : idx)}
                className="w-full flex items-center gap-3 px-4 py-3 hover:bg-zinc-50 transition text-left"
              >
                <div className="flex items-center gap-1 text-zinc-600">
                  {!readOnly && (
                    <GripVertical className="h-3.5 w-3.5 cursor-grab" />
                  )}
                  <span className="w-6 h-6 rounded-md bg-zinc-100 text-[#1e40af] text-[11px] font-bold flex items-center justify-center">
                    {idx + 1}
                  </span>
                </div>
                <div className="flex-1 min-w-0">
                  <div className="text-[12px] text-zinc-700 truncate">
                    {scene.image_prompt || "(empty scene)"}
                  </div>
                </div>
                <span className="text-[10px] text-zinc-600 tnum shrink-0">
                  {scene.duration || 5}s
                </span>
                {isExpanded ? (
                  <ChevronUp className="h-3.5 w-3.5 text-zinc-500" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5 text-zinc-500" />
                )}
              </button>

              {/* Expanded editor */}
              {isExpanded && (
                <div className="px-4 pb-4 space-y-3 border-t border-white/[0.04]">
                  {/* Image prompt */}
                  <div className="pt-3">
                    <label className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold flex items-center gap-1.5 mb-1">
                      <ImageIcon className="h-3 w-3" />
                      Image prompt
                    </label>
                    <textarea
                      value={scene.image_prompt}
                      onChange={(e) =>
                        updateScene(idx, { image_prompt: e.target.value })
                      }
                      readOnly={readOnly}
                      rows={3}
                      className="w-full bg-zinc-50 ring-1 ring-zinc-200 rounded-md px-3 py-2 text-[12px] text-zinc-800 placeholder-zinc-600 focus:outline-none focus:ring-zinc-900/10 resize-none"
                      placeholder="Describe what the scene looks like..."
                    />
                  </div>

                  {/* Motion / dialogue prompt */}
                  <div>
                    <label className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold flex items-center gap-1.5 mb-1">
                      <Type className="h-3 w-3" />
                      Motion / dialogue prompt
                    </label>
                    <textarea
                      value={scene.motion_prompt}
                      onChange={(e) =>
                        updateScene(idx, { motion_prompt: e.target.value })
                      }
                      readOnly={readOnly}
                      rows={4}
                      className="w-full bg-zinc-50 ring-1 ring-zinc-200 rounded-md px-3 py-2 text-[12px] text-zinc-800 placeholder-zinc-600 focus:outline-none focus:ring-zinc-900/10 resize-none"
                      placeholder="Camera movement, character dialogue, actions..."
                    />
                  </div>

                  {/* Duration + actions */}
                  <div className="flex items-center justify-between gap-4">
                    <div className="flex items-center gap-2">
                      <label className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">
                        Duration
                      </label>
                      <div className="flex items-center ring-1 ring-zinc-200 rounded-md overflow-hidden">
                        {[3, 5, 8, 10].map((d) => (
                          <button
                            key={d}
                            onClick={() => updateScene(idx, { duration: d })}
                            disabled={readOnly}
                            className={`px-2.5 py-1 text-[11px] font-medium transition ${
                              scene.duration === d
                                ? "bg-zinc-100 text-zinc-700"
                                : "text-zinc-500 hover:text-zinc-700 hover:bg-zinc-50"
                            }`}
                          >
                            {d}s
                          </button>
                        ))}
                      </div>
                    </div>

                    {!readOnly && (
                      <div className="flex items-center gap-1">
                        <button
                          onClick={() => moveScene(idx, -1)}
                          disabled={idx === 0}
                          className="p-1.5 rounded text-zinc-500 hover:text-zinc-800 disabled:opacity-30 transition"
                          title="Move up"
                        >
                          <ChevronUp className="h-3.5 w-3.5" />
                        </button>
                        <button
                          onClick={() => moveScene(idx, 1)}
                          disabled={idx === scenes.length - 1}
                          className="p-1.5 rounded text-zinc-500 hover:text-zinc-800 disabled:opacity-30 transition"
                          title="Move down"
                        >
                          <ChevronDown className="h-3.5 w-3.5" />
                        </button>
                        <button
                          onClick={() => removeScene(idx)}
                          className="p-1.5 rounded text-zinc-500 hover:text-rose-400 hover:bg-rose-500/10 transition"
                          title="Delete scene"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </Card>
          );
        })}
      </div>

      {/* Add scene */}
      {!readOnly && scenes.length < 8 && (
        <button
          onClick={addScene}
          className="w-full flex items-center justify-center gap-2 py-3 rounded-lg border border-dashed border-zinc-300 text-[12px] text-zinc-400 hover:border-violet-500/40 hover:text-zinc-700 hover:bg-zinc-50 transition"
        >
          <Plus className="h-3.5 w-3.5" />
          Add scene
        </button>
      )}
    </div>
  );
}
