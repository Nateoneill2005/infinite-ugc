/** Analytics — in-depth platform usage analytics dashboard. */
import { useState, useEffect, useCallback, useMemo } from "react";
import {
  Activity, Clock, Eye, Users, Zap, MousePointerClick, Layers,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  analytics,
  type AnalyticsOverview,
  type AnalyticsDayRow,
  type AnalyticsPageRow,
  type AnalyticsFeatureRow,
  type AnalyticsActionRow,
  type AnalyticsSession,
  type AnalyticsEvent,
  type AnalyticsHeatmapRow,
} from "@/lib/api";
import { Card, SectionHeader, toast } from "@/components/ui";

const PERIOD_OPTIONS = [
  { value: 7, label: "7 days" },
  { value: 14, label: "14 days" },
  { value: 30, label: "30 days" },
  { value: 90, label: "90 days" },
] as const;

const DAY_LABELS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

type Tab = "overview" | "pages" | "features" | "sessions" | "events";

export default function AnalyticsPage() {
  const [days, setDays] = useState(30);
  const [tab, setTab] = useState<Tab>("overview");
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [daily, setDaily] = useState<AnalyticsDayRow[]>([]);
  const [pages, setPages] = useState<AnalyticsPageRow[]>([]);
  const [features, setFeatures] = useState<AnalyticsFeatureRow[]>([]);
  const [actions, setActions] = useState<AnalyticsActionRow[]>([]);
  const [sessions, setSessions] = useState<AnalyticsSession[]>([]);
  const [heatmap, setHeatmap] = useState<AnalyticsHeatmapRow[]>([]);
  const [recentEvents, setRecentEvents] = useState<AnalyticsEvent[]>([]);
  const [sessionTimeline, setSessionTimeline] = useState<AnalyticsEvent[]>([]);
  const [selectedSession, setSelectedSession] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [ov, dy, pg, ft, ac, ss, hm] = await Promise.all([
        analytics.overview(days),
        analytics.byDay(days),
        analytics.topPages(days),
        analytics.topFeatures(days),
        analytics.topActions(days),
        analytics.sessions(days),
        analytics.heatmap(days),
      ]);
      setOverview(ov);
      setDaily(dy);
      setPages(pg);
      setFeatures(ft);
      setActions(ac);
      setSessions(ss);
      setHeatmap(hm);
    } catch {
      toast({ title: "Failed to load analytics", tone: "amber" });
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => { load(); }, [load]);

  async function loadRecentEvents() {
    const events = await analytics.recent(200);
    setRecentEvents(events);
  }

  async function loadSessionTimeline(sid: string) {
    setSelectedSession(sid);
    const events = await analytics.sessionTimeline(sid);
    setSessionTimeline(events);
  }

  useEffect(() => {
    if (tab === "events") loadRecentEvents();
  }, [tab]);

  return (
    <div className="px-6 py-6 max-w-[1400px] mx-auto space-y-6">
      {/* Header */}
      <BlurFade delay={0.05} inView>
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Analytics
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            In-depth platform usage data &mdash; pages, features, sessions, actions
          </p>
        </div>
        <select
          className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-800 text-[13px]"
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
        >
          {PERIOD_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>
      </div>
      </BlurFade>

      {/* KPI cards */}
      {overview && <KpiRow overview={overview} />}

      {/* Tabs */}
      <div className="flex gap-1 border-b border-zinc-200 pb-px">
        {(["overview", "pages", "features", "sessions", "events"] as Tab[]).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-2 text-[12px] font-medium rounded-t-lg transition ${
              tab === t
                ? "bg-zinc-100 text-zinc-900 border border-zinc-200 border-b-0"
                : "text-zinc-500 hover:text-zinc-700"
            }`}
          >
            {t.charAt(0).toUpperCase() + t.slice(1)}
          </button>
        ))}
      </div>

      {loading && (
        <div className="flex justify-center py-20">
          <Activity className="h-5 w-5 text-[#1e40af] animate-spin" />
        </div>
      )}

      {!loading && tab === "overview" && (
        <div className="space-y-6">
          <DailyChart data={daily} />
          <div className="grid grid-cols-2 gap-6">
            <HeatmapChart data={heatmap} />
            <TopActionsTable data={actions} />
          </div>
        </div>
      )}

      {!loading && tab === "pages" && <PagesTable data={pages} />}
      {!loading && tab === "features" && <FeaturesTable data={features} />}
      {!loading && tab === "sessions" && (
        <SessionsPanel
          sessions={sessions}
          selected={selectedSession}
          timeline={sessionTimeline}
          onSelect={loadSessionTimeline}
        />
      )}
      {!loading && tab === "events" && <EventsTable events={recentEvents} />}
    </div>
  );
}

/* ─── KPI Row ───────────────────────────────────────── */

function KpiRow({ overview }: { overview: AnalyticsOverview }) {
  const kpis = [
    { label: "Total Events", value: fmtNum(overview.total_events), icon: Zap, color: "text-[#1e40af]" },
    { label: "Unique Sessions", value: fmtNum(overview.unique_sessions), icon: Users, color: "text-blue-400" },
    { label: "Page Views", value: fmtNum(overview.page_views), icon: Eye, color: "text-emerald-400" },
    { label: "Actions", value: fmtNum(overview.actions), icon: MousePointerClick, color: "text-amber-400" },
    { label: "API Calls", value: fmtNum(overview.api_calls), icon: Activity, color: "text-pink-400" },
    { label: "Avg Page Duration", value: fmtDuration(overview.avg_page_duration_ms), icon: Clock, color: "text-cyan-400" },
  ];
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
      {kpis.map((k) => (
        <Card key={k.label} className="p-4">
          <div className="flex items-center gap-2 mb-2">
            <k.icon className={`h-4 w-4 ${k.color}`} />
            <span className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider">
              {k.label}
            </span>
          </div>
          <div className="text-xl font-bold text-zinc-900">{k.value}</div>
        </Card>
      ))}
    </div>
  );
}

/* ─── Daily Chart (bar chart via CSS) ───────────────── */

function DailyChart({ data }: { data: AnalyticsDayRow[] }) {
  const maxEvents = Math.max(1, ...data.map((d) => d.events));
  const maxSessions = Math.max(1, ...data.map((d) => d.sessions));

  return (
    <Card className="p-5">
      <SectionHeader
        title="Daily Activity"
        description="Events and sessions over time"
      />
      {data.length === 0 ? (
        <p className="text-[12px] text-zinc-600 py-8 text-center">No data yet</p>
      ) : (
        <div className="mt-4">
          <div className="flex items-end gap-[2px] h-[160px]">
            {data.map((d, i) => {
              const eventH = (d.events / maxEvents) * 100;
              const sessionH = (d.sessions / maxSessions) * 100;
              return (
                <div
                  key={i}
                  className="flex-1 flex flex-col items-center gap-[1px] group relative"
                >
                  <div className="absolute -top-14 left-1/2 -translate-x-1/2 opacity-0 group-hover:opacity-100 transition bg-zinc-800 border border-zinc-200 rounded-lg px-2 py-1 text-[10px] text-zinc-800 whitespace-nowrap z-10 pointer-events-none">
                    <div className="font-semibold">{d.day}</div>
                    <div>{d.events} events · {d.sessions} sessions</div>
                    <div>{d.views} views · {d.actions} actions</div>
                  </div>
                  <div
                    className="w-full rounded-t bg-zinc-900/60 transition-all group-hover:bg-violet-400/80"
                    style={{ height: `${eventH}%`, minHeight: d.events > 0 ? 2 : 0 }}
                  />
                  <div
                    className="w-full rounded-t bg-blue-500/40 transition-all group-hover:bg-blue-400/60"
                    style={{ height: `${sessionH}%`, minHeight: d.sessions > 0 ? 2 : 0 }}
                  />
                </div>
              );
            })}
          </div>
          <div className="flex justify-between mt-2 text-[9px] text-zinc-600">
            <span>{data[0]?.day}</span>
            <span>{data[data.length - 1]?.day}</span>
          </div>
          <div className="flex items-center gap-4 mt-3 text-[10px] text-zinc-500">
            <span className="flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded bg-zinc-900/60" /> Events
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded bg-blue-500/40" /> Sessions
            </span>
          </div>
        </div>
      )}
    </Card>
  );
}

/* ─── Heatmap ────────────────────────────────────────── */

function HeatmapChart({ data }: { data: AnalyticsHeatmapRow[] }) {
  const maxCount = Math.max(1, ...data.map((d) => d.count));
  const grid = useMemo(() => {
    const m: Record<string, number> = {};
    for (const d of data) m[`${d.dow}-${d.hour}`] = d.count;
    return m;
  }, [data]);

  return (
    <Card className="p-5">
      <SectionHeader
        title="Activity Heatmap"
        description="Events by day of week and hour"
      />
      {data.length === 0 ? (
        <p className="text-[12px] text-zinc-600 py-8 text-center">No data yet</p>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <div className="min-w-[480px]">
            <div className="flex gap-[2px] mb-1">
              <div className="w-8" />
              {Array.from({ length: 24 }, (_, h) => (
                <div key={h} className="flex-1 text-center text-[8px] text-zinc-600">
                  {h % 6 === 0 ? `${h}` : ""}
                </div>
              ))}
            </div>
            {DAY_LABELS.map((dayLabel, dow) => (
              <div key={dow} className="flex gap-[2px] mb-[2px]">
                <div className="w-8 text-[9px] text-zinc-600 flex items-center">
                  {dayLabel}
                </div>
                {Array.from({ length: 24 }, (_, hour) => {
                  const count = grid[`${dow}-${hour}`] || 0;
                  const intensity = count / maxCount;
                  return (
                    <div
                      key={hour}
                      className="flex-1 h-4 rounded-[2px] transition group relative"
                      style={{
                        backgroundColor: count > 0
                          ? `rgba(139, 92, 246, ${0.15 + intensity * 0.75})`
                          : "rgba(255,255,255,0.02)",
                      }}
                      title={`${dayLabel} ${hour}:00 — ${count} events`}
                    />
                  );
                })}
              </div>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}

/* ─── Top Actions ────────────────────────────────────── */

function TopActionsTable({ data }: { data: AnalyticsActionRow[] }) {
  const top = data.slice(0, 12);
  return (
    <Card className="p-5">
      <SectionHeader
        title="Top Actions"
        description="Most frequent events"
      />
      {top.length === 0 ? (
        <p className="text-[12px] text-zinc-600 py-8 text-center">No actions yet</p>
      ) : (
        <div className="mt-3 space-y-1.5">
          {top.map((a, i) => (
            <div
              key={i}
              className="flex items-center gap-3 px-3 py-2 rounded-lg bg-zinc-50 text-[11px]"
            >
              <span className="text-zinc-600 w-5 text-right">{i + 1}</span>
              <span className={`px-1.5 py-0.5 rounded text-[9px] font-semibold uppercase ${
                a.event_type === "api_call" ? "bg-pink-500/15 text-pink-300"
                : a.event_type === "page_view" ? "bg-emerald-500/15 text-emerald-300"
                : "bg-amber-500/15 text-amber-300"
              }`}>
                {a.event_type}
              </span>
              <span className="flex-1 text-zinc-800 truncate font-mono">
                {a.event_name}
              </span>
              <span className="text-zinc-400 font-semibold">{fmtNum(a.count)}</span>
              <span className="text-zinc-600 text-[10px]">
                {a.unique_sessions} sess
              </span>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

/* ─── Pages Table ────────────────────────────────────── */

function PagesTable({ data }: { data: AnalyticsPageRow[] }) {
  const maxViews = Math.max(1, ...data.map((p) => p.views));
  return (
    <Card className="p-5">
      <SectionHeader
        title="Page Analytics"
        description="Views, unique sessions, and avg time per page"
      />
      {data.length === 0 ? (
        <p className="text-[12px] text-zinc-600 py-8 text-center">No page views yet</p>
      ) : (
        <div className="mt-4 space-y-1">
          <div className="flex items-center gap-3 px-3 py-1.5 text-[10px] text-zinc-500 font-semibold uppercase">
            <span className="flex-1">Page</span>
            <span className="w-20 text-right">Views</span>
            <span className="w-20 text-right">Sessions</span>
            <span className="w-24 text-right">Avg Duration</span>
            <span className="w-[200px]" />
          </div>
          {data.map((p) => (
            <div key={p.page} className="flex items-center gap-3 px-3 py-2.5 rounded-lg bg-zinc-50">
              <span className="flex-1 text-[12px] text-zinc-800 font-mono truncate">
                {p.page || "/"}
              </span>
              <span className="w-20 text-right text-[12px] text-zinc-700 font-semibold">
                {fmtNum(p.views)}
              </span>
              <span className="w-20 text-right text-[12px] text-zinc-400">
                {fmtNum(p.unique_sessions)}
              </span>
              <span className="w-24 text-right text-[12px] text-zinc-400">
                {fmtDuration(p.avg_duration_ms)}
              </span>
              <div className="w-[200px]">
                <div className="h-2 bg-zinc-100 rounded-full overflow-hidden">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-violet-500 to-purple-500"
                    style={{ width: `${(p.views / maxViews) * 100}%` }}
                  />
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

/* ─── Features Table ─────────────────────────────────── */

function FeaturesTable({ data }: { data: AnalyticsFeatureRow[] }) {
  const maxCount = Math.max(1, ...data.map((f) => f.count));
  return (
    <Card className="p-5">
      <SectionHeader
        title="Feature Usage"
        description="Which features are being used the most"
      />
      {data.length === 0 ? (
        <p className="text-[12px] text-zinc-600 py-8 text-center">No feature data yet</p>
      ) : (
        <div className="mt-4 space-y-1">
          <div className="flex items-center gap-3 px-3 py-1.5 text-[10px] text-zinc-500 font-semibold uppercase">
            <span className="flex-1">Feature</span>
            <span className="flex-1">Event</span>
            <span className="w-20 text-right">Count</span>
            <span className="w-20 text-right">Sessions</span>
            <span className="w-[180px]" />
          </div>
          {data.map((f, i) => (
            <div key={i} className="flex items-center gap-3 px-3 py-2.5 rounded-lg bg-zinc-50">
              <span className="flex-1 text-[12px] text-zinc-800 font-medium capitalize">
                {f.feature.replace(/[-_]/g, " ")}
              </span>
              <span className="flex-1 text-[11px] text-zinc-400 font-mono truncate">
                {f.event_name}
              </span>
              <span className="w-20 text-right text-[12px] text-zinc-700 font-semibold">
                {fmtNum(f.count)}
              </span>
              <span className="w-20 text-right text-[12px] text-zinc-500">
                {fmtNum(f.unique_sessions)}
              </span>
              <div className="w-[180px]">
                <div className="h-2 bg-zinc-100 rounded-full overflow-hidden">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-emerald-500 to-teal-500"
                    style={{ width: `${(f.count / maxCount) * 100}%` }}
                  />
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

/* ─── Sessions Panel ─────────────────────────────────── */

function SessionsPanel({
  sessions, selected, timeline, onSelect,
}: {
  sessions: AnalyticsSession[];
  selected: string | null;
  timeline: AnalyticsEvent[];
  onSelect: (sid: string) => void;
}) {
  return (
    <div className="grid grid-cols-[1fr_1.5fr] gap-4">
      <Card className="p-4 max-h-[600px] overflow-y-auto">
        <SectionHeader
          title="Sessions"
          description={`${sessions.length} recent sessions`}
        />
        <div className="mt-3 space-y-1">
          {sessions.map((s) => {
            const dur = s.last_event_at - s.started_at;
            return (
              <button
                key={s.session_id}
                onClick={() => onSelect(s.session_id)}
                className={`w-full text-left px-3 py-2.5 rounded-lg text-[11px] transition ${
                  selected === s.session_id
                    ? "bg-zinc-100 ring-1 ring-zinc-400 text-zinc-900"
                    : "bg-zinc-50 text-zinc-400 hover:bg-zinc-100"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] truncate max-w-[140px]">
                    {s.session_id.slice(0, 16)}…
                  </span>
                  <span className="text-zinc-500">{fmtDuration(dur * 1000)}</span>
                </div>
                <div className="flex items-center gap-2 mt-1 text-[10px] text-zinc-500">
                  <span>{s.event_count} events</span>
                  <span>·</span>
                  <span>{s.pages_visited} pages</span>
                  <span>·</span>
                  <span>{s.actions} actions</span>
                </div>
                <div className="text-[9px] text-zinc-600 mt-0.5">
                  {new Date(s.started_at * 1000).toLocaleString()}
                </div>
              </button>
            );
          })}
        </div>
      </Card>

      <Card className="p-4 max-h-[600px] overflow-y-auto">
        {selected ? (
          <>
            <SectionHeader
              title="Session Timeline"
              description={`Events for ${selected.slice(0, 20)}…`}
            />
            <div className="mt-3 relative">
              <div className="absolute left-[18px] top-0 bottom-0 w-px bg-zinc-100" />
              <div className="space-y-0">
                {timeline.map((e) => (
                  <div key={e.id} className="flex items-start gap-3 py-2 relative">
                    <div className={`w-2.5 h-2.5 rounded-full mt-1 relative z-10 ${
                      e.event_type === "page_view" ? "bg-emerald-400"
                      : e.event_type === "api_call" ? "bg-pink-400"
                      : "bg-amber-400"
                    }`} />
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className={`text-[9px] px-1.5 py-0.5 rounded font-semibold uppercase ${
                          e.event_type === "page_view" ? "bg-emerald-500/15 text-emerald-300"
                          : e.event_type === "api_call" ? "bg-pink-500/15 text-pink-300"
                          : "bg-amber-500/15 text-amber-300"
                        }`}>
                          {e.event_type}
                        </span>
                        <span className="text-[11px] text-zinc-800 font-mono truncate">
                          {e.event_name}
                        </span>
                      </div>
                      <div className="flex items-center gap-3 mt-0.5 text-[10px] text-zinc-500">
                        {e.page && <span>{e.page}</span>}
                        {e.duration_ms > 0 && <span>{fmtDuration(e.duration_ms)}</span>}
                        <span>{new Date(e.created_at * 1000).toLocaleTimeString()}</span>
                      </div>
                      {e.metadata && Object.keys(e.metadata).length > 0 && (
                        <pre className="text-[9px] text-zinc-600 mt-1 truncate">
                          {JSON.stringify(e.metadata)}
                        </pre>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </>
        ) : (
          <div className="flex flex-col items-center justify-center py-20 text-zinc-600">
            <Layers className="h-8 w-8 mb-2" />
            <p className="text-[12px]">Select a session to view timeline</p>
          </div>
        )}
      </Card>
    </div>
  );
}

/* ─── Events Table ───────────────────────────────────── */

function EventsTable({ events }: { events: AnalyticsEvent[] }) {
  return (
    <Card className="p-5">
      <SectionHeader
        title="Recent Events"
        description={`Last ${events.length} events (raw log)`}
      />
      {events.length === 0 ? (
        <p className="text-[12px] text-zinc-600 py-8 text-center">No events yet</p>
      ) : (
        <div className="mt-4 max-h-[500px] overflow-y-auto space-y-0.5">
          <div className="flex items-center gap-2 px-3 py-1.5 text-[9px] text-zinc-500 font-semibold uppercase sticky top-0 bg-zinc-900/95 backdrop-blur z-10">
            <span className="w-12">ID</span>
            <span className="w-16">Type</span>
            <span className="flex-1">Event</span>
            <span className="w-20">Page</span>
            <span className="w-20">Feature</span>
            <span className="w-14 text-right">Duration</span>
            <span className="w-32 text-right">Time</span>
          </div>
          {events.map((e) => (
            <div key={e.id} className="flex items-center gap-2 px-3 py-1.5 rounded bg-white/[0.01] text-[10px] hover:bg-zinc-50 transition">
              <span className="w-12 text-zinc-600 font-mono">{e.id}</span>
              <span className={`w-16 px-1 py-0.5 rounded text-[8px] font-semibold uppercase text-center ${
                e.event_type === "page_view" ? "bg-emerald-500/15 text-emerald-300"
                : e.event_type === "api_call" ? "bg-pink-500/15 text-pink-300"
                : "bg-amber-500/15 text-amber-300"
              }`}>
                {e.event_type}
              </span>
              <span className="flex-1 text-zinc-700 font-mono truncate">{e.event_name}</span>
              <span className="w-20 text-zinc-500 truncate">{e.page}</span>
              <span className="w-20 text-zinc-500 truncate capitalize">{e.feature}</span>
              <span className="w-14 text-right text-zinc-500">
                {e.duration_ms > 0 ? fmtDuration(e.duration_ms) : "—"}
              </span>
              <span className="w-32 text-right text-zinc-600">
                {new Date(e.created_at * 1000).toLocaleString()}
              </span>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

/* ─── Utilities ──────────────────────────────────────── */

function fmtNum(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(n);
}

function fmtDuration(ms: number): string {
  if (ms < 1000) return `${Math.round(ms)}ms`;
  const sec = ms / 1000;
  if (sec < 60) return `${sec.toFixed(1)}s`;
  const min = Math.floor(sec / 60);
  const remSec = Math.round(sec % 60);
  if (min < 60) return `${min}m ${remSec}s`;
  const hrs = Math.floor(min / 60);
  const remMin = min % 60;
  return `${hrs}h ${remMin}m`;
}