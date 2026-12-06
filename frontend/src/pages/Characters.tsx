import { useEffect, useState, useRef } from "react";
import {
  Plus,
  Trash2,
  Upload,
  Link as LinkIcon,
  User as UserIcon,
  Search,
  Mic,
  ImagePlus,
  X,
  ScanFace,
  Volume2,
  Users,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  apiMediaUrl,
  characters as charApi,
  clones as cloneApi,
  type Character,
  type Clone,
} from "@/lib/api";
import { useClientContext } from "@/hooks/useClientContext";
import { BrandFilterSelect } from "@/components/BrandSelect";
import { brandDisplayName } from "@/lib/brandLabels";
import {
  Button,
  Card,
  EmptyState,
  SectionHeader,
  Skeleton,
  toast,
} from "@/components/ui";

type Tab = "characters" | "clones";

export default function Characters({ embedded }: { embedded?: boolean } = {}) {
  const { clientId, setClientId, clientList } = useClientContext();
  const [tab, setTab] = useState<Tab>("characters");
  const [chars, setChars] = useState<Character[] | null>(null);
  const [cloneList, setCloneList] = useState<Clone[] | null>(null);
  const [q, setQ] = useState("");

  function loadChars() {
    charApi.list(clientId).then(setChars).catch(() => setChars([]));
  }
  function loadClones() {
    cloneApi.list().then(setCloneList).catch(() => setCloneList([]));
  }
  useEffect(() => {
    loadChars();
    loadClones();
  }, [clientId]);

  return (
    <div
      className={
        embedded
          ? "h-full overflow-y-auto px-4 py-4 sm:px-6 space-y-6 max-w-[1200px] mx-auto"
          : "px-6 py-6 max-w-[1200px] mx-auto space-y-6"
      }
    >
      {!embedded && (
        <BlurFade delay={0.05} inView>
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-zinc-100 to-zinc-50 ring-1 ring-zinc-200 text-[#1e40af] mt-0.5">
                <Users className="h-4 w-4" />
              </div>
              <div>
                <h1 className="text-xl font-semibold tracking-tight text-zinc-900">Cast Library</h1>
                <p className="text-[13px] text-zinc-500 mt-0.5">
                  Characters, clones, and voice profiles
                  {clientId ? ` · ${brandDisplayName(clientId, clientList)}` : ""}
                </p>
              </div>
              <BrandFilterSelect
                value={clientId}
                onChange={setClientId}
                brands={clientList}
              />
            </div>
          </div>
        </BlurFade>
      )}
      {embedded && (
        <div className="flex justify-end">
          <BrandFilterSelect
            value={clientId}
            onChange={setClientId}
            brands={clientList}
          />
        </div>
      )}

      {/* Tabs */}
      <div className="flex items-center gap-1 p-0.5 bg-zinc-50 rounded-lg ring-1 ring-zinc-200 w-fit">
        {(["characters", "clones"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-1.5 rounded-md text-[13px] font-medium transition ${
              tab === t
                ? "bg-zinc-200 text-zinc-900 shadow-sm"
                : "text-zinc-500 hover:text-zinc-700"
            }`}
          >
            {t === "characters" ? `Characters (${chars?.length ?? "…"})` : `Clones (${cloneList?.length ?? "…"})`}
          </button>
        ))}
      </div>

      {/* Search */}
      <div className="relative max-w-sm">
        <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-zinc-500" />
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={tab === "characters" ? "Search characters..." : "Search clones..."}
          className="input pl-8"
        />
      </div>

      {tab === "characters" ? (
        <CharactersTab chars={chars} q={q} onReload={loadChars} />
      ) : (
        <ClonesTab clones={cloneList} q={q} onReload={loadClones} />
      )}
    </div>
  );
}

// ── Characters tab ─────────────────────────────────────────────

function CharactersTab({
  chars,
  q,
  onReload,
}: {
  chars: Character[] | null;
  q: string;
  onReload: () => void;
}) {
  const [showAdd, setShowAdd] = useState(false);
  const [cantina, setCantina] = useState("");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  async function handleCantina() {
    if (!cantina.trim()) return;
    setBusy(true);
    try {
      await charApi.fromCantina(cantina.trim());
      setCantina("");
      setShowAdd(false);
      toast({ title: "Character imported", tone: "emerald" });
      onReload();
    } catch (e) {
      toast({
        title: "Import failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("name", file.name.replace(/\.[^.]+$/, "").replace(/[_-]/g, " "));
    fd.append("reference_image", file);
    setBusy(true);
    try {
      await charApi.create(fd);
      toast({ title: "Character added", tone: "emerald" });
      onReload();
    } finally {
      setBusy(false);
      setShowAdd(false);
    }
  }

  async function handleDelete(id: number, name: string) {
    if (!confirm(`Delete ${name}?`)) return;
    await charApi.delete(id);
    toast({ title: "Deleted", tone: "amber" });
    onReload();
  }

  const filtered = chars?.filter((c) =>
    q ? c.name.toLowerCase().includes(q.toLowerCase()) : true
  );

  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <Button
          variant="primary"
          icon={<Plus className="h-3.5 w-3.5" />}
          onClick={() => setShowAdd(!showAdd)}
        >
          Add character
        </Button>
      </div>

      {showAdd && (
        <Card className="p-5 animate-in">
          <SectionHeader title="Add a new character" description="Import from Cantina or upload a reference image" />
          <div className="space-y-3">
            <div className="flex gap-2">
              <div className="flex-1 relative">
                <LinkIcon className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-zinc-500" />
                <input
                  value={cantina}
                  onChange={(e) => setCantina(e.target.value)}
                  placeholder="https://cantina.com/users/crystal-johnson"
                  className="input pl-8"
                />
              </div>
              <Button variant="secondary" loading={busy} disabled={!cantina.trim()} onClick={handleCantina}>
                Import
              </Button>
            </div>
            <div className="flex items-center gap-3 text-[11px] text-zinc-600">
              <div className="flex-1 h-px bg-zinc-100" />
              <span>OR</span>
              <div className="flex-1 h-px bg-zinc-100" />
            </div>
            <button
              onClick={() => fileRef.current?.click()}
              className="w-full flex items-center justify-center gap-2 py-4 rounded-lg border border-dashed border-zinc-300 text-[12.5px] text-zinc-400 hover:border-violet-500/50 hover:text-zinc-700 hover:bg-zinc-50 transition"
            >
              <Upload className="h-3.5 w-3.5" />
              Upload reference image
            </button>
            <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={handleFile} />
          </div>
        </Card>
      )}

      {chars === null ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="h-20" />
          ))}
        </div>
      ) : filtered!.length === 0 ? (
        <Card className="p-0">
          <EmptyState
            icon={<UserIcon className="h-6 w-6" />}
            title={q ? "No matches" : "No characters yet"}
            description={q ? `Nothing matches "${q}"` : "Import from Cantina or upload reference images to build your cast"}
            action={!q && (
              <Button variant="primary" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => setShowAdd(true)}>
                Add first character
              </Button>
            )}
          />
        </Card>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
          {filtered!.map((ch) => (
            <Card key={ch.id} className="p-3 group" hover>
              <div className="flex items-center gap-3">
                <div className="shrink-0 w-12 h-12 rounded-lg bg-zinc-100 ring-1 ring-zinc-200 flex items-center justify-center overflow-hidden">
                  {ch.reference_image_path ? (
                    <img src={apiMediaUrl(`/api/characters/${ch.id}/image`)} alt={ch.name} className="w-full h-full object-cover" />
                  ) : (
                    <UserIcon className="h-5 w-5 text-zinc-600" />
                  )}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="text-[13px] font-medium text-zinc-900 truncate">{ch.name}</div>
                  <div className="text-[11px] text-zinc-500 mt-0.5 flex items-center gap-2">
                    {ch.voice_id && (
                      <span className="inline-flex items-center gap-1">
                        <span className="dot bg-emerald-400" />
                        Voice
                      </span>
                    )}
                    {ch.cantina_url && (
                      <span className="inline-flex items-center gap-1">
                        <span className="dot bg-blue-400" />
                        Cantina
                      </span>
                    )}
                    {!ch.voice_id && !ch.cantina_url && <span className="text-zinc-600">No voice</span>}
                  </div>
                </div>
                <button
                  onClick={(e) => { e.preventDefault(); handleDelete(ch.id, ch.name); }}
                  className="opacity-0 group-hover:opacity-100 p-1.5 rounded-md text-zinc-500 hover:text-rose-400 hover:bg-rose-500/10 transition"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Clones tab ─────────────────────────────────────────────────

function ClonesTab({
  clones,
  q,
  onReload,
}: {
  clones: Clone[] | null;
  q: string;
  onReload: () => void;
}) {
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [styleNotes, setStyleNotes] = useState("");
  const [faceFiles, setFaceFiles] = useState<File[]>([]);
  const [voiceFile, setVoiceFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const faceRef = useRef<HTMLInputElement>(null);
  const voiceRef = useRef<HTMLInputElement>(null);

  function addFaceFiles(files: FileList | null) {
    if (!files) return;
    setFaceFiles((prev) => [...prev, ...Array.from(files)].slice(0, 8));
  }

  function removeFace(idx: number) {
    setFaceFiles((prev) => prev.filter((_, i) => i !== idx));
  }

  async function handleCreate() {
    if (!name.trim()) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("name", name.trim());
      fd.append("style_notes", styleNotes.trim());
      faceFiles.forEach((f) => fd.append("face_refs", f));
      if (voiceFile) fd.append("voice_sample", voiceFile);
      await cloneApi.create(fd);
      toast({ title: "Clone created", description: name, tone: "emerald" });
      setName("");
      setStyleNotes("");
      setFaceFiles([]);
      setVoiceFile(null);
      setShowCreate(false);
      onReload();
    } catch (e) {
      toast({ title: "Clone failed", description: e instanceof Error ? e.message : "", tone: "rose" });
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete(id: number, cloneName: string) {
    if (!confirm(`Delete clone "${cloneName}"? This removes all assets.`)) return;
    await cloneApi.delete(id);
    toast({ title: "Clone deleted", tone: "amber" });
    onReload();
  }

  const filtered = clones?.filter((c) =>
    q ? c.name.toLowerCase().includes(q.toLowerCase()) : true
  );

  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <Button
          variant="primary"
          icon={<ScanFace className="h-3.5 w-3.5" />}
          onClick={() => setShowCreate(!showCreate)}
        >
          New clone
        </Button>
      </div>

      {showCreate && (
        <Card className="p-5 animate-in">
          <SectionHeader
            title="Create a person clone"
            description="Upload 2–4 face reference photos and optionally a 3–30s voice sample"
          />
          <div className="space-y-4 mt-3">
            {/* Name */}
            <div>
              <label className="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold">
                Name
              </label>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Sarah, My Clone, Brand Avatar"
                className="input mt-1"
              />
            </div>

            {/* Style notes */}
            <div>
              <label className="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold">
                Style notes <span className="text-zinc-600">(optional)</span>
              </label>
              <input
                value={styleNotes}
                onChange={(e) => setStyleNotes(e.target.value)}
                placeholder="e.g. casual, energetic, Gen-Z aesthetic"
                className="input mt-1"
              />
            </div>

            {/* Face refs */}
            <div>
              <label className="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold mb-2 block">
                Face references ({faceFiles.length}/8)
              </label>
              <div className="flex flex-wrap gap-2">
                {faceFiles.map((f, i) => (
                  <div
                    key={i}
                    className="relative w-16 h-16 rounded-lg ring-1 ring-zinc-200 overflow-hidden group/thumb"
                  >
                    <img
                      src={URL.createObjectURL(f)}
                      alt={f.name}
                      className="w-full h-full object-cover"
                    />
                    <button
                      onClick={() => removeFace(i)}
                      className="absolute inset-0 bg-black/60 flex items-center justify-center opacity-0 group-hover/thumb:opacity-100 transition"
                    >
                      <X className="h-3.5 w-3.5 text-white" />
                    </button>
                  </div>
                ))}
                {faceFiles.length < 8 && (
                  <button
                    onClick={() => faceRef.current?.click()}
                    className="w-16 h-16 rounded-lg border border-dashed border-zinc-300 flex items-center justify-center text-zinc-500 hover:border-violet-500/40 hover:text-zinc-700 transition"
                  >
                    <ImagePlus className="h-4 w-4" />
                  </button>
                )}
              </div>
              <input
                ref={faceRef}
                type="file"
                accept="image/*"
                multiple
                className="hidden"
                onChange={(e) => addFaceFiles(e.target.files)}
              />
              <p className="text-[10px] text-zinc-600 mt-1.5">
                Upload 2–4 photos from different angles for best consistency. Front, 3/4, profile.
              </p>
            </div>

            {/* Voice sample */}
            <div>
              <label className="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold mb-2 block">
                Voice sample <span className="text-zinc-600">(optional)</span>
              </label>
              {voiceFile ? (
                <div className="flex items-center gap-2 p-2.5 rounded-lg bg-zinc-50 ring-1 ring-zinc-200">
                  <Mic className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
                  <span className="text-[12px] text-zinc-700 truncate flex-1">{voiceFile.name}</span>
                  <span className="text-[10px] text-zinc-600 tnum shrink-0">
                    {(voiceFile.size / 1024 / 1024).toFixed(1)} MB
                  </span>
                  <button
                    onClick={() => setVoiceFile(null)}
                    className="p-1 rounded text-zinc-500 hover:text-rose-400 transition"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              ) : (
                <button
                  onClick={() => voiceRef.current?.click()}
                  className="w-full flex items-center justify-center gap-2 py-3 rounded-lg border border-dashed border-zinc-300 text-[12px] text-zinc-400 hover:border-emerald-500/40 hover:text-emerald-300 hover:bg-emerald-500/[0.03] transition"
                >
                  <Mic className="h-3.5 w-3.5" />
                  Upload voice sample (3–30s audio)
                </button>
              )}
              <input
                ref={voiceRef}
                type="file"
                accept="audio/*"
                className="hidden"
                onChange={(e) => setVoiceFile(e.target.files?.[0] ?? null)}
              />
              <p className="text-[10px] text-zinc-600 mt-1.5">
                MP3, WAV, or M4A. Clear speech, minimal background noise. Auto-cloned via ElevenLabs if API key is set.
              </p>
            </div>

            {/* Submit */}
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="secondary" onClick={() => setShowCreate(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                loading={busy}
                disabled={!name.trim() || faceFiles.length === 0}
                onClick={handleCreate}
                icon={<ScanFace className="h-3.5 w-3.5" />}
              >
                Create clone
              </Button>
            </div>
          </div>
        </Card>
      )}

      {clones === null ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-32" />
          ))}
        </div>
      ) : filtered!.length === 0 ? (
        <Card className="p-0">
          <EmptyState
            icon={<ScanFace className="h-6 w-6" />}
            title={q ? "No matches" : "No clones yet"}
            description={
              q
                ? `Nothing matches "${q}"`
                : "Create a clone by uploading face photos and a voice sample"
            }
            action={
              !q && (
                <Button variant="primary" icon={<ScanFace className="h-3.5 w-3.5" />} onClick={() => setShowCreate(true)}>
                  Create first clone
                </Button>
              )
            }
          />
        </Card>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {filtered!.map((clone) => {
            const faces = clone.assets.filter((a) => a.asset_type === "face");
            const voices = clone.assets.filter((a) => a.asset_type === "voice");
            return (
              <Card key={clone.id} className="p-4 group" hover>
                <div className="flex items-start justify-between mb-3">
                  <div>
                    <div className="text-[14px] font-semibold text-zinc-900">
                      {clone.name}
                    </div>
                    {clone.style_notes && (
                      <div className="text-[11px] text-zinc-500 mt-0.5">
                        {clone.style_notes}
                      </div>
                    )}
                  </div>
                  <button
                    onClick={() => handleDelete(clone.id, clone.name)}
                    className="opacity-0 group-hover:opacity-100 p-1.5 rounded-md text-zinc-500 hover:text-rose-400 hover:bg-rose-500/10 transition"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>

                {/* Face refs preview */}
                <div className="flex gap-1.5 mb-3">
                  {faces.slice(0, 4).map((a) => (
                    <div
                      key={a.id}
                      className="w-12 h-12 rounded-lg ring-1 ring-zinc-200 overflow-hidden"
                    >
                      <img
                        src={cloneApi.assetUrl(clone.id, a.id)}
                        alt="face ref"
                        className="w-full h-full object-cover"
                      />
                    </div>
                  ))}
                  {faces.length > 4 && (
                    <div className="w-12 h-12 rounded-lg bg-zinc-100 ring-1 ring-zinc-200 flex items-center justify-center text-[10px] text-zinc-500">
                      +{faces.length - 4}
                    </div>
                  )}
                  {faces.length === 0 && (
                    <div className="text-[11px] text-zinc-600 italic">No face refs</div>
                  )}
                </div>

                {/* Status badges */}
                <div className="flex items-center gap-2 text-[11px]">
                  <span className="inline-flex items-center gap-1 text-zinc-500">
                    <ImagePlus className="h-3 w-3" />
                    {faces.length} face{faces.length !== 1 ? "s" : ""}
                  </span>
                  {voices.length > 0 ? (
                    <span className="inline-flex items-center gap-1 text-emerald-400">
                      <Volume2 className="h-3 w-3" />
                      Voice
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-zinc-600">
                      <Mic className="h-3 w-3" />
                      No voice
                    </span>
                  )}
                  {clone.voice_id && (
                    <span className="inline-flex items-center gap-1 text-[#1e40af]">
                      <span className="dot bg-violet-400" />
                      Cloned
                    </span>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
