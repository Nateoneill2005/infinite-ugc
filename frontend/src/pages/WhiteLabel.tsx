/** White Label — per-client branding, custom domains, and billing. */
import { useState, useEffect, useCallback } from "react";
import { Palette, Globe, DollarSign, Check, Settings2 } from "lucide-react";
import {
  whiteLabel, clients,
  type WhiteLabelConfig, type ClientWorkspace,
} from "@/lib/api";
import { Button, Card, SectionHeader, toast } from "@/components/ui";

const PLANS = [
  { id: "starter", label: "Starter", price: 49, features: ["5 creatives/mo", "1 user", "Basic captions"] },
  { id: "growth", label: "Growth", price: 149, features: ["25 creatives/mo", "5 users", "All captions", "Export"] },
  { id: "scale", label: "Scale", price: 399, features: ["Unlimited creatives", "Unlimited users", "All features", "White label", "Custom domain"] },
  { id: "enterprise", label: "Enterprise", price: 0, features: ["Custom", "Dedicated support", "SLA", "API access"] },
] as const;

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
    billing_plan: "starter",
    billing_amount: 49,
    billing_currency: "USD",
    billing_interval: "monthly",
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
        billing_plan: wl.billing_plan,
        billing_amount: wl.billing_amount,
        billing_currency: wl.billing_currency,
        billing_interval: wl.billing_interval,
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
        billing_plan: "starter",
        billing_amount: 49,
        billing_currency: "USD",
        billing_interval: "monthly",
      });
    }
  }

  async function handleSave() {
    if (!selectedClient) return;
    await whiteLabel.upsert(selectedClient, form);
    toast({ title: "White label config saved", tone: "emerald" });
    loadConfig(selectedClient);
  }

  function selectPlan(planId: string) {
    const plan = PLANS.find((p) => p.id === planId);
    if (plan) {
      setForm({ ...form, billing_plan: planId, billing_amount: plan.price });
    }
  }

  return (
    <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">
          White Label & Billing
        </h1>
        <p className="text-[13px] text-zinc-500 mt-1">
          Custom branding, domains, and billing per client
        </p>
      </div>

      {/* Client selector */}
      <div className="flex gap-2 overflow-x-auto pb-1">
        {clientList.map((c) => (
          <button
            key={c.id}
            onClick={() => loadConfig(c.id)}
            className={`px-3 py-2 rounded-lg text-[12px] font-medium whitespace-nowrap transition ${
              selectedClient === c.id
                ? "bg-violet-500/20 text-violet-300 ring-1 ring-violet-500/40"
                : "bg-white/[0.04] text-zinc-400 hover:text-zinc-200"
            }`}
          >
            {c.name}
          </button>
        ))}
        {clientList.length === 0 && (
          <p className="text-[13px] text-zinc-600">
            No clients — create one first in Client Workspaces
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
                className="px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
                placeholder="Brand name"
                value={form.brand_name}
                onChange={(e) => setForm({ ...form, brand_name: e.target.value })}
              />
              <input
                className="px-3 py-2 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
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
                    className="flex-1 px-2 py-1 rounded bg-white/[0.04] border border-white/[0.06] text-zinc-200 text-[12px] font-mono"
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
                    className="flex-1 px-2 py-1 rounded bg-white/[0.04] border border-white/[0.06] text-zinc-200 text-[12px] font-mono"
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
                    className="flex-1 px-2 py-1 rounded bg-white/[0.04] border border-white/[0.06] text-zinc-200 text-[12px]"
                    placeholder="app.clientdomain.com"
                    value={form.custom_domain}
                    onChange={(e) => setForm({ ...form, custom_domain: e.target.value })}
                  />
                </div>
              </div>
            </div>

            {/* Preview */}
            <div className="p-4 rounded-lg border border-white/[0.06]"
                 style={{ background: `linear-gradient(135deg, ${form.primary_color}20, ${form.secondary_color}20)` }}>
              <div className="flex items-center gap-2 mb-2">
                <div
                  className="w-6 h-6 rounded"
                  style={{ background: `linear-gradient(135deg, ${form.primary_color}, ${form.secondary_color})` }}
                />
                <span className="text-[14px] font-bold text-zinc-100">{form.brand_name || "Brand"}</span>
              </div>
              <p className="text-[11px] text-zinc-400">
                White-labeled interface with custom branding
              </p>
            </div>
          </Card>

          {/* Billing Plans */}
          <Card className="p-4 space-y-4">
            <SectionHeader title="Billing Plan" description="Select pricing tier" />
            <div className="grid grid-cols-4 gap-3">
              {PLANS.map((plan) => (
                <div
                  key={plan.id}
                  role="button"
                  tabIndex={0}
                  onClick={() => selectPlan(plan.id)}
                  onKeyDown={(e) => e.key === "Enter" && selectPlan(plan.id)}
                  className={`p-4 rounded-lg cursor-pointer transition text-center ${
                    form.billing_plan === plan.id
                      ? "bg-violet-500/15 ring-2 ring-violet-500/40"
                      : "bg-white/[0.03] hover:bg-white/[0.05]"
                  }`}
                >
                  <div className="text-[14px] font-bold text-zinc-100">{plan.label}</div>
                  <div className="text-[20px] font-bold text-zinc-200 mt-1">
                    {plan.price ? `$${plan.price}` : "Custom"}
                    {plan.price > 0 && <span className="text-[11px] text-zinc-500">/mo</span>}
                  </div>
                  <div className="mt-2 space-y-0.5">
                    {plan.features.map((f, i) => (
                      <div key={i} className="text-[10px] text-zinc-400 flex items-center gap-1 justify-center">
                        <Check className="h-2.5 w-2.5 text-emerald-400" /> {f}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </Card>

          <Button onClick={handleSave}>Save Configuration</Button>
        </>
      )}
    </div>
  );
}
