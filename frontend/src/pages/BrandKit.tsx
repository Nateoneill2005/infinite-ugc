/** Brand Kit page — colors, voice, tone, target audience.
 *  Active kit influences script generation downstream.
 */
import { useEffect, useState } from "react";
import {
  Palette,
  Plus,
  Trash2,
  Check,
  Star,
  Type,
  MessageSquare,
  Target,
  Globe,
  Building2,
  Loader2,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import { brandKits, onboarding, type BrandKit, type CompanyKb } from "@/lib/api";
import {
  Button,
  Card,
  EmptyState,
  Skeleton,
  toast,
} from "@/components/ui";
import { GridPattern, BorderBeam } from "@/components/magic";

const DEFAULT_COLORS = ["#667eea", "#764ba2", "#10b981", "#f59e0b"];

export default function BrandKitPage() {
  const [kits, setKits] = useState<BrandKit[] | null>(null);
  const [selected, setSelected] = useState<BrandKit | null>(null);
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    load();
  }, []);

  function load() {
    brandKits.list().then((all) => {
      setKits(all);
      if (!selected && all.length > 0) {
        setSelected(all.find((k) => k.is_active) ?? all[0]);
      }
    });
  }

  async function handleCreate() {
    const name = prompt("Brand kit name?");
    if (!name?.trim()) return;
    const kit = await brandKits.create({
      name: name.trim(),
      colors: DEFAULT_COLORS,
      fonts: ["Inter", "Manrope"],
    });
    toast({ title: "Brand kit created", tone: "emerald" });
    setSelected(kit);
    setEditing(true);
    load();
  }

  async function handleActivate(id: number) {
    await brandKits.activate(id);
    toast({ title: "Activated", description: "Now influencing script generation", tone: "violet" });
    load();
  }

  async function handleDelete(id: number) {
    if (!confirm("Delete this brand kit?")) return;
    await brandKits.delete(id);
    toast({ title: "Deleted", tone: "amber" });
    if (selected?.id === id) setSelected(null);
    load();
  }

  return (
    <div className="px-6 py-6 max-w-[1300px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Brand Kit
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Define your brand voice once — bias every script and creative downstream
          </p>
        </div>
        <Button
          variant="primary"
          icon={<Plus className="h-3.5 w-3.5" />}
          onClick={handleCreate}
        >
          New brand kit
        </Button>
      </div>
      </BlurFade>

      {kits === null ? (
        <div className="grid grid-cols-[260px_1fr] gap-4">
          <Skeleton className="h-96" />
          <Skeleton className="h-96" />
        </div>
      ) : kits.length === 0 ? (
        <Card className="relative overflow-hidden p-0">
          <GridPattern />
          <EmptyState
            icon={<Palette className="h-6 w-6" />}
            title="No brand kits yet"
            description="Save your brand colors, voice, tone, and target audience. Active kit gets injected into every script generation as system context."
            action={
              <Button
                variant="primary"
                icon={<Plus className="h-3.5 w-3.5" />}
                onClick={handleCreate}
              >
                Create first kit
              </Button>
            }
          />
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-[280px_1fr] gap-4">
          {/* Sidebar list */}
          <div className="space-y-2">
            {kits.map((k) => (
              <button
                key={k.id}
                onClick={() => {
                  setSelected(k);
                  setEditing(false);
                }}
                className={`relative w-full text-left p-3 rounded-xl ring-1 transition ${
                  selected?.id === k.id
                    ? "bg-zinc-900/[0.08] ring-zinc-400"
                    : "bg-ink-900/40 hover:bg-ink-900/60 ring-zinc-200"
                }`}
              >
                {k.is_active === 1 && (
                  <BorderBeam duration={6} size={120} />
                )}
                <div className="flex items-center justify-between mb-2">
                  <div className="text-[13px] font-semibold text-zinc-900 truncate">
                    {k.name}
                  </div>
                  {k.is_active === 1 && (
                    <Star className="h-3 w-3 text-[#1e40af] fill-violet-400 shrink-0" />
                  )}
                </div>
                {k.description && (
                  <div className="text-[11px] text-zinc-500 line-clamp-1 mb-2">
                    {k.description}
                  </div>
                )}
                <div className="flex items-center gap-1">
                  {k.colors.slice(0, 5).map((c, i) => (
                    <div
                      key={i}
                      className="h-4 w-4 rounded-full ring-1 ring-zinc-200"
                      style={{ background: c }}
                    />
                  ))}
                </div>
              </button>
            ))}
          </div>

          {/* Detail editor */}
          {selected && (
            <BrandKitDetail
              key={selected.id}
              kit={selected}
              editing={editing}
              setEditing={setEditing}
              onSave={(updated) => {
                setSelected(updated);
                load();
              }}
              onActivate={() => handleActivate(selected.id)}
              onDelete={() => handleDelete(selected.id)}
            />
          )}
        </div>
      )}
    </div>
  );
}

