/** Notifications — Telegram, Discord, and Slack outbound alerts. */
import { useCallback, useEffect, useState } from "react";
import {
  Bell,
  Plus,
  Trash2,
  Zap,
  CheckCircle,
  XCircle,
  MessageCircle,
  Hash,
  Send,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  notifications,
  type NotificationChannel,
  type NotificationProvider,
  type NotificationProvidersResponse,
} from "@/lib/api";
import { Button, Card, SectionHeader, Skeleton, EmptyState, toast } from "@/components/ui";
import { ConfirmDialog } from "@/components/ConfirmDialog";

const EVENT_OPTIONS = [
  { id: "*", label: "All events" },
  { id: "episode.done", label: "Episode finished" },
  { id: "episode.failed", label: "Episode failed" },
  { id: "batch.done", label: "UGC batch finished" },
  { id: "batch.failed", label: "UGC batch failed" },
  { id: "operator.done", label: "Operator run finished" },
  { id: "operator.failed", label: "Operator run failed" },
  { id: "credits.low", label: "Credits low" },
];

const PROVIDER_ICONS: Record<NotificationProvider, typeof Bell> = {
  telegram: Send,
  discord: Hash,
  slack: MessageCircle,
};

function providerLabel(p: NotificationProvider) {
  return p.charAt(0).toUpperCase() + p.slice(1);
}

