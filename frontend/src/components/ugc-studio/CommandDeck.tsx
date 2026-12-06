import { useEffect, useMemo, useRef, useState } from "react";
import {
  Bot,
  CheckCircle2,
  ChevronUp,
  Coins,
  Eye,
  Hammer,
  Lightbulb,
  Link2,
  List,
  Play,
  Send,
  Sparkles,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Button, toast } from "@/components/ui";
import {
  operatorApi,
  type OperatorAttachmentRef,
  type OperatorUgcContext,
  type VideoIdea,
} from "@/lib/api";
import { OperatorAttachmentBar } from "@/components/OperatorAttachmentBar";
import { useOperatorAttachments } from "@/hooks/useOperatorAttachments";
import { formatOperatorSummary } from "./operatorUtils";

type ChatItem = {
  role: "user" | "assistant";
  content: string;
  runId?: number;
  approvalToken?: string;
};

type ActionSuggestion = {
  action: string;
  message?: string;
  mode?: string;
};

const QUICK_ACTIONS = [
  { label: "5 ideas", icon: Lightbulb, prompt: "generate 5 ideas for my concept" },
  { label: "Storyboard", icon: Sparkles, prompt: "create a storyboard plan from my hook" },
  { label: "Run build", icon: Play, prompt: "quick build a UGC video from my concept", preferBuild: true },
  { label: "Pipeline", icon: Hammer, prompt: "run full pipeline autopilot from my concept" },
  { label: "Styles", icon: List, prompt: "list seedance styles" },
  { label: "Apply style", icon: Sparkles, prompt: "apply seedance style walking_selfie_default" },
  {
    label: "Style from brief",
    icon: Sparkles,
    prompt:
      "create seedance style named Brand Walking from my attached brief with continuation mode walking_selfie_full",
  },
  {
    label: "Brief → pipeline",
    icon: Hammer,
    prompt: "create pipeline from brief and save it",
  },
  { label: "List pipelines", icon: List, prompt: "list pipelines" },
  { label: "Run pipeline", icon: Play, prompt: "run pipeline #1" },
  { label: "Generate ep", icon: Play, prompt: "generate episode from my current episode" },
  { label: "Credits", icon: Coins, prompt: "check my credits and usage" },
  { label: "My Videos", icon: List, prompt: "list my recent videos" },
  { label: "Workflows", icon: List, prompt: "list my workflows" },
  { label: "Scrape", icon: Eye, prompt: "scrape instagram for viral content from my concept" },
  { label: "Schedules", icon: List, prompt: "list my schedules" },
  { label: "URL → ad", icon: Link2, prompt: "help me turn a product URL into ad concepts" },
  { label: "Spy", icon: Eye, prompt: "open competitor ad spy and suggest remix angles" },
  {
    label: "Brief → workflow",
    icon: Sparkles,
    prompt: "Analyze my attached brief and create a workflow from it",
  },
  { label: "Publish queue", icon: List, prompt: "list episodes pending publish approval" },
  { label: "Brands", icon: List, prompt: "list my brand workspaces" },
  { label: "Analytics", icon: Coins, prompt: "show analytics summary for the last 30 days" },
] as const;

