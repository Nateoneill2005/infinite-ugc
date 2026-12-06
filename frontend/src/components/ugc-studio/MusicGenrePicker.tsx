import { useEffect, useState } from "react";
import { AlertCircle, ExternalLink, Loader2, Music2, Sparkles } from "lucide-react";
import { cn } from "@/lib/utils";
import {
  musicApi,
  type MusicSuggestResponse,
  type TikTokSoundItem,
} from "@/lib/api";
import { toast } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import type { MusicSelection, MusicVibeHints } from "./types";

function toSelection(
  res: MusicSuggestResponse,
  autoVolume: boolean,
  manualVolume: number,
  youtubeUrl?: string,
): MusicSelection {
  const vol =
    autoVolume && res.recommended_volume != null
      ? res.recommended_volume
      : manualVolume / 100;
  return {
    genres: res.genres,
    track_id: res.track.id,
    title: res.track.title,
    artist: res.track.artist,
    segment_start_s: res.segment.start_s,
    segment_end_s: res.segment.end_s,
    segment_duration_s: res.segment.duration_s,
    segment_label: res.segment.label,
    segment_reason: res.segment_reason || res.segment.reason || res.segment.label,
    source: res.source,
    source_label: res.source_label,
    local_file: res.track.local_file,
    preview_url: res.track.preview_url,
    spotify_id: res.track.spotify_id,
    popularity: res.track.popularity,
    vibe_match_score: res.vibe_match_score,
    mux_note: res.mux_note,
    preview_limited: res.preview_limited,
    full_track_resolved: res.full_track_resolved,
    full_track_path: res.full_track_path,
    youtube_url:
      youtubeUrl?.trim() ||
      res.full_track_download?.youtube_url ||
      undefined,
    auto_volume: autoVolume,
    music_volume: autoVolume ? undefined : vol,
    recommended_volume: res.recommended_volume ?? vol,
    volume_reason: res.volume_reason,
    has_speech: res.has_speech,
    measured_lufs: res.measured_lufs,
  };
}

function inferPace(durationS: number): string {
  if (durationS <= 20) return "fast";
  if (durationS >= 45) return "slow";
  return "medium";
}

