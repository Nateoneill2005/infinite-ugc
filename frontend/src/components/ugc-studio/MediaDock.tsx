import { useEffect, useRef, useState } from "react";
import {
  Check,
  Image as ImageIcon,
  Mic,
  Upload,
  User,
  Video,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { avatars, avatarImageUrl, library } from "@/lib/api";
import { toast } from "@/components/ui";
import { MusicGenrePicker } from "./MusicGenrePicker";
import type { MusicSelection, MusicVibeHints, StudioMediaRef } from "./types";

export function MediaDock({
  open,
  onClose,
  selected,
  onChange,
  musicSelection,
  onMusicChange,
  videoDurationS = 30,
  vibeHints,
  videoPath,
}: {
  open: boolean;
  onClose: () => void;
  selected: StudioMediaRef[];
  onChange: (refs: StudioMediaRef[]) => void;
  musicSelection?: MusicSelection | null;
  onMusicChange?: (sel: MusicSelection | null) => void;
  videoDurationS?: number;
  vibeHints?: MusicVibeHints;
  /** Server path for adaptive volume (e.g. data/output/.../clip.mp4) */
  videoPath?: string | null;
}) {
  const [avatarList, setAvatarList] = useState<
    { id: string; url: string; filename: string; label?: string; source?: string }[]
  >([]);
  const [builtinList, setBuiltinList] = useState<
    { id: string; url: string; filename: string; label?: string; source?: string }[]
  >([]);
  const [loading, setLoading] = useState(false);
  const [avatarUploading, setAvatarUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const actorPhotoRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    Promise.all([
      avatars.listGenerated(),
      avatars.listBuiltin().catch(() => ({ actors: [], count: 0 })),
    ])
      .then(([generated, builtinRes]) => {
        setAvatarList(generated);
        setBuiltinList(
          (builtinRes.actors || []).map((a) => ({
            id: a.id,
            url: a.url,
            filename: a.filename,
            label: a.label,
            source: "builtin" as const,
          })),
        );
      })
      .catch(() => {
        setAvatarList([]);
        setBuiltinList([]);
      })
      .finally(() => setLoading(false));
  }, [open]);

  function toggleAvatar(item: {
    id: string;
    url: string;
    filename: string;
    label?: string;
    source?: string;
  }) {
    const id = `avatar-${item.id}`;
    const exists = selected.find((r) => r.id === id);
    if (exists) {
      onChange(selected.filter((r) => r.id !== id));
      return;
    }
    const isBuiltin = item.source === "builtin";
    onChange([
      ...selected,
      {
        id,
        type: "avatar",
        label: item.label || item.filename || "Avatar",
        url: item.url,
        serverPath: isBuiltin
          ? `data/avatars/builtin/${item.filename}`
          : `data/avatars/${item.filename}`,
      },
    ]);
  }

  async function handleActorPhotoUpload(files: FileList | null) {
    if (!files?.length) return;
    const images = Array.from(files).filter((f) => f.type.startsWith("image/"));
    if (!images.length) {
      toast({ title: "Choose a photo (PNG, JPG, or WebP)", tone: "amber" });
      return;
    }
    setAvatarUploading(true);
    try {
      const res = await avatars.uploadPhotos(images);
      const added = res.avatars.map((a) => ({
        id: a.id,
        url: a.url,
        filename: a.filename,
        label: a.label,
      }));
      setAvatarList((prev) => {
        const seen = new Set(prev.map((p) => p.id));
        return [...added.filter((a) => !seen.has(a.id)), ...prev];
      });
      const newRefs = added.map((item) => ({
        id: `avatar-${item.id}`,
        type: "avatar" as const,
        label: item.label || item.filename || "Avatar",
        url: item.url,
        serverPath: `data/avatars/${item.filename}`,
      }));
      const existingIds = new Set(selected.map((r) => r.id));
      onChange([...selected, ...newRefs.filter((r) => !existingIds.has(r.id))]);
      toast({
        title: `${res.count} actor photo${res.count > 1 ? "s" : ""} added`,
        description: "Selected for face reference in Build.",
        tone: "emerald",
      });
    } catch (e) {
      toast({ title: "Actor photo upload failed", description: String(e), tone: "rose" });
    } finally {
      setAvatarUploading(false);
    }
  }

  function isSelected(id: string) {
    return selected.some((r) => r.id === id);
  }

  async function handleFiles(files: FileList | null) {
    if (!files?.length) return;
    const list = Array.from(files);
    const images = list.filter((f) => f.type.startsWith("image/"));
    const videos = list.filter((f) => f.type.startsWith("video/"));
    const audios = list.filter((f) => f.type.startsWith("audio/"));

    if (images.length) {
      try {
        const res = await library.uploadImages(images);
        const added: StudioMediaRef[] = images.map((f, i) => ({
          id: `lib-${res.ids[i] ?? Date.now()}-${i}`,
          type: "image" as const,
          label: f.name,
          url: library.imageUrl(res.ids[i]),
          libraryImageId: res.ids[i],
        }));
        onChange([...selected, ...added]);
        toast({
          title: `${images.length} image${images.length > 1 ? "s" : ""} added`,
          tone: "emerald",
        });
      } catch (e) {
        toast({ title: "Image upload failed", description: String(e), tone: "rose" });
      }
    }

    if (videos.length) {
      try {
        const res = await library.uploadVideos(videos);
        const added: StudioMediaRef[] = res.videos.map((row, i) => ({
          id: `vid-${Date.now()}-${i}`,
          type: "video" as const,
          label: videos[i]?.name || row.filename,
          url: library.videoUrl(row.path),
          serverPath: row.path,
        }));
        onChange([...selected, ...added]);
        toast({
          title: `${videos.length} video${videos.length > 1 ? "s" : ""} uploaded`,
          description: "Music can analyze vibe and auto volume from your clip.",
          tone: "emerald",
        });
      } catch (e) {
        toast({ title: "Video upload failed", description: String(e), tone: "rose" });
      }
    }

    for (const f of audios) {
      const url = URL.createObjectURL(f);
      onChange([
        ...selected,
        {
          id: `local-audio-${Date.now()}-${f.name}`,
          type: "audio",
          label: f.name,
          url,
        },
      ]);
    }

    if (audios.length) {
      toast({
        title: "Audio attached",
        description: "Stored for this session.",
        tone: "emerald",
      });
    }
  }

  if (!open) return null;

  return (
    <>
      <button
        type="button"
        aria-label="Close media dock"
        className="fixed inset-0 z-40 bg-zinc-900/20"
        onClick={onClose}
      />
      <aside
        className={cn(
          "fixed top-0 right-0 bottom-0 z-50 w-full max-w-md",
          "flex flex-col bg-white border-l border-zinc-200 shadow-xl",
        )}
      >
        <div className="shrink-0 flex items-center justify-between px-4 py-3 border-b border-zinc-200">
          <div>
            <h2 className="text-sm font-semibold text-zinc-900">Reference media</h2>
            <p className="text-[10px] text-zinc-500 mt-0.5">
              Avatars from library + your uploads
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-md text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-6 bg-[#fafaf9]">
          <section>
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold flex items-center gap-1.5">
                <User className="h-3.5 w-3.5" />
                Actor library
              </h3>
              <a
                href="/avatars"
                className="text-[10px] text-[#1e40af] hover:underline"
              >
                Open full library →
              </a>
            </div>
            <label
              className={cn(
                "flex items-center justify-center gap-2 mb-3 rounded-lg border border-dashed",
                "border-zinc-300 bg-white py-3 cursor-pointer hover:border-zinc-400 hover:bg-zinc-50 transition",
                avatarUploading && "opacity-60 pointer-events-none",
              )}
            >
              <Upload className="h-4 w-4 text-zinc-500" />
              <span className="text-[11px] text-zinc-600 font-medium">
                {avatarUploading ? "Uploading…" : "Upload your actor photo"}
              </span>
              <input
                ref={actorPhotoRef}
                type="file"
                accept="image/png,image/jpeg,image/webp"
                multiple
                className="hidden"
                onChange={(e) => {
                  void handleActorPhotoUpload(e.target.files);
                  e.target.value = "";
                }}
              />
            </label>
            {loading ? (
              <p className="text-[11px] text-zinc-500">Loading avatars…</p>
            ) : avatarList.length === 0 && builtinList.length === 0 ? (
              <p className="text-[11px] text-zinc-500">
                No actors yet. Built-in library seeds on deploy; upload or generate in Actor Library.
              </p>
            ) : (
              <div className="space-y-3">
                {builtinList.length > 0 && (
                  <div>
                    <p className="text-[10px] text-emerald-800 font-medium mb-1.5">Built-in</p>
                    <div className="grid grid-cols-3 gap-2">
                      {builtinList.map((a) => {
                        const sel = isSelected(`avatar-${a.id}`);
                        return (
                          <button
                            key={`bi-${a.id}`}
                            type="button"
                            onClick={() => toggleAvatar(a)}
                            className={cn(
                              "relative aspect-square rounded-lg overflow-hidden ring-2 transition",
                              sel ? "ring-[#1e40af]" : "ring-transparent hover:ring-zinc-300",
                            )}
                          >
                            <img
                              src={avatarImageUrl(a.url)}
                              alt=""
                              className="h-full w-full object-cover"
                            />
                            <span className="absolute bottom-0 inset-x-0 bg-emerald-800/85 text-[8px] text-white text-center py-0.5">
                              Built-in
                            </span>
                            {sel && (
                              <span className="absolute top-1 right-1 rounded-full bg-zinc-900 p-0.5">
                                <Check className="h-3 w-3 text-white" />
                              </span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}
                {avatarList.length > 0 && (
                  <div>
                    {builtinList.length > 0 && (
                      <p className="text-[10px] text-zinc-500 font-medium mb-1.5">Your library</p>
                    )}
                    <div className="grid grid-cols-3 gap-2">
                      {avatarList.map((a) => {
                        const sel = isSelected(`avatar-${a.id}`);
                        return (
                          <button
                            key={a.id}
                            type="button"
                            onClick={() => toggleAvatar(a)}
                            className={cn(
                              "relative aspect-square rounded-lg overflow-hidden ring-2 transition",
                              sel ? "ring-[#1e40af]" : "ring-transparent hover:ring-zinc-300",
                            )}
                          >
                            <img
                              src={avatarImageUrl(a.url)}
                              alt=""
                              className="h-full w-full object-cover"
                            />
                            {sel && (
                              <span className="absolute top-1 right-1 rounded-full bg-zinc-900 p-0.5">
                                <Check className="h-3 w-3 text-white" />
                              </span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            )}
          </section>

          {onMusicChange && (
            <section className="rounded-xl bg-white ring-1 ring-zinc-200 p-3">
              <MusicGenrePicker
                durationS={videoDurationS}
                selection={musicSelection ?? null}
                vibeHints={vibeHints}
                videoPath={videoPath}
                onSelect={(sel) => {
                  onMusicChange(sel);
                  if (!sel) {
                    onChange(selected.filter((r) => !r.id.startsWith("music-")));
                    return;
                  }
                  const id = `music-${sel.track_id}`;
                  const ref: StudioMediaRef = {
                    id,
                    type: "audio",
                    label: `${sel.title} — ${sel.artist}`,
                    url: sel.preview_url || "",
                    musicSelection: sel,
                  };
                  onChange([
                    ...selected.filter((r) => !r.id.startsWith("music-")),
                    ref,
                  ]);
                }}
              />
            </section>
          )}

          <section>
            <h3 className="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold mb-2 flex items-center gap-1.5">
              <Upload className="h-3.5 w-3.5" />
              Upload
            </h3>
            <label
              className={cn(
                "flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed",
                "border-zinc-300 bg-white py-8 cursor-pointer hover:border-zinc-400 hover:bg-zinc-50 transition",
              )}
            >
              <ImageIcon className="h-6 w-6 text-zinc-400" />
              <span className="text-[11px] text-zinc-600">
                Images, video, or audio
              </span>
              <input
                ref={fileRef}
                type="file"
                accept="image/*,video/*,audio/*"
                multiple
                className="hidden"
                onChange={(e) => {
                  handleFiles(e.target.files);
                  e.target.value = "";
                }}
              />
            </label>
            <div className="flex gap-3 mt-2 text-[9px] text-zinc-500">
              <span className="flex items-center gap-1">
                <ImageIcon className="h-3 w-3" /> Images → library
              </span>
              <span className="flex items-center gap-1">
                <Video className="h-3 w-3" /> Video session
              </span>
              <span className="flex items-center gap-1">
                <Mic className="h-3 w-3" /> Audio session
              </span>
            </div>
          </section>

          {selected.length > 0 && (
            <section>
              <h3 className="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold mb-2">
                Selected ({selected.length})
              </h3>
              <ul className="space-y-1.5">
                {selected.map((r) => (
                  <li
                    key={r.id}
                    className="flex items-center gap-2 rounded-lg bg-white ring-1 ring-zinc-200 px-2 py-1.5 text-[11px] text-zinc-600"
                  >
                    <span className="truncate flex-1">{r.label}</span>
                    <button
                      type="button"
                      className="text-zinc-400 hover:text-rose-600"
                      onClick={() =>
                        onChange(selected.filter((x) => x.id !== r.id))
                      }
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </aside>
    </>
  );
}