export default function NotificationsPage() {
  const [list, setList] = useState<NotificationChannel[] | null>(null);
  const [meta, setMeta] = useState<NotificationProvidersResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [provider, setProvider] = useState<NotificationProvider>("telegram");
  const [label, setLabel] = useState("");
  const [chatId, setChatId] = useState("");
  const [topicId, setTopicId] = useState("");
  const [parseMode, setParseMode] = useState("");
  const [webhookUrl, setWebhookUrl] = useState("");
  const [selectedEvents, setSelectedEvents] = useState<string[]>(["episode.done", "episode.failed"]);
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      const [channels, providers] = await Promise.all([
        notifications.list(),
        notifications.providers(),
      ]);
      setList(channels);
      setMeta(providers);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load notifications");
      setList([]);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function toggleEvent(ev: string) {
    if (ev === "*") {
      setSelectedEvents(["*"]);
      return;
    }
    setSelectedEvents((prev) => {
      const without = prev.filter((x) => x !== "*" && x !== ev);
      if (prev.includes(ev)) {
        return without.length ? without : ["episode.done"];
      }
      return [...without, ev];
    });
  }

  async function handleCreate() {
    const config =
      provider === "telegram"
        ? {
            chat_id: chatId.trim(),
            ...(topicId.trim() ? { message_thread_id: topicId.trim() } : {}),
            ...(parseMode.trim() ? { parse_mode: parseMode.trim() } : {}),
          }
        : { webhook_url: webhookUrl.trim() };

    try {
      await notifications.create({
        provider,
        label: label.trim() || providerLabel(provider),
        config,
        events: selectedEvents,
      });
      setAdding(false);
      setLabel("");
      setChatId("");
      setTopicId("");
      setWebhookUrl("");
      toast({ title: "Channel added", tone: "emerald" });
      load();
    } catch (e) {
      toast({
        title: "Failed to add channel",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    }
  }

  async function handleDelete(id: number) {
    try {
      await notifications.delete(id);
      setDeleteTarget(null);
      toast({ title: "Channel removed", tone: "amber" });
      load();
    } catch (e) {
      toast({ title: "Delete failed", description: e instanceof Error ? e.message : "", tone: "rose" });
    }
  }

  async function handleTest(id: number) {
    try {
      await notifications.test(id);
      toast({ title: "Test message sent", tone: "emerald" });
      load();
    } catch (e) {
      toast({ title: "Test failed", description: e instanceof Error ? e.message : "", tone: "rose" });
    }
  }

  async function handleToggle(ch: NotificationChannel) {
    await notifications.update(ch.id, { enabled: !ch.enabled });
    load();
  }

  const telegramConfigured = meta?.providers?.telegram?.configured ?? false;
  const provMeta = meta?.providers?.[provider];

  return (
    <div className="px-6 py-6 max-w-[900px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-zinc-900">Notifications</h1>
            <p className="text-[13px] text-zinc-500 mt-1">
              Alert Telegram, Discord, or Slack when episodes, batches, or operator runs finish
            </p>
          </div>
          <Button onClick={() => setAdding(true)} size="sm">
            <Plus className="h-3.5 w-3.5 mr-1" /> Add channel
          </Button>
        </div>
      </BlurFade>

      {!telegramConfigured && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-[13px] text-amber-900">
          Telegram requires <code className="text-[12px]">TELEGRAM_BOT_TOKEN</code> on the server.
          Discord and Slack only need your webhook URLs.
        </div>
      )}

      {error && (
        <div className="rounded-lg bg-rose-500/10 border border-rose-500/20 px-4 py-3 text-[13px] text-rose-700">
          {error}
        </div>
      )}

      {adding && (
        <Card className="p-4 space-y-4">
          <SectionHeader title="New alert channel" />
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block text-[12px] text-zinc-600">
              Provider
              <select
                value={provider}
                onChange={(e) => setProvider(e.target.value as NotificationProvider)}
                className="mt-1 w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm text-zinc-900"
              >
                <option value="telegram">Telegram</option>
                <option value="discord">Discord</option>
                <option value="slack">Slack</option>
              </select>
            </label>
            <label className="block text-[12px] text-zinc-600">
              Label
              <input
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                placeholder={providerLabel(provider)}
                className="mt-1 w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm text-zinc-900"
              />
            </label>
          </div>

          {provMeta && (
            <p className="text-[12px] text-zinc-500">{provMeta.description}</p>
          )}

          {provider === "telegram" ? (
            <div className="space-y-3 rounded-lg border border-zinc-100 bg-zinc-50/80 p-3">
              <label className="block text-[12px] text-zinc-600">
                Chat ID
                <input
                  value={chatId}
                  onChange={(e) => setChatId(e.target.value)}
                  placeholder="-1001234567890 or your user id"
                  className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm font-mono text-zinc-900"
                />
              </label>
              <p className="text-[11px] text-zinc-500 leading-relaxed">
                DM: message{" "}
                <a
                  href="https://t.me/userinfobot"
                  target="_blank"
                  rel="noreferrer"
                  className="text-zinc-700 underline"
                >
                  @userinfobot
                </a>{" "}
                for your id. Group/supergroup: add your bot, send a message, then read{" "}
                <code className="text-[10px]">chat.id</code> from Bot API getUpdates.
              </p>
              <label className="block text-[12px] text-zinc-600">
                Topic ID (forum supergroups, optional)
                <input
                  value={topicId}
                  onChange={(e) => setTopicId(e.target.value)}
                  placeholder="message_thread_id from topic URL"
                  className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm font-mono text-zinc-900"
                />
              </label>
              <p className="text-[11px] text-zinc-500 leading-relaxed">
                For forum/topic groups: open the topic in Telegram — the URL contains the thread id, or
                use the API <code className="text-[10px]">message_thread_id</code> from a message in that
                topic.
              </p>
              <label className="block text-[12px] text-zinc-600">
                Parse mode (optional)
                <select
                  value={parseMode}
                  onChange={(e) => setParseMode(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900"
                >
                  <option value="">Plain text</option>
                  <option value="HTML">HTML</option>
                  <option value="Markdown">Markdown</option>
                </select>
              </label>
            </div>
          ) : (
            <div className="space-y-2">
              <label className="block text-[12px] text-zinc-600">
                Webhook URL
                <input
                  type="url"
                  value={webhookUrl}
                  onChange={(e) => setWebhookUrl(e.target.value)}
                  placeholder={
                    provider === "discord"
                      ? "https://discord.com/api/webhooks/..."
                      : "https://hooks.slack.com/services/..."
                  }
                  className="mt-1 w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm font-mono text-zinc-900"
                />
              </label>
              <p className="text-[11px] text-zinc-500">
                {provider === "discord"
                  ? "Discord: Server Settings → Integrations → Webhooks → New Webhook → Copy URL."
                  : "Slack: Create an Incoming Webhook for your workspace/channel and paste the hooks.slack.com URL."}
              </p>
            </div>
          )}

          <div>
            <span className="text-[12px] text-zinc-600">Events</span>
            <div className="mt-2 flex flex-wrap gap-2">
              {EVENT_OPTIONS.map((ev) => (
                <label
                  key={ev.id}
                  className="flex items-center gap-1.5 rounded-md border border-zinc-200 bg-white px-2 py-1 text-[12px] text-zinc-700 cursor-pointer"
                >
                  <input
                    type="checkbox"
                    checked={selectedEvents.includes(ev.id)}
                    onChange={() => toggleEvent(ev.id)}
                    className="rounded border-zinc-300"
                  />
                  {ev.label}
                </label>
              ))}
            </div>
          </div>

          <div className="flex gap-2">
            <Button onClick={handleCreate} size="sm">
              Create
            </Button>
            <Button onClick={() => setAdding(false)} size="sm" variant="ghost">
              Cancel
            </Button>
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
            icon={<Bell className="h-6 w-6" />}
            title="No notification channels"
            description="Add Telegram, Discord, or Slack to get alerts when production events complete."
            action={
              <Button onClick={() => setAdding(true)} size="sm">
                <Plus className="h-3.5 w-3.5 mr-1" /> Add channel
              </Button>
            }
          />
        </Card>
      ) : (
        <div className="space-y-2">
          {list.map((ch) => {
            const Icon = PROVIDER_ICONS[ch.provider] ?? Bell;
            const summary =
              ch.provider === "telegram"
                ? `Chat ${ch.config.chat_id ?? "—"}${ch.config.message_thread_id ? ` · topic ${ch.config.message_thread_id}` : ""}`
                : (ch.config.webhook_url ?? "").replace(/\/[^/]{8}[^/]*$/, "/…");
            return (
              <Card key={ch.id} className="p-4 flex items-center gap-4">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-zinc-100 text-zinc-600">
                  <Icon className="h-4 w-4" />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span
                      className={`h-2 w-2 rounded-full ${ch.enabled ? "bg-emerald-400" : "bg-zinc-400"}`}
                    />
                    <span className="text-[13px] font-medium text-zinc-800">{ch.label}</span>
                    <span className="text-[11px] text-zinc-500 capitalize">{ch.provider}</span>
                  </div>
                  <div className="text-[11px] text-zinc-500 font-mono truncate mt-0.5">{summary}</div>
                  <div className="flex items-center gap-3 mt-1 text-[11px] text-zinc-500">
                    <span>
                      Events:{" "}
                      {ch.events.includes("*")
                        ? "all"
                        : ch.events.join(", ")}
                    </span>
                    {ch.last_sent_at && (
                      <span className="flex items-center gap-1">
                        {!ch.last_error ? (
                          <CheckCircle className="h-3 w-3 text-emerald-500" />
                        ) : (
                          <XCircle className="h-3 w-3 text-rose-500" />
                        )}
                        Last sent
                      </span>
                    )}
                    {ch.last_error && (
                      <span className="text-rose-600 truncate max-w-[200px]" title={ch.last_error}>
                        {ch.last_error}
                      </span>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  <Button size="sm" variant="ghost" onClick={() => handleTest(ch.id)}>
                    <Zap className="h-3.5 w-3.5" />
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => handleToggle(ch)}>
                    {ch.enabled ? "Disable" : "Enable"}
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setDeleteTarget(ch.id)}>
                    <Trash2 className="h-3.5 w-3.5 text-rose-500" />
                  </Button>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete channel?"
        description="This alert destination will stop receiving messages."
        confirmLabel="Delete"
        variant="danger"
        onConfirm={() => deleteTarget !== null && handleDelete(deleteTarget)}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
