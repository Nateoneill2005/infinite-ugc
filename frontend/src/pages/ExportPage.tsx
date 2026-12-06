/** Export — bulk export creatives to platform-specific specs. */
import { useState, useEffect, useCallback } from "react";
import {
  Download, Check, AlertCircle, Clock, RefreshCw,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  exports, creatives, clients, apiMediaUrl,
  type ExportJob, type PlatformSpec, type AdCreative, type ClientWorkspace,
} from "@/lib/api";
import { Button, Card, SectionHeader, toast } from "@/components/ui";
import { trackProductEvent } from "@/hooks/useAnalytics";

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
    try {
      const [s, j, c, cl] = await Promise.all([
        exports.specs(), exports.list(), creatives.list(), clients.list(),
      ]);
      setSpecs(s);
      setJobs(j);
      setCreativeList(c);
      setClientList(cl);
    } catch {
      // Silent fail
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!jobs.some((j) => j.status === "pending" || j.status === "processing")) return;
    const t = window.setInterval(() => { void load(); }, 4000);
    return () => window.clearInterval(t);
  }, [jobs, load]);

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
    const exportStartedAt = Date.now();
    trackProductEvent("export_start", {
      feature: "ugc_studio",
      metadata: {
        creative_count: selectedCreatives.length,
        platform_count: selectedPlatforms.length,
        platforms: selectedPlatforms,
      },
    });
    try {
      await exports.bulk(selectedCreatives, selectedPlatforms);
      trackProductEvent("export_done", {
        feature: "ugc_studio",
        duration_ms: Date.now() - exportStartedAt,
        metadata: {
          creative_count: selectedCreatives.length,
          platform_count: selectedPlatforms.length,
        },
      });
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
      <BlurFade delay={0.05} inView>
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
          Ad Platform Export
        </h1>
        <p className="text-[13px] text-zinc-500 mt-1">
          Export creatives to Meta, TikTok, YouTube specs — single or bulk
        </p>
      </div>
      </BlurFade>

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
                ? "bg-zinc-100 ring-1 ring-zinc-400 text-zinc-700"
                : "bg-zinc-50 text-zinc-500 hover:bg-white/[0.05]"
            }`}
          >
            <div className="font-semibold text-[12px]">
              {PLATFORM_LABELS[key] || key}
            </div>
            <div>Max {spec.max_duration_s}s · {spec.max_file_mb}MB</div>
            <div className="flex gap-1 mt-1">
              {spec.formats.map((f) => (
                <span key={f} className="px-1 py-0.5 rounded bg-zinc-100 text-[9px]">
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
                    : "bg-zinc-50 hover:bg-zinc-100"
                }`}
              >
                <div className="text-[12px] font-medium text-zinc-800">{c.name}</div>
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
                className="flex items-center gap-3 p-2 rounded-lg bg-zinc-50 text-[11px]"
              >
                {statusIcon[job.status] || statusIcon.pending}
                <span className="font-medium text-zinc-800">
                  {PLATFORM_LABELS[job.platform] || job.platform}
                </span>
                <span className="text-zinc-500">{job.format}</span>
                <span className="text-zinc-500">{job.aspect_ratio}</span>
                {job.max_duration_s && (
                  <span className="text-zinc-600">≤{job.max_duration_s}s</span>
                )}
                {job.status === "error" && job.error && (
                  <span className="text-red-500 truncate max-w-[120px]" title={job.error}>
                    {job.error}
                  </span>
                )}
                {job.status === "ready" && job.output_path && (
                  <a
                    href={apiMediaUrl(`/export/jobs/${job.id}/file`)}
                    className="inline-flex items-center gap-1 text-emerald-600 hover:underline"
                    download
                  >
                    <Download className="h-3 w-3" />
                    Download
                  </a>
                )}
                <span className="ml-auto text-zinc-600 capitalize">{job.status}</span>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}