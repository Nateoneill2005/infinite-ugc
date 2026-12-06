/** Video card with hover-play preview — Higgsfield/Runway style. */
import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Play, Clock } from "lucide-react";
import { episodes as api, type Episode } from "@/lib/api";
import { StatusPill } from "./ui";

export function VideoCard({ ep }: { ep: Episode }) {
  const vidRef = useRef<HTMLVideoElement>(null);
  const [hover, setHover] = useState(false);
  const [outputMissing, setOutputMissing] = useState(false);
  const hasOutput = ep.status === "done" && ep.output_path && !outputMissing;

  return (
    <Link
      to={`/episodes/${ep.id}`}
      onMouseEnter={() => {
        setHover(true);
        if (hasOutput) vidRef.current?.play().catch(() => {});
      }}
      onMouseLeave={() => {
        setHover(false);
        if (hasOutput) {
          vidRef.current?.pause();
          if (vidRef.current) vidRef.current.currentTime = 0;
        }
      }}
      className="group relative block aspect-[9/16] rounded-xl overflow-hidden ring-1 ring-zinc-200 hover:ring-zinc-300 transition-all bg-ink-900"
    >
      {hasOutput ? (
        <video
          ref={vidRef}
          src={ep.playback_url || api.outputUrl(ep.id)}
          muted
          loop
          playsInline
          preload="metadata"
          className="absolute inset-0 w-full h-full object-cover"
          onError={() => setOutputMissing(true)}
        />
      ) : outputMissing ? (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-1 bg-gradient-to-br from-ink-800 to-ink-900 px-3 text-center">
          <Clock className="h-6 w-6 text-amber-600/80" />
          <span className="text-[10px] text-amber-200/90 leading-snug">
            Video file missing on server — open episode to re-render
          </span>
        </div>
      ) : (
        <div className="absolute inset-0 flex items-center justify-center bg-gradient-to-br from-ink-800 to-ink-900">
          <Clock className="h-6 w-6 text-zinc-700" />
        </div>
      )}

      {/* Gradient overlay */}
      <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/0 to-black/40" />

      {/* Top: status */}
      <div className="absolute top-2 left-2 right-2 flex items-center justify-between">
        <StatusPill status={ep.status} />
        <span className="text-[10px] text-zinc-400 font-mono bg-black/40 backdrop-blur-sm px-1.5 py-0.5 rounded">
          #{ep.id}
        </span>
      </div>

      {/* Play overlay */}
      {hasOutput && (
        <div
          className={`absolute inset-0 flex items-center justify-center transition-opacity ${
            hover ? "opacity-0" : "opacity-100"
          }`}
        >
          <div className="w-10 h-10 rounded-full bg-white/10 backdrop-blur-md ring-1 ring-white/20 flex items-center justify-center">
            <Play className="h-4 w-4 text-white fill-white ml-0.5" />
          </div>
        </div>
      )}

      {/* Bottom: title */}
      <div className="absolute bottom-0 left-0 right-0 p-3">
        <div className="text-[12.5px] font-medium text-white truncate">
          {ep.title}
        </div>
        <div className="text-[10.5px] text-zinc-400 mt-0.5">
          {timeAgo(ep.created_at)}
        </div>
      </div>
    </Link>
  );
}

function timeAgo(ts: number): string {
  const s = Math.floor(Date.now() / 1000 - ts);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}
