/** Winning ads library — mark winners and spin variant batches. */
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Crown, RefreshCw, Sparkles, Trash2 } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  winningAds,
  type WinningAd,
  type WinningAdCandidate,
} from "@/lib/api";
import {
  Button,
  Card,
  EmptyState,
  SectionHeader,
  Skeleton,
  toast,
} from "@/components/ui";
import { SpinVariantsModal } from "@/components/SpinVariantsModal";
import { useClientContext } from "@/hooks/useClientContext";
import { BrandFilterSelect } from "@/components/BrandSelect";
import { ConfirmDialog } from "@/components/ConfirmDialog";

export default function WinningAdsPage() {
  const { clientId: globalClientId, clientList } = useClientContext();
  const [filterClient, setFilterClient] = useState<number | undefined>();
  const activeFilter = globalClientId ?? filterClient;
  const [items, setItems] = useState<WinningAd[] | null>(null);
  const [candidates, setCandidates] = useState<WinningAdCandidate[]>([]);
  const [spinTarget, setSpinTarget] = useState<WinningAd | null>(null);
  const [deleteId, setDeleteId] = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      const [list, det] = await Promise.all([
        winningAds.list(activeFilter),
        winningAds.detectCandidates(activeFilter),
      ]);
      setItems(list);
      setCandidates(det.candidates);
    } catch (e) {
      toast({
        title: "Failed to load winning ads",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
      setItems([]);
    }
  }, [activeFilter]);

  useEffect(() => {
    load();
  }, [load]);

  async function markCandidate(c: WinningAdCandidate) {
    try {
      await winningAds.mark({
        source_type: c.source_type as "episode" | "creative",
        source_id: c.source_id,
        episode_id: c.source_type === "episode" ? c.source_id : undefined,
        creative_id: c.source_type === "creative" ? c.source_id : undefined,
        title: c.title,
        mark_reason: c.reason,
        winning_score: c.winning_score,
      });
      toast({ title: "Marked as winning", tone: "emerald" });
      load();
    } catch (e) {
      toast({
        title: "Mark failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    }
  }

  async function handleDelete(id: number) {
    try {
      await winningAds.delete(id);
      setDeleteId(null);
      toast({ title: "Removed", tone: "amber" });
      load();
    } catch (e) {
      toast({ title: "Delete failed", tone: "rose" });
    }
  }

  return (
    <div className="px-6 py-6 max-w-[1200px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-amber-500/15 ring-1 ring-amber-500/25 text-amber-300">
              <Crown className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
                Winning Ads
              </h1>
              <p className="text-[13px] text-zinc-500 mt-0.5">
                Top performers — spin hooks, angles, formats, and episode batches
              </p>
            </div>
          </div>
          <div className="flex gap-2">
            <BrandFilterSelect
              value={globalClientId ?? filterClient}
              onChange={setFilterClient}
              brands={clientList}
              disabled={globalClientId !== undefined}
            />
            <Button variant="ghost" size="sm" onClick={load}>
              <RefreshCw className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      </BlurFade>

      {candidates.length > 0 && (
        <Card className="p-4 space-y-3">
          <SectionHeader
            title="Suggested winners"
            description="High creative score or strong performance metrics"
          />
          <div className="space-y-2">
            {candidates.slice(0, 5).map((c) => (
              <div
                key={`${c.source_type}-${c.source_id}`}
                className="flex items-center justify-between gap-3 py-2 border-b border-white/[0.04] last:border-0"
              >
                <div className="min-w-0">
                  <div className="text-[13px] font-medium text-zinc-800 truncate">
                    {c.title}
                  </div>
                  <div className="text-[10px] text-zinc-500">
                    {c.source_type} #{c.source_id} · {c.reason.replace("_", " ")}
                    {c.winning_score != null ? ` · ${c.winning_score}` : ""}
                  </div>
                </div>
                <Button size="sm" variant="ghost" onClick={() => markCandidate(c)}>
                  Mark
                </Button>
              </div>
            ))}
          </div>
        </Card>
      )}

      {items === null ? (
        <div className="space-y-3">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : items.length === 0 ? (
        <Card className="p-0">
          <EmptyState
            icon={<Crown className="h-6 w-6" />}
            title="No winning ads yet"
            description="Mark high-scoring creatives or top performers from Episodes, Ad Creatives, or Performance."
          />
        </Card>
      ) : (
        <div className="space-y-3">
          {items.map((w) => (
            <Card key={w.id} className="p-4">
              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <h3 className="text-[14px] font-semibold text-zinc-900">{w.title}</h3>
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 font-medium">
                      {w.mark_reason.replace("_", " ")}
                    </span>
                    {w.winning_score > 0 && (
                      <span className="text-[10px] text-zinc-500">
                        score {Math.round(w.winning_score)}
                      </span>
                    )}
                  </div>
                  {w.hook_text && (
                    <p className="text-[12px] text-zinc-400 mt-1 line-clamp-2">
                      {w.hook_text}
                    </p>
                  )}
                  <div className="flex gap-3 mt-2 text-[10px] text-zinc-500">
                    <span>{w.source_type}</span>
                    {w.episode_id && (
                      <Link to={`/episodes/${w.episode_id}`} className="text-[#1e40af] hover:underline">
                        Episode #{w.episode_id}
                      </Link>
                    )}
                    {w.creative_id && (
                      <Link to="/ad-creatives" className="text-[#1e40af] hover:underline">
                        Creative #{w.creative_id}
                      </Link>
                    )}
                    <span>{w.variant_count ?? 0} variants</span>
                  </div>
                </div>
                <div className="flex gap-2 shrink-0">
                  <Button
                    size="sm"
                    variant="primary"
                    icon={<Sparkles className="h-3.5 w-3.5" />}
                    onClick={() => setSpinTarget(w)}
                  >
                    Spin variants
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => setDeleteId(w.id)}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-zinc-500" />
                  </Button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      <SpinVariantsModal
        winning={spinTarget}
        open={!!spinTarget}
        onClose={() => setSpinTarget(null)}
        onComplete={load}
      />

      <ConfirmDialog
        open={deleteId != null}
        title="Remove winning ad?"
        description="Variants are deleted too. Source episodes/creatives stay."
        confirmLabel="Remove"
        variant="danger"
        onConfirm={() => deleteId != null && handleDelete(deleteId)}
        onCancel={() => setDeleteId(null)}
      />
    </div>
  );
}