export function MusicGenrePicker({
  durationS = 30,
  selection,
  onSelect,
  vibeHints,
  videoPath,
}: {
  durationS?: number;
  selection: MusicSelection | null;
  onSelect: (sel: MusicSelection | null) => void;
  vibeHints?: MusicVibeHints;
  /** Server-relative path under data/output or data/uploads for auto volume */
  videoPath?: string | null;
}) {
  const [genres, setGenres] = useState<{ id: string; label: string }[]>([]);
  const [spotifyOn, setSpotifyOn] = useState(false);
  const [spotifyReady, setSpotifyReady] = useState(false);
  const [spotifyHint, setSpotifyHint] = useState<string | null>(null);
  const [demoFallback, setDemoFallback] = useState(false);
  const [picked, setPicked] = useState<string[]>(selection?.genres ?? []);
  const [loading, setLoading] = useState(false);
  const [suggesting, setSuggesting] = useState(false);
  const [lastResult, setLastResult] = useState<MusicSuggestResponse | null>(null);
  const [configError, setConfigError] = useState<string | null>(null);
  const [autoVolume, setAutoVolume] = useState(selection?.auto_volume !== false);
  const [manualVolume, setManualVolume] = useState(
    Math.round((selection?.music_volume ?? 0.2) * 100),
  );
  const [youtubeUrl, setYoutubeUrl] = useState(selection?.youtube_url ?? "");
  const [resolvingFull, setResolvingFull] = useState(false);

  const [youtubeFullOn, setYoutubeFullOn] = useState(true);
  const [tiktokOn, setTiktokOn] = useState(false);
  const [tiktokTrending, setTiktokTrending] = useState<TikTokSoundItem[]>([]);
  const [tiktokLoading, setTiktokLoading] = useState(false);
  const [tiktokPickingUrl, setTiktokPickingUrl] = useState<string | null>(null);
  const [tiktokUrl, setTiktokUrl] = useState("");

  useEffect(() => {
    setLoading(true);
    musicApi
      .genres()
      .then((r) => {
        setGenres(r.genres);
        setSpotifyOn(r.spotify_configured);
        setSpotifyReady(Boolean(r.spotify_ready));
        setSpotifyHint(r.spotify_status?.hint || r.spotify_status?.error || null);
        setDemoFallback(Boolean(r.demo_fallback_available));
        setYoutubeFullOn(r.youtube_full_enabled !== false);
        setTiktokOn(Boolean(r.tiktok_configured));
      })
      .catch(() => setGenres([]))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!tiktokOn) return;
    setTiktokLoading(true);
    musicApi
      .tiktokTrending(8)
      .then((r) => {
        const items = r.items?.length ? r.items : r.library ?? [];
        setTiktokTrending(items);
      })
      .catch(() => setTiktokTrending([]))
      .finally(() => setTiktokLoading(false));
  }, [tiktokOn]);

  function tiktokSelectionFromApi(
    res: { music_selection?: Record<string, unknown>; title?: string; artist?: string },
  ): MusicSelection {
    const raw = res.music_selection ?? {};
    const seg = (raw.segment as Record<string, unknown>) || {};
    return {
      genres: (raw.genres as string[]) ?? ["tiktok"],
      track_id: String(raw.track_id ?? "tiktok"),
      title: String(raw.title ?? res.title ?? "TikTok sound"),
      artist: String(raw.artist ?? res.artist ?? "Unknown artist"),
      segment_start_s: Number(raw.segment_start_s ?? seg.start_s ?? 0),
      segment_end_s: Number(raw.segment_end_s ?? seg.end_s ?? durationS),
      segment_duration_s: Number(raw.segment_duration_s ?? seg.duration_s ?? durationS),
      segment_label: String(raw.segment_label ?? seg.label ?? "TikTok sound"),
      segment_reason: String(raw.segment_reason ?? seg.reason ?? ""),
      source: "tiktok",
      source_label: String(raw.source_label ?? "TikTok viral sound"),
      local_file: (raw.local_file as string) ?? undefined,
      preview_limited: false,
      mux_note: String(raw.mux_note ?? ""),
      auto_volume: raw.auto_volume !== false,
      tiktok_video_id: String(raw.tiktok_video_id ?? ""),
      tiktok_music_id: String(raw.tiktok_music_id ?? ""),
      tiktok_url: String(raw.tiktok_url ?? ""),
    };
  }

  async function handlePickTikTok(item: TikTokSoundItem) {
    if (!item.url) return;
    setTiktokPickingUrl(item.url);
    try {
      const res = await musicApi.tiktokFromUrl(item.url, {
        duration_s: durationS,
        feed_hint: { ...item } as Record<string, unknown>,
      });
      if (!res.ok) throw new Error(res.error || "TikTok download failed");
      const sel = tiktokSelectionFromApi(res);
      onSelect(sel);
      toast({
        title: sel.title,
        description: `${sel.artist} · TikTok sound`,
        tone: "emerald",
      });
    } catch (e) {
      toast({ title: "TikTok sound failed", description: String(e), tone: "rose" });
    } finally {
      setTiktokPickingUrl(null);
    }
  }

  async function handleTikTokUrlImport() {
    const url = tiktokUrl.trim();
    if (!url.includes("tiktok.com")) {
      toast({ title: "Paste a TikTok video URL", tone: "amber" });
      return;
    }
    await handlePickTikTok({ url, title: "TikTok", artist: "" });
  }

  useEffect(() => {
    if (selection?.youtube_url) setYoutubeUrl(selection.youtube_url);
  }, [selection?.track_id, selection?.youtube_url]);

  useEffect(() => {
    if (!selection) return;
    const vol =
      autoVolume && selection.recommended_volume != null
        ? selection.recommended_volume
        : manualVolume / 100;
    const nextVol = autoVolume ? undefined : vol;
    if (
      selection.auto_volume === autoVolume &&
      selection.music_volume === nextVol
    ) {
      return;
    }
    onSelect({
      ...selection,
      auto_volume: autoVolume,
      music_volume: nextVol,
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- sync volume knobs into persisted selection
  }, [autoVolume, manualVolume]);

  function toggleGenre(id: string) {
    setPicked((prev) =>
      prev.includes(id) ? prev.filter((g) => g !== id) : [...prev, id],
    );
  }

  async function handleSuggest() {
    if (!picked.length) {
      toast({ title: "Pick at least one genre", tone: "amber" });
      return;
    }
    setSuggesting(true);
    setConfigError(null);
    try {
      const res = await musicApi.suggest(picked, {
        duration_s: durationS,
        mood: vibeHints?.mood,
        energy: vibeHints?.energy,
        pace: vibeHints?.pace || inferPace(durationS),
        hook_text: vibeHints?.hook_text,
        visual_vibe: vibeHints?.visual_vibe,
        video_path: autoVolume && videoPath ? videoPath : undefined,
        auto_volume: autoVolume,
        youtube_url: youtubeUrl.trim() || undefined,
      });
      setLastResult(res);
      let sel = toSelection(res, autoVolume, manualVolume, youtubeUrl);

      if (
        res.preview_limited &&
        !res.full_track_resolved &&
        res.youtube_full_enabled !== false &&
        sel.title
      ) {
        try {
          const full = await musicApi.resolveFull({
            artist: sel.artist,
            title: sel.title,
            spotify_id: sel.spotify_id,
            youtube_url: youtubeUrl.trim() || undefined,
            expected_duration_s: res.track.duration_s,
          });
          if (full.ok) {
            const yt = full.youtube_url || res.full_track_download?.youtube_url;
            if (yt) setYoutubeUrl(yt);
            sel = {
              ...sel,
              full_track_resolved: true,
              full_track_path: full.full_track_path ?? sel.full_track_path,
              youtube_url: yt || sel.youtube_url,
              preview_limited: false,
              mux_note:
                "Full track resolved via YouTube. You must have sync rights for commercial UGC.",
            };
          }
        } catch {
          /* keep preview-limited selection */
        }
      } else if (res.full_track_resolved) {
        const yt =
          res.full_track_download?.youtube_url ||
          (typeof res.full_track_download === "object"
            ? (res.full_track_download as { youtube_url?: string }).youtube_url
            : undefined);
        if (yt) setYoutubeUrl(yt);
      }

      onSelect(sel);
      toast({
        title: sel.title,
        description: sel.full_track_resolved
          ? `${sel.segment_label || "Segment"} · full song ready`
          : `${res.segment_reason || res.segment.label} · ${res.source_label || res.source}`,
        tone: sel.full_track_resolved ? "emerald" : res.preview_limited ? "amber" : "emerald",
      });
    } catch (e) {
      const msg = String(e);
      if (msg.includes("Spotify API blocked") || msg.includes("Premium required")) {
        setConfigError(
          "Spotify Premium must be on the same email as your Spotify Developer app. iTunes preview fallback may still work.",
        );
      } else if (msg.includes("Spotify credentials") || msg.includes("503")) {
        setConfigError(
          "Set SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET for real trending music.",
        );
      }
      toast({ title: "Music suggest failed", description: msg, tone: "rose" });
    } finally {
      setSuggesting(false);
    }
  }

  async function handleResolveFull() {
    if (!selection?.title && !youtubeUrl.trim()) {
      toast({ title: "Pick a track or paste a YouTube URL", tone: "amber" });
      return;
    }
    setResolvingFull(true);
    try {
      const res = await musicApi.resolveFull({
        artist: selection?.artist,
        title: selection?.title,
        spotify_id: selection?.spotify_id,
        youtube_url: youtubeUrl.trim() || undefined,
      });
      if (!res.ok) {
        throw new Error(res.error || "Full track download failed");
      }
      const updated: MusicSelection = {
        ...selection!,
        full_track_resolved: true,
        full_track_path: res.full_track_path ?? selection?.full_track_path,
        youtube_url: res.youtube_url || youtubeUrl.trim() || selection?.youtube_url,
        preview_limited: false,
        mux_note:
          res.video_title
            ? `Full track: ${res.video_title}. You must have sync rights for commercial UGC.`
            : "Full track resolved via YouTube. You must have sync rights for commercial UGC.",
      };
      if (updated.youtube_url) setYoutubeUrl(updated.youtube_url);
      onSelect(updated);
      toast({ title: "Full track ready", description: "Episode mix will use full song segment", tone: "emerald" });
    } catch (e) {
      toast({ title: "Full track failed", description: String(e), tone: "rose" });
    } finally {
      setResolvingFull(false);
    }
  }

  const previewUrl =
    selection?.preview_url || lastResult?.track.preview_url || null;
  const externalUrl = lastResult?.track.external_url;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold flex items-center gap-1.5">
          <Music2 className="h-3.5 w-3.5" />
          Background music
        </h3>
        {spotifyOn && spotifyReady ? (
          <span className="text-[9px] text-emerald-700 bg-emerald-50 px-1.5 py-0.5 rounded ring-1 ring-emerald-200">
            Trending on Spotify
          </span>
        ) : spotifyOn ? (
          <span className="text-[9px] text-amber-700 bg-amber-50 px-1.5 py-0.5 rounded ring-1 ring-amber-200">
            Spotify blocked — iTunes fallback
          </span>
        ) : demoFallback ? (
          <span className="text-[9px] text-amber-700 bg-amber-50 px-1.5 py-0.5 rounded ring-1 ring-amber-200">
            Demo fallback only
          </span>
        ) : (
          <span className="text-[9px] text-rose-700 bg-rose-50 px-1.5 py-0.5 rounded ring-1 ring-rose-200">
            Spotify keys required
          </span>
        )}
      </div>

      {spotifyOn && !spotifyReady && spotifyHint && (
        <div className="flex gap-2 rounded-lg bg-amber-50 ring-1 ring-amber-200 p-2.5 text-[10px] text-amber-900">
          <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <p>{spotifyHint}</p>
            <p>
              House/electronic picks use iTunes 30s previews until Spotify unlocks. Optional{" "}
              <code className="text-[9px]">SPOTIFY_REFRESH_TOKEN</code> does not bypass the
              app-owner Premium requirement.
            </p>
            <a
              href="https://developer.spotify.com/documentation/web-api/concepts/quota-modes"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-[#1e40af] hover:underline font-medium"
            >
              Spotify Extended Quota docs
              <ExternalLink className="h-3 w-3" />
            </a>
          </div>
        </div>
      )}

      {!spotifyOn && !demoFallback && (
        <div className="flex gap-2 rounded-lg bg-rose-50 ring-1 ring-rose-200 p-2.5 text-[10px] text-rose-800">
          <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
          <p>
            Add <code className="text-[9px]">SPOTIFY_CLIENT_ID</code> and{" "}
            <code className="text-[9px]">SPOTIFY_CLIENT_SECRET</code> to suggest real
            viral tracks. Curated library is not used unless{" "}
            <code className="text-[9px]">MUSIC_ALLOW_DEMO_FALLBACK=1</code>.
          </p>
        </div>
      )}

      <div className="rounded-lg bg-violet-50 ring-1 ring-violet-200 p-2.5 text-[10px] text-violet-900 space-y-1">
        <p className="font-medium flex items-center gap-2">
          Full songs (not 30s previews)
          {youtubeFullOn ? (
            <span className="text-[9px] font-normal text-emerald-800 bg-emerald-50 px-1.5 py-0.5 rounded ring-1 ring-emerald-200">
              YouTube full track on
            </span>
          ) : (
            <span className="text-[9px] font-normal text-amber-800 bg-amber-50 px-1.5 py-0.5 rounded ring-1 ring-amber-200">
              YouTube disabled on server
            </span>
          )}
        </p>
        <p>
          Spotify only licenses ~30s previews. We identify the track on Spotify, then download
          the full audio from YouTube (yt-dlp) and trim your best segment for the video.
        </p>
        <p className="text-violet-800">
          You are responsible for sync rights on paid UGC. For production ads, use a licensed
          library (Epidemic, Artlist) or tracks you own.
        </p>
        <p className="text-violet-700">
          If auto-download fails (YouTube bot check), paste a direct YouTube link or set{" "}
          <code className="text-[9px]">MUSIC_YOUTUBE_COOKIES_FILE</code> on Railway.
        </p>
      </div>

      {configError && (
        <p className="text-[10px] text-rose-600">{configError}</p>
      )}

      {tiktokOn && (
        <div className="rounded-lg bg-pink-50 ring-1 ring-pink-200 p-3 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[11px] font-semibold text-pink-900">TikTok viral sounds</p>
            <span className="text-[9px] text-pink-700 bg-pink-100 px-1.5 py-0.5 rounded ring-1 ring-pink-200">
              Real trending audio
            </span>
          </div>
          <p className="text-[10px] text-pink-800 leading-snug">
            Picks show <strong>song name</strong> and <strong>artist</strong> from TikTok. Verify sync
            rights before running paid ads.
          </p>
          <div className="flex gap-2">
            <input
              type="url"
              placeholder="https://www.tiktok.com/@user/video/…"
              value={tiktokUrl}
              onChange={(e) => setTiktokUrl(e.target.value)}
              className="flex-1 h-8 rounded-md border border-pink-200 px-2 text-[11px] text-zinc-800 bg-white"
            />
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="h-8 text-[10px] shrink-0"
              disabled={!!tiktokPickingUrl}
              onClick={() => void handleTikTokUrlImport()}
            >
              {tiktokPickingUrl === tiktokUrl.trim() ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                "Import"
              )}
            </Button>
          </div>
          {tiktokLoading ? (
            <p className="text-[10px] text-pink-700 flex items-center gap-1">
              <Loader2 className="h-3 w-3 animate-spin" /> Loading FYP sounds…
            </p>
          ) : tiktokTrending.length > 0 ? (
            <ul className="space-y-1.5 max-h-40 overflow-y-auto">
              {tiktokTrending.map((item) => (
                <li key={item.url}>
                  <button
                    type="button"
                    disabled={!!tiktokPickingUrl}
                    onClick={() => void handlePickTikTok(item)}
                    className={cn(
                      "w-full text-left rounded-md px-2.5 py-2 bg-white ring-1 ring-pink-100",
                      "hover:ring-pink-300 transition-colors",
                      tiktokPickingUrl === item.url && "opacity-60",
                    )}
                  >
                    <div className="text-[11px] font-medium text-zinc-900 truncate">
                      {item.title || item.music_title || "TikTok sound"}
                    </div>
                    <div className="text-[10px] text-zinc-500 truncate">
                      {item.artist || item.music_author || item.author || "Unknown artist"}
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-[10px] text-pink-700">
              No FYP sounds loaded — paste a TikTok URL above or check server cookies/proxy.
            </p>
          )}
        </div>
      )}

      {vibeHints?.hook_text && (
        <p className="text-[10px] text-zinc-500">
          Vibe match uses plan hook
          {vibeHints.mood ? ` · ${vibeHints.mood}` : ""}
        </p>
      )}

      {lastResult?.video_vibe_analysis?.summary && (
        <div className="rounded-lg bg-sky-50 ring-1 ring-sky-200 p-2.5 text-[10px] text-sky-900 space-y-1">
          <p className="font-medium">Video vibe</p>
          <p>{lastResult.video_vibe_analysis.summary}</p>
          <p className="text-sky-800">
            {lastResult.video_vibe_analysis.content_type}
            {lastResult.video_vibe_analysis.has_speech ? " · speech" : ""}
            {lastResult.video_vibe_analysis.mood
              ? ` · ${lastResult.video_vibe_analysis.mood}`
              : ""}
          </p>
        </div>
      )}

      {lastResult?.genre_hint_warning && (
        <p className="text-[10px] text-amber-800 bg-amber-50 ring-1 ring-amber-200 rounded-lg p-2">
          {lastResult.genre_hint_warning}
        </p>
      )}

      <div>
        <Label className="text-[10px] text-zinc-600 mb-1.5 block">Genres</Label>
        {loading ? (
          <p className="text-[11px] text-zinc-500">Loading genres…</p>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {genres.map((g) => {
              const on = picked.includes(g.id);
              return (
                <button
                  key={g.id}
                  type="button"
                  onClick={() => toggleGenre(g.id)}
                  className={cn(
                    "px-2 py-1 rounded-md text-[10px] font-medium transition ring-1",
                    on
                      ? "bg-zinc-900 text-white ring-zinc-900"
                      : "bg-white text-zinc-600 ring-zinc-200 hover:ring-zinc-300",
                  )}
                >
                  {g.label}
                </button>
              );
            })}
          </div>
        )}
      </div>

      <div className="rounded-lg bg-zinc-50 ring-1 ring-zinc-200 p-2.5 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <Label className="text-[10px] text-zinc-600">Music bed level</Label>
          <div className="flex items-center gap-1.5 text-[10px]">
            <button
              type="button"
              onClick={() => setAutoVolume(true)}
              className={cn(
                "px-2 py-0.5 rounded-md ring-1 transition",
                autoVolume
                  ? "bg-zinc-900 text-white ring-zinc-900"
                  : "bg-white text-zinc-600 ring-zinc-200",
              )}
            >
              Auto
            </button>
            <button
              type="button"
              onClick={() => setAutoVolume(false)}
              className={cn(
                "px-2 py-0.5 rounded-md ring-1 transition",
                !autoVolume
                  ? "bg-zinc-900 text-white ring-zinc-900"
                  : "bg-white text-zinc-600 ring-zinc-200",
              )}
            >
              Manual
            </button>
          </div>
        </div>
        {autoVolume ? (
          <p className="text-[10px] text-zinc-600 leading-snug">
            {selection?.recommended_volume != null ? (
              <>
                Auto volume:{" "}
                <span className="font-medium text-emerald-700">
                  {Math.round(selection.recommended_volume * 100)}%
                </span>
                {selection.volume_reason && ` (${selection.volume_reason})`}
              </>
            ) : videoPath ? (
              "Analyzes attached video when you pick a track."
            ) : (
              "Upload a video in Media dock for vibe match and auto volume — or generate an episode first."
            )}
          </p>
        ) : (
          <div className="flex items-center gap-2">
            <input
              type="range"
              min={10}
              max={45}
              value={manualVolume}
              onChange={(e) => setManualVolume(Number(e.target.value))}
              className="flex-1 h-1.5 accent-zinc-900"
            />
            <span className="text-[10px] font-medium text-zinc-800 w-8 text-right">
              {manualVolume}%
            </span>
          </div>
        )}
      </div>

      <div className="space-y-1.5">
        <Label className="text-[10px] text-zinc-500">YouTube URL (optional)</Label>
        <input
          type="url"
          placeholder="https://youtube.com/watch?v=… (auto-search if empty)"
          value={youtubeUrl}
          onChange={(e) => setYoutubeUrl(e.target.value)}
          className="w-full h-8 rounded-md border border-zinc-200 px-2 text-[11px] text-zinc-800"
        />
      </div>

      <div className="flex items-center gap-2 flex-wrap">
        <Button
          type="button"
          variant="brand"
          size="sm"
          className="h-9 text-[11px] gap-1"
          disabled={suggesting || !picked.length}
          onClick={handleSuggest}
        >
          {suggesting ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin mr-1" />
          ) : (
            <Sparkles className="h-3.5 w-3.5 mr-1" />
          )}
          Find trending clip
        </Button>
        <span className="text-[9px] text-zinc-500">~{durationS}s segment</span>
        {selection && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="h-9 text-[11px]"
            disabled={resolvingFull}
            onClick={handleResolveFull}
          >
            {resolvingFull ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin mr-1" />
            ) : null}
            Retry full download
          </Button>
        )}
      </div>

      {selection && (
        <div className="rounded-lg bg-white ring-1 ring-zinc-200 p-3 space-y-2">
          <div className="text-[12px] font-medium text-zinc-900">{selection.title}</div>
          <div className="text-[10px] text-zinc-500">
            {selection.artist}
            {selection.popularity != null && ` · pop ${selection.popularity}`}
            {selection.vibe_match_score != null &&
              ` · vibe ${Math.round(selection.vibe_match_score * 100)}%`}
          </div>
          <div className="text-[10px] text-emerald-700 font-medium">
            {selection.source_label ||
              (selection.source === "tiktok"
                ? "TikTok viral sound"
                : selection.source === "spotify"
                  ? "Trending on Spotify"
                  : "Offline demo library")}
          </div>
          {(lastResult?.vibe_match_reason || selection.vibe_match_score != null) && (
            <p className="text-[10px] text-zinc-600 leading-snug">
              {lastResult?.vibe_match_reason ||
                (selection.vibe_match_score != null
                  ? `Vibe match ${Math.round(selection.vibe_match_score * 100)}%`
                  : "")}
            </p>
          )}
          <div className="text-[10px] text-zinc-600">
            Clip: {selection.segment_label || "segment"}
            {selection.segment_reason && ` — ${selection.segment_reason}`}
            <br />
            {selection.segment_start_s}s → {selection.segment_end_s}s (
            {selection.segment_duration_s}s)
          </div>
          {selection.full_track_resolved ? (
            <span className="inline-block text-[9px] text-emerald-800 bg-emerald-50 px-1.5 py-0.5 rounded ring-1 ring-emerald-200 font-medium">
              Full song · YouTube audio
            </span>
          ) : selection.preview_limited ? (
            <span className="inline-block text-[9px] text-amber-800 bg-amber-50 px-1.5 py-0.5 rounded ring-1 ring-amber-200 font-medium">
              30s preview only — retry full download
            </span>
          ) : null}
          {selection.mux_note && (
            <p className="text-[9px] text-zinc-500 leading-snug">{selection.mux_note}</p>
          )}
          {previewUrl && (
            <audio controls className="w-full h-8" src={previewUrl} preload="none">
              <track kind="captions" />
            </audio>
          )}
          {externalUrl && (
            <a
              href={externalUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-[10px] text-[#1e40af] hover:underline"
            >
              Open on Spotify
              <ExternalLink className="h-3 w-3" />
            </a>
          )}
          <button
            type="button"
            className="text-[10px] text-zinc-500 hover:text-rose-600"
            onClick={() => {
              onSelect(null);
              setLastResult(null);
            }}
          >
            Clear music
          </button>
        </div>
      )}
    </div>
  );
}