function BrandKitDetail({
  kit,
  editing,
  setEditing,
  onSave,
  onActivate,
  onDelete,
}: {
  kit: BrandKit;
  editing: boolean;
  setEditing: (b: boolean) => void;
  onSave: (updated: BrandKit) => void;
  onActivate: () => void;
  onDelete: () => void;
}) {
  const [form, setForm] = useState({
    name: kit.name,
    description: kit.description ?? "",
    colors: [...kit.colors],
    fonts: [...kit.fonts],
    voice_traits: kit.voice_traits ?? "",
    tone_of_voice: kit.tone_of_voice ?? "",
    target_audience: kit.target_audience ?? "",
    do_say: kit.do_say ?? "",
    dont_say: kit.dont_say ?? "",
    company_website: kit.company_website ?? "",
    company_name: kit.company_name ?? kit.kb?.company_name ?? "",
    industry: kit.industry ?? kit.kb?.industry ?? "",
    product_summary: kit.kb?.product_summary ?? kit.description ?? "",
    kb: (kit.kb ?? {}) as CompanyKb,
  });
  const [rescraping, setRescraping] = useState(false);

  async function handleSave() {
    const payload = {
      ...form,
      description: form.product_summary || form.description,
      kb: {
        ...form.kb,
        company_name: form.company_name,
        industry: form.industry,
        product_summary: form.product_summary,
        tone_of_voice: form.tone_of_voice,
        voice_traits: form.voice_traits,
        target_audience: form.target_audience,
        do_say: form.do_say,
        dont_say: form.dont_say,
      },
    };
    const updated = await brandKits.update(kit.id, payload);
    toast({ title: "Saved", tone: "emerald" });
    setEditing(false);
    onSave(updated);
  }

  async function handleRescrape() {
    const url = form.company_website.trim();
    if (!url) {
      toast({ title: "Enter a website URL first", tone: "amber" });
      return;
    }
    setRescraping(true);
    try {
      const result = await onboarding.analyzeWebsite({
        url,
        company_name: form.company_name.trim() || undefined,
      });
      const kb = result.kb ?? {};
      setForm((f) => ({
        ...f,
        company_name: kb.company_name ?? f.company_name,
        industry: kb.industry ?? f.industry,
        product_summary: kb.product_summary ?? f.product_summary,
        tone_of_voice: kb.tone_of_voice ?? f.tone_of_voice,
        voice_traits: kb.voice_traits ?? f.voice_traits,
        target_audience: kb.target_audience ?? f.target_audience,
        do_say: kb.do_say ?? f.do_say,
        dont_say: kb.dont_say ?? f.dont_say,
        kb: { ...f.kb, ...kb },
      }));
      setEditing(true);
      toast({ title: "Website re-analyzed", description: "Review and save changes", tone: "emerald" });
    } catch (err) {
      toast({
        title: "Re-scrape failed",
        description: err instanceof Error ? err.message : "Check URL or LLM config",
        tone: "rose",
      });
    } finally {
      setRescraping(false);
    }
  }

  function addColor() {
    setForm((f) => ({
      ...f,
      colors: [...f.colors, "#8b5cf6"],
    }));
  }

  return (
    <Card className="p-5 relative overflow-hidden">
      <GridPattern className="opacity-50" />
      <div className="relative">
        <div className="flex items-start justify-between gap-3 mb-5">
          <div className="flex-1 min-w-0">
            {editing ? (
              <input
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="input text-xl font-semibold"
              />
            ) : (
              <h2 className="text-xl font-semibold tracking-tight text-zinc-900">
                {kit.name}
                {kit.is_active === 1 && (
                  <span className="ml-2 inline-flex items-center gap-1 text-[10.5px] uppercase tracking-wider text-zinc-700 bg-zinc-900/[0.1] px-2 py-0.5 rounded-md">
                    <Check className="h-2.5 w-2.5" /> Active
                  </span>
                )}
              </h2>
            )}
            {editing ? (
              <input
                value={form.description}
                onChange={(e) =>
                  setForm({ ...form, description: e.target.value })
                }
                placeholder="Brand description..."
                className="input mt-2 text-[12.5px]"
              />
            ) : (
              <p className="text-[12.5px] text-zinc-500 mt-1">
                {kit.description || (
                  <span className="text-zinc-700 italic">No description</span>
                )}
              </p>
            )}
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {editing ? (
              <>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setEditing(false)}
                >
                  Cancel
                </Button>
                <Button variant="primary" size="sm" onClick={handleSave}>
                  Save
                </Button>
              </>
            ) : (
              <>
                {kit.is_active !== 1 && (
                  <Button
                    variant="secondary"
                    size="sm"
                    icon={<Star className="h-3 w-3" />}
                    onClick={onActivate}
                  >
                    Activate
                  </Button>
                )}
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setEditing(true)}
                >
                  Edit
                </Button>
                <Button
                  variant="danger"
                  size="sm"
                  icon={<Trash2 className="h-3 w-3" />}
                  onClick={onDelete}
                />
              </>
            )}
          </div>
        </div>

        <Section
          icon={<Building2 className="h-3.5 w-3.5" />}
          title="Company knowledge"
          className="mb-5 md:col-span-2"
        >
          <div className="rounded-xl border border-zinc-200 bg-zinc-50/80 p-4 space-y-3">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <div className="text-[10px] uppercase tracking-wider text-zinc-500 mb-1">Website</div>
                {editing ? (
                  <input
                    value={form.company_website}
                    onChange={(e) => setForm({ ...form, company_website: e.target.value })}
                    placeholder="https://yourcompany.com"
                    className="input text-[12px]"
                  />
                ) : (
                  <p className="text-[12.5px] text-zinc-700 flex items-center gap-1.5">
                    <Globe className="h-3 w-3 text-zinc-400" />
                    {form.company_website || (
                      <span className="text-zinc-500 italic">Not set</span>
                    )}
                  </p>
                )}
              </div>
              <div>
                <div className="text-[10px] uppercase tracking-wider text-zinc-500 mb-1">Company</div>
                {editing ? (
                  <input
                    value={form.company_name}
                    onChange={(e) => setForm({ ...form, company_name: e.target.value })}
                    className="input text-[12px]"
                  />
                ) : (
                  <p className="text-[12.5px] text-zinc-700">
                    {form.company_name || (
                      <span className="text-zinc-500 italic">Not set</span>
                    )}
                  </p>
                )}
              </div>
            </div>
            <div>
              <div className="text-[10px] uppercase tracking-wider text-zinc-500 mb-1">Product summary</div>
              {editing ? (
                <textarea
                  value={form.product_summary}
                  onChange={(e) => setForm({ ...form, product_summary: e.target.value })}
                  rows={2}
                  className="input resize-none text-[12px]"
                />
              ) : (
                <p className="text-[12.5px] text-zinc-700">
                  {form.product_summary || (
                    <span className="text-zinc-500 italic">Not set — Operator uses this for context</span>
                  )}
                </p>
              )}
            </div>
            {!editing && form.kb?.key_benefits && form.kb.key_benefits.length > 0 && (
              <div>
                <div className="text-[10px] uppercase tracking-wider text-zinc-500 mb-1">Key benefits</div>
                <ul className="text-[12px] text-zinc-600 list-disc pl-4 space-y-0.5">
                  {form.kb.key_benefits.slice(0, 5).map((b) => (
                    <li key={b}>{b}</li>
                  ))}
                </ul>
              </div>
            )}
            <div className="flex justify-end">
              <Button
                variant="secondary"
                size="sm"
                disabled={rescraping || !form.company_website.trim()}
                icon={rescraping ? <Loader2 className="h-3 w-3 animate-spin" /> : <Globe className="h-3 w-3" />}
                onClick={handleRescrape}
              >
                {rescraping ? "Analyzing…" : "Re-scrape website"}
              </Button>
            </div>
          </div>
        </Section>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {/* Colors */}
          <Section icon={<Palette className="h-3.5 w-3.5" />} title="Colors">
            <div className="flex flex-wrap items-center gap-2">
              {form.colors.map((c, i) => (
                <div key={i} className="relative group">
                  {editing ? (
                    <input
                      type="color"
                      value={c}
                      onChange={(e) => {
                        const next = [...form.colors];
                        next[i] = e.target.value;
                        setForm({ ...form, colors: next });
                      }}
                      className="h-9 w-9 rounded-lg ring-1 ring-zinc-200 cursor-pointer bg-transparent"
                    />
                  ) : (
                    <div
                      className="h-9 w-9 rounded-lg ring-1 ring-zinc-200"
                      style={{ background: c }}
                    />
                  )}
                  <div className="text-[9.5px] text-zinc-600 font-mono tnum text-center mt-1">
                    {c}
                  </div>
                </div>
              ))}
              {editing && (
                <button
                  onClick={addColor}
                  className="h-9 w-9 rounded-lg border border-dashed border-zinc-300 flex items-center justify-center text-zinc-500 hover:text-zinc-800 hover:border-white/[0.2] transition"
                >
                  <Plus className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </Section>

          {/* Fonts */}
          <Section icon={<Type className="h-3.5 w-3.5" />} title="Fonts">
            {editing ? (
              <input
                value={form.fonts.join(", ")}
                onChange={(e) =>
                  setForm({
                    ...form,
                    fonts: e.target.value
                      .split(",")
                      .map((s) => s.trim())
                      .filter(Boolean),
                  })
                }
                placeholder="Inter, Manrope, ..."
                className="input"
              />
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {form.fonts.length === 0 ? (
                  <span className="text-zinc-700 italic text-[12px]">
                    No fonts
                  </span>
                ) : (
                  form.fonts.map((f) => (
                    <span
                      key={f}
                      className="px-2 py-1 text-[11.5px] rounded-md bg-zinc-100 ring-1 ring-zinc-200 text-zinc-700"
                      style={{ fontFamily: f }}
                    >
                      {f}
                    </span>
                  ))
                )}
              </div>
            )}
          </Section>

          {/* Tone of voice */}
          <Section
            icon={<MessageSquare className="h-3.5 w-3.5" />}
            title="Tone of voice"
            className="md:col-span-2"
          >
            {editing ? (
              <textarea
                value={form.tone_of_voice}
                onChange={(e) =>
                  setForm({ ...form, tone_of_voice: e.target.value })
                }
                placeholder="Bold, witty, confident with light irony. Punchy short sentences..."
                rows={2}
                className="input resize-none"
              />
            ) : (
              <p className="text-[12.5px] text-zinc-700 text-pretty">
                {form.tone_of_voice || (
                  <span className="text-zinc-700 italic">Not set</span>
                )}
              </p>
            )}
          </Section>

          {/* Voice traits */}
          <Section title="Voice traits">
            {editing ? (
              <input
                value={form.voice_traits}
                onChange={(e) =>
                  setForm({ ...form, voice_traits: e.target.value })
                }
                placeholder="Honest, direct, no fluff..."
                className="input"
              />
            ) : (
              <p className="text-[12.5px] text-zinc-700">
                {form.voice_traits || (
                  <span className="text-zinc-700 italic">Not set</span>
                )}
              </p>
            )}
          </Section>

          {/* Target audience */}
          <Section icon={<Target className="h-3.5 w-3.5" />} title="Audience">
            {editing ? (
              <input
                value={form.target_audience}
                onChange={(e) =>
                  setForm({ ...form, target_audience: e.target.value })
                }
                placeholder="Gen Z creators making UGC content..."
                className="input"
              />
            ) : (
              <p className="text-[12.5px] text-zinc-700">
                {form.target_audience || (
                  <span className="text-zinc-700 italic">Not set</span>
                )}
              </p>
            )}
          </Section>

          {/* Do / don't say */}
          <Section title="Do say" className="md:col-span-2">
            {editing ? (
              <textarea
                value={form.do_say}
                onChange={(e) => setForm({ ...form, do_say: e.target.value })}
                placeholder="Drama, story, plot twist, viral moment..."
                rows={2}
                className="input resize-none"
              />
            ) : (
              <p className="text-[12.5px] text-emerald-300/80">
                {form.do_say || (
                  <span className="text-zinc-700 italic">Not set</span>
                )}
              </p>
            )}
          </Section>
          <Section title="Don't say" className="md:col-span-2">
            {editing ? (
              <textarea
                value={form.dont_say}
                onChange={(e) =>
                  setForm({ ...form, dont_say: e.target.value })
                }
                placeholder="Synergy, leverage, ecosystem, AI-powered..."
                rows={2}
                className="input resize-none"
              />
            ) : (
              <p className="text-[12.5px] text-rose-300/80">
                {form.dont_say || (
                  <span className="text-zinc-700 italic">Not set</span>
                )}
              </p>
            )}
          </Section>
        </div>
      </div>
    </Card>
  );
}

function Section({
  title,
  icon,
  children,
  className,
}: {
  title: string;
  icon?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={className}>
      <div className="flex items-center gap-1.5 mb-2 text-[10.5px] uppercase tracking-wider text-zinc-500 font-semibold">
        {icon && <span className="text-zinc-600">{icon}</span>}
        {title}
      </div>
      {children}
    </div>
  );
}