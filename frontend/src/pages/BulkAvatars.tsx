/** Bulk avatar generator — Nano Banana 2 + optional Grok prompts, saved to Cast with brand client_id. */
import { useState, useCallback, useEffect } from "react";
import { Users, Sparkles, Check, Loader2 } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import { bulkAvatars } from "@/lib/api";
import { useClientContext } from "@/hooks/useClientContext";
import { BrandOptionalSelect } from "@/components/BrandSelect";
import { Button, Card, SectionHeader, toast } from "@/components/ui";
import { BRAND_LABELS } from "@/lib/brandLabels";

type Slot = {
  index: number;
  prompt: string;
  taskId?: string;
  status: string;
  imageUrl?: string;
  name: string;
};

export default function BulkAvatarsPage({ embedded }: { embedded?: boolean } = {}) {
  const { clientId, setClientId, clientList } = useClientContext();
  const [descriptions, setDescriptions] = useState("");
  const [slots, setSlots] = useState<Slot[]>([]);
  const [busy, setBusy] = useState(false);

  async function handleDescribe() {
    const lines = descriptions
      .split("\n")
      .map((l) => l.trim())
      .filter(Boolean);
    if (!lines.length) {
      toast({ title: "Add one description per line", tone: "amber" });
      return;
    }
    setBusy(true);
    try {
      const res = await bulkAvatars.describeToJson(lines);
      const prompts = res.prompts || [];
      setSlots(
        prompts.map((p, i) => ({
          index: i,
          prompt: typeof p === "string" ? p : p.prompt || "",
          status: "ready",
          name: lines[i]?.slice(0, 40) || `Avatar ${i + 1}`,
        })),
      );
      toast({ title: `${prompts.length} prompts ready`, tone: "emerald" });
    } catch (e) {
      toast({
        title: "Describe failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleGenerate() {
    if (!slots.length) return;
    setBusy(true);
    try {
      const res = await bulkAvatars.generate(slots.map((s) => ({ prompt: s.prompt })));
      setSlots((prev) =>
        prev.map((s) => {
          const t = res.tasks[String(s.index)];
          return t
            ? { ...s, taskId: t.task_id, status: "pending" }
            : { ...s, status: res.errors[String(s.index)] ? "error" : s.status };
        }),
      );
      toast({ title: "Generation started", tone: "emerald" });
    } catch (e) {
      toast({
        title: "Generate failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  const pollOnce = useCallback(async () => {
    const updates = await Promise.all(
      slots.map(async (s) => {
        if (!s.taskId || s.status === "finished") return s;
        try {
          const st = await bulkAvatars.status(s.taskId);
          return { ...s, status: st.status, imageUrl: st.image_url };
        } catch {
          return { ...s, status: "error" };
        }
      }),
    );
    setSlots(updates);
  }, [slots]);

  useEffect(() => {
    const pending = slots.some(
      (s) => s.taskId && s.status !== "finished" && s.status !== "error",
    );
    if (!pending) return;
    const id = setInterval(() => {
      void pollOnce();
    }, 4000);
    return () => clearInterval(id);
  }, [slots, pollOnce]);

  async function handleApproveAll() {
    const ready = slots.filter((s) => s.imageUrl && s.name);
    if (!ready.length) {
      toast({ title: "No finished avatars to approve", tone: "amber" });
      return;
    }
    setBusy(true);
    try {
      const res = await bulkAvatars.approveBatch({
        client_id: clientId,
        avatars: ready.map((s) => ({
          name: s.name,
          image_url: s.imageUrl!,
        })),
      });
      toast({
        title: `Saved ${res.saved.length} to Cast`,
        description: res.errors.length ? `${res.errors.length} failed` : undefined,
        tone: "emerald",
      });
    } catch (e) {
      toast({
        title: "Approve failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className={
        embedded
          ? "h-full overflow-y-auto px-4 py-4 sm:px-6 max-w-[1000px] mx-auto space-y-6"
          : "px-6 py-6 max-w-[1000px] mx-auto space-y-6"
      }
    >
      {!embedded && (
        <BlurFade delay={0.05} inView>
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-zinc-100 to-zinc-50 ring-1 ring-zinc-200 text-[#1e40af]">
              <Users className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
                Bulk Avatars
              </h1>
              <p className="text-[13px] text-zinc-500 mt-0.5">
                Generate cast faces with Nano Banana 2 — approved avatars save to Cast
                {clientId ? ` under ${BRAND_LABELS.singular.toLowerCase()}` : " (pick a brand to scope)"}
              </p>
            </div>
          </div>
        </BlurFade>
      )}

      <Card className="p-4 space-y-3">
        <BrandOptionalSelect
          value={clientId}
          onChange={setClientId}
          brands={clientList}
          showHint
        />
        <SectionHeader
          title="Descriptions"
          description="One short line per avatar (age, vibe, setting). Grok or studio LLM expands to image prompts."
        />
        <textarea
          className="w-full min-h-[120px] px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] font-mono"
          placeholder={"28yo woman, wellness coach, morning kitchen\n32yo man, tech founder, home office"}
          value={descriptions}
          onChange={(e) => setDescriptions(e.target.value)}
        />
        <div className="flex flex-wrap gap-2">
          <Button size="sm" loading={busy} onClick={handleDescribe}>
            <Sparkles className="h-3.5 w-3.5 mr-1" />
            Expand to prompts
          </Button>
          {slots.length > 0 && (
            <Button variant="secondary" size="sm" loading={busy} onClick={handleGenerate}>
              Generate images
            </Button>
          )}
          {slots.some((s) => s.taskId) && (
            <Button variant="secondary" size="sm" onClick={pollOnce}>
              Refresh status
            </Button>
          )}
          {slots.some((s) => s.imageUrl) && (
            <Button size="sm" loading={busy} onClick={handleApproveAll}>
              <Check className="h-3.5 w-3.5 mr-1" />
              Approve all → Cast
            </Button>
          )}
        </div>
      </Card>

      {slots.length > 0 && (
        <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
          {slots.map((s) => (
            <Card key={s.index} className="p-3 space-y-2">
              <input
                className="w-full px-2 py-1 rounded bg-zinc-100 border border-zinc-200 text-[12px]"
                value={s.name}
                onChange={(e) =>
                  setSlots((prev) =>
                    prev.map((x) =>
                      x.index === s.index ? { ...x, name: e.target.value } : x,
                    ),
                  )
                }
              />
              <p className="text-[11px] text-zinc-500 line-clamp-3">{s.prompt}</p>
              <div className="flex items-center gap-1 text-[11px] text-zinc-600">
                {s.status === "pending" && (
                  <Loader2 className="h-3 w-3 animate-spin" />
                )}
                {s.status}
              </div>
              {s.imageUrl && (
                <img
                  src={s.imageUrl}
                  alt={s.name}
                  className="w-full aspect-[9/16] object-cover rounded-lg"
                />
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
