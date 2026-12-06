/** Agentic Operator — embeddable chat panel for UGC Studio and standalone /operator. */
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  History,
  List,
  ListTree,
  MessageSquare,
  Send,
  Sparkles,
  Clapperboard,
  Lightbulb,
  Play,
  Coins,
  Link2,
  Eye,
  Gauge,
  Hammer,
  type LucideIcon,
} from "lucide-react";
import { Button, Card, SectionHeader, toast } from "@/components/ui";
import { cn } from "@/lib/cn";
import {
  operatorApi,
  brandKits,
  type BrandKit,
  type OperatorActionLog,
  type OperatorAttachmentRef,
  type OperatorRun,
  type OperatorUgcContext,
  type VideoIdea,
} from "@/lib/api";
import { OperatorAttachmentBar } from "@/components/OperatorAttachmentBar";
import { formatOperatorSummary } from "@/components/ugc-studio/operatorUtils";
import { useOperatorAttachments } from "@/hooks/useOperatorAttachments";

type ChatItem = {
  role: "user" | "assistant";
  content: string;
  runId?: number;
  approvalToken?: string;
};

const UGC_QUICK_PROMPTS = [
  "generate 5 ideas for my concept",
  "create a storyboard plan from my hook",
  "generate hooks for my concept",
  "check my credits and usage",
  "go to build mode",
] as const;

type QuickAction = {
  id: string;
  label: string;
  icon: LucideIcon;
  prompt: string;
  path?: string;
};

const POPUP_QUICK_ACTIONS: QuickAction[] = [
  { id: "ideas", label: "Generate ideas", icon: Lightbulb, prompt: "generate 5 ideas for my concept" },
  { id: "build", label: "Quick build", icon: Play, prompt: "quick build a UGC video from my concept" },
  {
    id: "slideshow",
    label: "Photo slideshow",
    icon: Sparkles,
    prompt: "create a 5-slide IG carousel slideshow from my concept using my selected actor",
    path: "/slideshow",
  },
  { id: "pipeline", label: "Run pipeline", icon: Hammer, prompt: "run full pipeline autopilot from my concept" },
  { id: "styles", label: "Seedance styles", icon: List, prompt: "list seedance styles" },
  { id: "apply_style", label: "Apply style", icon: Sparkles, prompt: "apply seedance style walking_selfie_default" },
  {
    id: "style_brief",
    label: "Style from brief",
    icon: Sparkles,
    prompt: "create seedance style named Brand Walking from my attached brief",
  },
  {
    id: "pipe_brief",
    label: "Brief to pipeline",
    icon: Hammer,
    prompt: "create pipeline from brief and save it",
    path: "/pipeline",
  },
  { id: "pipelines", label: "List pipelines", icon: ListTree, prompt: "list pipelines", path: "/pipeline" },
  { id: "credits", label: "Check credits", icon: Coins, prompt: "check my credits and usage" },
  { id: "episodes", label: "List episodes", icon: List, prompt: "list my recent episodes" },
  { id: "workflows", label: "Workflows", icon: List, prompt: "list my workflows", path: "/workflows" },
  { id: "scrape", label: "Scrape viral", icon: Eye, prompt: "scrape instagram for viral content from my concept", path: "/content-scraper" },
  { id: "schedules", label: "My schedules", icon: List, prompt: "list my schedules" },
  { id: "url", label: "URL to ad", icon: Link2, prompt: "help me turn a product URL into ad concepts", path: "/url-to-ad" },
  { id: "spy", label: "Spy competitors", icon: Eye, prompt: "open competitor ad spy and suggest remix angles", path: "/competitor-ads" },
  { id: "score", label: "Score creative", icon: Gauge, prompt: "score my current concept for virality and conversion" },
  {
    id: "winners",
    label: "Winning ads",
    icon: List,
    prompt: "list my winning ads and spin variants from the best one",
    path: "/winning-ads",
  },
  {
    id: "spin",
    label: "Spin variants",
    icon: Lightbulb,
    prompt: "find my best content and make 10 hook and angle variants",
  },
  { id: "settings", label: "Settings", icon: Gauge, prompt: "read my studio settings and autonomy mode" },
  { id: "publish", label: "Publish queue", icon: List, prompt: "list episodes pending publish approval", path: "/publish-queue" },
  { id: "brands", label: "Brands", icon: List, prompt: "list my brand workspaces", path: "/clients" },
  { id: "library", label: "Media library", icon: List, prompt: "list my media library images", path: "/library" },
  { id: "analytics", label: "Analytics", icon: Gauge, prompt: "show analytics summary for the last 30 days", path: "/analytics" },
  { id: "approvals", label: "Approvals", icon: List, prompt: "list pending team approvals", path: "/team-approvals" },
  {
    id: "brief",
    label: "Analyze brief",
    icon: Sparkles,
    prompt: "Analyze my attached brief and suggest workflows, formats, and schedules",
  },
];

