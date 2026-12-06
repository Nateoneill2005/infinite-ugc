/** Brands & Workspaces — optional workspaces for your brand or agency clients. */
import { useState, useEffect, useCallback } from "react";
import { Plus, Trash2, Globe, Palette, ExternalLink, Key, Copy } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import { clients, type ClientWorkspace } from "@/lib/api";
import { Button, Card, SectionHeader, Skeleton, EmptyState, toast } from "@/components/ui";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { BRAND_LABELS } from "@/lib/brandLabels";

export default function ClientsPage() {
  const [list, setList] = useState<ClientWorkspace[] | null>(null);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({
    name: "",
    website_url: "",
    brand_colors: "",
    brand_voice: "",
    notes: "",
  });
  const [selected, setSelected] = useState<ClientWorkspace | null>(null);
  const [editing, setEditing] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ingestInfo, setIngestInfo] = useState<{
    ingest_api_key: string;
    ingest_url: string;
  } | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await clients.list();
      setList(data);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load brands");
      setList([]);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!selected) {
      setIngestInfo(null);
      return;
    }
    clients.getIngestKey(selected.id).then(setIngestInfo).catch(() => setIngestInfo(null));
  }, [selected?.id]);

  async function handleCreate() {
    if (!form.name.trim()) return;
    await clients.create({
      name: form.name.trim(),
      slug: form.name.trim().toLowerCase().replace(/\s+/g, "-"),
      website_url: form.website_url || null,
      brand_colors: form.brand_colors || null,
      brand_voice: form.brand_voice || null,
      notes: form.notes || null,
    });
    setForm({ name: "", website_url: "", brand_colors: "", brand_voice: "", notes: "" });
    setCreating(false);
    toast({ title: "Brand workspace created", tone: "emerald" });
    load();
  }

  async function handleDelete(id: number) {
    try {
      await clients.delete(id);
      setSelected(null);
      setDeleteTarget(null);
      toast({ title: "Brand workspace deleted", tone: "amber" });
      load();
    } catch (e) {
      toast({ title: "Delete failed", description: e instanceof Error ? e.message : "", tone: "rose" });
    }
  }

  async function handleUpdate() {
    if (!selected) return;
    await clients.update(selected.id, {
      name: selected.name,
      website_url: selected.website_url,
      brand_colors: selected.brand_colors,
      brand_voice: selected.brand_voice,
      notes: selected.notes,
    });
    setEditing(false);
    toast({ title: "Brand workspace updated", tone: "emerald" });
    load();
  }

  return (
    <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            {BRAND_LABELS.pageTitle}
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            {BRAND_LABELS.pageSubtitle(list?.length ?? 0)}
          </p>
        </div>
        <Button onClick={() => setCreating(true)}>
          <Plus className="h-3.5 w-3.5 mr-1" /> {BRAND_LABELS.addBrand}
        </Button>
      </div>
      </BlurFade>

      {creating && (
        <Card className="p-4 space-y-3">
          <SectionHeader
            title={BRAND_LABELS.newBrand}
            description="Optional — for your company or a separate client brand (agencies)"
          />
          <div className="grid grid-cols-2 gap-3">
            <input
              className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="Brand / workspace name"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
            <input
              className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="Website URL"
              value={form.website_url}
              onChange={(e) => setForm({ ...form, website_url: e.target.value })}
            />
            <input
              className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="Brand colors (hex, comma-separated)"
              value={form.brand_colors}
              onChange={(e) => setForm({ ...form, brand_colors: e.target.value })}
            />
            <input
              className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="Brand voice (e.g. casual, professional, edgy)"
              value={form.brand_voice}
              onChange={(e) => setForm({ ...form, brand_voice: e.target.value })}
            />
          </div>
          <textarea
            className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] h-20"
            placeholder="Notes (industry, ICP, key products, etc.)"
            value={form.notes}
            onChange={(e) => setForm({ ...form, notes: e.target.value })}
          />
          <div className="flex gap-2">
            <Button onClick={handleCreate}>Create</Button>
            <Button variant="ghost" onClick={() => setCreating(false)}>Cancel</Button>
          </div>
        </Card>
      )}

      {list === null ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-28 rounded-xl" />
          ))}
        </div>
      ) : list.length === 0 && !creating ? (
        <Card className="p-0">
          <EmptyState
            icon={<Plus className="h-6 w-6" />}
            title={BRAND_LABELS.noBrandsYet}
            description={BRAND_LABELS.noBrandsDescription}
            action={
              <Button onClick={() => setCreating(true)}>
                <Plus className="h-3.5 w-3.5 mr-1" /> {BRAND_LABELS.addBrand}
              </Button>
            }
          />
        </Card>
      ) : (
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        {(list ?? []).map((c) => (
          <div
            key={c.id}
            role="button"
            tabIndex={0}
            onClick={() => { setSelected(c); setEditing(false); }}
            onKeyDown={(e) => e.key === "Enter" && setSelected(c)}
            className={`surface p-4 cursor-pointer transition space-y-2 ${
              selected?.id === c.id
                ? "ring-2 ring-violet-500"
                : "hover:ring-1 hover:ring-white/[0.1]"
            }`}
          >
            <div className="flex items-center justify-between">
              <h3 className="text-[13px] font-semibold text-zinc-900">{c.name}</h3>
              <span className="text-[10px] text-zinc-600 font-mono">{c.slug}</span>
            </div>
            {c.website_url && (
              <div className="flex items-center gap-1 text-[11px] text-zinc-500">
                <Globe className="h-3 w-3" />
                <span className="truncate">{c.website_url}</span>
              </div>
            )}
            {c.brand_colors && (
              <div className="flex items-center gap-1">
                <Palette className="h-3 w-3 text-zinc-500" />
                <div className="flex gap-1">
                  {c.brand_colors.split(",").map((color, i) => (
                    <div
                      key={i}
                      className="w-4 h-4 rounded ring-1 ring-white/[0.1]"
                      style={{ backgroundColor: color.trim() }}
                    />
                  ))}
                </div>
              </div>
            )}
            {c.brand_voice && (
              <p className="text-[10px] text-zinc-500 italic truncate">{c.brand_voice}</p>
            )}
          </div>
        ))}
      </div>
      )}

      {error && (
        <div className="rounded-lg bg-rose-500/10 border border-rose-500/20 px-4 py-3 text-[13px] text-rose-300">
          {error}
        </div>
      )}

      {selected && (
        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <SectionHeader
              title={selected.name}
              description={`Workspace for ${selected.name}`}
            />
            <div className="flex gap-2">
              <Button variant="ghost" size="sm" onClick={() => setEditing(!editing)}>
                {editing ? "Cancel" : "Edit"}
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setDeleteTarget(selected.id)}
                className="text-red-400 hover:text-red-300"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>

          {editing ? (
            <div className="space-y-3">
              <input
                className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                value={selected.name}
                onChange={(e) => setSelected({ ...selected, name: e.target.value })}
              />
              <input
                className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                value={selected.website_url || ""}
                onChange={(e) => setSelected({ ...selected, website_url: e.target.value })}
                placeholder="Website URL"
              />
              <input
                className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                value={selected.brand_colors || ""}
                onChange={(e) => setSelected({ ...selected, brand_colors: e.target.value })}
                placeholder="Brand colors"
              />
              <input
                className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                value={selected.brand_voice || ""}
                onChange={(e) => setSelected({ ...selected, brand_voice: e.target.value })}
                placeholder="Brand voice"
              />
              <textarea
                className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] h-20"
                value={selected.notes || ""}
                onChange={(e) => setSelected({ ...selected, notes: e.target.value })}
                placeholder="Notes"
              />
              <Button onClick={handleUpdate}>Save Changes</Button>
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-4 text-[12px]">
              <DetailItem label="Website" value={selected.website_url || "—"} />
              <DetailItem label="Brand Colors" value={selected.brand_colors || "—"} />
              <DetailItem label="Brand Voice" value={selected.brand_voice || "—"} />
              <DetailItem label="Notes" value={selected.notes || "—"} />
              <DetailItem
                label="Created"
                value={new Date(selected.created_at * 1000).toLocaleDateString()}
              />
            </div>
          )}

          {!editing && ingestInfo && (
            <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3 space-y-2">
              <div className="flex items-center gap-2 text-[12px] font-medium text-zinc-800">
                <Key className="h-3.5 w-3.5" />
                Research ingest (webhook)
              </div>
              <p className="text-[11px] text-zinc-500">
                POST to ingest URL with header <code className="text-zinc-700">X-API-Key</code> — JSON may include items, scripts, rules, niches.
              </p>
              <div className="flex gap-2 items-center">
                <input
                  readOnly
                  className="flex-1 px-2 py-1 rounded bg-white border border-zinc-200 text-[11px] font-mono text-zinc-700"
                  value={ingestInfo.ingest_url}
                />
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    void navigator.clipboard.writeText(ingestInfo.ingest_url);
                    toast({ title: "URL copied", tone: "emerald" });
                  }}
                >
                  <Copy className="h-3 w-3" />
                </Button>
              </div>
              <div className="flex gap-2 items-center">
                <input
                  readOnly
                  className="flex-1 px-2 py-1 rounded bg-white border border-zinc-200 text-[11px] font-mono text-zinc-700"
                  value={ingestInfo.ingest_api_key}
                />
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    void navigator.clipboard.writeText(ingestInfo.ingest_api_key);
                    toast({ title: "API key copied", tone: "emerald" });
                  }}
                >
                  <Copy className="h-3 w-3" />
                </Button>
              </div>
              <Button
                variant="secondary"
                size="sm"
                onClick={async () => {
                  const res = await clients.rotateIngestKey(selected.id);
                  setIngestInfo((prev) =>
                    prev ? { ...prev, ingest_api_key: res.ingest_api_key } : prev,
                  );
                  toast({ title: "API key rotated", tone: "amber" });
                }}
              >
                Rotate API key
              </Button>
            </div>
          )}
        </Card>
      )}
      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete brand workspace?"
        description="This will permanently delete this workspace and associated data. This cannot be undone."
        confirmLabel="Delete workspace"
        variant="danger"
        onConfirm={() => deleteTarget && handleDelete(deleteTarget)}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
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