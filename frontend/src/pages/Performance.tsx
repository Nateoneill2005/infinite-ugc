/** Performance Dashboard — track creative ad performance metrics (CTR, CPA, ROAS). */
import { useState, useEffect, useCallback } from "react";
import {
  TrendingUp,
  TrendingDown,
  DollarSign,
  MousePointerClick,
  Eye,
  Target,
  BarChart3,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  creatives,
  clients,
  type AdCreative,
  type CreativePerformance,
  type ClientWorkspace,
} from "@/lib/api";
import { Card, SectionHeader, Skeleton, EmptyState, toast } from "@/components/ui";
import { MarkWinningButton } from "@/components/MarkWinningButton";
import { SpinVariantsModal } from "@/components/SpinVariantsModal";
import { winningAds, type WinningAd } from "@/lib/api";
import { useClientContext } from "@/hooks/useClientContext";
import { BrandFilterSelect } from "@/components/BrandSelect";

interface CreativeWithPerf extends AdCreative {
  perf: CreativePerformance | null;
}

export default function PerformancePage() {
  const { clientId: globalClientId, clientList } = useClientContext();
  const [items, setItems] = useState<CreativeWithPerf[]>([]);
  const [filterClient, setFilterClient] = useState<number | undefined>();
  const activeFilter = globalClientId ?? filterClient;
  const [editingPerf, setEditingPerf] = useState<number | null>(null);
  const [perfForm, setPerfForm] = useState({
    impressions: 0,
    clicks: 0,
    spend: 0,
    conversions: 0,
    roas: 0,
  });
  const [spinTarget, setSpinTarget] = useState<WinningAd | null>(null);

  async function openSpin(winningAdId: number) {
    try {
      const w = await winningAds.get(winningAdId);
      setSpinTarget(w);
    } catch {
      toast({ title: "Could not load winning ad", tone: "rose" });
    }
  }

  const load = useCallback(async () => {
    try {
      const cList = await creatives.list(activeFilter);
      const withPerf: CreativeWithPerf[] = await Promise.all(
        cList.map(async (c) => {
          const perfs = await creatives.getPerformance(c.id);
          return { ...c, perf: perfs.length > 0 ? perfs[0] : null };
        }),
      );
      setItems(withPerf);
    } catch (e) {
      toast({ title: "Failed to load performance data", description: e instanceof Error ? e.message : "", tone: "rose" });
    }
  }, [activeFilter]);

  useEffect(() => { load(); }, [load]);

  const totalSpend = items.reduce((s, i) => s + (i.perf?.spend ?? 0), 0);
  const totalImpressions = items.reduce((s, i) => s + (i.perf?.impressions ?? 0), 0);
  const totalClicks = items.reduce((s, i) => s + (i.perf?.clicks ?? 0), 0);
  const totalConversions = items.reduce((s, i) => s + (i.perf?.conversions ?? 0), 0);
  const avgCTR = totalImpressions > 0 ? (totalClicks / totalImpressions) * 100 : 0;
  const avgCPA = totalConversions > 0 ? totalSpend / totalConversions : 0;
  const avgROAS = totalSpend > 0
    ? items.reduce((s, i) => s + (i.perf?.roas ?? 0), 0) / items.filter((i) => i.perf).length || 0
    : 0;

  async function handleSavePerf(id: number) {
    const ctr = perfForm.impressions > 0
      ? (perfForm.clicks / perfForm.impressions) * 100
      : 0;
    const cpa = perfForm.conversions > 0
      ? perfForm.spend / perfForm.conversions
      : 0;
    await creatives.upsertPerformance(id, {
      ...perfForm,
      ctr: Math.round(ctr * 100) / 100,
      cpa: Math.round(cpa * 100) / 100,
    });
    setEditingPerf(null);
    toast({ title: "Performance updated", tone: "emerald" });
    load();
  }

  return (
    <div className="px-6 py-6 max-w-[1200px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Creative Performance
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Track ad performance — link creatives to real ROAS, CPA, CTR
          </p>
        </div>
        <BrandFilterSelect
          value={globalClientId ?? filterClient}
          onChange={setFilterClient}
          brands={clientList}
          disabled={globalClientId !== undefined}
        />
      </div>
      </BlurFade>

      {/* KPI cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3">
        <KPICard
          icon={<Eye className="h-4 w-4 text-blue-400" />}
          label="Impressions"
          value={totalImpressions.toLocaleString()}
        />
        <KPICard
          icon={<MousePointerClick className="h-4 w-4 text-emerald-400" />}
          label="Clicks"
          value={totalClicks.toLocaleString()}
        />
        <KPICard
          icon={<Target className="h-4 w-4 text-purple-400" />}
          label="Avg CTR"
          value={`${avgCTR.toFixed(2)}%`}
        />
        <KPICard
          icon={<DollarSign className="h-4 w-4 text-amber-400" />}
          label="Total Spend"
          value={`$${totalSpend.toFixed(2)}`}
        />
        <KPICard
          icon={<TrendingDown className="h-4 w-4 text-red-400" />}
          label="Avg CPA"
          value={`$${avgCPA.toFixed(2)}`}
        />
        <KPICard
          icon={<TrendingUp className="h-4 w-4 text-emerald-400" />}
          label="Avg ROAS"
          value={`${avgROAS.toFixed(2)}x`}
        />
      </div>

      {/* Creative performance table */}
      {items.length === 0 ? (
        <Card className="p-0">
          <EmptyState
            icon={<BarChart3 className="h-6 w-6" />}
            title="No performance data yet"
            description="Create ad creatives first, then come back to track their performance."
          />
        </Card>
      ) : (
      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-[12px]">
            <thead>
              <tr className="border-b border-white/[0.04]">
                <th className="text-left px-4 py-3 text-zinc-500 font-semibold uppercase tracking-wider">
                  Creative
                </th>
                <th className="text-left px-3 py-3 text-zinc-500 font-semibold uppercase tracking-wider">
                  Platform
                </th>
                <th className="text-right px-3 py-3 text-zinc-500 font-semibold uppercase tracking-wider">
                  Impressions
                </th>
                <th className="text-right px-3 py-3 text-zinc-500 font-semibold uppercase tracking-wider">
                  Clicks
                </th>
                <th className="text-right px-3 py-3 text-zinc-500 font-semibold uppercase tracking-wider">
                  CTR
                </th>
                <th className="text-right px-3 py-3 text-zinc-500 font-semibold uppercase tracking-wider">
                  Spend
                </th>
                <th className="text-right px-3 py-3 text-zinc-500 font-semibold uppercase tracking-wider">
                  CPA
                </th>
                <th className="text-right px-3 py-3 text-zinc-500 font-semibold uppercase tracking-wider">
                  ROAS
                </th>
                <th className="text-center px-3 py-3 text-zinc-500 font-semibold uppercase tracking-wider">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => {
                const p = item.perf;
                const isEditing = editingPerf === item.id;
                return (
                  <tr
                    key={item.id}
                    className="border-b border-white/[0.02] hover:bg-zinc-50 transition"
                  >
                    <td className="px-4 py-3">
                      <div className="font-medium text-zinc-800">{item.name}</div>
                      <div className="text-[10px] text-zinc-500">
                        {item.status} &middot; {item.caption_style}
                      </div>
                    </td>
                    <td className="px-3 py-3 text-zinc-400">{item.platform}</td>
                    {isEditing ? (
                      <>
                        <td className="px-2 py-2">
                          <input
                            type="number"
                            className="w-20 px-2 py-1 rounded bg-zinc-100 border border-zinc-200 text-zinc-900 text-[11px] text-right"
                            value={perfForm.impressions}
                            onChange={(e) =>
                              setPerfForm({ ...perfForm, impressions: Number(e.target.value) })
                            }
                          />
                        </td>
                        <td className="px-2 py-2">
                          <input
                            type="number"
                            className="w-16 px-2 py-1 rounded bg-zinc-100 border border-zinc-200 text-zinc-900 text-[11px] text-right"
                            value={perfForm.clicks}
                            onChange={(e) =>
                              setPerfForm({ ...perfForm, clicks: Number(e.target.value) })
                            }
                          />
                        </td>
                        <td className="px-3 py-3 text-right text-zinc-400">—</td>
                        <td className="px-2 py-2">
                          <input
                            type="number"
                            step="0.01"
                            className="w-20 px-2 py-1 rounded bg-zinc-100 border border-zinc-200 text-zinc-900 text-[11px] text-right"
                            value={perfForm.spend}
                            onChange={(e) =>
                              setPerfForm({ ...perfForm, spend: Number(e.target.value) })
                            }
                          />
                        </td>
                        <td className="px-3 py-3 text-right text-zinc-400">—</td>
                        <td className="px-2 py-2">
                          <input
                            type="number"
                            step="0.01"
                            className="w-16 px-2 py-1 rounded bg-zinc-100 border border-zinc-200 text-zinc-900 text-[11px] text-right"
                            value={perfForm.roas}
                            onChange={(e) =>
                              setPerfForm({ ...perfForm, roas: Number(e.target.value) })
                            }
                          />
                        </td>
                        <td className="px-3 py-3 text-center">
                          <button
                            onClick={() => handleSavePerf(item.id)}
                            className="text-[10px] text-emerald-400 hover:text-emerald-300 font-semibold"
                          >
                            Save
                          </button>
                        </td>
                      </>
                    ) : (
                      <>
                        <td className="px-3 py-3 text-right text-zinc-700">
                          {p?.impressions?.toLocaleString() ?? "—"}
                        </td>
                        <td className="px-3 py-3 text-right text-zinc-700">
                          {p?.clicks?.toLocaleString() ?? "—"}
                        </td>
                        <td className="px-3 py-3 text-right text-zinc-700">
                          {p ? `${p.ctr.toFixed(2)}%` : "—"}
                        </td>
                        <td className="px-3 py-3 text-right text-zinc-700">
                          {p ? `$${p.spend.toFixed(2)}` : "—"}
                        </td>
                        <td className="px-3 py-3 text-right text-zinc-700">
                          {p ? `$${p.cpa.toFixed(2)}` : "—"}
                        </td>
                        <td className="px-3 py-3 text-right">
                          <span
                            className={
                              p && p.roas >= 2
                                ? "text-emerald-400 font-semibold"
                                : p && p.roas >= 1
                                  ? "text-amber-400"
                                  : "text-zinc-400"
                            }
                          >
                            {p ? `${p.roas.toFixed(2)}x` : "—"}
                          </span>
                        </td>
                        <td className="px-3 py-3 text-center">
                          <div className="flex flex-col items-center gap-1">
                            <button
                              onClick={() => {
                                setEditingPerf(item.id);
                                setPerfForm({
                                  impressions: p?.impressions ?? 0,
                                  clicks: p?.clicks ?? 0,
                                  spend: p?.spend ?? 0,
                                  conversions: p?.conversions ?? 0,
                                  roas: p?.roas ?? 0,
                                });
                              }}
                              className="text-[10px] text-[#1e40af] hover:text-zinc-700 font-semibold"
                            >
                              Edit
                            </button>
                            <MarkWinningButton
                              sourceType="creative"
                              creativeId={item.id}
                              sourceId={item.id}
                              title={item.name}
                              hook={item.hook_text ?? undefined}
                              script={item.script ?? undefined}
                              clientId={item.client_id ?? undefined}
                              performance={p ? { ...p } : undefined}
                              size="xs"
                              onSpinRequest={openSpin}
                            />
                          </div>
                        </td>
                      </>
                    )}
                  </tr>
                );
              })}
              {items.length === 0 && (
                <tr>
                  <td colSpan={9} className="px-4 py-8 text-center text-zinc-600 text-[13px]">
                    No creatives yet — create one from the Ad Creatives page
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>
      )}

      <SpinVariantsModal
        winning={spinTarget}
        open={!!spinTarget}
        onClose={() => setSpinTarget(null)}
        onComplete={load}
      />
    </div>
  );
}

function KPICard({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
}) {
  return (
    <Card className="p-3 space-y-1">
      <div className="flex items-center gap-2">
        {icon}
        <span className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider">
          {label}
        </span>
      </div>
      <p className="text-lg font-bold text-zinc-900">{value}</p>
    </Card>
  );
}