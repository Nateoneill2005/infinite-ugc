/** /avatars — Avatar Marketplace with demographic filters.
 *  Browse 1000+ stock AI actors + custom clones.
 *  Inspired by Arcads actor library + MakeUGC avatar picker.
 */
import { useState } from "react";
import {
  Search,
  SlidersHorizontal,
  Users,
  Star,
  Plus,
  Upload,
  X,
  Check,
  Heart,
  Filter,
  Sparkles,
  Loader2,
  Wand2,
} from "lucide-react";
import { Button, toast } from "@/components/ui";
import { cn } from "@/lib/cn";
import { avatars as avatarsApi, type GeneratedAvatar } from "@/lib/api";

// ── Filter constants ──────────────────────────────────────────

const GENDERS = ["All", "Female", "Male", "Non-binary"] as const;
const AGE_RANGES = ["All", "18-25", "26-35", "36-45", "46-55", "55+"] as const;
const ETHNICITIES = ["All", "Asian", "Black", "Caucasian", "Hispanic", "Middle Eastern", "South Asian", "Mixed"] as const;
const SETTINGS = ["All", "Home", "Office", "Outdoor", "Gym", "Studio", "Car", "Café"] as const;
const VIBES = ["All", "Professional", "Casual", "Energetic", "Calm", "Friendly", "Edgy", "Luxury"] as const;

type AvatarType = "stock" | "custom" | "cloned";

interface Avatar {
  id: string;
  name: string;
  gender: string;
  age_range: string;
  ethnicity: string;
  setting: string;
  vibe: string;
  type: AvatarType;
  languages: string[];
  rating: number;
  uses: number;
  thumbnail: string;
  featured: boolean;
}

// ── Mock data (no API calls) ──────────────────────────────────

const AVATAR_COUNT = 200;

const FEMALE_NAMES = [
  "Sarah","Aisha","Yuki","Priya","Fatima","Luna","Amara","Sofia","Nina","Bella",
  "Mei","Zara","Leila","Ava","Emma","Isla","Naomi","Jade","Anika","Rosa",
  "Dina","Camila","Hana","Olivia","Nadia","Chloe","Maya","Jasmine","Lila","Zoe",
  "Sana","Maria","Valentina","Aria","Mia","Elena","Layla","Sakura","Ines","Aaliyah",
  "Grace","Freya","Amina","Lucia","Elara","Ruby","Noor","Sienna","Iris","Dahlia",
];
const MALE_NAMES = [
  "Marcus","Diego","Alex","James","Chen","Ryan","Kenji","Omar","Tyler","Carlos",
  "David","Ravi","Kofi","Kai","Leon","Marco","Ethan","Liam","Andre","Victor",
  "Hassan","Mateo","Arjun","Noah","Idris","Lucas","Takeshi","Miguel","Enzo","Dante",
  "Rohan","Felix","Adrian","Jayden","Ezra","Oscar","Malik","Sebastian","Kaito","Remy",
  "Brandon","Isaiah","Vikram","Tobias","Axel","Finn","Samir","Hugo","Rafael","Derek",
];

const GENDERS_POOL: string[] = ["Female", "Male", "Female", "Male", "Female", "Male", "Non-binary"];
const AGES_POOL = ["18-25", "18-25", "26-35", "26-35", "26-35", "36-45", "36-45", "46-55", "55+"];
const ETHS_POOL = ["Asian", "Black", "Caucasian", "Hispanic", "Middle Eastern", "South Asian", "Mixed"];
const SETS_POOL = ["Home", "Office", "Outdoor", "Gym", "Studio", "Car", "Café"];
const VIBS_POOL = ["Professional", "Casual", "Energetic", "Calm", "Friendly", "Edgy", "Luxury"];
const LANGS_POOL = ["English", "Spanish", "French", "German", "Japanese", "Portuguese", "Korean", "Arabic", "Hindi", "Mandarin", "Italian", "Turkish", "Dutch", "Swedish", "Polish"];

