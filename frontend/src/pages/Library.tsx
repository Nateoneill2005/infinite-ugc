/** Image Library — folders + image grid, upload, generate with GPT Image 2. */
import { useEffect, useState, useRef } from "react";
import {
  Plus,
  FolderOpen,
  Upload,
  Trash2,
  ArrowLeft,
  Sparkles,
  ImageIcon,
  Search,
  Loader2,
  X,
  MoveRight,
  ChevronDown,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  library as api,
  type LibraryFolder,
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

type View = "folders" | "folder" | "generate";

export default function LibraryPage() {
  const [view, setView] = useState<View>("folders");
  const [folders, setFolders] = useState<LibraryFolder[] | null>(null);
  const [images, setImages] = useState<LibraryImage[] | null>(null);
  const [activeFolderId, setActiveFolderId] = useState<number | null>(null);
  const [activeFolder, setActiveFolder] = useState<LibraryFolder | null>(null);
  const [search, setSearch] = useState("");

  // Create folder
  const [creating, setCreating] = useState(false);
  const [folderName, setFolderName] = useState("");

  // Generate
  const [genPrompts, setGenPrompts] = useState<string[]>([""]);
  const [genFolderId, setGenFolderId] = useState<number | null>(null);
  const [genSize, setGenSize] = useState("1024x1536");
  const [genQuality, setGenQuality] = useState("high");
  const [genBusy, setGenBusy] = useState(false);

  // Upload
  const fileRef = useRef<HTMLInputElement>(null);

  // Move image
  const [movingImgId, setMovingImgId] = useState<number | null>(null);

  useEffect(() => {
    loadFolders();
  }, []);

  function loadFolders() {
    api.listFolders().then(setFolders).catch(() => setFolders([]));
  }

  function openFolder(f: LibraryFolder) {
    setActiveFolderId(f.id);
    setActiveFolder(f);
    setView("folder");
    setImages(null);
    api.listImages(f.id).then(setImages).catch(() => setImages([]));
  }

  function openAllImages() {
    setActiveFolderId(null);
    setActiveFolder(null);
    setView("folder");
    setImages(null);
    api.listImages().then(setImages).catch(() => setImages([]));
  }

  async function handleCreateFolder() {
    if (!folderName.trim()) return;
    try {
      await api.createFolder(folderName.trim());
      toast({ title: "Folder created", tone: "emerald" });
      setCreating(false);
      setFolderName("");
      loadFolders();
    } catch {
      toast({ title: "Create failed", tone: "rose" });
    }
  }

  async function handleDeleteFolder(id: number) {
    try {
      await api.deleteFolder(id);
      toast({ title: "Folder deleted", tone: "amber" });
      loadFolders();
    } catch {
      toast({ title: "Delete failed", tone: "rose" });
    }
  }

  async function handleUpload(files: FileList | null) {
    if (!files?.length) return;
    try {
      const r = await api.uploadImages(
        Array.from(files),
        activeFolderId ?? undefined,
      );
      toast({
        title: `${r.ids.length} image${r.ids.length !== 1 ? "s" : ""} uploaded`,
        tone: "emerald",
      });
      // Refresh
      const fid = activeFolderId ?? undefined;
      api.listImages(fid).then(setImages);
      loadFolders();
    } catch {
      toast({ title: "Upload failed", tone: "rose" });
    }
  }

  async function handleDeleteImage(id: number) {
    try {
      await api.deleteImage(id);
      setImages((prev) => prev?.filter((i) => i.id !== id) ?? null);
      loadFolders();
    } catch {
      toast({ title: "Delete failed", tone: "rose" });
    }
  }

  async function handleMoveImage(imgId: number, folderId: number | null) {
    try {
      await api.moveImage(imgId, folderId);
      setImages((prev) => prev?.filter((i) => i.id !== imgId) ?? null);
      setMovingImgId(null);
      loadFolders();
      toast({ title: "Moved", tone: "emerald" });
    } catch {
      toast({ title: "Move failed", tone: "rose" });
    }
  }

  async function handleGenerate() {
    const validPrompts = genPrompts.filter((p) => p.trim());
    if (validPrompts.length === 0) return;
    setGenBusy(true);
    try {
      const r = await api.generate(validPrompts, {
        folder_id: genFolderId ?? undefined,
        size: genSize,
        quality: genQuality,
      });
      const ok = r.images.filter((i) => i.id);
      const failed = r.images.filter((i) => i.error);
      toast({
        title: `${ok.length} generated${failed.length ? `, ${failed.length} failed` : ""}`,
        tone: ok.length > 0 ? "emerald" : "rose",
      });
      if (ok.length > 0) {
        loadFolders();
        // If viewing a folder, refresh it
        if (genFolderId != null) {
          openFolder({ id: genFolderId, name: "", description: "", cover_image_id: null, image_count: 0, created_at: 0 });
        }
      }
    } catch (e) {
      toast({
        title: "Generation failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    } finally {
      setGenBusy(false);
    }
  }

  // ── Generate view ────────────────────────────────────────────
  if (view === "generate") {
    return (
      <BlurFade delay={0.05} inView>
      <div className="px-6 py-6 max-w-[900px] mx-auto space-y-6">
        <div>
          <button
            onClick={() => setView("folders")}
            className="inline-flex items-center gap-1.5 text-[12px] text-zinc-500 hover:text-zinc-800 mb-3 transition"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to library
          </button>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Generate images
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            GPT Image 2 — up to 10 images per batch
          </p>
        </div>

        <Card className="p-5 space-y-4">
          {/* Prompts */}
          <div>
            <SectionHeader
              title="Prompts"
              description="One prompt per image. Add slides for carousels."
            />
            <div className="space-y-2 mt-2">
              {genPrompts.map((p, idx) => (
                <div key={idx} className="flex items-start gap-2">
                  <span className="w-6 h-6 rounded-md bg-zinc-100 text-[#1e40af] text-[11px] font-bold flex items-center justify-center shrink-0 mt-1">
                    {idx + 1}
                  </span>
                  <textarea
                    value={p}
                    onChange={(e) => {
                      const next = [...genPrompts];
                      next[idx] = e.target.value;
                      setGenPrompts(next);
                    }}
                    rows={2}
                    className="flex-1 bg-zinc-50 ring-1 ring-zinc-200 rounded-md px-3 py-2 text-[12px] text-zinc-800 placeholder-zinc-600 focus:outline-none focus:ring-zinc-900/10 resize-none"
                    placeholder={`Image ${idx + 1} prompt...`}
                  />
                  {genPrompts.length > 1 && (
                    <button
                      onClick={() =>
                        setGenPrompts(genPrompts.filter((_, i) => i !== idx))
                      }
                      className="p-1.5 text-zinc-600 hover:text-rose-400 transition mt-1"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              ))}
            </div>
            {genPrompts.length < 10 && (
              <button
                onClick={() => setGenPrompts([...genPrompts, ""])}
                className="mt-2 w-full flex items-center justify-center gap-1.5 py-2 rounded-lg border border-dashed border-zinc-300 text-[11px] text-zinc-400 hover:border-violet-500/40 hover:text-zinc-700 transition"
              >
                <Plus className="h-3 w-3" /> Add slide
              </button>
            )}
          </div>

          {/* Settings */}
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-1 block">
                Size
              </label>
              <select
                value={genSize}
                onChange={(e) => setGenSize(e.target.value)}
                className="input w-full text-[12px]"
              >
                <option value="1024x1536">Portrait (1024×1536)</option>
                <option value="1024x1024">Square (1024×1024)</option>
                <option value="1536x1024">Landscape (1536×1024)</option>
                <option value="auto">Auto</option>
              </select>
            </div>
            <div>
              <label className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-1 block">
                Quality
              </label>
              <select
                value={genQuality}
                onChange={(e) => setGenQuality(e.target.value)}
                className="input w-full text-[12px]"
              >
                <option value="high">High (~$0.08)</option>
                <option value="medium">Medium (~$0.04)</option>
                <option value="low">Low (~$0.02)</option>
              </select>
            </div>
            <div>
              <label className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-1 block">
                Save to folder
              </label>
              <select
                value={genFolderId ?? ""}
                onChange={(e) =>
                  setGenFolderId(e.target.value ? Number(e.target.value) : null)
                }
                className="input w-full text-[12px]"
              >
                <option value="">Unsorted</option>
                {folders?.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Generate button */}
          <div className="flex justify-end pt-2">
            <Button
              variant="primary"
              size="lg"
              onClick={handleGenerate}
              loading={genBusy}
              disabled={genPrompts.every((p) => !p.trim())}
              icon={!genBusy && <Sparkles className="h-3.5 w-3.5" />}
            >
              Generate {genPrompts.filter((p) => p.trim()).length} image
              {genPrompts.filter((p) => p.trim()).length !== 1 ? "s" : ""}
            </Button>
          </div>
        </Card>
      </div>
      </BlurFade>
    );
  }

  // ── Folder view (images) ─────────────────────────────────────
  if (view === "folder") {
    return (
      <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
        <div className="flex items-center justify-between gap-4">
          <div>
            <button
              onClick={() => {
                setView("folders");
                setImages(null);
              }}
              className="inline-flex items-center gap-1.5 text-[12px] text-zinc-500 hover:text-zinc-800 mb-2 transition"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> All folders
            </button>
            <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
              {activeFolder?.name ?? "All images"}
            </h1>
          </div>
          <div className="flex items-center gap-2">
            <input
              ref={fileRef}
              type="file"
              accept="image/*"
              multiple
              className="hidden"
              onChange={(e) => handleUpload(e.target.files)}
            />
            <Button
              variant="secondary"
              size="md"
              icon={<Upload className="h-3.5 w-3.5" />}
              onClick={() => fileRef.current?.click()}
            >
              Upload
            </Button>
          </div>
        </div>

        {images === null ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3">
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <Skeleton key={i} className="aspect-[4/5] rounded-xl" />
            ))}
          </div>
        ) : images.length === 0 ? (
          <EmptyState
            icon={<ImageIcon className="h-5 w-5" />}
            title="No images yet"
            description="Upload or generate images to get started"
          />
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3">
            {images.map((img) => (
              <div
                key={img.id}
                className="group relative rounded-xl overflow-hidden ring-1 ring-zinc-200 bg-ink-900/40"
              >
                <img
                  src={api.imageUrl(img.id)}
                  alt={img.prompt || img.filename}
                  className="w-full aspect-[4/5] object-cover"
                  loading="lazy"
                />
                {/* Overlay */}
                <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-transparent to-transparent opacity-0 group-hover:opacity-100 transition-opacity">
                  <div className="absolute bottom-0 left-0 right-0 p-2">
                    {img.prompt && (
                      <div className="text-[10px] text-zinc-700 line-clamp-2 mb-1.5">
                        {img.prompt}
                      </div>
                    )}
                    <div className="flex items-center gap-1">
                      {/* Move */}
                      {movingImgId === img.id ? (
                        <div className="flex items-center gap-1 flex-1">
                          <select
                            className="input text-[10px] flex-1 py-0.5"
                            defaultValue=""
                            onChange={(e) => {
                              const fid = e.target.value
                                ? Number(e.target.value)
                                : null;
                              handleMoveImage(img.id, fid);
                            }}
                          >
                            <option value="">Unsorted</option>
                            {folders
                              ?.filter((f) => f.id !== activeFolderId)
                              .map((f) => (
                                <option key={f.id} value={f.id}>
                                  {f.name}
                                </option>
                              ))}
                          </select>
                          <button
                            onClick={() => setMovingImgId(null)}
                            className="p-1 text-zinc-400"
                          >
                            <X className="h-3 w-3" />
                          </button>
                        </div>
                      ) : (
                        <>
                          <button
                            onClick={() => setMovingImgId(img.id)}
                            className="p-1.5 rounded bg-white/10 text-zinc-700 hover:text-white transition"
                            title="Move to folder"
                          >
                            <MoveRight className="h-3 w-3" />
                          </button>
                          <button
                            onClick={() => handleDeleteImage(img.id)}
                            className="p-1.5 rounded bg-white/10 text-zinc-700 hover:text-rose-400 transition"
                            title="Delete"
                          >
                            <Trash2 className="h-3 w-3" />
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                </div>
                {/* Source badge */}
                {img.source !== "upload" && (
                  <span className="absolute top-1.5 right-1.5 text-[8px] px-1.5 py-0.5 rounded-full bg-zinc-100 text-zinc-700 ring-1 ring-zinc-300">
                    {img.source === "gpt_image_2" ? "GPT" : img.source}
                  </span>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }

  // ── Folders view (default) ───────────────────────────────────
  return (
    <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Image Library
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Organize images into folders for story sequences and carousels
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="secondary"
            size="md"
            icon={<Sparkles className="h-3.5 w-3.5" />}
            onClick={() => setView("generate")}
          >
            Generate
          </Button>
          <Button
            variant="primary"
            size="md"
            icon={<Plus className="h-3.5 w-3.5" />}
            onClick={() => setCreating(true)}
          >
            New folder
          </Button>
        </div>
      </div>

      {/* Create folder form */}
      {creating && (
        <Card className="p-4 space-y-3">
          <SectionHeader title="New folder" />
          <input
            value={folderName}
            onChange={(e) => setFolderName(e.target.value)}
            placeholder="Folder name (e.g. 'Shrek Episode 5 Scenes')"
            className="input w-full"
            autoFocus
            onKeyDown={(e) => e.key === "Enter" && handleCreateFolder()}
          />
          <div className="flex justify-end gap-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setCreating(false);
                setFolderName("");
              }}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              disabled={!folderName.trim()}
              onClick={handleCreateFolder}
            >
              Create
            </Button>
          </div>
        </Card>
      )}

      {/* "All images" tile + folder grid */}
      {folders === null ? (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
          {[1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-36 rounded-xl" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
          {/* All images tile */}
          <button
            onClick={openAllImages}
            className="group rounded-xl ring-1 ring-zinc-200 hover:ring-zinc-300 bg-ink-900/40 hover:bg-ink-900/60 transition-all p-5 text-left"
          >
            <div className="p-2.5 rounded-lg bg-zinc-100 w-fit mb-3">
              <ImageIcon className="h-5 w-5 text-zinc-400 group-hover:text-[#1e40af] transition" />
            </div>
            <div className="text-[13px] font-semibold text-zinc-900">
              All images
            </div>
            <div className="text-[11px] text-zinc-500 mt-0.5">
              Browse everything
            </div>
          </button>

          {/* Folder tiles */}
          {folders.map((f) => (
            <div key={f.id} className="group relative">
              <button
                onClick={() => openFolder(f)}
                className="w-full rounded-xl ring-1 ring-zinc-200 hover:ring-zinc-300 bg-ink-900/40 hover:bg-ink-900/60 transition-all p-5 text-left"
              >
                <div className="p-2.5 rounded-lg bg-zinc-100 w-fit mb-3">
                  <FolderOpen className="h-5 w-5 text-[#1e40af]" />
                </div>
                <div className="text-[13px] font-semibold text-zinc-900 truncate">
                  {f.name}
                </div>
                <div className="text-[11px] text-zinc-500 mt-0.5">
                  {f.image_count} image{f.image_count !== 1 ? "s" : ""}
                </div>
              </button>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  handleDeleteFolder(f.id);
                }}
                className="absolute top-2 right-2 p-1.5 rounded-md text-zinc-600 hover:text-rose-400 hover:bg-rose-500/10 opacity-0 group-hover:opacity-100 transition"
                title="Delete folder"
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}