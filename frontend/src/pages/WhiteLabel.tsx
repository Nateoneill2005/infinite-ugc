/** White Label — per-client branding and custom domains. */
import { useState, useEffect, useCallback } from "react";
import { Palette, Globe, DollarSign, Check, Settings2 } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  whiteLabel, clients,
  type WhiteLabelConfig, type ClientWorkspace,
} from "@/lib/api";
import { Button, Card, SectionHeader, toast } from "@/components/ui";


export default function WhiteLabelPage() {
  const [clientList, setClientList] = useState<ClientWorkspace[]>([]);
  const [selectedClient, setSelectedClient] = useState<number | null>(null);
  const [config, setConfig] = useState<WhiteLabelConfig | null>(null);
  const [form, setForm] = useState({
    brand_name: "",
    logo_url: "",
    primary_color: "#667eea",
    secondary_color: "#764ba2",
    custom_domain: "",
  });

  const loadClients = useCallback(async () => {
    const c = await clients.list();
    setClientList(c);
  }, []);

  useEffect(() => { loadClients(); }, [loadClients]);

  async function loadConfig(clientId: number) {
    setSelectedClient(clientId);
    try {
      const wl = await whiteLabel.get(clientId);
      setConfig(wl);
      setForm({
        brand_name: wl.brand_name,
        logo_url: wl.logo_url || "",
        primary_color: wl.primary_color,
        secondary_color: wl.secondary_color,
        custom_domain: wl.custom_domain || "",
      });
    } catch {
      setConfig(null);
      const client = clientList.find((c) => c.id === clientId);
      setForm({
        brand_name: client?.name || "",
        logo_url: "",
        primary_color: "#667eea",
        secondary_color: "#764ba2",
        custom_domain: "",
      });
    }
  }

  async function handleSave() {
    if (!selectedClient) return;
    await whiteLabel.upsert(selectedClient, form);
    toast({ title: "White label config saved", tone: "emerald" });
    loadConfig(selectedClient);
  }



  return (
    <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
          White Label
        </h1>
        <p className="text-[13px] text-zinc-500 mt-1">
          Custom branding and domains per brand workspace
        </p>
      </div>
      </BlurFade>

      {/* Client selector */}
      <div className="flex gap-2 overflow-x-auto pb-1">
        {clientList.map((c) => (
          <button
            key={c.id}
            onClick={() => loadConfig(c.id)}
            className={`px-3 py-2 rounded-lg text-[12px] font-medium whitespace-nowrap transition ${
              selectedClient === c.id
                ? "bg-zinc-100 text-zinc-700 ring-1 ring-zinc-400"
                : "bg-zinc-100 text-zinc-400 hover:text-zinc-800"
            }`}
          >
            {c.name}
          </button>
        ))}
        {clientList.length === 0 && (
          <p className="text-[13px] text-zinc-600">
            No brand workspaces yet — add one under Brands & Workspaces (optional)
          </p>
        )}
      </div>

      {selectedClient && (
        <>
          {/* Branding */}
          <Card className="p-4 space-y-4">
            <SectionHeader title="Branding" description="Custom colors, logo, domain" />
            <div className="grid grid-cols-2 gap-3">
              <input
                className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                placeholder="Brand name"
                value={form.brand_name}
                onChange={(e) => setForm({ ...form, brand_name: e.target.value })}
              />
              <input
                className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                placeholder="Logo URL"
                value={form.logo_url}
                onChange={(e) => setForm({ ...form, logo_url: e.target.value })}
              />
            </div>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="text-[10px] text-zinc-500 font-semibold uppercase block mb-1">
                  Primary Color
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="color"
                    value={form.primary_color}
                    onChange={(e) => setForm({ ...form, primary_color: e.target.value })}
                    className="w-8 h-8 rounded cursor-pointer"
                  />
                  <input
                    className="flex-1 px-2 py-1 rounded bg-zinc-100 border border-zinc-200 text-zinc-800 text-[12px] font-mono"
                    value={form.primary_color}
                    onChange={(e) => setForm({ ...form, primary_color: e.target.value })}
                  />
                </div>
              </div>
              <div>
                <label className="text-[10px] text-zinc-500 font-semibold uppercase block mb-1">
                  Secondary Color
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="color"
                    value={form.secondary_color}
                    onChange={(e) => setForm({ ...form, secondary_color: e.target.value })}
                    className="w-8 h-8 rounded cursor-pointer"
                  />
                  <input
                    className="flex-1 px-2 py-1 rounded bg-zinc-100 border border-zinc-200 text-zinc-800 text-[12px] font-mono"
                    value={form.secondary_color}
                    onChange={(e) => setForm({ ...form, secondary_color: e.target.value })}
                  />
                </div>
              </div>
              <div>
                <label className="text-[10px] text-zinc-500 font-semibold uppercase block mb-1">
                  Custom Domain
                </label>
                <div className="flex items-center gap-1">
                  <Globe className="h-3.5 w-3.5 text-zinc-500" />
                  <input
                    className="flex-1 px-2 py-1 rounded bg-zinc-100 border border-zinc-200 text-zinc-800 text-[12px]"
                    placeholder="app.clientdomain.com"
                    value={form.custom_domain}
                    onChange={(e) => setForm({ ...form, custom_domain: e.target.value })}
                  />
                </div>
              </div>
            </div>

            {/* Preview */}
            <div className="p-4 rounded-lg border border-zinc-200"
                 style={{ background: `linear-gradient(135deg, ${form.primary_color}20, ${form.secondary_color}20)` }}>
              <div className="flex items-center gap-2 mb-2">
                <div
                  className="w-6 h-6 rounded"
                  style={{ background: `linear-gradient(135deg, ${form.primary_color}, ${form.secondary_color})` }}
                />
                <span className="text-[14px] font-bold text-zinc-900">{form.brand_name || "Brand"}</span>
              </div>
              <p className="text-[11px] text-zinc-400">
                White-labeled interface with custom branding
              </p>
            </div>
          </Card>

          <Button onClick={handleSave}>Save Configuration</Button>
        </>
      )}
    </div>
  );
}