export function CommandDeck({
  context,
  agentEnabled,
  onNavigate,
  onIdeas,
  onPlan,
  onAfterExecute,
  onQuickBuild,
  className,
}: {
  context: OperatorUgcContext;
  agentEnabled: boolean;
  onNavigate?: (hint: {
    mode?: string;
    path?: string;
    message?: string;
    concept?: string;
  }) => void;
  onIdeas?: (ideas: VideoIdea[]) => void;
  onPlan?: (plan: Record<string, unknown>) => void;
  onAfterExecute?: (ctx?: { action?: string; result?: Record<string, unknown> }) => void;
  /** When set, "Run build" starts quick_build SSE if context has a concept */
  onQuickBuild?: () => void;
  className?: string;
}) {
  const [prompt, setPrompt] = useState("");
  const [messages, setMessages] = useState<ChatItem[]>([]);
  const [sending, setSending] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [suggestion, setSuggestion] = useState<ActionSuggestion | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const deckRef = useRef<HTMLDivElement>(null);
  const {
    attachments,
    uploading,
    fileRef,
    uploadFile,
    removeAttachment,
    hasAttachments,
  } = useOperatorAttachments();

  const contextHint = useMemo(() => {
    const parts: string[] = [];
    if (context.studio_mode) parts.push(context.studio_mode);
    if (context.concept) parts.push(context.concept.slice(0, 48));
    return parts.join(" · ");
  }, [context]);

  useEffect(() => {
    if (expanded) endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, expanded]);

  useEffect(() => {
    if (!suggestion) return;
    const onDown = (e: MouseEvent) => {
      if (deckRef.current && !deckRef.current.contains(e.target as Node)) {
        setSuggestion(null);
      }
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [suggestion]);

  useEffect(() => {
    if (!suggestion) return;
    const t = window.setTimeout(() => setSuggestion(null), 8000);
    return () => window.clearTimeout(t);
  }, [suggestion]);

  function handleOperatorResult(
    action: string | undefined,
    result?: Record<string, unknown>,
  ) {
    if (!result) {
      setSuggestion(null);
      return;
    }
    const nav = result.navigate as
      | { mode?: string; path?: string; message?: string; concept?: string }
      | undefined;
    const concept = (result.concept as string | undefined) || nav?.concept;
    if (nav || concept) onNavigate?.({ ...nav, concept });
    const epId = result.episode_id as number | undefined;
    if (epId && !nav?.path) {
      onNavigate?.({ path: `/episodes/${epId}`, mode: "build", message: `Episode #${epId} updated.` });
    }
    const ideas = result.ideas as VideoIdea[] | undefined;
    if (ideas?.length) onIdeas?.(ideas);
    const plan = result.plan as Record<string, unknown> | undefined;
    if (plan) onPlan?.(plan);

    if (nav && !epId) {
      setSuggestion({
        action: action || "operator",
        message: nav.message || (result.message as string | undefined),
        mode: nav.mode,
      });
    } else {
      setSuggestion(null);
    }
  }

  async function maybeAutoContinue(result?: Record<string, unknown>) {
    if (!result) return;
    const cont = result.auto_continue as
      | { action?: string; input?: Record<string, unknown> }
      | undefined;
    if (!cont?.action) return;
    try {
      const attachPayload: OperatorAttachmentRef[] | undefined = hasAttachments
        ? attachments.map((a) => ({ id: a.id, filename: a.filename }))
        : undefined;
      const res = await operatorApi.execute({
        action: cont.action,
        input: cont.input,
        context,
        attachments: attachPayload,
        attachment_ids: attachPayload?.map((a) => a.id),
      });
      const summary = formatOperatorSummary(res.action, res.result);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `Autopilot: ${summary}`, runId: res.run_id },
      ]);
      handleOperatorResult(res.action, res.result);
      onAfterExecute?.({ action: res.action, result: res.result });
    } catch (err) {
      toast({ title: "Autopilot chain failed", description: String(err), tone: "rose" });
    }
  }

  async function sendPrompt(text?: string) {
    const userText = (text ?? prompt).trim();
    if (!userText || sending) return;
    if (!agentEnabled) {
      toast({ title: "Enable Agent to run commands", tone: "amber" });
      return;
    }
    setSuggestion(null);
    setPrompt("");
    setMessages((prev) => [...prev, { role: "user", content: userText }]);
    setExpanded(true);
    setSending(true);
    try {
      const attachPayload: OperatorAttachmentRef[] | undefined = hasAttachments
        ? attachments.map((a) => ({ id: a.id, filename: a.filename }))
        : undefined;
      const res = await operatorApi.execute({
        prompt: userText,
        agentic: true,
        context,
        attachments: attachPayload,
        attachment_ids: attachPayload?.map((a) => a.id),
      });
      const summary = formatOperatorSummary(res.action, res.result);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: summary, runId: res.run_id },
      ]);
      handleOperatorResult(res.action, res.result);
      await maybeAutoContinue(res.result);
      onAfterExecute?.({ action: res.action, result: res.result });
    } catch (err) {
      const msg = String(err);
      toast({ title: "Operator request failed", description: msg, tone: "rose" });
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `Error: ${String(err)}` },
      ]);
    } finally {
      setSending(false);
    }
  }

  async function approveAction(msg: ChatItem) {
    if (!msg.runId || !msg.approvalToken) return;
    try {
      const res = await operatorApi.execute({
        run_id: msg.runId,
        approve: true,
        approval_token: msg.approvalToken,
        context,
      });
      const summary = formatOperatorSummary(res.action, res.result);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `Approved: ${summary}`, runId: msg.runId },
      ]);
      handleOperatorResult(res.action, res.result);
      await maybeAutoContinue(res.result);
      onAfterExecute?.({ action: res.action, result: res.result });
    } catch (err) {
      toast({ title: "Approval failed", description: String(err), tone: "rose" });
    }
  }

  return (
    <div
      ref={deckRef}
      className={cn(
        "shrink-0 border-t border-zinc-200 bg-white",
        className,
      )}
    >
      {suggestion && (
        <div className="flex items-center gap-2 px-3 py-2 border-b border-emerald-100 bg-emerald-50/80">
          <Bot className="h-3.5 w-3.5 shrink-0 text-[#1e40af]" />
          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-semibold text-zinc-900 truncate">
              {suggestion.action.replace(/_/g, " ")}
            </p>
            {suggestion.message && (
              <p className="text-[10px] text-zinc-600 truncate">{suggestion.message}</p>
            )}
          </div>
          {suggestion.mode === "build" && onQuickBuild && (
            <button
              type="button"
              onClick={() => {
                setSuggestion(null);
                onQuickBuild();
              }}
              className="shrink-0 rounded-full px-2.5 py-1 text-[10px] font-medium text-white bg-[#1e40af] hover:bg-[#1e3a8a] transition"
            >
              Open build
            </button>
          )}
          <button
            type="button"
            onClick={() => setSuggestion(null)}
            className="shrink-0 rounded-md p-1 text-zinc-400 hover:text-zinc-700 hover:bg-white/80 transition"
            aria-label="Dismiss suggestion"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {expanded && messages.length > 0 && (
        <div className="max-h-[200px] overflow-y-auto px-4 py-3 space-y-2 border-b border-zinc-100 bg-zinc-50/80">
          {messages.map((msg, idx) => (
            <div
              key={idx}
              className={cn(
                "rounded-lg px-3 py-2 text-[12px] leading-relaxed max-w-[90%]",
                msg.role === "user"
                  ? "ml-auto bg-zinc-900 text-white"
                  : "bg-white text-zinc-700 ring-1 ring-zinc-200",
              )}
            >
              <div className="whitespace-pre-wrap">{msg.content}</div>
              {msg.role === "assistant" && msg.approvalToken && (
                <Button
                  variant="primary"
                  size="sm"
                  className="mt-2"
                  icon={<CheckCircle2 className="h-3.5 w-3.5" />}
                  onClick={() => approveAction(msg)}
                >
                  Approve
                </Button>
              )}
            </div>
          ))}
          <div ref={endRef} />
        </div>
      )}

      <div className="px-3 py-2 flex flex-wrap gap-1.5">
        {QUICK_ACTIONS.map((action) => {
          const { label, icon: Icon, prompt: q } = action;
          const preferBuild = "preferBuild" in action && action.preferBuild;
          return (
          <button
            key={label}
            type="button"
            disabled={sending}
            onClick={() => {
              if (preferBuild && onQuickBuild && (context.concept || "").trim()) {
                setSuggestion(null);
                onQuickBuild();
                return;
              }
              if (label === "Generate ep" && context.episode_id) {
                sendPrompt(`generate episode #${context.episode_id}`);
                return;
              }
              sendPrompt(q);
            }}
            className="flex items-center gap-1 rounded-full px-2.5 py-1 text-[10px] font-medium text-zinc-600 bg-white ring-1 ring-zinc-200 hover:text-zinc-900 hover:bg-zinc-50 transition disabled:opacity-40"
          >
            <Icon className="h-3 w-3 text-[#1e40af]" />
            {label}
          </button>
          );
        })}
      </div>

      <div className="px-3 pb-1">
        <OperatorAttachmentBar
          attachments={attachments}
          uploading={uploading}
          fileRef={fileRef}
          onSelectFile={uploadFile}
          onRemove={removeAttachment}
          disabled={!agentEnabled || sending}
        />
      </div>

      <div className="flex items-end gap-2 px-3 pb-3">
        <div className="flex-1 relative rounded-xl bg-white ring-1 ring-zinc-300 focus-within:ring-2 focus-within:ring-zinc-900/10 transition">
          <textarea
            rows={1}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                sendPrompt();
              }
            }}
            placeholder={
              agentEnabled
                ? hasAttachments
                  ? "Describe what to do with your attached brief…"
                  : "Operator is autonomous — describe what to create"
                : "Turn on Agent to run commands…"
            }
            disabled={!agentEnabled}
            className="w-full resize-none bg-transparent text-[13px] text-zinc-900 placeholder:text-zinc-400 px-4 py-3 pr-24 focus:outline-none min-h-[48px] max-h-[120px]"
          />
          {contextHint && (
            <span className="absolute left-4 bottom-1 text-[9px] text-zinc-400 truncate max-w-[70%]">
              {contextHint}
            </span>
          )}
          <button
            type="button"
            onClick={() => sendPrompt()}
            disabled={sending || !prompt.trim() || !agentEnabled}
            className="absolute right-2 bottom-2 p-2 rounded-lg bg-zinc-900 text-white hover:bg-zinc-800 disabled:opacity-30 transition"
          >
            {sending ? (
              <span className="block h-4 w-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
          </button>
        </div>

        <button
          type="button"
          onClick={() => setExpanded((e) => !e)}
          className="p-2.5 rounded-lg text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100 transition"
          title={expanded ? "Collapse transcript" : "Show transcript"}
        >
          <ChevronUp className={cn("h-4 w-4 transition", expanded && "rotate-180")} />
        </button>

        <div
          className={cn(
            "flex items-center gap-1 px-2 py-1 rounded-lg text-[10px] font-medium",
            agentEnabled ? "text-[#1e40af]" : "text-zinc-400",
          )}
          title="Agent uses Operator API"
        >
          <Bot className="h-3.5 w-3.5" />
          {agentEnabled ? "On" : "Off"}
        </div>
      </div>
    </div>
  );
}
