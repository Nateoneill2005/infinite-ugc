/** /avatars — Avatar Marketplace: browse generated AI actors + create new ones. */
import { useCallback, useEffect, useState } from "react";
import {
  Search,
  SlidersHorizontal,
  Users,
  Star,
  Upload,
  X,
  Check,
  Heart,
  Filter,
  Sparkles,
  Loader2,
  Wand2,
} from "lucide-react";
import { Button, EmptyState, toast } from "@/components/ui";
import { trackProductEvent } from "@/hooks/useAnalytics";
import { cn } from "@/lib/cn";
import {
  avatars as avatarsApi,
  avatarImageUrl,
  type BuiltinActor,
  type GeneratedAvatar,
} from "@/lib/api";

const GENDERS = ["All", "Female", "Male", "Non-binary"] as const;
const AGE_RANGES = ["All", "18-25", "26-35", "36-45", "46-55", "55+"] as const;
const ETHNICITIES = ["All", "Asian", "Black", "Caucasian", "Hispanic", "Middle Eastern", "South Asian", "Mixed"] as const;
const SETTINGS = ["All", "Home", "Office", "Outdoor", "Gym", "Studio", "Car", "Café"] as const;
const VIBES = ["All", "Professional", "Casual", "Energetic", "Calm", "Friendly", "Edgy", "Luxury"] as const;

const UNKNOWN = "—";

interface Avatar {
  id: string;
  name: string;
  gender: string;
  age_range: string;
  ethnicity: string;
  setting: string;
  vibe: string;
  languages: string[];
  rating: number;
  uses: number;
  thumbnail: string;
  featured: boolean;
  source?: "upload" | "generate" | "builtin";
}

function mapBuiltin(item: BuiltinActor, index: number): Avatar {
  const thumb = item.public_url || item.url;
  const gender =
    item.gender === "female"
      ? "Female"
      : item.gender === "male"
        ? "Male"
        : UNKNOWN;
  return {
    id: item.id,
    name: item.label || `Built-in ${item.id}`,
    gender,
    age_range: item.age_range || UNKNOWN,
    ethnicity: item.ethnicity || UNKNOWN,
    setting: item.setting ? item.setting.charAt(0).toUpperCase() + item.setting.slice(1) : UNKNOWN,
    vibe: item.vibe ? item.vibe.charAt(0).toUpperCase() + item.vibe.slice(1) : UNKNOWN,
    languages: ["English"],
    rating: 4.7,
    uses: 0,
    thumbnail: thumb,
    featured: index < 4,
    source: "builtin",
  };
}

function mapGenerated(
  item: { id: string; url: string; filename: string; public_url?: string | null; label?: string },
  index: number,
): Avatar {
  const fromLabel = (item.label || "").trim();
  const label = fromLabel || item.filename.replace(/\.png$/i, "").replace(/_/g, " ");
  const thumb = item.public_url || item.url;
  return {
    id: item.id,
    name: label.length > 2 ? label : `Avatar ${item.id.slice(0, 6)}`,
    gender: UNKNOWN,
    age_range: UNKNOWN,
    ethnicity: UNKNOWN,
    setting: UNKNOWN,
    vibe: UNKNOWN,
    languages: ["English"],
    rating: 4.5,
    uses: 0,
    thumbnail: thumb,
    featured: index < 4,
  };
}

function mapFromGenerate(av: GeneratedAvatar, index: number): Avatar {
  return {
    id: av.id,
    name: av.name || `Avatar ${av.id.slice(0, 6)}`,
    gender: av.gender || UNKNOWN,
    age_range: av.age_range || UNKNOWN,
    ethnicity: av.ethnicity || UNKNOWN,
    setting: av.setting || UNKNOWN,
    vibe: av.vibe || UNKNOWN,
    languages: ["English"],
    rating: 4.8,
    uses: 0,
    thumbnail: av.public_url || av.url,
    featured: index < 4,
  };
}

function matchesFilter(value: string, filter: string): boolean {
  if (filter === "All") return true;
  if (value === UNKNOWN) return true;
  return value === filter;
}

