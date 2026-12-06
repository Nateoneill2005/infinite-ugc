/** Webhooks management — enterprise event notifications. */
import { useState, useEffect, useCallback } from "react";
import { Webhook as WebhookIcon, Plus, Trash2, Zap, CheckCircle, XCircle } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import { webhooks, type Webhook } from "@/lib/api";
import { Button, Card, SectionHeader, Skeleton, EmptyState, toast } from "@/components/ui";
import { ConfirmDialog } from "@/components/ConfirmDialog";

const EVENT_OPTIONS = ["*", "client.created", "client.deleted", "creative.created", "creative.deleted", "episode.created"];

export default function WebhooksPage() {
  const [list, setList] = useState<Webhook[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [newUrl, setNewUrl] = useState("");
  const [newEvents, setNewEvents] = useState("*");
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await webhooks.list();
      setList(data);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load webhooks");
      setList([]);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function handleCreate() {
    if (!newUrl.trim()) return;
    try {
      await webhooks.create(newUrl.trim(), newEvents);
      setNewUrl("");
      setAdding(false);
      toast({ title: "Webhook created", tone: "emerald" });
      load();
    } catch (e) {
      toast({ title: "Failed", description: e instanceof Error ? e.message : "", tone: "rose" });
    }
  }

  async function handleDelete(id: number) {
    try {
      await webhooks.delete(id);
      setDeleteTarget(null);
      toast({ title: "Webhook deleted", tone: "amber" });
      load();
    } catch (e) {
      toast({ title: "Delete failed", description: e instanceof Error ? e.message : "", tone: "rose" });
    }
  }

  async function handleTest(id: number) {
    try {
      const res = await webhooks.test(id);
      toast({ title: `Test sent — ${res.status_code}`, tone: res.status_code < 400 ? "emerald" : "amber" });
      load();
    } catch (e) {
      toast({ title: "Test failed", description: e instanceof Error ? e.message : "", tone: "rose" });
    }
  }

  async function handleToggle(hook: Webhook) {
    await webhooks.update(hook.id, { active: hook.active ? 0 : 1 });
    load();
  }

  return (
    <div className="px-6 py-6 max-w-[900px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-zinc-900">Webhooks</h1>
            <p className="text-[13px] text-zinc-500 mt-1">
              Get notified when events happen — integrate with external systems
            </p>
          </div>
          <Button onClick={() => setAdding(true)} size="sm">
            <Plus className="h-3.5 w-3.5 mr-1" /> Add Webhook
          </Button>
        </div>
      </BlurFade>

      {error && (
        <div className="rounded-lg bg-rose-500/10 border border-rose-500/20 px-4 py-3 text-[13px] text-rose-300">
          {error}
        </div>
      )}

      {adding && (
        <Card className="p-4 space-y-3">
          <SectionHeader title="New Webhook" />
          <input
            type="url"
            placeholder="https://your-server.com/webhook"
            value={newUrl}
            onChange={(e) => setNewUrl(e.target.value)}
            className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm text-zinc-900 placeholder:text-zinc-600 focus:border-zinc-400 focus:outline-none"
          />
          <select
            value={newEvents}
            onChange={(e) => setNewEvents(e.target.value)}
            className="rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm text-zinc-900"
          >
            {EVENT_OPTIONS.map((ev) => (
              <option key={ev} value={ev}>
                {ev === "*" ? "All events" : ev}
              </option>
            ))}
          </select>
          <div className="flex gap-2">
            <Button onClick={handleCreate} size="sm">Create</Button>
            <Button onClick={() => setAdding(false)} size="sm" variant="ghost">Cancel</Button>
          </div>
        </Card>
      )}

      {list === null ? (
        <div className="space-y-2">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-16 rounded-xl" />
          ))}
        </div>
      ) : list.length === 0 ? (
        <Card className="p-0">
          <EmptyState
            icon={<WebhookIcon className="h-6 w-6" />}
            title="No webhooks"
            description="Add a webhook URL to receive real-time event notifications."
            action={<Button onClick={() => setAdding(true)} size="sm"><Plus className="h-3.5 w-3.5 mr-1" /> Add Webhook</Button>}
          />
        </Card>
      ) : (
        <div className="space-y-2">
          {list.map((hook) => (
            <Card key={hook.id} className="p-4 flex items-center gap-4">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className={`h-2 w-2 rounded-full ${hook.active ? "bg-emerald-400" : "bg-zinc-600"}`} />
                  <span className="text-[13px] text-zinc-800 font-mono truncate">{hook.url}</span>
                </div>
                <div className="flex items-center gap-3 mt-1 text-[11px] text-zinc-500">
                  <span>Events: {hook.events === "*" ? "all" : hook.events}</span>
                  {hook.last_triggered_at && (
                    <span className="flex items-center gap-1">
                      {hook.last_status && hook.last_status < 400 ? (
                        <CheckCircle className="h-3 w-3 text-emerald-500" />
                      ) : (
                        <XCircle className="h-3 w-3 text-rose-500" />
                      )}
                      Last: {new Date(hook.last_triggered_at * 1000).toLocaleString()}
                    </span>
                  )}
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  onClick={() => handleToggle(hook)}
                  className="px-2 py-1 rounded text-[10px] font-medium border border-zinc-200 hover:bg-white/[0.05] text-zinc-400"
                >
                  {hook.active ? "Disable" : "Enable"}
                </button>
                <button
                  onClick={() => handleTest(hook.id)}
                  className="px-2 py-1 rounded text-[10px] font-medium border border-zinc-200 hover:bg-white/[0.05] text-[#1e40af]"
                  title="Send test event"
                >
                  <Zap className="h-3 w-3" />
                </button>
                <button
                  onClick={() => setDeleteTarget(hook.id)}
                  className="px-2 py-1 rounded text-[10px] font-medium border border-zinc-200 hover:bg-white/[0.05] text-rose-400"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            </Card>
          ))}
        </div>
      )}

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete webhook?"
        description="This will permanently remove this webhook endpoint."
        confirmLabel="Delete"
        variant="danger"
        onConfirm={() => deleteTarget && handleDelete(deleteTarget)}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
