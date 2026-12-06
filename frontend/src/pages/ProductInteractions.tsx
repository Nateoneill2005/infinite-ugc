/** Product Interactions — AI avatar holds/shows/demos product via reference images. */
import { useState, useEffect, useCallback } from "react";
import { Plus, Trash2, Sparkles, Package, User, Copy } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  productInteractions, clients,
  type ProductInteraction, type ClientWorkspace,
} from "@/lib/api";
import { Button, Card, SectionHeader, toast } from "@/components/ui";
import { BrandOptionalSelect } from "@/components/BrandSelect";

const INTERACTION_TYPES = [
  { id: "hold", label: "Hold Product", desc: "Avatar holds product up to camera" },
  { id: "show", label: "Show Product", desc: "Avatar presents product features" },
  { id: "unbox", label: "Unbox", desc: "Avatar unboxes product" },
  { id: "apply", label: "Apply/Use", desc: "Avatar applies or uses the product" },
  { id: "compare", label: "Compare", desc: "Avatar compares two products" },
  { id: "review", label: "Review", desc: "Avatar reviews product to camera" },
] as const;

export default function ProductInteractionsPage() {
  const [list, setList] = useState<ProductInteraction[]>([]);
  const [clientList, setClientList] = useState<ClientWorkspace[]>([]);
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState<ProductInteraction | null>(null);
  const [generating, setGenerating] = useState(false);
  const [genResult, setGenResult] = useState<{
    image_prompt: string;
    video_prompt: string;
    duration_s: number;
  } | null>(null);

  const [form, setForm] = useState({
    product_name: "",
    client_id: undefined as number | undefined,
    interaction_type: "hold",
    product_ref_image: "",
    avatar_ref_image: "",
    prompt_override: "",
  });

  const load = useCallback(async () => {
    try {
      const [p, c] = await Promise.all([
        productInteractions.list(),
        clients.list(),
      ]);
      setList(p);
      setClientList(c);
    } catch {
      // Silent fail
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function handleCreate() {
    if (!form.product_name.trim()) return;
    await productInteractions.create(form);
    setForm({
      product_name: "", client_id: undefined, interaction_type: "hold",
      product_ref_image: "", avatar_ref_image: "", prompt_override: "",
    });
    setCreating(false);
    toast({ title: "Product interaction created", tone: "emerald" });
    load();
  }

  async function handleGenerate(id: number) {
    setGenerating(true);
    setGenResult(null);
    try {
      const result = await productInteractions.generate(id);
      setGenResult(result);
      toast({ title: "Prompts generated", tone: "emerald" });
    } catch {
      toast({ title: "Generation failed", tone: "amber" });
    } finally {
      setGenerating(false);
    }
  }

  async function handleDelete(id: number) {
    await productInteractions.delete(id);
    setSelected(null);
    toast({ title: "Deleted", tone: "amber" });
    load();
  }

  function copyText(text: string) {
    navigator.clipboard.writeText(text);
    toast({ title: "Copied", tone: "emerald" });
  }

  return (
    <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Product Interactions
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            AI avatar + product reference image &rarr; UGC-style product demo
          </p>
        </div>
        <Button onClick={() => setCreating(true)}>
          <Plus className="h-3.5 w-3.5 mr-1" /> New Interaction
        </Button>
      </div>
      </BlurFade>

      {creating && (
        <Card className="p-4 space-y-3">
          <SectionHeader
            title="New Product Interaction"
            description="Set up avatar + product for video generation"
          />
          <div className="grid grid-cols-2 gap-3">
            <input
              className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="Product name"
              value={form.product_name}
              onChange={(e) => setForm({ ...form, product_name: e.target.value })}
            />
            <BrandOptionalSelect
              compact
              showHint
              value={form.client_id}
              onChange={(client_id) => setForm({ ...form, client_id })}
              brands={clientList}
            />
          </div>

          <div className="grid grid-cols-3 gap-2">
            {INTERACTION_TYPES.map((t) => (
              <div
                key={t.id}
                role="button"
                tabIndex={0}
                onClick={() => setForm({ ...form, interaction_type: t.id })}
                onKeyDown={(e) => e.key === "Enter" && setForm({ ...form, interaction_type: t.id })}
                className={`p-3 rounded-lg cursor-pointer transition text-center ${
                  form.interaction_type === t.id
                    ? "bg-zinc-100 ring-1 ring-zinc-400"
                    : "bg-zinc-50 hover:bg-white/[0.05]"
                }`}
              >
                <div className="text-[12px] font-semibold text-zinc-800">{t.label}</div>
                <div className="text-[10px] text-zinc-500">{t.desc}</div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <input
              className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="Product reference image path (optional)"
              value={form.product_ref_image}
              onChange={(e) => setForm({ ...form, product_ref_image: e.target.value })}
            />
            <input
              className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="Avatar reference image path (optional)"
              value={form.avatar_ref_image}
              onChange={(e) => setForm({ ...form, avatar_ref_image: e.target.value })}
            />
          </div>
          <textarea
            className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] h-16"
            placeholder="Custom prompt instructions (optional)"
            value={form.prompt_override}
            onChange={(e) => setForm({ ...form, prompt_override: e.target.value })}
          />
          <div className="flex gap-2">
            <Button onClick={handleCreate}>Create</Button>
            <Button variant="ghost" onClick={() => setCreating(false)}>Cancel</Button>
          </div>
        </Card>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        {list.map((p) => {
          const interType = INTERACTION_TYPES.find((t) => t.id === p.interaction_type);
          return (
            <div
              key={p.id}
              role="button"
              tabIndex={0}
              onClick={() => { setSelected(p); setGenResult(null); }}
              onKeyDown={(e) => e.key === "Enter" && setSelected(p)}
              className={`surface p-4 cursor-pointer transition space-y-2 ${
                selected?.id === p.id
                  ? "ring-2 ring-violet-500"
                  : "hover:ring-1 hover:ring-white/[0.1]"
              }`}
            >
              <div className="flex items-center justify-between">
                <h3 className="text-[13px] font-semibold text-zinc-900">{p.product_name}</h3>
                <span className="text-[9px] px-1.5 py-0.5 rounded-full bg-blue-500/20 text-blue-300 font-semibold uppercase">
                  {interType?.label || p.interaction_type}
                </span>
              </div>
              <div className="flex gap-2 text-[10px] text-zinc-500">
                {p.product_ref_image && (
                  <span className="flex items-center gap-1"><Package className="h-3 w-3" /> Product ref</span>
                )}
                {p.avatar_ref_image && (
                  <span className="flex items-center gap-1"><User className="h-3 w-3" /> Avatar ref</span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {selected && (
        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <SectionHeader title={selected.product_name} description={`${selected.interaction_type} interaction`} />
            <div className="flex gap-2">
              <Button
                size="sm"
                onClick={() => handleGenerate(selected.id)}
                disabled={generating}
              >
                <Sparkles className="h-3.5 w-3.5 mr-1" />
                {generating ? "Generating..." : "Generate Prompts"}
              </Button>
              <button
                onClick={() => handleDelete(selected.id)}
                className="p-1.5 text-zinc-600 hover:text-red-400 transition"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          {genResult && (
            <div className="space-y-3">
              <PromptBlock
                label="Image Prompt (start frame)"
                text={genResult.image_prompt}
                onCopy={() => copyText(genResult.image_prompt)}
              />
              <PromptBlock
                label="Video Prompt (animation)"
                text={genResult.video_prompt}
                onCopy={() => copyText(genResult.video_prompt)}
              />
              <div className="text-[11px] text-zinc-500">
                Recommended duration: {genResult.duration_s}s
              </div>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}

function PromptBlock({ label, text, onCopy }: { label: string; text: string; onCopy: () => void }) {
  return (
    <div className="p-3 rounded-lg bg-zinc-50 border border-white/[0.04]">
      <div className="flex items-center justify-between mb-1">
        <span className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider">
          {label}
        </span>
        <button onClick={onCopy} className="p-1 text-zinc-600 hover:text-zinc-700 transition">
          <Copy className="h-3 w-3" />
        </button>
      </div>
      <p className="text-[12px] text-zinc-700 leading-relaxed">{text}</p>
    </div>
  );
}