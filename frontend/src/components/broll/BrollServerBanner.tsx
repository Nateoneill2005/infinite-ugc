/** Shows B-roll Node server connectivity — required for clip upload and batch render. */
import { useEffect, useState } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { checkBrollHealth } from "@/lib/brollApi";
import { Button } from "@/components/ui";

export function BrollServerBanner() {
  const [health, setHealth] = useState<{ ok: boolean; detail?: string } | null>(null);
  const [checking, setChecking] = useState(true);

  async function refresh() {
    setChecking(true);
    try {
      setHealth(await checkBrollHealth());
    } catch {
      setHealth({ ok: false, detail: "Could not reach API" });
    } finally {
      setChecking(false);
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  if (checking || health?.ok) return null;

  return (
    <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-[12px] text-amber-950">
      <AlertTriangle className="h-4 w-4 shrink-0" />
      <div className="flex-1 min-w-[200px]">
        <p className="font-medium">B-roll server offline</p>
        <p className="text-amber-800/90 mt-0.5">
          Start the Node server locally:{" "}
          <code className="rounded bg-amber-100/80 px-1 py-0.5 text-[11px]">
            .\scripts\start_broll_server.ps1
          </code>
          {health?.detail ? ` — ${health.detail}` : null}
        </p>
      </div>
      <Button size="sm" variant="ghost" onClick={refresh} disabled={checking}>
        <RefreshCw className="h-3.5 w-3.5 mr-1" /> Retry
      </Button>
    </div>
  );
}
