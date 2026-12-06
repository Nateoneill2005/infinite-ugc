/** Hook Generator — AI generates batch hook variants from a single ad script. */
import { useState, useEffect, useCallback } from "react";
import { Sparkles, Trash2, Copy, Zap, ChevronDown, ChevronUp } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  adHooks,
  clients,
  type AdHookRecord,
  type AdHookVariant,
  type ClientWorkspace,
} from "@/lib/api";
import { Button, Card, SectionHeader, Skeleton, EmptyState, toast } from "@/components/ui";
import { BrandOptionalSelect } from "@/components/BrandSelect";
import { brandDisplayName } from "@/lib/brandLabels";
import { ConfirmDialog } from "@/components/ConfirmDialog";

export default function HookGeneratorPage() {
  const [records, setRecords] = useState<AdHookRecord[] | null>(null);
  const [clientList, setClientList] = useState<ClientWorkspace[]>([]);
  const [generating, setGenerating] = useState(false);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    product_name: "",
    script: "",
    num_hooks: 10,
    client_id: undefined as number | undefined,
  });

  const load = useCallback(async () => {
    try {
      const [h, c] = await Promise.all([adHooks.list(), clients.list()]);
      setRecords(h);
      setClientList(c);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load hooks");
      setRecords([]);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function handleGenerate() {
    if (!form.script.trim()) return;
    setGenerating(true);
    try {
      await adHooks.generate({
        product_name: form.product_name,
        script: form.script,
        num_hooks: form.num_hooks,
        client_id: form.client_id,
      });
      toast({ title: `${form.num_hooks} hooks generated`, tone: "emerald" });
      setForm({ product_name: "", script: "", num_hooks: 10, client_id: undefined });
      load();
    } catch {
      toast({ title: "Generation failed", tone: "amber" });
    } finally {
      setGenerating(false);
    }
  }

  function copyHook(hook: AdHookVariant) {
    navigator.clipboard.writeText(hook.full_script);
    toast({ title: "Script copied", tone: "emerald" });
  }

  async function handleDelete(id: number) {
    try {
      await adHooks.delete(id);
      setExpanded(null);
      setDeleteTarget(null);
      toast({ title: "Deleted", tone: "amber" });
      load();
    } catch (e) {
      toast({ title: "Delete failed", description: e instanceof Error ? e.message : "", tone: "rose" });
    }
  }

  const hookTypeColors: Record<string, string> = {
    curiosity: "bg-blue-500/20 text-blue-300",
    "pain point": "bg-red-500/20 text-red-300",
    "social proof": "bg-emerald-500/20 text-emerald-300",
    urgency: "bg-amber-500/20 text-amber-300",
    contrarian: "bg-purple-500/20 text-purple-300",
    story: "bg-pink-500/20 text-pink-300",
    statistic: "bg-cyan-500/20 text-cyan-300",
    question: "bg-indigo-500/20 text-indigo-300",
    "bold claim": "bg-orange-500/20 text-orange-300",
    "before/after": "bg-teal-500/20 text-teal-300",
  };

  return (
    <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
          Hook Generator
        </h1>
        <p className="text-[13px] text-zinc-500 mt-1">
          1 script &rarr; 10+ hook variants &rarr; batch test on Meta/TikTok
        </p>
      </div>
      </BlurFade>

      {/* Generator form */}
      <Card className="p-4 space-y-3">
        <SectionHeader
          title="Generate Hooks"
          description="Paste your base ad script and AI will generate multiple hook openings"
        />
        <div className="grid grid-cols-2 gap-3">
          <input
            className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
            placeholder="Product name"
            value={form.product_name}
            onChange={(e) => setForm({ ...form, product_name: e.target.value })}
          />
          <div className="flex gap-2">
            <BrandOptionalSelect
              compact
              className="flex-1"
              value={form.client_id}
              onChange={(client_id) => setForm({ ...form, client_id })}
              brands={clientList}
            />
            <select
              className="w-24 px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              value={form.num_hooks}
              onChange={(e) => setForm({ ...form, num_hooks: Number(e.target.value) })}
            >
              {[5, 10, 15, 20].map((n) => (
                <option key={n} value={n}>{n} hooks</option>
              ))}
            </select>
          </div>
        </div>
        <textarea
          className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] h-32"
          placeholder="Paste your base ad script here... AI will generate different hook openings for A/B testing"
          value={form.script}
          onChange={(e) => setForm({ ...form, script: e.target.value })}
        />
        <Button onClick={handleGenerate} disabled={generating || !form.script.trim()}>
          <Sparkles className="h-3.5 w-3.5 mr-1" />
          {generating ? "Generating..." : `Generate ${form.num_hooks} Hooks`}
        </Button>
      </Card>

      {/* Previous generations */}
      {records === null ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-20 rounded-xl" />
          ))}
        </div>
      ) : records.length === 0 ? (
        <Card className="p-0">
          <EmptyState
            icon={<Zap className="h-6 w-6" />}
            title="No hook sets generated yet"
            description="Paste an ad script above and generate your first batch of hook variants."
          />
        </Card>
      ) : (
      <div className="space-y-3">
        {records.map((rec) => {
          const isExpanded = expanded === rec.id;
          return (
            <Card key={rec.id} className="overflow-hidden">
              <div
                role="button"
                tabIndex={0}
                className="flex items-center justify-between p-4 cursor-pointer hover:bg-zinc-50 transition"
                onClick={() => setExpanded(isExpanded ? null : rec.id)}
                onKeyDown={(e) => e.key === "Enter" && setExpanded(isExpanded ? null : rec.id)}
              >
                <div className="flex items-center gap-3">
                  <Zap className="h-4 w-4 text-amber-400" />
                  <div>
                    <h3 className="text-[13px] font-semibold text-zinc-900">
                      {rec.product_name}
                    </h3>
                    <p className="text-[11px] text-zinc-500">
                      {rec.hooks.length} hooks &middot;{" "}
                      {brandDisplayName(rec.client_id, clientList)} &middot;{" "}
                      {new Date(rec.created_at * 1000).toLocaleDateString()}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={(e) => { e.stopPropagation(); setDeleteTarget(rec.id); }}
                    className="p-1 text-zinc-600 hover:text-red-400 transition"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                  {isExpanded ? (
                    <ChevronUp className="h-4 w-4 text-zinc-500" />
                  ) : (
                    <ChevronDown className="h-4 w-4 text-zinc-500" />
                  )}
                </div>
              </div>

              {isExpanded && (
                <div className="border-t border-white/[0.04] p-4 space-y-3">
                  <div className="text-[11px] text-zinc-500 mb-2">
                    <strong>Original script:</strong>{" "}
                    <span className="text-zinc-400">{rec.original_script.slice(0, 200)}...</span>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {rec.hooks.map((hook, i) => (
                      <div
                        key={i}
                        className="p-3 rounded-lg bg-zinc-50 border border-white/[0.04] space-y-2"
                      >
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-2">
                            <span className="text-[10px] font-bold text-zinc-400">
                              #{i + 1}
                            </span>
                            <span
                              className={`text-[9px] px-1.5 py-0.5 rounded-full font-semibold uppercase ${
                                hookTypeColors[hook.type.toLowerCase()] ||
                                "bg-zinc-500/20 text-zinc-700"
                              }`}
                            >
                              {hook.type}
                            </span>
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="text-[10px] text-zinc-500">
                              est. CTR: {hook.estimated_ctr}
                            </span>
                            <span className="text-[9px] px-1.5 py-0.5 rounded bg-zinc-100 text-zinc-500">
                              {hook.best_for}
                            </span>
                            <button
                              onClick={() => copyHook(hook)}
                              className="p-1 text-zinc-600 hover:text-zinc-700 transition"
                            >
                              <Copy className="h-3 w-3" />
                            </button>
                          </div>
                        </div>
                        <p className="text-[12px] text-zinc-800 font-medium leading-relaxed">
                          &ldquo;{hook.hook_text}&rdquo;
                        </p>
                        <p className="text-[11px] text-zinc-500 leading-relaxed line-clamp-3">
                          {hook.full_script}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </Card>
          );
        })}
      </div>
      )}

      {error && (
        <div className="rounded-lg bg-rose-500/10 border border-rose-500/20 px-4 py-3 text-[13px] text-rose-300">
          {error}
        </div>
      )}

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete hook record?"
        description="This will permanently delete this hook generation and all its variants."
        confirmLabel="Delete"
        variant="danger"
        onConfirm={() => deleteTarget && handleDelete(deleteTarget)}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}