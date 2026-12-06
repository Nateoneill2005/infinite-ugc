/** Ad Creatives — manage ad creative assets, assign caption styles, track status. */
import { useState, useEffect, useCallback } from "react";
import { Plus, Trash2, Video, Eye, Copy } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  creatives,
  type AdCreative,
  type ClientWorkspace,
} from "@/lib/api";
import { CAPTION_STYLES, findCaptionStyle } from "@/lib/captions";
import { Button, Card, SectionHeader, Skeleton, EmptyState, toast } from "@/components/ui";
import { useClientContext } from "@/hooks/useClientContext";
import { BrandFilterSelect, BrandOptionalSelect } from "@/components/BrandSelect";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { MarkWinningButton } from "@/components/MarkWinningButton";
import { SpinVariantsModal } from "@/components/SpinVariantsModal";
import { winningAds, type WinningAd } from "@/lib/api";

const PLATFORMS = ["meta", "tiktok", "youtube", "instagram"] as const;
const FORMATS = ["9:16", "16:9", "1:1", "4:5"] as const;
const STATUSES = ["draft", "review", "approved", "live", "paused"] as const;

export default function AdCreativesPage() {
  const { clientId: globalClientId, clientList } = useClientContext();
  const [list, setList] = useState<AdCreative[] | null>(null);
  const [filterClient, setFilterClient] = useState<number | undefined>();
  const activeFilter = globalClientId ?? filterClient;
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState<AdCreative | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [spinTarget, setSpinTarget] = useState<WinningAd | null>(null);

  async function openSpin(winningAdId: number) {
    try {
      setSpinTarget(await winningAds.get(winningAdId));
    } catch {
      toast({ title: "Could not load winning ad", tone: "rose" });
    }
  }
  const [form, setForm] = useState({
    name: "",
    client_id: undefined as number | undefined,
    platform: "meta",
    format: "9:16",
    caption_style: "tiktok_bounce",
    script: "",
    hook_text: "",
    cta_text: "",
  });

  const load = useCallback(async () => {
    try {
      const c = await creatives.list(activeFilter);
      setList(c);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load creatives");
      setList([]);
    }
  }, [activeFilter]);

  useEffect(() => { load(); }, [load]);

  async function handleCreate() {
    if (!form.name.trim()) return;
    await creatives.create(form);
    setForm({
      name: "", client_id: undefined, platform: "meta", format: "9:16",
      caption_style: "tiktok_bounce", script: "", hook_text: "", cta_text: "",
    });
    setCreating(false);
    toast({ title: "Creative created", tone: "emerald" });
    load();
  }

  async function handleStatusChange(id: number, status: string) {
    await creatives.update(id, { status });
    toast({ title: `Status → ${status}`, tone: "emerald" });
    load();
  }

  async function handleDelete(id: number) {
    try {
      await creatives.delete(id);
      setSelected(null);
      setDeleteTarget(null);
      toast({ title: "Deleted", tone: "amber" });
      load();
    } catch (e) {
      toast({ title: "Delete failed", description: e instanceof Error ? e.message : "", tone: "rose" });
    }
  }

  const statusColors: Record<string, string> = {
    draft: "bg-zinc-500/20 text-zinc-400",
    review: "bg-amber-500/20 text-amber-300",
    approved: "bg-blue-500/20 text-blue-300",
    live: "bg-emerald-500/20 text-emerald-300",
    paused: "bg-red-500/20 text-red-300",
  };

  return (
    <div className="px-6 py-6 max-w-[1200px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Ad Creatives
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            {list?.length ?? 0} creatives — ad assets for your brand and platforms
          </p>
        </div>
        <div className="flex gap-2">
          <BrandFilterSelect
            value={globalClientId ?? filterClient}
            onChange={setFilterClient}
            brands={clientList}
            disabled={globalClientId !== undefined}
          />
          <Button onClick={() => setCreating(true)}>
            <Plus className="h-3.5 w-3.5 mr-1" /> New Creative
          </Button>
        </div>
      </div>
      </BlurFade>

      {creating && (
        <Card className="p-4 space-y-3">
          <SectionHeader title="New Ad Creative" description="Set up a new ad creative asset" />
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <input
              className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="Creative name"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
            <BrandOptionalSelect
              compact
              showHint
              value={form.client_id}
              onChange={(client_id) => setForm({ ...form, client_id })}
              brands={clientList}
            />
            <select
              className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              value={form.platform}
              onChange={(e) => setForm({ ...form, platform: e.target.value })}
            >
              {PLATFORMS.map((p) => (
                <option key={p} value={p}>{p.charAt(0).toUpperCase() + p.slice(1)}</option>
              ))}
            </select>
            <select
              className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              value={form.format}
              onChange={(e) => setForm({ ...form, format: e.target.value })}
            >
              {FORMATS.map((f) => (
                <option key={f} value={f}>{f}</option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <select
              className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              value={form.caption_style}
              onChange={(e) => setForm({ ...form, caption_style: e.target.value })}
            >
              {CAPTION_STYLES.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.label} ({s.category})
                </option>
              ))}
            </select>
            <input
              className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="CTA text (e.g. Shop Now)"
              value={form.cta_text}
              onChange={(e) => setForm({ ...form, cta_text: e.target.value })}
            />
          </div>
          <input
            className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
            placeholder="Hook text (first line of the ad)"
            value={form.hook_text}
            onChange={(e) => setForm({ ...form, hook_text: e.target.value })}
          />
          <textarea
            className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] h-24"
            placeholder="Full ad script"
            value={form.script}
            onChange={(e) => setForm({ ...form, script: e.target.value })}
          />
          <div className="flex gap-2">
            <Button onClick={handleCreate}>Create</Button>
            <Button variant="ghost" onClick={() => setCreating(false)}>Cancel</Button>
          </div>
        </Card>
      )}

      {/* Creative cards */}
      {list === null ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-28 rounded-xl" />
          ))}
        </div>
      ) : list.length === 0 && !creating ? (
        <Card className="p-0">
          <EmptyState
            icon={<Video className="h-6 w-6" />}
            title="No ad creatives yet"
            description="Create your first ad creative — brand workspace is optional."
            action={
              <Button onClick={() => setCreating(true)}>
                <Plus className="h-3.5 w-3.5 mr-1" /> New Creative
              </Button>
            }
          />
        </Card>
      ) : (
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        {list.map((c) => {
          const captionStyle = findCaptionStyle(c.caption_style);
          const client = clientList.find((cl) => cl.id === c.client_id);
          return (
            <div
              key={c.id}
              role="button"
              tabIndex={0}
              onClick={() => setSelected(c)}
              onKeyDown={(e) => e.key === "Enter" && setSelected(c)}
              className={`surface p-4 cursor-pointer transition space-y-2 ${
                selected?.id === c.id
                  ? "ring-2 ring-violet-500"
                  : "hover:ring-1 hover:ring-white/[0.1]"
              }`}
            >
              <div className="flex items-center justify-between">
                <h3 className="text-[13px] font-semibold text-zinc-900 truncate">
                  {c.name}
                </h3>
                <span
                  className={`text-[9px] px-1.5 py-0.5 rounded-full font-semibold uppercase ${
                    statusColors[c.status] || statusColors.draft
                  }`}
                >
                  {c.status}
                </span>
              </div>
              <div className="flex flex-wrap gap-1">
                <Tag>{c.platform}</Tag>
                <Tag>{c.format}</Tag>
                {captionStyle && <Tag>{captionStyle.label}</Tag>}
                {client && <Tag>{client.name}</Tag>}
              </div>
              {c.hook_text && (
                <p className="text-[11px] text-zinc-400 italic truncate">
                  &ldquo;{c.hook_text}&rdquo;
                </p>
              )}
            </div>
          );
        })}
      </div>
      )}

      {/* Detail panel */}
      {selected && (
        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <SectionHeader title={selected.name} description="Creative details" />
            <div className="flex gap-2 items-center">
              <MarkWinningButton
                sourceType="creative"
                creativeId={selected.id}
                sourceId={selected.id}
                title={selected.name}
                hook={selected.hook_text ?? undefined}
                script={selected.script ?? undefined}
                clientId={selected.client_id ?? undefined}
                format={selected.format}
                onSpinRequest={openSpin}
              />
              <select
                className="px-2 py-1 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[11px]"
                value={selected.status}
                onChange={(e) => handleStatusChange(selected.id, e.target.value)}
              >
                {STATUSES.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
              <button
                onClick={() => setDeleteTarget(selected.id)}
                className="p-1.5 text-zinc-600 hover:text-red-400 transition"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 text-[12px]">
            <DetailItem label="Platform" value={selected.platform} />
            <DetailItem label="Format" value={selected.format} />
            <DetailItem label="Caption Style" value={selected.caption_style} />
            <DetailItem label="CTA" value={selected.cta_text || "—"} />
          </div>
          {selected.hook_text && (
            <div>
              <span className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider">
                Hook
              </span>
              <p className="text-[13px] text-zinc-800 mt-1">&ldquo;{selected.hook_text}&rdquo;</p>
            </div>
          )}
          {selected.script && (
            <div>
              <span className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider">
                Script
              </span>
              <p className="text-[12px] text-zinc-400 mt-1 whitespace-pre-wrap">
                {selected.script}
              </p>
            </div>
          )}
        </Card>
      )}

      {error && (
        <div className="rounded-lg bg-rose-500/10 border border-rose-500/20 px-4 py-3 text-[13px] text-rose-300">
          {error}
        </div>
      )}

      <SpinVariantsModal
        winning={spinTarget}
        open={!!spinTarget}
        onClose={() => setSpinTarget(null)}
      />

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete creative?"
        description="This will permanently delete this ad creative. This cannot be undone."
        confirmLabel="Delete"
        variant="danger"
        onConfirm={() => deleteTarget && handleDelete(deleteTarget)}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}

function Tag({ children }: { children: React.ReactNode }) {
  return (
    <span className="text-[9px] px-1.5 py-0.5 rounded bg-zinc-100 text-zinc-500 font-medium uppercase">
      {children}
    </span>
  );
}

function DetailItem({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <span className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider">
        {label}
      </span>
      <p className="text-zinc-700 mt-0.5">{value}</p>
    </div>
  );
}
