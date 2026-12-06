/** User cron / scheduled jobs — recurring operator, workflow, and episode runs. */
import { useCallback, useEffect, useState } from "react";
import {
  CalendarClock,
  Play,
  Plus,
  Trash2,
  ToggleLeft,
  ToggleRight,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  schedules,
  workflows as wfApi,
  SCHEDULE_OPERATOR_ACTIONS,
  type ScheduledJob,
  type ScheduleCreatePayload,
  type Workflow,
} from "@/lib/api";
import { Button, Card, SectionHeader, Skeleton, EmptyState, toast } from "@/components/ui";
import { ConfirmDialog } from "@/components/ConfirmDialog";

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

const TEMPLATES: Array<{ label: string; data: ScheduleCreatePayload }> = [
  {
    label: "Daily ideas",
    data: {
      name: "Daily ideas",
      schedule_kind: "daily",
      run_at_hour: 9,
      run_at_minute: 0,
      action_type: "operator",
      operator_action: "ugc_generate_ideas",
      input: { count: 5, prompt: "fresh UGC angles for my brand" },
    },
  },
  {
    label: "Weekly workflow run",
    data: {
      name: "Weekly workflow run",
      schedule_kind: "weekly",
      weekday: 0,
      run_at_hour: 10,
      run_at_minute: 0,
      action_type: "workflow",
      workflow_id: 0,
      concept: "",
    },
  },
  {
    label: "Monday spin winners",
    data: {
      name: "Monday spin winners",
      schedule_kind: "weekly",
      weekday: 0,
      run_at_hour: 8,
      run_at_minute: 0,
      action_type: "operator",
      operator_action: "spin_variants_from_winning",
      input: { count: 10 },
    },
  },
];

const defaultForm = (): ScheduleCreatePayload => ({
  name: "",
  schedule_kind: "daily",
  timezone: "UTC",
  run_at_hour: 9,
  run_at_minute: 0,
  weekday: 0,
  month_day: 1,
  action_type: "operator",
  operator_action: "ugc_generate_ideas",
  input: {},
  respect_client_autonomy: true,
  force_autonomous_pipeline: false,
});

function formatNextRun(ts: number | null): string {
  if (!ts) return "—";
  return new Date(ts * 1000).toLocaleString();
}

function scheduleSummary(job: ScheduledJob): string {
  const h = job.run_at_hour ?? 9;
  const m = String(job.run_at_minute ?? 0).padStart(2, "0");
  if (job.schedule_kind === "cron" && job.cron_expr) {
    return `Cron ${job.cron_expr}`;
  }
  if (job.schedule_kind === "weekly") {
    return `Weekly ${WEEKDAYS[job.weekday ?? 0] ?? "?"} ${h}:${m}`;
  }
  if (job.schedule_kind === "monthly") {
    return `Monthly day ${job.month_day ?? 1} ${h}:${m}`;
  }
  return `Daily ${h}:${m} (${job.timezone || "UTC"})`;
}

