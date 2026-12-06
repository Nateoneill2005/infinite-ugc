import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Check, Clock, ExternalLink, RefreshCw } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import { Button, Card, EmptyState, PageHeader, SectionHeader, toast } from "@/components/ui";
import { episodes as epApi, publishQueue, type Episode } from "@/lib/api";

export default function PublishQueuePage() {
  const [items, setItems] = useState<Episode[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await publishQueue.list();
      setItems(res.items);
    } catch (err) {
      toast({ title: "Failed to load publish queue", description: String(err), tone: "rose" });
      setItems([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function approve(ep: Episode) {
    setBusyId(ep.id);
    try {
      await epApi.approvePublish(ep.id, "approved");
      toast({ title: "Approved for publish", tone: "emerald" });
      await load();
    } catch (err) {
      toast({ title: "Approve failed", description: String(err), tone: "rose" });
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="px-6 py-6 max-w-[960px] mx-auto space-y-6">
      <PageHeader
        title="Publish Queue"
        description="Rendered episodes waiting for your approval before posting."
        icon={<Clock className="h-4 w-4" />}
        action={
          <Button variant="secondary" icon={<RefreshCw className="h-3.5 w-3.5" />} onClick={load}>
            Refresh
          </Button>
        }
      />

      <Card className="p-4">
        <SectionHeader
          title="Pending review"
          description="Approve to trigger publish webhooks (configure in Webhooks)."
        />
        {loading ? (
          <div className="text-sm text-zinc-500 py-8">Loading…</div>
        ) : items.length === 0 ? (
          <EmptyState
            icon={<Check className="h-5 w-5" />}
            title="Queue empty"
            description="No videos awaiting publish approval."
          />
        ) : (
          <div className="space-y-2 mt-3">
            {items.map((ep, i) => (
              <BlurFade key={ep.id} delay={i * 0.03}>
                <div className="flex flex-wrap items-center gap-3 rounded-lg bg-zinc-50 ring-1 ring-zinc-200 p-3">
                  <div className="flex-1 min-w-[200px]">
                    <div className="text-sm font-medium text-zinc-900">{ep.title}</div>
                    <div className="text-xs text-zinc-500 mt-0.5">
                      Episode #{ep.id} · {ep.status}
                      {ep.output_path ? " · rendered" : ""}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Link
                      to={`/episodes/${ep.id}`}
                      className="text-xs text-[#1e40af] hover:underline inline-flex items-center gap-1"
                    >
                      View <ExternalLink className="h-3 w-3" />
                    </Link>
                    <Button
                      variant="primary"
                      size="sm"
                      loading={busyId === ep.id}
                      icon={<Check className="h-3.5 w-3.5" />}
                      onClick={() => approve(ep)}
                    >
                      Approve publish
                    </Button>
                  </div>
                </div>
              </BlurFade>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
