/** Export — bulk export creatives to platform-specific specs. */
import { useState, useEffect, useCallback } from "react";
import {
  Download, Check, AlertCircle, Clock, RefreshCw,
} from "lucide-react";
import {
  exports, creatives, clients,
  type ExportJob, type PlatformSpec, type AdCreative, type ClientWorkspace,
} from "@/lib/api";
import { Button, Card, SectionHeader, toast } from "@/components/ui";

const PLATFORM_LABELS: Record<string, string> = {
  meta: "Meta (FB/IG)", tiktok: "TikTok", youtube_shorts: "YT Shorts",
  youtube: "YouTube", instagram_story: "IG Story",
  instagram_feed: "IG Feed", twitter: "X / Twitter", linkedin: "LinkedIn",
};

export default function ExportPage() {
  const [specs, setSpecs] = useState<Record<string, PlatformSpec>>({});
  const [jobs, setJobs] = useState<ExportJob[]>([]);
  const [creativeList, setCreativeList] = useState<AdCreative[]>([]);
  const [clientList, setClientList] = useState<ClientWorkspace[]>([]);
  const [selectedCreatives, setSelectedCreatives] = useState<number[]>([]);
  const [selectedPlatforms, setSelectedPlatforms] = useState<string[]>(["meta", "tiktok"]);
  const [exporting, setExporting] = useState(false);

  const load = useCallback(async () => {
    const [s, j, c, cl] = await Promise.all([
      exports.specs(), exports.list(), creatives.list(), clients.list(),
    ]);
    setSpecs(s);
    setJobs(j);
    setCreativeList(c);
    setClientList(cl);
  }, []);

  useEffect(() => { load(); }, [load]);

  function toggleCreative(id: number) {
    setSelectedCreatives((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
  }

  function togglePlatform(p: string) {
    setSelectedPlatforms((prev) =>
      prev.includes(p) ? prev.filter((x) => x !== p) : [...prev, p],
    );
  }

  async function handleBulkExport() {
    if (!selectedCreatives.length || !selectedPlatforms.length) return;
    setExporting(true);
    try {
      await exports.bulk(selectedCreatives, selectedPlatforms);
      toast({
        title: `${selectedCreatives.length * selectedPlatforms.length} exports queued`,
        tone: "emerald",
      });
      setSelectedCreatives([]);
      load();
    } catch {
      toast({ title: "Export failed", tone: "amber" });
    } finally {
      setExporting(false);
    }
  }

  const statusIcon: Record<string, React.ReactNode> = {
    pending: <Clock className="h-3.5 w-3.5 text-zinc-500" />,
    ready: <Check className="h-3.5 w-3.5 text-emerald-400" />,
    processing: <RefreshCw className="h-3.5 w-3.5 text-blue-400 animate-spin" />,
    error: <AlertCircle className="h-3.5 w-3.5 text-red-400" />,
  };

  return (
    <div className="px-6 py-6 max-w-[1200px] mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">
          Ad Platform Export
        </h1>
        <p className="text-[13px] text-zinc-500 mt-1">
          Export creatives to Meta, TikTok, YouTube specs — single or bulk
        </p>
      </div>

      {/* Platform specs */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
        {Object.entries(specs).map(([key, spec]) => (
          <div
            key={key}
            role="button"
            tabIndex={0}
            onClick={() => togglePlatform(key)}
            onKeyDown={(e) => e.key === "Enter" && togglePlatform(key)}
            className={`p-3 rounded-lg cursor-pointer transition text-[11px] ${
              selectedPlatforms.includes(key)
                ? "bg-violet-500/15 ring-1 ring-violet-500/40 text-violet-300"
                : "bg-white/[0.03] text-zinc-500 hover:bg-white/[0.05]"
            }`}
          >
            <div className="font-semibold text-[12px]">
              {PLATFORM_LABELS[key] || key}
            </div>
            <div>Max {spec.max_duration_s}s · {spec.max_file_mb}MB</div>
            <div className="flex gap-1 mt-1">
              {spec.formats.map((f) => (
                <span key={f} className="px-1 py-0.5 rounded bg-white/[0.06] text-[9px]">
                  {f}
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>

      {/* Creative picker */}
      <Card className="p-4 space-y-3">
        <SectionHeader
          title="Select Creatives"
          description="Pick creatives to export in bulk"
        />
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2">
          {creativeList.map((c) => {
            const client = clientList.find((cl) => cl.id === c.client_id);
            return (
              <div
                key={c.id}
                role="button"
                tabIndex={0}
                onClick={() => toggleCreative(c.id)}
                onKeyDown={(e) => e.key === "Enter" && toggleCreative(c.id)}
                className={`p-3 rounded-lg cursor-pointer transition ${
                  selectedCreatives.includes(c.id)
                    ? "bg-emerald-500/15 ring-1 ring-emerald-500/40"
                    : "bg-white/[0.02] hover:bg-white/[0.04]"
                }`}
              >
                <div className="text-[12px] font-medium text-zinc-200">{c.name}</div>
                <div className="text-[10px] text-zinc-500">
                  {c.platform} · {c.format} · {c.status}
                  {client && ` · ${client.name}`}
                </div>
              </div>
            );
          })}
        </div>
        {selectedCreatives.length > 0 && selectedPlatforms.length > 0 && (
          <Button onClick={handleBulkExport} disabled={exporting}>
            <Download className="h-3.5 w-3.5 mr-1" />
            {exporting
              ? "Exporting..."
              : `Export ${selectedCreatives.length} × ${selectedPlatforms.length} platforms`}
          </Button>
        )}
      </Card>

      {/* Export history */}
      {jobs.length > 0 && (
        <Card className="p-4 space-y-2">
          <SectionHeader title="Export History" description={`${jobs.length} jobs`} />
          <div className="space-y-1">
            {jobs.map((job) => (
              <div
                key={job.id}
                className="flex items-center gap-3 p-2 rounded-lg bg-white/[0.02] text-[11px]"
              >
                {statusIcon[job.status] || statusIcon.pending}
                <span className="font-medium text-zinc-200">
                  {PLATFORM_LABELS[job.platform] || job.platform}
                </span>
                <span className="text-zinc-500">{job.format}</span>
                <span className="text-zinc-500">{job.aspect_ratio}</span>
                {job.max_duration_s && (
                  <span className="text-zinc-600">≤{job.max_duration_s}s</span>
                )}
                <span className="ml-auto text-zinc-600">
                  {new Date(job.created_at * 1000).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
