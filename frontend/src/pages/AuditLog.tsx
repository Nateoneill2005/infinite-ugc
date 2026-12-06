/** Audit Log — enterprise activity trail showing who did what, when. */
import { useState, useEffect, useCallback } from "react";
import { Shield, Clock, User, ArrowRight } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import { auditLogs, type AuditLog } from "@/lib/api";
import { Card, SectionHeader, Skeleton, EmptyState } from "@/components/ui";

const ACTION_COLORS: Record<string, string> = {
  create: "bg-emerald-500/20 text-emerald-300",
  delete: "bg-rose-500/20 text-rose-300",
  update: "bg-blue-500/20 text-blue-300",
  login: "bg-zinc-100 text-zinc-700",
};

export default function AuditLogPage() {
  const [logs, setLogs] = useState<AuditLog[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await auditLogs.list(200);
      setLogs(data);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load audit logs");
      setLogs([]);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  return (
    <div className="px-6 py-6 max-w-[1000px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Audit Log
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Activity trail — every significant action is recorded
          </p>
        </div>
      </BlurFade>

      {error && (
        <div className="rounded-lg bg-rose-500/10 border border-rose-500/20 px-4 py-3 text-[13px] text-rose-300">
          {error}
        </div>
      )}

      {logs === null ? (
        <div className="space-y-2">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="h-14 rounded-xl" />
          ))}
        </div>
      ) : logs.length === 0 ? (
        <Card className="p-0">
          <EmptyState
            icon={<Shield className="h-6 w-6" />}
            title="No activity yet"
            description="Actions like creating brands, deleting creatives, and login events will appear here."
          />
        </Card>
      ) : (
        <Card className="divide-y divide-zinc-100">
          {logs.map((log) => (
            <div key={log.id} className="flex items-center gap-4 px-4 py-3">
              <div className="flex-shrink-0">
                <div className={`px-2 py-0.5 rounded text-[10px] font-semibold uppercase ${ACTION_COLORS[log.action] || "bg-zinc-500/20 text-zinc-400"}`}>
                  {log.action}
                </div>
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 text-[12px] text-zinc-800">
                  <span className="font-medium">{log.resource_type}</span>
                  {log.resource_id && (
                    <>
                      <ArrowRight className="h-3 w-3 text-zinc-600" />
                      <span className="text-zinc-400">#{log.resource_id}</span>
                    </>
                  )}
                  {log.metadata && Object.keys(log.metadata).length > 0 && (
                    <span className="text-zinc-500 truncate">
                      {Object.entries(log.metadata).map(([k, v]) => `${k}: ${v}`).join(", ")}
                    </span>
                  )}
                </div>
              </div>
              <div className="flex items-center gap-3 text-[11px] text-zinc-500 flex-shrink-0">
                {log.ip && (
                  <span className="flex items-center gap-1">
                    <User className="h-3 w-3" />
                    {log.ip}
                  </span>
                )}
                <span className="flex items-center gap-1">
                  <Clock className="h-3 w-3" />
                  {new Date(log.created_at * 1000).toLocaleString()}
                </span>
              </div>
            </div>
          ))}
        </Card>
      )}
    </div>
  );
}
