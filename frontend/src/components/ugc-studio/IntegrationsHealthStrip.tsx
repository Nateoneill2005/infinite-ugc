import { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { system } from "@/lib/api";

type Chip = {
  id: string;
  label: string;
  ok: boolean;
  hint?: string;
};

function chipsFromEnv(env: Record<string, boolean>): Chip[] {
  return [
    {
      id: "spotify",
      label: "Spotify",
      ok: Boolean(env.spotify_ready),
      hint: env.spotify ? "Credentials set" : "Not configured",
    },
    {
      id: "tiktok",
      label: "TikTok",
      ok: Boolean(env.tiktok_configured),
      hint: env.tiktok_scraper_enabled ? "Cookies + proxy" : "Scraper disabled",
    },
    {
      id: "gemini",
      label: "Gemini",
      ok: Boolean(env.gemini),
      hint: "Content analysis",
    },
    {
      id: "replicate",
      label: "Atlas",
      ok: Boolean(env.replicate),
      hint: "Seedance video",
    },
    {
      id: "ffmpeg",
      label: "FFmpeg",
      ok: Boolean(env.music_ffmpeg),
      hint: "Music mux",
    },
  ];
}

export function IntegrationsHealthStrip({ className }: { className?: string }) {
  const [chips, setChips] = useState<Chip[] | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    system
      .env()
      .then((env) => {
        if (!cancelled) {
          setChips(chipsFromEnv(env));
          setError(false);
        }
      })
      .catch(() => {
        if (!cancelled) setError(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (error) {
    return (
      <div
        className={cn(
          "flex items-center gap-1.5 text-[10px] text-amber-700",
          className,
        )}
      >
        <AlertCircle className="h-3 w-3 shrink-0" />
        <span>Integrations status unavailable</span>
      </div>
    );
  }

  if (!chips) {
    return (
      <div className={cn("flex items-center gap-1 text-[10px] text-zinc-400", className)}>
        <Loader2 className="h-3 w-3 animate-spin" />
        <span>Checking integrations…</span>
      </div>
    );
  }

  const allOk = chips.every((c) => c.ok);

  return (
    <div
      className={cn(
        "flex flex-wrap items-center gap-1.5",
        className,
      )}
      title="Server-side integration health (music, scrapers, video)"
    >
      <span className="text-[9px] uppercase tracking-wider text-zinc-400 font-semibold mr-0.5">
        Integrations
      </span>
      {chips.map((c) => (
        <span
          key={c.id}
          title={c.hint}
          className={cn(
            "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[9px] font-medium ring-1",
            c.ok
              ? "bg-emerald-50 text-emerald-800 ring-emerald-200"
              : "bg-amber-50 text-amber-800 ring-amber-200",
          )}
        >
          {c.ok ? (
            <CheckCircle2 className="h-2.5 w-2.5" />
          ) : (
            <AlertCircle className="h-2.5 w-2.5" />
          )}
          {c.label}
        </span>
      ))}
      {allOk && (
        <span className="text-[9px] text-emerald-600 hidden sm:inline">All ready</span>
      )}
    </div>
  );
}