function seededRandom(seed: number): () => number {
  let s = seed;
  return () => { s = (s * 16807 + 0) % 2147483647; return s / 2147483647; };
}

function generateMockAvatars(): Avatar[] {
  const rand = seededRandom(42);
  const pick = <T,>(arr: T[]) => arr[Math.floor(rand() * arr.length)];

  return Array.from({ length: AVATAR_COUNT }, (_, i) => {
    const gender = pick(GENDERS_POOL);
    const name = gender === "Female"
      ? FEMALE_NAMES[i % FEMALE_NAMES.length]
      : gender === "Male"
        ? MALE_NAMES[i % MALE_NAMES.length]
        : pick([...FEMALE_NAMES.slice(0, 5), ...MALE_NAMES.slice(0, 5)]);

    const langCount = 1 + Math.floor(rand() * 4);
    const langs = ["English"];
    while (langs.length < langCount) {
      const l = pick(LANGS_POOL);
      if (!langs.includes(l)) langs.push(l);
    }

    const portraitIdx = (i * 7 + 13) % 100;
    const thumbnail = gender === "Female"
      ? `https://randomuser.me/api/portraits/women/${portraitIdx}.jpg`
      : gender === "Male"
        ? `https://randomuser.me/api/portraits/men/${portraitIdx}.jpg`
        : `https://randomuser.me/api/portraits/${rand() > 0.5 ? "women" : "men"}/${portraitIdx}.jpg`;

    return {
      id: `av_${i}`,
      name,
      gender,
      age_range: pick(AGES_POOL),
      ethnicity: pick(ETHS_POOL),
      setting: pick(SETS_POOL),
      vibe: pick(VIBS_POOL),
      type: "stock" as AvatarType,
      languages: langs,
      rating: Math.round((3.5 + rand() * 1.5) * 10) / 10,
      uses: Math.floor(rand() * 8000) + 50,
      thumbnail,
      featured: i < 12,
    };
  });
}

const ALL_AVATARS = generateMockAvatars();

// ── Component ─────────────────────────────────────────────────