export default function SchedulesPage() {
  const [list, setList] = useState<ScheduledJob[] | null>(null);
  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [form, setForm] = useState<ScheduleCreatePayload>(defaultForm);
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      const [jobs, wfs] = await Promise.all([schedules.list(), wfApi.list()]);
      setList(jobs);
      setWorkflows(wfs);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load schedules");
      setList([]);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function applyTemplate(t: (typeof TEMPLATES)[0]) {
    const data = { ...t.data };
    if (data.action_type === "workflow" && workflows[0]) {
      data.workflow_id = workflows[0].id;
    }
    setForm(data);
    setAdding(true);
  }

  async function handleCreate() {
    if (!form.name.trim()) {
      toast({ title: "Name required", tone: "rose" });
      return;
    }
    if (form.schedule_kind === "cron" && !form.cron_expr?.trim()) {
      toast({ title: "Cron expression required", tone: "rose" });
      return;
    }
    if (form.action_type === "workflow" && !form.workflow_id) {
      toast({ title: "Select a workflow", tone: "rose" });
      return;
    }
    try {
      await schedules.create(form);
      setAdding(false);
      setForm(defaultForm());
      toast({ title: "Schedule created", tone: "emerald" });
      load();
    } catch (e) {
      toast({
        title: "Failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    }
  }

  async function handleToggle(job: ScheduledJob) {
    await schedules.update(job.id, { enabled: !job.enabled });
    load();
  }

  async function handleRunNow(id: number) {
    try {
      const res = await schedules.runNow(id);
      toast({ title: "Queued", description: `Job #${res.job_id}`, tone: "emerald" });
    } catch (e) {
      toast({ title: "Run failed", description: e instanceof Error ? e.message : "", tone: "rose" });
    }
  }

  async function handleDelete(id: number) {
    try {
      await schedules.delete(id);
      setDeleteTarget(null);
      toast({ title: "Schedule deleted", tone: "amber" });
      load();
    } catch (e) {
      toast({ title: "Delete failed", description: e instanceof Error ? e.message : "", tone: "rose" });
    }
  }

  return (
    <div className="px-6 py-6 max-w-[960px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
        <div className="flex items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-zinc-900">Schedules</h1>
            <p className="text-[13px] text-zinc-500 mt-1">
              Recurring operator actions, workflows, and episode generation
            </p>
          </div>
          <Button onClick={() => setAdding(true)} size="sm">
            <Plus className="h-3.5 w-3.5 mr-1" /> New schedule
          </Button>
        </div>
      </BlurFade>

      <div className="flex flex-wrap gap-2">
        {TEMPLATES.map((t) => (
          <Button key={t.label} variant="ghost" size="sm" onClick={() => applyTemplate(t)}>
            {t.label}
          </Button>
        ))}
      </div>

      {error && (
        <div className="rounded-lg bg-rose-500/10 border border-rose-500/20 px-4 py-3 text-[13px] text-rose-600">
          {error}
        </div>
      )}

      {adding && (
        <Card className="p-4 space-y-4">
          <SectionHeader title="New schedule" />
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-zinc-500">Name</span>
              <input
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm"
                placeholder="Daily UGC ideas"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-zinc-500">Timezone</span>
              <input
                value={form.timezone || "UTC"}
                onChange={(e) => setForm({ ...form, timezone: e.target.value })}
                className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-zinc-500">Frequency</span>
              <select
                value={form.schedule_kind}
                onChange={(e) =>
                  setForm({
                    ...form,
                    schedule_kind: e.target.value as ScheduleCreatePayload["schedule_kind"],
                  })
                }
                className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm"
              >
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
                <option value="cron">Cron</option>
              </select>
            </label>
            {form.schedule_kind === "cron" ? (
              <label className="block space-y-1 sm:col-span-2">
                <span className="text-[11px] font-medium text-zinc-500">Cron expression</span>
                <input
                  value={form.cron_expr || ""}
                  onChange={(e) => setForm({ ...form, cron_expr: e.target.value })}
                  className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm font-mono"
                  placeholder="0 9 * * *"
                />
              </label>
            ) : (
              <>
                {form.schedule_kind === "weekly" && (
                  <label className="block space-y-1">
                    <span className="text-[11px] font-medium text-zinc-500">Weekday (0=Mon)</span>
                    <select
                      value={form.weekday ?? 0}
                      onChange={(e) => setForm({ ...form, weekday: Number(e.target.value) })}
                      className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm"
                    >
                      {WEEKDAYS.map((d, i) => (
                        <option key={d} value={i}>
                          {d}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {form.schedule_kind === "monthly" && (
                  <label className="block space-y-1">
                    <span className="text-[11px] font-medium text-zinc-500">Day of month (1–28)</span>
                    <input
                      type="number"
                      min={1}
                      max={28}
                      value={form.month_day ?? 1}
                      onChange={(e) => setForm({ ...form, month_day: Number(e.target.value) })}
                      className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm"
                    />
                  </label>
                )}
                <label className="block space-y-1">
                  <span className="text-[11px] font-medium text-zinc-500">Hour (0–23)</span>
                  <input
                    type="number"
                    min={0}
                    max={23}
                    value={form.run_at_hour ?? 9}
                    onChange={(e) => setForm({ ...form, run_at_hour: Number(e.target.value) })}
                    className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm"
                  />
                </label>
                <label className="block space-y-1">
                  <span className="text-[11px] font-medium text-zinc-500">Minute</span>
                  <input
                    type="number"
                    min={0}
                    max={59}
                    value={form.run_at_minute ?? 0}
                    onChange={(e) => setForm({ ...form, run_at_minute: Number(e.target.value) })}
                    className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm"
                  />
                </label>
              </>
            )}
            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-zinc-500">Action type</span>
              <select
                value={form.action_type}
                onChange={(e) =>
                  setForm({
                    ...form,
                    action_type: e.target.value as ScheduleCreatePayload["action_type"],
                  })
                }
                className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm"
              >
                <option value="operator">Operator action</option>
                <option value="workflow">Workflow</option>
                <option value="job">Generate episode</option>
              </select>
            </label>
            {form.action_type === "operator" && (
              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-zinc-500">Operator action</span>
                <select
                  value={form.operator_action || ""}
                  onChange={(e) => setForm({ ...form, operator_action: e.target.value })}
                  className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm"
                >
                  {SCHEDULE_OPERATOR_ACTIONS.map((a) => (
                    <option key={a} value={a}>
                      {a}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {form.action_type === "workflow" && (
              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-zinc-500">Workflow</span>
                <select
                  value={form.workflow_id || ""}
                  onChange={(e) => setForm({ ...form, workflow_id: Number(e.target.value) })}
                  className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm"
                >
                  <option value="">Select…</option>
                  {workflows.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {form.action_type === "job" && (
              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-zinc-500">Episode ID</span>
                <input
                  type="number"
                  value={form.episode_id || ""}
                  onChange={(e) => setForm({ ...form, episode_id: Number(e.target.value) })}
                  className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm"
                />
              </label>
            )}
            {(form.action_type === "operator" || form.action_type === "workflow") && (
              <label className="block space-y-1 sm:col-span-2">
                <span className="text-[11px] font-medium text-zinc-500">Concept (optional)</span>
                <input
                  value={form.concept || ""}
                  onChange={(e) => setForm({ ...form, concept: e.target.value })}
                  className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-sm"
                />
              </label>
            )}
          </div>
          <label className="flex items-center gap-2 text-[13px] text-zinc-600">
            <input
              type="checkbox"
              checked={form.force_autonomous_pipeline ?? false}
              onChange={(e) =>
                setForm({ ...form, force_autonomous_pipeline: e.target.checked })
              }
            />
            Force auto-generate on workflow runs (ignore manual client mode)
          </label>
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
            icon={<CalendarClock className="h-6 w-6" />}
            title="No schedules"
            description="Create a recurring job or use a template above."
            action={
              <Button onClick={() => setAdding(true)} size="sm">
                <Plus className="h-3.5 w-3.5 mr-1" /> New schedule
              </Button>
            }
          />
        </Card>
      ) : (
        <div className="space-y-2">
          {list.map((job) => (
            <Card key={job.id} className="p-4 flex items-start gap-4">
              <div className="flex-1 min-w-0 space-y-1">
                <div className="flex items-center gap-2">
                  <span
                    className={`h-2 w-2 rounded-full shrink-0 ${
                      job.enabled ? "bg-emerald-400" : "bg-zinc-400"
                    }`}
                  />
                  <span className="text-[13px] font-medium text-zinc-900 truncate">
                    {job.name}
                  </span>
                </div>
                <p className="text-[12px] text-zinc-500">
                  {scheduleSummary(job)} · {job.action_type}
                  {job.action_type === "operator" &&
                    typeof job.action?.action === "string" &&
                    ` · ${job.action.action}`}
                </p>
                <p className="text-[11px] text-zinc-400">
                  Next: {formatNextRun(job.next_run_at)}
                  {job.last_error && (
                    <span className="text-rose-500 ml-2">Error: {job.last_error}</span>
                  )}
                </p>
              </div>
              <div className="flex items-center gap-1 shrink-0">
                <button
                  type="button"
                  onClick={() => handleToggle(job)}
                  className="p-2 text-zinc-500 hover:text-zinc-800"
                  title={job.enabled ? "Disable" : "Enable"}
                >
                  {job.enabled ? (
                    <ToggleRight className="h-4 w-4 text-emerald-600" />
                  ) : (
                    <ToggleLeft className="h-4 w-4" />
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => handleRunNow(job.id)}
                  className="p-2 text-zinc-500 hover:text-zinc-800"
                  title="Run now"
                >
                  <Play className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setDeleteTarget(job.id)}
                  className="p-2 text-zinc-500 hover:text-rose-600"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </Card>
          ))}
        </div>
      )}

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete schedule?"
        description="This cannot be undone."
        confirmLabel="Delete"
        variant="danger"
        onConfirm={() => deleteTarget && handleDelete(deleteTarget)}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
