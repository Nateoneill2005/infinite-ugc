/** Global maintenance + announcement banner from /api/platform/status */
import { useEffect, useState } from "react";
import { AlertTriangle, Info } from "lucide-react";
import { platform, type PlatformAnnouncement } from "@/lib/api";

export function PlatformStatusBanner() {
  const [maintenance, setMaintenance] = useState<{ enabled: boolean; message: string } | null>(null);
  const [announcements, setAnnouncements] = useState<PlatformAnnouncement[]>([]);

  useEffect(() => {
    platform.status().then((s) => {
      setMaintenance(s.maintenance);
      setAnnouncements(s.announcements || []);
    }).catch(() => {});
  }, []);

  if (!maintenance?.enabled && announcements.length === 0) return null;

  return (
    <div className="shrink-0 border-b border-zinc-200">
      {maintenance?.enabled && (
        <div className="flex items-center gap-2 px-4 py-2 bg-amber-500/15 text-amber-900 text-[12px]">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{maintenance.message || "Platform maintenance in progress."}</span>
        </div>
      )}
      {announcements.map((a) => (
        <div
          key={a.id}
          className="flex items-center gap-2 px-4 py-2 bg-blue-500/10 text-blue-900 text-[12px] border-t border-zinc-100"
        >
          <Info className="h-4 w-4 shrink-0" />
          <span>
            {a.title ? <strong className="font-medium">{a.title}: </strong> : null}
            {a.message}
          </span>
        </div>
      ))}
    </div>
  );
}