export default function AvatarMarketplace() {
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
  const [generatedAvatars, setGeneratedAvatars] = useState<GeneratedAvatar[]>([]);

  const filtered = ALL_AVATARS.filter((a) => {
    if (search && !a.name.toLowerCase().includes(search.toLowerCase())) return false;
    if (gender !== "All" && a.gender !== gender) return false;
    if (age !== "All" && a.age_range !== age) return false;
    if (ethnicity !== "All" && a.ethnicity !== ethnicity) return false;
    if (setting !== "All" && a.setting !== setting) return false;
    if (vibe !== "All" && a.vibe !== vibe) return false;
    return true;
  });

  function toggleFav(id: string) {
    setFavorites((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  }

  return (
    <div className="flex h-full">
      {/* ── Sidebar Filters ─────────────────────── */}
      {showFilters && (
        <div className="w-64 shrink-0 border-r border-white/[0.06] overflow-y-auto bg-zinc-950/50">
          <div className="p-4 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-[13px] font-semibold text-zinc-100 flex items-center gap-2">
                <Filter className="h-3.5 w-3.5 text-violet-400" /> Filters
              </h3>
              <button
                onClick={() => { setGender("All"); setAge("All"); setEthnicity("All"); setSetting("All"); setVibe("All"); }}
                className="text-[10px] text-zinc-500 hover:text-violet-400 transition"
              >
                Reset
              </button>
            </div>

            <FilterGroup label="Gender" options={GENDERS} value={gender} onChange={setGender} />
            <FilterGroup label="Age Range" options={AGE_RANGES} value={age} onChange={setAge} />
            <FilterGroup label="Ethnicity" options={ETHNICITIES} value={ethnicity} onChange={setEthnicity} />
            <FilterGroup label="Setting" options={SETTINGS} value={setting} onChange={setSetting} />
            <FilterGroup label="Vibe" options={VIBES} value={vibe} onChange={setVibe} />

            <div className="pt-2 border-t border-white/[0.04]">
              <label className="flex flex-col items-center justify-center gap-2 py-6 rounded-lg border border-dashed border-white/[0.1] text-zinc-500 cursor-pointer hover:border-violet-500/30 hover:text-zinc-400 transition">
                <Upload className="h-5 w-5" />
                <span className="text-[11px] font-medium">Create Custom Avatar</span>
                <span className="text-[9px] text-zinc-600">Upload video to train clone</span>
                <input type="file" accept="video/*" className="hidden" onChange={() => {
                  toast({ title: "Avatar training queued", description: "Custom avatars take up to 1hr to train", tone: "violet" });
                }} />
              </label>
            </div>
          </div>
        </div>
      )}

      {/* ── Main Grid ───────────────────────────── */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Search bar */}
        <div className="shrink-0 flex items-center gap-3 px-4 py-3 border-b border-white/[0.06]">
          <button onClick={() => setShowFilters(!showFilters)} className="p-1.5 rounded-lg hover:bg-white/[0.06] transition">
            <SlidersHorizontal className="h-4 w-4 text-zinc-500" />
          </button>
          <div className="flex-1 relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-zinc-600" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search avatars..."
              className="w-full bg-zinc-900/60 pl-9 pr-3 py-2 rounded-lg text-[12px] text-zinc-200 ring-1 ring-white/[0.08] focus:outline-none focus:ring-violet-500/40 placeholder-zinc-600"
            />
          </div>
          <span className="text-[11px] text-zinc-500 tabular-nums shrink-0">{filtered.length} avatars</span>
          <Button variant="primary" size="sm" onClick={() => setShowGenerate(true)}>
            <Sparkles className="h-3 w-3 mr-1" /> Generate AI
          </Button>
        </div>

        {/* Grid */}
        <div className="flex-1 overflow-y-auto p-4">
          <div className="grid grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6 gap-3">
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
          {filtered.length === 0 && (
            <div className="flex flex-col items-center justify-center py-20 gap-3 text-center">
              <Users className="h-8 w-8 text-zinc-700" />
              <p className="text-[13px] text-zinc-500">No avatars match these filters</p>
            </div>
          )}
        </div>
      </div>

      {/* ── Detail panel ────────────────────────── */}
      {selectedAvatar && (
        <div className="w-72 shrink-0 border-l border-white/[0.06] overflow-y-auto bg-zinc-950/50">
          <div className="p-4 space-y-4">
            <div className="flex items-center justify-between">
              <h4 className="text-[13px] font-semibold text-zinc-100">{selectedAvatar.name}</h4>
              <button onClick={() => setSelectedAvatar(null)} className="p-1 rounded hover:bg-white/[0.06]">
                <X className="h-3.5 w-3.5 text-zinc-500" />
              </button>
            </div>

            <div className="aspect-square rounded-xl overflow-hidden bg-zinc-800 ring-1 ring-white/[0.06]">
              <img src={selectedAvatar.thumbnail} alt={selectedAvatar.name} className="w-full h-full object-cover" />
            </div>

            <div className="space-y-2">
              <DetailRow label="Gender" value={selectedAvatar.gender} />
              <DetailRow label="Age" value={selectedAvatar.age_range} />
              <DetailRow label="Ethnicity" value={selectedAvatar.ethnicity} />
              <DetailRow label="Setting" value={selectedAvatar.setting} />
              <DetailRow label="Vibe" value={selectedAvatar.vibe} />
              <DetailRow label="Rating" value={`${selectedAvatar.rating.toFixed(1)} ⭐`} />
              <DetailRow label="Used" value={`${selectedAvatar.uses.toLocaleString()} times`} />
              <DetailRow label="Languages" value={selectedAvatar.languages.join(", ")} />
            </div>

            <div className="flex gap-2 pt-2">
              <Button variant="primary" size="md" className="flex-1" onClick={() => {
                toast({ title: `${selectedAvatar.name} selected`, description: "Go to Studio to use this avatar", tone: "emerald" });
              }}>
                <Check className="h-3.5 w-3.5 mr-1" /> Use
              </Button>
              <Button variant="secondary" size="md" onClick={() => toggleFav(selectedAvatar.id)}>
                <Heart className={cn("h-3.5 w-3.5", favorites.has(selectedAvatar.id) ? "fill-rose-400 text-rose-400" : "")} />
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* ── AI Generation Modal ─────────────────── */}
      {showGenerate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
          <div className="w-[560px] max-h-[85vh] bg-zinc-900 rounded-2xl ring-1 ring-white/[0.08] shadow-2xl flex flex-col overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-white/[0.06]">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-xl bg-gradient-to-br from-violet-500/15 to-blue-500/15 ring-1 ring-violet-500/20">
                  <Wand2 className="h-5 w-5 text-violet-400" />
                </div>
                <div>
                  <h3 className="text-[14px] font-bold text-zinc-100">Generate AI Avatar</h3>
                  <p className="text-[11px] text-zinc-500">GPT-Image-2 — photorealistic UGC creator faces</p>
                </div>
              </div>
              <button onClick={() => setShowGenerate(false)} className="p-1.5 rounded-lg hover:bg-white/[0.06] transition">
                <X className="h-4 w-4 text-zinc-500" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-6 space-y-4">
              <div className="space-y-1">
                <span className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">Name</span>
                <input
                  value={genName}
                  onChange={(e) => setGenName(e.target.value)}
                  placeholder="e.g. Sarah, Marcus..."
                  className="w-full bg-zinc-800 px-3 py-2 rounded-lg text-[12px] text-zinc-200 ring-1 ring-white/[0.08] focus:outline-none focus:ring-violet-500/40 placeholder-zinc-600"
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
                      onClick={() => setGenVibe(v)}
                      className={cn(
                        "text-[10px] px-2.5 py-1 rounded-md ring-1 transition",
                        genVibe === v
                          ? "bg-violet-500/15 ring-violet-500/30 text-violet-300"
                          : "bg-zinc-800 ring-white/[0.06] text-zinc-500 hover:ring-white/[0.12]",
                      )}
                    >
                      {v}
                    </button>
                  ))}
                </div>
              </div>

              <div className="rounded-lg bg-zinc-800/40 ring-1 ring-white/[0.06] p-3">
                <div className="text-[10px] text-zinc-400">
                  <strong className="text-zinc-300">Prompt preview:</strong>{" "}
                  Professional UGC-style portrait of a {genEthnicity.toLowerCase()} {genGender.toLowerCase()} person, age {genAge}, {genVibe.toLowerCase()} expression. Setting: {genSetting.toLowerCase()}. Shot on iPhone, natural lighting.
                </div>
              </div>

              {/* Generated results */}
              {generatedAvatars.length > 0 && (
                <div className="space-y-2">
                  <span className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">Generated ({generatedAvatars.length})</span>
                  <div className="grid grid-cols-4 gap-2">
                    {generatedAvatars.map((av) => (
                      <div key={av.id} className="rounded-lg overflow-hidden bg-zinc-800 ring-1 ring-white/[0.06] aspect-square">
                        <img src={av.url} alt={av.name} className="w-full h-full object-cover" />
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="flex items-center justify-between px-6 py-4 border-t border-white/[0.06]">
              <div className="text-[10px] text-zinc-500">
                ~$0.04 per avatar (GPT-Image-2 medium quality)
              </div>
              <div className="flex gap-2">
                <Button variant="secondary" size="md" onClick={() => setShowGenerate(false)}>Close</Button>
                <Button
                  variant="primary"
                  size="md"
                  loading={generating}
                  onClick={async () => {
                    setGenerating(true);
                    try {
                      const result = await avatarsApi.generate({
                        name: genName || `${genGender} ${genAge}`,
                        gender: genGender,
                        age_range: genAge,
                        ethnicity: genEthnicity,
                        setting: genSetting,
                        vibe: genVibe,
                      });
                      setGeneratedAvatars((prev) => [result, ...prev]);
                      toast({ title: "Avatar generated!", description: result.name, tone: "emerald" });
                    } catch (err) {
                      toast({ title: "Generation failed", description: String(err), tone: "rose" });
                    } finally {
                      setGenerating(false);
                    }
                  }}
                >
                  <Sparkles className="h-3.5 w-3.5 mr-1" />
                  {generating ? "Generating..." : "Generate Avatar"}
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function GenSelect({ label, value, onChange, options }: { label: string; value: string; onChange: (v: string) => void; options: string[] }) {
  return (
    <div className="space-y-1">
      <span className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full bg-zinc-800 px-3 py-2 rounded-lg text-[12px] text-zinc-200 ring-1 ring-white/[0.08] focus:outline-none focus:ring-violet-500/40"
      >
        {options.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
    </div>
  );
}

function FilterGroup({
  label, options, value, onChange,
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
            onClick={() => onChange(opt)}
            className={cn(
              "text-[10px] px-2 py-1 rounded-md ring-1 transition",
              value === opt
                ? "bg-violet-500/15 ring-violet-500/30 text-violet-300"
                : "bg-zinc-900/60 ring-white/[0.06] text-zinc-500 hover:ring-white/[0.12]",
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
  avatar, isFav, onToggleFav, onSelect,
}: {
  avatar: Avatar;
  isFav: boolean;
  onToggleFav: () => void;
  onSelect: () => void;
}) {
  return (
    <button onClick={onSelect} className="group rounded-xl overflow-hidden bg-zinc-900/60 ring-1 ring-white/[0.06] hover:ring-violet-500/30 transition text-left">
      <div className="relative aspect-square bg-zinc-800">
        <img src={avatar.thumbnail} alt={avatar.name} className="w-full h-full object-cover" />
        <button
          onClick={(e) => { e.stopPropagation(); onToggleFav(); }}
          className="absolute top-1.5 right-1.5 p-1 rounded-full bg-black/50 backdrop-blur-sm hover:bg-black/70 transition"
        >
          <Heart className={cn("h-3 w-3", isFav ? "fill-rose-400 text-rose-400" : "text-white/60")} />
        </button>
        {avatar.featured && (
          <div className="absolute top-1.5 left-1.5 px-1.5 py-0.5 rounded bg-violet-500/80 text-[8px] text-white font-bold uppercase">
            Featured
          </div>
        )}
      </div>
      <div className="p-2.5">
        <div className="text-[11px] font-semibold text-zinc-200 truncate">{avatar.name}</div>
        <div className="flex items-center gap-1 mt-0.5">
          <span className="text-[9px] text-zinc-500">{avatar.age_range}</span>
          <span className="text-zinc-700">·</span>
          <span className="text-[9px] text-zinc-500">{avatar.setting}</span>
          <span className="text-zinc-700">·</span>
          <span className="text-[9px] text-zinc-500">{avatar.vibe}</span>
        </div>
        <div className="flex items-center gap-1 mt-1">
          <Star className="h-2.5 w-2.5 text-amber-400 fill-amber-400" />
          <span className="text-[9px] text-zinc-500">{avatar.rating.toFixed(1)}</span>
        </div>
      </div>
    </button>
  );
}

function DetailRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-[10px] text-zinc-500">{label}</span>
      <span className="text-[10px] text-zinc-300 font-medium">{value}</span>
    </div>
  );
}