export default function AvatarMarketplace({ embedded }: { embedded?: boolean } = {}) {
  const [search, setSearch] = useState("");
  const [gender, setGender] = useState("All");
  const [age, setAge] = useState("All");
  const [ethnicity, setEthnicity] = useState("All");
  const [setting, setSetting] = useState("All");
  const [vibe, setVibe] = useState("All");
  const [showFilters, setShowFilters] = useState(true);
  const [favorites, setFavorites] = useState<Set<string>>(new Set());
  const [selectedAvatar, setSelectedAvatar] = useState<Avatar | null>(null);
  const [showGenerate, setShowGenerate] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [genGender, setGenGender] = useState("Female");
  const [genAge, setGenAge] = useState("26-35");
  const [genEthnicity, setGenEthnicity] = useState("Caucasian");
  const [genSetting, setGenSetting] = useState("Home");
  const [genVibe, setGenVibe] = useState("Friendly");
  const [genName, setGenName] = useState("");
  const [avatars, setAvatars] = useState<Avatar[]>([]);
  const [builtinAvatars, setBuiltinAvatars] = useState<Avatar[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [generatedAvatars, setGeneratedAvatars] = useState<GeneratedAvatar[]>([]);
  const [uploading, setUploading] = useState(false);

  const loadAvatars = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    const [generatedRes, builtinRes] = await Promise.all([
      avatarsApi.listGenerated().catch(() => [] as Awaited<ReturnType<typeof avatarsApi.listGenerated>>),
      avatarsApi.listBuiltin().catch(() => ({ actors: [] as BuiltinActor[], count: 0 })),
    ]);
    setAvatars(generatedRes.map(mapGenerated));
    setBuiltinAvatars((builtinRes.actors || []).map(mapBuiltin));
    if (generatedRes.length === 0 && (builtinRes.actors || []).length === 0) {
      setLoadError("Could not load actor library. Check your connection and try again.");
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    loadAvatars();
  }, [loadAvatars]);

  const filterList = (list: Avatar[]) =>
    list.filter((a) => {
      if (search && !a.name.toLowerCase().includes(search.toLowerCase())) return false;
      if (!matchesFilter(a.gender, gender)) return false;
      if (!matchesFilter(a.age_range, age)) return false;
      if (!matchesFilter(a.ethnicity, ethnicity)) return false;
      if (!matchesFilter(a.setting, setting)) return false;
      if (!matchesFilter(a.vibe, vibe)) return false;
      return true;
    });

  const filteredBuiltin = filterList(builtinAvatars);
  const filtered = filterList(avatars);

  function toggleFav(id: string) {
    setFavorites((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  }

  return (
    <div className={cn("flex h-full", embedded ? "bg-transparent" : "bg-[#fafaf9]")}>
      {showFilters && (
        <div className="w-64 shrink-0 border-r border-zinc-200 overflow-y-auto bg-white">
          <div className="p-4 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-[13px] font-semibold text-zinc-900 flex items-center gap-2">
                <Filter className="h-3.5 w-3.5 text-[#1e40af]" /> Filters
              </h3>
              <button
                type="button"
                onClick={() => {
                  setGender("All");
                  setAge("All");
                  setEthnicity("All");
                  setSetting("All");
                  setVibe("All");
                }}
                className="text-[10px] text-zinc-500 hover:text-[#1e40af] transition"
              >
                Reset
              </button>
            </div>

            <FilterGroup label="Gender" options={GENDERS} value={gender} onChange={setGender} />
            <FilterGroup label="Age Range" options={AGE_RANGES} value={age} onChange={setAge} />
            <FilterGroup label="Ethnicity" options={ETHNICITIES} value={ethnicity} onChange={setEthnicity} />
            <FilterGroup label="Setting" options={SETTINGS} value={setting} onChange={setSetting} />
            <FilterGroup label="Vibe" options={VIBES} value={vibe} onChange={setVibe} />

            <div className="pt-2 border-t border-zinc-100">
              <label
                className={cn(
                  "flex flex-col items-center justify-center gap-2 py-6 rounded-lg border border-dashed border-zinc-300 text-zinc-500 cursor-pointer hover:border-zinc-400 hover:text-zinc-700 transition",
                  uploading && "opacity-60 pointer-events-none",
                )}
              >
                <Upload className="h-5 w-5" />
                <span className="text-[11px] font-medium">
                  {uploading ? "Uploading…" : "Upload your actor"}
                </span>
                <span className="text-[9px] text-zinc-500 text-center px-2">
                  PNG, JPG, or WebP — up to 12MB each
                </span>
                <input
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  multiple
                  className="hidden"
                  onChange={async (e) => {
                    const files = Array.from(e.target.files ?? []);
                    e.target.value = "";
                    if (!files.length) return;
                    setUploading(true);
                    try {
                      const res = await avatarsApi.uploadPhotos(files);
                      const mapped = res.avatars.map((a, i) =>
                        mapGenerated(
                          {
                            id: a.id,
                            url: a.url,
                            filename: a.filename,
                          },
                          i,
                        ),
                      );
                      setAvatars((prev) => {
                        const seen = new Set(prev.map((p) => p.id));
                        return [...mapped.filter((a) => !seen.has(a.id)), ...prev];
                      });
                      toast({
                        title: `${res.count} actor photo${res.count > 1 ? "s" : ""} uploaded`,
                        description: "Use in Studio, Clone Reel, or UGC Build.",
                        tone: "emerald",
                      });
                    } catch (err) {
                      toast({
                        title: "Upload failed",
                        description: err instanceof Error ? err.message : String(err),
                        tone: "rose",
                      });
                    } finally {
                      setUploading(false);
                    }
                  }}
                />
              </label>
            </div>
          </div>
        </div>
      )}

      <div className="flex-1 flex flex-col overflow-hidden">
        <div className="shrink-0 flex items-center gap-3 px-4 py-3 border-b border-zinc-200 bg-white">
          <button
            type="button"
            onClick={() => setShowFilters(!showFilters)}
            className="p-1.5 rounded-lg hover:bg-zinc-100 transition"
          >
            <SlidersHorizontal className="h-4 w-4 text-zinc-500" />
          </button>
          <div className="flex-1 relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-zinc-400" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search built-in and your actors…"
              className="field-input pl-9 w-full"
            />
          </div>
          <span className="text-[11px] text-zinc-500 tabular-nums shrink-0">
            {filteredBuiltin.length + filtered.length} avatar
            {filteredBuiltin.length + filtered.length === 1 ? "" : "s"}
          </span>
          <label
            className={cn(
              "inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-[12px] font-medium cursor-pointer",
              "bg-white text-zinc-700 ring-1 ring-zinc-200 hover:bg-zinc-50 transition",
              uploading && "opacity-60 pointer-events-none",
            )}
          >
            <Upload className="h-3 w-3" />
            {uploading ? "Uploading…" : "Upload photo"}
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp"
              multiple
              className="hidden"
              onChange={async (e) => {
                const files = Array.from(e.target.files ?? []);
                e.target.value = "";
                if (!files.length) return;
                setUploading(true);
                try {
                  const res = await avatarsApi.uploadPhotos(files);
                  const mapped = res.avatars.map((a, i) =>
                    mapGenerated({ id: a.id, url: a.url, filename: a.filename }, i),
                  );
                  setAvatars((prev) => {
                    const seen = new Set(prev.map((p) => p.id));
                    return [...mapped.filter((a) => !seen.has(a.id)), ...prev];
                  });
                  toast({
                    title: `${res.count} actor photo${res.count > 1 ? "s" : ""} uploaded`,
                    tone: "emerald",
                  });
                } catch (err) {
                  toast({
                    title: "Upload failed",
                    description: err instanceof Error ? err.message : String(err),
                    tone: "rose",
                  });
                } finally {
                  setUploading(false);
                }
              }}
            />
          </label>
          <Button variant="primary" size="sm" onClick={() => setShowGenerate(true)}>
            <Sparkles className="h-3 w-3 mr-1" /> Generate AI
          </Button>
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {loading ? (
            <div className="flex flex-col items-center justify-center py-20 gap-3 text-zinc-500">
              <Loader2 className="h-8 w-8 animate-spin text-zinc-400" />
              <p className="text-[13px]">Loading your actor library…</p>
            </div>
          ) : loadError ? (
            <EmptyState
              icon={<Users className="h-6 w-6" />}
              title="Could not load avatars"
              description={loadError}
              action={
                <Button variant="secondary" size="sm" onClick={() => loadAvatars()}>
                  Retry
                </Button>
              }
            />
          ) : avatars.length === 0 && builtinAvatars.length === 0 ? (
            <EmptyState
              icon={<Users className="h-6 w-6" />}
              title="No avatars yet"
              description="Built-in Pinterest actors appear after server seeding. Generate your own AI actors or upload photos."
              action={
                <Button variant="primary" size="sm" onClick={() => setShowGenerate(true)}>
                  <Sparkles className="h-3.5 w-3.5 mr-1" />
                  Generate AI Avatar
                </Button>
              }
            />
          ) : filteredBuiltin.length === 0 && filtered.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-20 gap-3 text-center">
              <Users className="h-8 w-8 text-zinc-400" />
              <p className="text-[13px] text-zinc-500">No avatars match these filters</p>
            </div>
          ) : (
            <div className="space-y-8">
              {filtered.length > 0 && (
                <section>
                  <h2 className="text-[13px] font-semibold text-zinc-900 mb-3">Your Library</h2>
                  <p className="text-[11px] text-zinc-500 mb-3 max-w-xl">
                    AI-generated and uploaded face refs — your production actors.
                  </p>
                  <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6 gap-3">
                    {filtered.map((avatar) => (
                      <AvatarCard
                        key={avatar.id}
                        avatar={avatar}
                        isFav={favorites.has(avatar.id)}
                        onToggleFav={() => toggleFav(avatar.id)}
                        onSelect={() => setSelectedAvatar(avatar)}
                      />
                    ))}
                  </div>
                </section>
              )}
              {filteredBuiltin.length > 0 && (
                <section>
                  <div className="flex items-center gap-2 mb-3">
                    <h2 className="text-[13px] font-semibold text-zinc-900">Built-in Library</h2>
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200 font-medium">
                      Pinterest curated
                    </span>
                    <span className="text-[11px] text-zinc-500">{filteredBuiltin.length} ready</span>
                  </div>
                  <p className="text-[11px] text-zinc-500 mb-3 max-w-xl">
                    Selfie-style UGC face refs curated from Pinterest. Use in Studio or Clone Reel — upload your own actors for production ads.
                  </p>
                  <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6 gap-3">
                    {filteredBuiltin.map((avatar) => (
                      <AvatarCard
                        key={`builtin-${avatar.id}`}
                        avatar={avatar}
                        isFav={favorites.has(avatar.id)}
                        onToggleFav={() => toggleFav(avatar.id)}
                        onSelect={() => setSelectedAvatar(avatar)}
                      />
                    ))}
                  </div>
                </section>
              )}
            </div>
          )}
        </div>
      </div>

      {selectedAvatar && (
        <div className="w-72 shrink-0 border-l border-zinc-200 overflow-y-auto bg-white">
          <div className="p-4 space-y-4">
            <div className="flex items-center justify-between">
              <h4 className="text-[13px] font-semibold text-zinc-900">{selectedAvatar.name}</h4>
              <button
                type="button"
                onClick={() => setSelectedAvatar(null)}
                className="p-1 rounded hover:bg-zinc-100"
              >
                <X className="h-3.5 w-3.5 text-zinc-500" />
              </button>
            </div>

            <div className="aspect-square rounded-xl overflow-hidden bg-zinc-100 ring-1 ring-zinc-200">
              <img
                src={avatarImageUrl(selectedAvatar.thumbnail)}
                alt={selectedAvatar.name}
                className="w-full h-full object-cover"
              />
            </div>

            <div className="space-y-2">
              {selectedAvatar.gender !== UNKNOWN && (
                <DetailRow label="Gender" value={selectedAvatar.gender} />
              )}
              {selectedAvatar.age_range !== UNKNOWN && (
                <DetailRow label="Age" value={selectedAvatar.age_range} />
              )}
              {selectedAvatar.ethnicity !== UNKNOWN && (
                <DetailRow label="Ethnicity" value={selectedAvatar.ethnicity} />
              )}
              {selectedAvatar.setting !== UNKNOWN && (
                <DetailRow label="Setting" value={selectedAvatar.setting} />
              )}
              {selectedAvatar.vibe !== UNKNOWN && (
                <DetailRow label="Vibe" value={selectedAvatar.vibe} />
              )}
              <DetailRow label="Languages" value={selectedAvatar.languages.join(", ")} />
            </div>

            <div className="flex gap-2 pt-2">
              <Button
                variant="primary"
                size="md"
                className="flex-1"
                onClick={() => {
                  toast({
                    title: `${selectedAvatar.name} selected`,
                    description: "Go to Studio to use this avatar",
                    tone: "emerald",
                  });
                }}
              >
                <Check className="h-3.5 w-3.5 mr-1" /> Use
              </Button>
              <Button variant="secondary" size="md" onClick={() => toggleFav(selectedAvatar.id)}>
                <Heart
                  className={cn(
                    "h-3.5 w-3.5",
                    favorites.has(selectedAvatar.id) ? "fill-rose-400 text-rose-400" : "",
                  )}
                />
              </Button>
            </div>
          </div>
        </div>
      )}

      {showGenerate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
          <div className="w-[560px] max-h-[85vh] bg-white rounded-2xl ring-1 ring-zinc-200 shadow-2xl flex flex-col overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-zinc-200">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-xl bg-violet-50 ring-1 ring-violet-100">
                  <Wand2 className="h-5 w-5 text-violet-700" />
                </div>
                <div>
                  <h3 className="text-[14px] font-bold text-zinc-900">Generate AI Avatar</h3>
                  <p className="text-[11px] text-zinc-500">GPT-Image — photorealistic UGC creator faces</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowGenerate(false)}
                className="p-1.5 rounded-lg hover:bg-zinc-100 transition"
              >
                <X className="h-4 w-4 text-zinc-500" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-6 space-y-4">
              <div className="space-y-1">
                <span className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">Name</span>
                <input
                  value={genName}
                  onChange={(e) => setGenName(e.target.value)}
                  placeholder="e.g. Sarah, Marcus…"
                  className="field-input w-full"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <GenSelect label="Gender" value={genGender} onChange={setGenGender} options={["Female", "Male", "Non-binary"]} />
                <GenSelect label="Age" value={genAge} onChange={setGenAge} options={["18-25", "26-35", "36-45", "46-55", "55+"]} />
                <GenSelect label="Ethnicity" value={genEthnicity} onChange={setGenEthnicity} options={["Asian", "Black", "Caucasian", "Hispanic", "Middle Eastern", "South Asian", "Mixed"]} />
                <GenSelect label="Setting" value={genSetting} onChange={setGenSetting} options={["Home", "Office", "Outdoor", "Gym", "Studio", "Car", "Café"]} />
              </div>

              <div className="space-y-1">
                <span className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">Vibe / Energy</span>
                <div className="flex flex-wrap gap-1.5">
                  {["Professional", "Casual", "Energetic", "Calm", "Friendly", "Edgy", "Luxury"].map((v) => (
                    <button
                      key={v}
                      type="button"
                      onClick={() => setGenVibe(v)}
                      className={cn(
                        "text-[10px] px-2.5 py-1 rounded-md ring-1 transition",
                        genVibe === v
                          ? "bg-zinc-900 text-white ring-zinc-900"
                          : "bg-white ring-zinc-200 text-zinc-600 hover:ring-zinc-300",
                      )}
                    >
                      {v}
                    </button>
                  ))}
                </div>
              </div>

              <div className="rounded-lg bg-zinc-50 ring-1 ring-zinc-200 p-3">
                <div className="text-[10px] text-zinc-600">
                  <strong className="text-zinc-800">Prompt preview:</strong>{" "}
                  Professional UGC-style portrait of a {genEthnicity.toLowerCase()} {genGender.toLowerCase()}{" "}
                  person, age {genAge}, {genVibe.toLowerCase()} expression. Setting: {genSetting.toLowerCase()}.
                  Shot on iPhone, natural lighting.
                </div>
              </div>

              {generatedAvatars.length > 0 && (
                <div className="space-y-2">
                  <span className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">
                    Generated ({generatedAvatars.length})
                  </span>
                  <div className="grid grid-cols-4 gap-2">
                    {generatedAvatars.map((av) => (
                      <div
                        key={av.id}
                        className="rounded-lg overflow-hidden bg-zinc-100 ring-1 ring-zinc-200 aspect-square"
                      >
                        <img src={avatarImageUrl(av.url)} alt={av.name} className="w-full h-full object-cover" />
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="flex items-center justify-between px-6 py-4 border-t border-zinc-200">
              <div className="text-[10px] text-zinc-500">~$0.04 per avatar (medium quality)</div>
              <div className="flex gap-2">
                <Button variant="secondary" size="md" onClick={() => setShowGenerate(false)}>
                  Close
                </Button>
                <Button
                  variant="primary"
                  size="md"
                  loading={generating}
                  onClick={async () => {
                    setGenerating(true);
                    const genStartedAt = Date.now();
                    trackProductEvent("avatar_generate_start", {
                      feature: "avatar_marketplace",
                      metadata: { gender: genGender, age_range: genAge, setting: genSetting },
                    });
                    try {
                      const result = await avatarsApi.generate({
                        name: genName || `${genGender} ${genAge}`,
                        gender: genGender,
                        age_range: genAge,
                        ethnicity: genEthnicity,
                        setting: genSetting,
                        vibe: genVibe,
                      });
                      trackProductEvent("avatar_generate_done", {
                        feature: "avatar_marketplace",
                        duration_ms: Date.now() - genStartedAt,
                        metadata: { avatar_id: result.id, name: result.name },
                      });
                      setGeneratedAvatars((prev) => [result, ...prev]);
                      const mapped = mapFromGenerate(result, 0);
                      setAvatars((prev) => {
                        if (prev.some((a) => a.id === mapped.id)) return prev;
                        return [mapped, ...prev];
                      });
                      toast({ title: "Avatar generated!", description: result.name, tone: "emerald" });
                    } catch (err) {
                      toast({
                        title: "Generation failed",
                        description: String(err),
                        tone: "rose",
                      });
                    } finally {
                      setGenerating(false);
                    }
                  }}
                >
                  <Sparkles className="h-3.5 w-3.5 mr-1" />
                  {generating ? "Generating…" : "Generate Avatar"}
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function GenSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: string[];
}) {
  return (
    <div className="space-y-1">
      <span className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="field-input w-full text-[12px]"
      >
        {options.map((o) => (
          <option key={o} value={o}>
            {o}
          </option>
        ))}
      </select>
    </div>
  );
}

function FilterGroup({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: readonly string[];
  value: string;
  onChange: (v: string) => void;
}) {
  return (
    <div className="space-y-1.5">
      <span className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">{label}</span>
      <div className="flex flex-wrap gap-1">
        {options.map((opt) => (
          <button
            key={opt}
            type="button"
            onClick={() => onChange(opt)}
            className={cn(
              "text-[10px] px-2 py-1 rounded-md ring-1 transition",
              value === opt
                ? "bg-zinc-900 text-white ring-zinc-900"
                : "bg-white ring-zinc-200 text-zinc-600 hover:ring-zinc-300",
            )}
          >
            {opt}
          </button>
        ))}
      </div>
    </div>
  );
}

function AvatarCard({
  avatar,
  isFav,
  onToggleFav,
  onSelect,
}: {
  avatar: Avatar;
  isFav: boolean;
  onToggleFav: () => void;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className="group rounded-xl overflow-hidden bg-white ring-1 ring-zinc-200 hover:ring-zinc-300 transition text-left"
    >
      <div className="relative aspect-square bg-zinc-100">
        <img src={avatarImageUrl(avatar.thumbnail)} alt={avatar.name} className="w-full h-full object-cover" />
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onToggleFav();
          }}
          className="absolute top-1.5 right-1.5 p-1 rounded-full bg-black/50 backdrop-blur-sm hover:bg-black/70 transition"
        >
          <Heart className={cn("h-3 w-3", isFav ? "fill-rose-400 text-rose-400" : "text-white/80")} />
        </button>
        {avatar.source === "builtin" ? (
          <div className="absolute top-1.5 left-1.5 px-1.5 py-0.5 rounded bg-emerald-700/90 text-[8px] text-white font-bold uppercase">
            Built-in
          </div>
        ) : avatar.featured ? (
          <div className="absolute top-1.5 left-1.5 px-1.5 py-0.5 rounded bg-zinc-900/80 text-[8px] text-white font-bold uppercase">
            New
          </div>
        ) : null}
      </div>
      <div className="p-2.5">
        <div className="text-[11px] font-semibold text-zinc-900 truncate">{avatar.name}</div>
        {avatar.vibe !== UNKNOWN && (
          <div className="flex items-center gap-1 mt-1">
            <Star className="h-2.5 w-2.5 text-amber-400 fill-amber-400" />
            <span className="text-[9px] text-zinc-500">{avatar.rating.toFixed(1)}</span>
          </div>
        )}
      </div>
    </button>
  );
}

function DetailRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-[10px] text-zinc-500">{label}</span>
      <span className="text-[10px] text-zinc-800 font-medium">{value}</span>
    </div>
  );
}