export type OperatorPanelProps = {
  embedded?: boolean;
  variant?: "page" | "embedded" | "popup";
  expanded?: boolean;
  collapsed?: boolean;
  onCollapsedChange?: (collapsed: boolean) => void;
  context?: OperatorUgcContext;
  headerActions?: React.ReactNode;
  onClose?: () => void;
  onNavigate?: (hint: {
    mode?: string;
    path?: string;
    message?: string;
    concept?: string;
  }) => void;
  onIdeas?: (ideas: VideoIdea[]) => void;
  onPlan?: (plan: Record<string, unknown>) => void;
  className?: string;
};

export function OperatorPanel({
  embedded = false,
  variant: variantProp,
  expanded = false,
  collapsed: collapsedProp,
  onCollapsedChange,
  context,
  headerActions,
  onClose,
  onNavigate,
  onIdeas,
  onPlan,
  className,
}: OperatorPanelProps) {
  const variant = variantProp ?? (embedded ? "embedded" : "page");
  const isPopup = variant === "popup";
  const navigate = useNavigate();
  const [internalCollapsed, setInternalCollapsed] = useState(false);
  const collapsed = collapsedProp ?? internalCollapsed;
  const setCollapsed = onCollapsedChange ?? setInternalCollapsed;

  const [prompt, setPrompt] = useState("");
  const [messages, setMessages] = useState<ChatItem[]>([]);
  const [runs, setRuns] = useState<OperatorRun[]>([]);
  const [selectedRun, setSelectedRun] = useState<number | null>(null);
  const [actions, setActions] = useState<OperatorActionLog[]>([]);
  const [sending, setSending] = useState(false);
  const [showHistory, setShowHistory] = useState(!embedded && !isPopup);
  const [popupTab, setPopupTab] = useState<"chat" | "runs" | "actions">("chat");
  const [quickActionsOpen, setQuickActionsOpen] = useState(true);
  const [activeBrand, setActiveBrand] = useState<BrandKit | null>(null);
  const {
    attachments,
    uploading,
    fileRef,
    uploadFile,
    removeAttachment,
    hasAttachments,
  } = useOperatorAttachments();

  const buildPollRef = useRef<{ runId: number; until: number } | null>(null);
  const [buildPolling, setBuildPolling] = useState(false);

  const contextLabel = useMemo(() => {
    if (!context) return null;
    const parts: string[] = [];
    if (context.route) parts.push(context.route.replace(/^\//, "") || "home");
    if (context.studio_mode) parts.push(context.studio_mode);
    if (context.concept) parts.push(context.concept.slice(0, 40));
    if (context.episode_id) parts.push(`ep #${context.episode_id}`);
    return parts.length ? parts.join(" · ") : isPopup ? "Platform" : "UGC Studio";
  }, [context, isPopup]);

  async function loadRuns() {
    const list = await operatorApi.listRuns(embedded ? 30 : 80);
    setRuns(list);
    const poll = buildPollRef.current;
    if (poll) {
      const match = list.find((r) => r.id === poll.runId);
      if (match?.status && match.status !== "running") {
        buildPollRef.current = null;
        setBuildPolling(false);
        if (match.status === "failed") {
          const err = match.error || "Build failed.";
          toast({ title: "Build failed", description: err, tone: "rose" });
          setMessages((prev) => [...prev, { role: "assistant", content: `Build failed: ${err}`, runId: poll.runId }]);
        } else if (match.result?.episode_id) {
          handleOperatorResult(match.result);
        }
      }
    }
  }

  useEffect(() => {
    loadRuns().catch(() => {});
  }, []);

  useEffect(() => {
    brandKits
      .active()
      .then((bk) => {
        if (bk && "id" in bk && bk.company_name) setActiveBrand(bk as BrandKit);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!buildPolling) return;
    const id = window.setInterval(() => {
      const poll = buildPollRef.current;
      if (!poll) {
        setBuildPolling(false);
        return;
      }
      if (Date.now() > poll.until) {
        buildPollRef.current = null;
        setBuildPolling(false);
        return;
      }
      loadRuns().catch(() => {});
    }, 6000);
    return () => window.clearInterval(id);
  }, [buildPolling]);

  useEffect(() => {
    if (isPopup && messages.length > 0) {
      setQuickActionsOpen(false);
    }
  }, [isPopup, messages.length]);

  useEffect(() => {
    if (!selectedRun) {
      setActions([]);
      return;
    }
    operatorApi.runActions(selectedRun).then(setActions).catch(() => setActions([]));
  }, [selectedRun]);

  function handleOperatorResult(result?: Record<string, unknown>) {
    if (!result) return;
    const nav = result.navigate as
      | { mode?: string; path?: string; message?: string; concept?: string }
      | undefined;
    const concept = (result.concept as string | undefined) || nav?.concept;
    if (nav?.path) navigate(nav.path);
    const epId = result.episode_id as number | undefined;
    if (epId && !nav?.path) navigate(`/episodes/${epId}`);
    const seqId = result.sequence_id as number | undefined;
    if (seqId && !nav?.path) navigate(`/sequences?highlight=${seqId}`);
    if (nav || concept) {
      onNavigate?.({ ...nav, concept });
    }
    const ideas = result.ideas as VideoIdea[] | undefined;
    if (ideas?.length) onIdeas?.(ideas);
    const plan = result.plan as Record<string, unknown> | undefined;
    if (plan) onPlan?.(plan);
  }

  async function sendPrompt(text?: string) {
    const userText = (text ?? prompt).trim();
    if (!userText) return;
    setPrompt("");
    setMessages((prev) => [...prev, { role: "user", content: userText }]);
    setSending(true);
    try {
      const attachPayload: OperatorAttachmentRef[] | undefined = hasAttachments
        ? attachments.map((a) => ({ id: a.id, filename: a.filename }))
        : undefined;
      const res = await operatorApi.execute({
        prompt: userText,
        agentic: true,
        context: context ?? undefined,
        attachments: attachPayload,
        attachment_ids: attachPayload?.map((a) => a.id),
      });
      if (res.requires_approval) {
        setMessages((prev) => [
          ...prev,
          {
            role: "assistant",
            content: `${res.preview || "Approval required"}\nAction: ${res.action}`,
            runId: res.run_id,
            approvalToken: res.approval_token,
          },
        ]);
      } else {
        const summary = formatOperatorSummary(res.action, res.result);
        setMessages((prev) => [
          ...prev,
          {
            role: "assistant",
            content: summary,
            runId: res.run_id,
          },
        ]);
        handleOperatorResult(res.result);
        if ((res.action === "ugc_quick_build" || res.action === "ugc_start_build") && res.status === "running") {
          buildPollRef.current = { runId: res.run_id, until: Date.now() + 45 * 60 * 1000 };
          setBuildPolling(true);
          setSelectedRun(res.run_id);
        }
      }
      await loadRuns();
    } catch (err) {
      toast({ title: "Operator request failed", description: String(err), tone: "rose" });
      setMessages((prev) => [...prev, { role: "assistant", content: `Error: ${String(err)}` }]);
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
        agentic: true,
        context: context ?? undefined,
      });
      const summary = formatOperatorSummary(res.action, res.result);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `Approved: ${summary}`, runId: msg.runId },
      ]);
      handleOperatorResult(res.result);
      await loadRuns();
      setSelectedRun(msg.runId);
    } catch (err) {
      toast({ title: "Approval failed", description: String(err), tone: "rose" });
    }
  }

  if (embedded && collapsed) {
    return (
      <button
        type="button"
        onClick={() => setCollapsed(false)}
        className={cn(
          "shrink-0 flex flex-col items-center gap-2 px-2 py-4 border-l border-zinc-200 bg-white hover:bg-zinc-50 transition",
          className,
        )}
        title="Open Operator"
      >
        <Bot className="h-5 w-5 text-[#1e40af]" />
        <span className="text-[10px] text-zinc-500 [writing-mode:vertical-rl] rotate-180">Operator</span>
      </button>
    );
  }

  function runQuickAction(action: QuickAction) {
    if (action.path) navigate(action.path);
    sendPrompt(action.prompt);
  }

  const panel = (
    <div
      className={cn(
        embedded
          ? "shrink-0 w-[340px] flex flex-col border-l border-zinc-200 bg-white/90"
          : isPopup
            ? "flex flex-col h-full min-h-0"
            : "space-y-4",
        className,
      )}
    >
      <div className={cn("flex flex-col", embedded || isPopup ? "h-full min-h-0" : "")}>
        <div className="shrink-0 flex items-center gap-2 px-3 py-2.5 border-b border-zinc-200">
          {isPopup ? (
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-zinc-900 to-zinc-800">
              <Clapperboard className="h-4 w-4 text-white" />
            </div>
          ) : (
            <Bot className="h-4 w-4 text-[#1e40af]" />
          )}
          <div className="flex-1 min-w-0">
            <div className="text-[12px] font-semibold text-zinc-900">
              {isPopup ? "Infinite UGC Operator" : "Operator"}
            </div>
            {isPopup ? (
              <div className="flex items-center gap-1.5 mt-0.5">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
                <span className="text-[10px] text-emerald-400/90">Agentic · Online</span>
              </div>
            ) : (
              contextLabel && (
                <div className="text-[10px] text-zinc-500 truncate" title={contextLabel}>
                  {contextLabel}
                </div>
              )
            )}
          </div>
          {headerActions}
          {activeBrand?.company_name && (
            <button
              type="button"
              onClick={() => navigate("/brand")}
              className="shrink-0 rounded-full border border-zinc-200 bg-zinc-50 px-2 py-0.5 text-[10px] font-medium text-zinc-600 transition hover:border-zinc-300 hover:text-zinc-900"
              title="Edit company knowledge"
            >
              Knows: {activeBrand.company_name}
            </button>
          )}
          {embedded && (
            <button
              type="button"
              onClick={() => setCollapsed(true)}
              className="p-1 rounded-md text-zinc-500 hover:text-zinc-700 hover:bg-zinc-100"
              title="Collapse"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          )}
          {!embedded && !isPopup && (
            <button
              type="button"
              onClick={() => setShowHistory((v) => !v)}
              className="text-[10px] text-zinc-500 hover:text-zinc-700"
            >
              {showHistory ? "Hide history" : "History"}
            </button>
          )}
        </div>

        {isPopup && (
          <div className="shrink-0 flex border-b border-zinc-200 px-1">
            {(
              [
                { id: "chat" as const, label: "Chat", icon: MessageSquare },
                { id: "runs" as const, label: "Runs", icon: History },
                { id: "actions" as const, label: "Actions", icon: ListTree },
              ] as const
            ).map(({ id, label, icon: TabIcon }) => (
              <button
                key={id}
                type="button"
                onClick={() => setPopupTab(id)}
                className={cn(
                  "flex flex-1 items-center justify-center gap-1.5 border-b-2 px-2 py-2 text-[11px] font-medium transition -mb-px",
                  popupTab === id
                    ? "border-zinc-900 text-zinc-900"
                    : "border-transparent text-zinc-500 hover:text-zinc-700",
                )}
              >
                <TabIcon className="h-3.5 w-3.5 shrink-0" />
                {label}
              </button>
            ))}
          </div>
        )}

        {isPopup ? (
          <>
            <div className="flex-1 flex flex-col min-h-0 overflow-hidden">
              {popupTab === "chat" && (
                <div className="flex flex-1 flex-col min-h-0 overflow-hidden">
                  <div
                    className={cn(
                      "shrink-0 space-y-2 border-b border-zinc-100 px-3 py-2",
                      expanded && "px-4",
                    )}
                  >
                    {messages.length === 0 && (
                      <div className="rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-[11px] leading-relaxed text-zinc-700">
                        Full access to workflows, generation, spy, scoring, and studio build.
                        {contextLabel ? (
                          <span className="mt-1 block text-zinc-500">Context: {contextLabel}</span>
                        ) : null}
                      </div>
                    )}
                    <button
                      type="button"
                      onClick={() => setQuickActionsOpen((v) => !v)}
                      className="flex w-full items-center justify-between rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-[11px] font-medium text-zinc-700 hover:bg-zinc-50"
                    >
                      <span>Quick actions</span>
                      {quickActionsOpen ? (
                        <ChevronUp className="h-3.5 w-3.5 text-zinc-400" />
                      ) : (
                        <ChevronDown className="h-3.5 w-3.5 text-zinc-400" />
                      )}
                    </button>
                    {quickActionsOpen && (
                      <div className="grid max-h-[140px] grid-cols-2 gap-1.5 overflow-y-auto pb-1">
                        {POPUP_QUICK_ACTIONS.map((action) => {
                          const Icon = action.icon;
                          return (
                            <button
                              key={action.id}
                              type="button"
                              disabled={sending}
                              onClick={() => runQuickAction(action)}
                              className="flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-zinc-50 px-2 py-1.5 text-left text-[10px] font-medium text-zinc-600 transition hover:border-zinc-300 hover:bg-white hover:text-zinc-900"
                            >
                              <Icon className="h-3 w-3 shrink-0 text-[#1e40af]" />
                              <span className="line-clamp-2 leading-tight">{action.label}</span>
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                  <div
                    className={cn(
                      "flex-1 min-h-0 overflow-y-auto px-3 py-2",
                      expanded && "px-4",
                    )}
                  >
                    {messages.length === 0 ? (
                      <p className="text-sm text-zinc-500">
                        Expand quick actions or type a command below.
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {messages.map((msg, idx) => (
                          <div
                            key={idx}
                            className={cn(
                              "rounded-lg p-2.5 text-sm",
                              msg.role === "user"
                                ? "bg-zinc-100 text-zinc-800"
                                : "border border-zinc-200 bg-white text-zinc-800",
                            )}
                          >
                            <div className="whitespace-pre-wrap break-words">{msg.content}</div>
                            {msg.role === "assistant" && msg.approvalToken && (
                              <div className="mt-2">
                                <Button
                                  variant="primary"
                                  size="sm"
                                  icon={<CheckCircle2 className="h-3.5 w-3.5" />}
                                  onClick={() => approveAction(msg)}
                                >
                                  Approve action
                                </Button>
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {popupTab === "runs" && (
                <div className={cn("flex-1 min-h-0 overflow-y-auto p-3", expanded && "p-4")}>
                  <p className="mb-2 text-[11px] text-zinc-500">Recent operator runs</p>
                  <RunHistoryList
                    runs={runs}
                    selectedRun={selectedRun}
                    onSelect={(id) => {
                      setSelectedRun(id);
                      setPopupTab("actions");
                    }}
                    scrollClassName="max-h-none"
                  />
                </div>
              )}

              {popupTab === "actions" && (
                <div className={cn("flex-1 min-h-0 overflow-y-auto p-3", expanded && "p-4")}>
                  <p className="mb-2 text-[11px] text-zinc-500">
                    {selectedRun
                      ? `Actions for run #${selectedRun}`
                      : "Select a run on the Runs tab"}
                  </p>
                  <ActionLogList actions={actions} scrollClassName="max-h-none" />
                </div>
              )}
            </div>

            {popupTab === "chat" && (
              <div
                className={cn(
                  "shrink-0 space-y-2 border-t border-zinc-200 bg-white p-3",
                  expanded && "p-4",
                )}
              >
                <OperatorAttachmentBar
                  attachments={attachments}
                  uploading={uploading}
                  fileRef={fileRef}
                  onSelectFile={uploadFile}
                  onRemove={removeAttachment}
                  disabled={sending}
                  className="shrink-0"
                />
                <div className="flex items-end gap-2">
                  <textarea
                    rows={2}
                    className="input resize-none flex-1 text-[12px]"
                    placeholder={
                      hasAttachments
                        ? "Ask about your attached brief…"
                        : "Ask anything or give a command..."
                    }
                    value={prompt}
                    onChange={(e) => setPrompt(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        sendPrompt();
                      }
                    }}
                  />
                  <Button
                    variant="primary"
                    size="sm"
                    loading={sending}
                    icon={<Send className="h-3.5 w-3.5" />}
                    onClick={() => sendPrompt()}
                  />
                </div>
              </div>
            )}
          </>
        ) : (
          <div className={cn("flex-1 flex flex-col min-h-0 p-3 gap-2", expanded && "p-4")}>
            {embedded && (
              <div className="flex flex-wrap gap-1 shrink-0">
                {UGC_QUICK_PROMPTS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => sendPrompt(q)}
                    disabled={sending}
                    className="text-[9px] px-2 py-1 rounded-full bg-zinc-100 ring-1 ring-zinc-200 text-zinc-500 hover:text-zinc-700 hover:ring-zinc-200 transition"
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}

            <div
              className={cn(
                "rounded-xl bg-white/70 ring-1 ring-zinc-200 overflow-y-auto p-3 space-y-2",
                embedded ? "flex-1 min-h-[120px]" : "min-h-[380px] max-h-[520px]",
              )}
            >
              {messages.length === 0 ? (
                <div className="text-sm text-zinc-500 space-y-2">
                  <p>Ask Operator to run UGC workflows without leaving the studio.</p>
                  <p className="text-[11px] text-zinc-600">
                    Uses your current mode, concept, hook, and plan as context.
                  </p>
                </div>
              ) : (
                messages.map((msg, idx) => (
                  <div
                    key={idx}
                    className={cn(
                      "rounded-lg p-3 text-sm",
                      msg.role === "user"
                        ? "bg-zinc-100 text-zinc-800"
                        : "bg-zinc-50 text-zinc-800",
                    )}
                  >
                    <div className="whitespace-pre-wrap">{msg.content}</div>
                    {msg.role === "assistant" && msg.approvalToken && (
                      <div className="mt-2">
                        <Button
                          variant="primary"
                          size="sm"
                          icon={<CheckCircle2 className="h-3.5 w-3.5" />}
                          onClick={() => approveAction(msg)}
                        >
                          Approve action
                        </Button>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>

            <OperatorAttachmentBar
              attachments={attachments}
              uploading={uploading}
              fileRef={fileRef}
              onSelectFile={uploadFile}
              onRemove={removeAttachment}
              disabled={sending}
              className="shrink-0"
            />
            <div className="flex items-end gap-2 shrink-0">
              <textarea
                rows={2}
                className="input resize-none flex-1 text-[12px]"
                placeholder={
                  hasAttachments
                    ? "Ask about your attached brief…"
                    : "Tell Operator what to do..."
                }
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    sendPrompt();
                  }
                }}
              />
              <Button
                variant="primary"
                size="sm"
                loading={sending}
                icon={<Send className="h-3.5 w-3.5" />}
                onClick={() => sendPrompt()}
              />
            </div>
          </div>
        )}

        {showHistory && !embedded && !isPopup && (
          <Card className="p-4 space-y-3 mt-4">
            <SectionHeader title="Run History" description="Auditable operator runs." />
            <RunHistoryList runs={runs} selectedRun={selectedRun} onSelect={setSelectedRun} />
            <SectionHeader title="Action Log" />
            <ActionLogList actions={actions} />
          </Card>
        )}
      </div>
    </div>
  );

  if (isPopup) {
    return panel;
  }

  if (!embedded) {
    return (
      <div className="px-6 py-6 max-w-[1300px] mx-auto">
        <div className="mb-6">
          <h1 className="text-xl font-bold text-zinc-900 flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-[#1e40af]" />
            Operator
          </h1>
          <p className="text-sm text-zinc-500 mt-1">
            Prompt the operator to execute allowlisted actions across workflows and generation.
          </p>
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-[1fr_360px] gap-4">
          <Card className="p-0 overflow-hidden">{panel}</Card>
          {showHistory && (
            <Card className="p-4 space-y-3">
              <SectionHeader title="Run History" />
              <RunHistoryList runs={runs} selectedRun={selectedRun} onSelect={setSelectedRun} />
              <SectionHeader title="Action Log" />
              <ActionLogList actions={actions} />
            </Card>
          )}
        </div>
      </div>
    );
  }

  return panel;
}

function RunHistoryList({
  runs,
  selectedRun,
  onSelect,
  scrollClassName,
}: {
  runs: OperatorRun[];
  selectedRun: number | null;
  onSelect: (id: number) => void;
  scrollClassName?: string;
}) {
  if (runs.length === 0) {
    return <div className="text-xs text-zinc-500">No runs yet. Send a command in Chat.</div>;
  }
  return (
    <div className={cn("space-y-1.5 overflow-y-auto", scrollClassName ?? "max-h-[250px]")}>
      {runs.map((run) => (
        <button
          key={run.id}
          type="button"
          onClick={() => onSelect(run.id)}
          className={cn(
            "w-full rounded-md border text-left p-2.5 transition",
            selectedRun === run.id
              ? "border-zinc-300 bg-zinc-100"
              : "border-zinc-200 bg-white hover:border-zinc-300 hover:bg-zinc-50",
          )}
        >
          <div className="text-sm font-medium text-zinc-800">
            #{run.id} · {run.status}
          </div>
          <div
            className="mt-0.5 text-xs leading-snug text-zinc-500 line-clamp-2 break-words"
            title={`${run.action_name || "inferred"} · ${run.prompt}`}
          >
            {run.action_name || "inferred"} · {run.prompt}
          </div>
        </button>
      ))}
    </div>
  );
}

function ActionLogList({
  actions,
  scrollClassName,
}: {
  actions: OperatorActionLog[];
  scrollClassName?: string;
}) {
  if (actions.length === 0) {
    return <div className="text-xs text-zinc-500">Select a run to inspect actions.</div>;
  }
  return (
    <div className={cn("space-y-1.5 overflow-y-auto", scrollClassName ?? "max-h-[280px]")}>
      {actions.map((a) => (
        <div key={a.id} className="rounded-md border border-zinc-200 bg-zinc-50 p-2.5">
          <div className="text-xs text-zinc-700">
            {a.action_name} · {a.action_status}
          </div>
          {a.error && <div className="text-[11px] text-rose-600 mt-1 break-words">{a.error}</div>}
        </div>
      ))}
    </div>
  );
}

export function OperatorCollapseTab({
  onExpand,
  className,
}: {
  onExpand: () => void;
  className?: string;
}) {
  return (
    <button
      type="button"
      onClick={onExpand}
      className={cn(
        "flex items-center gap-1.5 px-3 py-2 rounded-lg text-[12px] font-medium text-zinc-500 hover:text-zinc-700 hover:bg-zinc-100 transition",
        className,
      )}
      title="Open Operator assistant"
    >
      <Bot className="h-3.5 w-3.5" />
      Operator
      <ChevronLeft className="h-3 w-3" />
    </button>
  );
}
