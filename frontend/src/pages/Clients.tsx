/** Client Workspaces — manage enterprise client accounts with brand kits. */
import { useState, useEffect, useCallback } from "react";
import { Plus, Trash2, Globe, Palette, ExternalLink } from "lucide-react";
import { clients, type ClientWorkspace } from "@/lib/api";
import { Button, Card, SectionHeader, toast } from "@/components/ui";

export default function ClientsPage() {
  const [list, setList] = useState<ClientWorkspace[]>([]);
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

  const load = useCallback(async () => {
    const data = await clients.list();
    setList(data);
  }, []);

  useEffect(() => { load(); }, [load]);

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
    toast({ title: "Client created", tone: "emerald" });
    load();
  }

  async function handleDelete(id: number) {
    await clients.delete(id);
    setSelected(null);
    toast({ title: "Client deleted", tone: "amber" });
    load();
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
    toast({ title: "Client updated", tone: "emerald" });
    load();
  }

  return (
    <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">
            Client Workspaces
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            {list.length} clients — manage brand kits, assets, and campaigns per client
          </p>
        </div>
        <Button onClick={() => setCreating(true)}>
          <Plus className="h-3.5 w-3.5 mr-1" /> Add Client
        </Button>
      </div>

      {creating && (
        <Card className="p-4 space-y-3">
          <SectionHeader title="New Client" description="Create a workspace for a new client" />
          <div className="grid grid-cols-2 gap-3">
            <input
              className="w-full px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
              placeholder="Client name"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
            <input
              className="w-full px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
              placeholder="Website URL"
              value={form.website_url}
              onChange={(e) => setForm({ ...form, website_url: e.target.value })}
            />
            <input
              className="w-full px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
              placeholder="Brand colors (hex, comma-separated)"
              value={form.brand_colors}
              onChange={(e) => setForm({ ...form, brand_colors: e.target.value })}
            />
            <input
              className="w-full px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
              placeholder="Brand voice (e.g. casual, professional, edgy)"
              value={form.brand_voice}
              onChange={(e) => setForm({ ...form, brand_voice: e.target.value })}
            />
          </div>
          <textarea
            className="w-full px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px] h-20"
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

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        {list.map((c) => (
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
              <h3 className="text-[13px] font-semibold text-zinc-100">{c.name}</h3>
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
                onClick={() => handleDelete(selected.id)}
                className="text-red-400 hover:text-red-300"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>

          {editing ? (
            <div className="space-y-3">
              <input
                className="w-full px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
                value={selected.name}
                onChange={(e) => setSelected({ ...selected, name: e.target.value })}
              />
              <input
                className="w-full px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
                value={selected.website_url || ""}
                onChange={(e) => setSelected({ ...selected, website_url: e.target.value })}
                placeholder="Website URL"
              />
              <input
                className="w-full px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
                value={selected.brand_colors || ""}
                onChange={(e) => setSelected({ ...selected, brand_colors: e.target.value })}
                placeholder="Brand colors"
              />
              <input
                className="w-full px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
                value={selected.brand_voice || ""}
                onChange={(e) => setSelected({ ...selected, brand_voice: e.target.value })}
                placeholder="Brand voice"
              />
              <textarea
                className="w-full px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px] h-20"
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
        </Card>
      )}
    </div>
  );
}

function DetailItem({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <span className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider">
        {label}
      </span>
      <p className="text-zinc-300 mt-0.5">{value}</p>
    </div>
  );
}
