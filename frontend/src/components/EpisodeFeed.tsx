/** TikTok-style vertical scroll feed for episodes.
 * Autoplays the visible video, pauses others. Snap-scrolling.
 */
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Heart,
  MessageCircle,
  Share2,
  Bookmark,
  Play,
  Pause,
  VolumeX,
  Volume2,
  Sparkles,
} from "lucide-react";
import { episodes as api, type Episode } from "@/lib/api";
import { cn } from "@/lib/cn";

interface Props {
  eps: Episode[];
  onClose?: () => void;
}

export function EpisodeFeed({ eps, onClose }: Props) {
  const navigate = useNavigate();
  const containerRef = useRef<HTMLDivElement>(null);
  const [activeIdx, setActiveIdx] = useState(0);
  const [muted, setMuted] = useState(true);

  // Filter to only episodes with output
  const playable = eps.filter((e) => e.status === "done" && e.output_path);

  // Track which item is in view
  useEffect(() => {
    if (!containerRef.current) return;
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting && entry.intersectionRatio > 0.5) {
            const idx = Number(
              (entry.target as HTMLElement).dataset.idx ?? "0",
            );
            setActiveIdx(idx);
          }
        });
      },
      { threshold: [0.5, 0.75] },
    );
    const items = containerRef.current.querySelectorAll("[data-idx]");
    items.forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, [playable.length]);

  return (
    <div className="fixed inset-0 z-40 bg-black flex items-center justify-center">
      {/* Close */}
      {onClose && (
        <button
          onClick={onClose}
          className="absolute top-4 right-4 z-50 px-3 py-1.5 rounded-lg bg-zinc-200 hover:bg-white/[0.12] text-zinc-800 text-[12px] backdrop-blur-md transition"
        >
          ✕ Close feed
        </button>
      )}

      {/* Mute toggle */}
      <button
        onClick={() => setMuted((m) => !m)}
        className="absolute top-4 left-4 z-50 p-2 rounded-full bg-zinc-200 hover:bg-white/[0.12] text-zinc-900 backdrop-blur-md transition"
      >
        {muted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
      </button>

      {/* Item counter */}
      <div className="absolute top-4 left-1/2 -translate-x-1/2 z-50 px-3 py-1 rounded-full bg-zinc-100 backdrop-blur-md text-[11px] text-zinc-700 tnum">
        {activeIdx + 1} / {playable.length}
      </div>

      {playable.length === 0 ? (
        <div className="text-center text-zinc-500 text-[13px]">
          <Sparkles className="h-8 w-8 mx-auto mb-3 text-zinc-700" />
          No completed episodes yet
        </div>
      ) : (
        <div
          ref={containerRef}
          className="h-full w-full overflow-y-auto snap-y snap-mandatory scroll-smooth no-scrollbar"
        >
          {playable.map((ep, i) => (
            <FeedItem
              key={ep.id}
              ep={ep}
              idx={i}
              active={i === activeIdx}
              muted={muted}
              onOpen={() => navigate(`/episodes/${ep.id}`)}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function FeedItem({
  ep,
  idx,
  active,
  muted,
  onOpen,
}: {
  ep: Episode;
  idx: number;
  active: boolean;
  muted: boolean;
  onOpen: () => void;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    if (active) {
      v.currentTime = 0;
      v.play().then(() => setPlaying(true)).catch(() => setPlaying(false));
    } else {
      v.pause();
      setPlaying(false);
    }
  }, [active]);

  function togglePlay() {
    const v = videoRef.current;
    if (!v) return;
    if (playing) {
      v.pause();
      setPlaying(false);
    } else {
      v.play().then(() => setPlaying(true));
    }
  }

  return (
    <div
      data-idx={idx}
      className="relative h-full w-full snap-start snap-always flex items-center justify-center"
    >
      {/* Vertical 9:16 phone-frame video */}
      <div className="relative h-[min(100vh,_900px)] aspect-[9/16] bg-white rounded-xl overflow-hidden ring-1 ring-zinc-200 shadow-2xl">
        <video
          ref={videoRef}
          src={api.outputUrl(ep.id)}
          loop
          muted={muted}
          playsInline
          onClick={togglePlay}
          className="h-full w-full object-cover cursor-pointer"
        />

        {/* Play/pause overlay when paused */}
        {!playing && (
          <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
            <div className="p-5 rounded-full bg-black/40 backdrop-blur-md ring-1 ring-white/10">
              <Play className="h-7 w-7 text-white" fill="currentColor" />
            </div>
          </div>
        )}

        {/* Bottom info gradient */}
        <div className="absolute bottom-0 left-0 right-0 p-4 bg-gradient-to-t from-black/80 via-black/40 to-transparent">
          <button
            onClick={onOpen}
            className="text-left text-white hover:underline"
          >
            <div className="text-[15px] font-semibold leading-tight line-clamp-2">
              {ep.title}
            </div>
          </button>
          <div className="flex items-center gap-2 mt-2 text-[11px] text-zinc-700">
            <span className="tnum">
              {new Date(ep.created_at * 1000).toLocaleDateString()}
            </span>
            {typeof ep.config?.template_id === "string" && (
              <>
                <span>·</span>
                <span className="capitalize">
                  {ep.config.template_id.replace(/_/g, " ")}
                </span>
              </>
            )}
          </div>
        </div>

        {/* Right rail — TikTok-style action buttons */}
        <div className="absolute right-2 bottom-24 flex flex-col items-center gap-4">
          <ActionBtn icon={<Heart className="h-5 w-5" />} label="" />
          <ActionBtn icon={<MessageCircle className="h-5 w-5" />} label="" />
          <ActionBtn icon={<Bookmark className="h-5 w-5" />} label="" />
          <ActionBtn icon={<Share2 className="h-5 w-5" />} label="" />
          <button
            onClick={togglePlay}
            className="p-3 rounded-full bg-white/10 hover:bg-white/20 text-white transition"
          >
            {playing ? (
              <Pause className="h-4 w-4" />
            ) : (
              <Play className="h-4 w-4" fill="currentColor" />
            )}
          </button>
        </div>
      </div>
    </div>
  );
}

function ActionBtn({ icon, label }: { icon: React.ReactNode; label: string }) {
  return (
    <button
      className={cn(
        "flex flex-col items-center gap-1 text-white/90 hover:text-white transition group",
      )}
    >
      <div className="p-3 rounded-full bg-white/10 group-hover:bg-white/20 transition group-active:scale-90">
        {icon}
      </div>
      {label && <span className="text-[10px] tnum">{label}</span>}
    </button>
  );
}
