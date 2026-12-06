import type { OperatorRun } from "@/lib/api";
import { mapToCanvasStatus } from "./mapStatus";
import type { MusicSelection } from "./types";

/** Meta/navigation operator runs should not appear as canvas tiles. */
export function shouldShowOperatorRunOnCanvas(run: OperatorRun): boolean {
  const status = mapToCanvasStatus(run.status);
  if (status === "running") return true;
  if (status === "failed") return true;
  if (run.result?.episode_id) return true;
  if (run.result?.batch_id) return true;
  if (run.result?.sequence_id) return true;
  return false;
}

/** Restore MusicSelection from API/draft payload (nested segment → flat UI). */
export function deserializeMusicSelection(
  raw: Record<string, unknown> | null | undefined,
): MusicSelection | null {
  if (!raw || typeof raw !== "object") return null;
  const trackId = String(raw.track_id || "").trim();
  if (!trackId) return null;
  const seg =
    raw.segment && typeof raw.segment === "object"
      ? (raw.segment as Record<string, unknown>)
      : {};
  const genres = Array.isArray(raw.genres)
    ? raw.genres.map(String)
    : raw.genre
      ? [String(raw.genre)]
      : [];
  return {
    genres,
    track_id: trackId,
    title: String(raw.title || "Track"),
    artist: String(raw.artist || "Unknown"),
    segment_start_s: Number(raw.segment_start_s ?? seg.start_s ?? 0),
    segment_end_s: Number(raw.segment_end_s ?? seg.end_s ?? 30),
    segment_duration_s: Number(raw.segment_duration_s ?? seg.duration_s ?? 30),
    segment_label: String(raw.segment_label ?? seg.label ?? ""),
    segment_reason: String(raw.segment_reason ?? seg.reason ?? ""),
    source: (raw.source as MusicSelection["source"]) || "spotify",
    source_label: raw.source_label ? String(raw.source_label) : undefined,
    local_file: raw.local_file ? String(raw.local_file) : null,
    preview_url: raw.preview_url ? String(raw.preview_url) : null,
    spotify_id: raw.spotify_id ? String(raw.spotify_id) : undefined,
    popularity: typeof raw.popularity === "number" ? raw.popularity : undefined,
    vibe_match_score:
      typeof raw.vibe_match_score === "number" ? raw.vibe_match_score : null,
    mux_note: raw.mux_note ? String(raw.mux_note) : undefined,
    preview_limited: Boolean(raw.preview_limited),
    full_track_resolved: Boolean(raw.full_track_resolved),
    full_track_path: raw.full_track_path ? String(raw.full_track_path) : null,
    youtube_url: raw.youtube_url ? String(raw.youtube_url) : null,
    auto_volume: raw.auto_volume !== false,
    music_volume:
      typeof raw.music_volume === "number" ? raw.music_volume : undefined,
    recommended_volume:
      typeof raw.recommended_volume === "number"
        ? raw.recommended_volume
        : undefined,
    volume_reason: raw.volume_reason ? String(raw.volume_reason) : undefined,
    has_speech: typeof raw.has_speech === "boolean" ? raw.has_speech : undefined,
    measured_lufs:
      typeof raw.measured_lufs === "number" ? raw.measured_lufs : null,
    tiktok_video_id: raw.tiktok_video_id ? String(raw.tiktok_video_id) : undefined,
    tiktok_music_id: raw.tiktok_music_id ? String(raw.tiktok_music_id) : undefined,
    tiktok_url: raw.tiktok_url ? String(raw.tiktok_url) : undefined,
  };
}

/** API/operator payload for music_selection (flat UI → nested segment). */
export function serializeMusicSelection(sel: MusicSelection | null | undefined) {
  if (!sel?.track_id) return undefined;
  return {
    genres: sel.genres,
    track_id: sel.track_id,
    spotify_id: sel.spotify_id,
    title: sel.title,
    artist: sel.artist,
    preview_url: sel.preview_url,
    segment: {
      start_s: sel.segment_start_s,
      end_s: sel.segment_end_s,
      duration_s: sel.segment_duration_s,
      label: sel.segment_label,
    },
    local_file: sel.local_file,
    source: sel.source,
    auto_volume: sel.auto_volume !== false,
    recommended_volume: sel.recommended_volume,
    music_volume: sel.music_volume,
    volume_reason: sel.volume_reason,
    full_track_resolved: sel.full_track_resolved,
    full_track_path: sel.full_track_path,
    youtube_url: sel.youtube_url,
    preview_limited: sel.preview_limited,
    mux_note: sel.mux_note,
  };
}

/** Server-relative path for timeline/export (under project ROOT). */
export function musicSelectionAudioPath(sel: MusicSelection | null | undefined): string | null {
  if (!sel) return null;
  const raw = (sel.full_track_path || sel.local_file || "").trim();
  if (!raw) return null;
  if (raw.startsWith("music_library/")) return raw;
  return `music_library/${raw.replace(/^\/+/, "")}`;
}

/** Shared operator result formatting for studio command deck. */
export function formatOperatorSummary(  action?: string,
  result?: Record<string, unknown>,
): string {
  if (!action) return "Done.";
  const building = (result?.build_in_progress as boolean | undefined) === true;
  if (building && (action === "ugc_quick_build" || action === "ugc_start_build")) {
    const msg = (result?.message as string | undefined)?.trim();
    return msg ? `Running ${action}… ${msg}` : `Running ${action}…`;
  }
  const reply = result?.reply as string | undefined;
  if (reply?.trim()) return reply.trim();
  const nav = result?.navigate as { message?: string } | undefined;
  if (nav?.message) return `${action}: ${nav.message}`;
  const ideas = result?.ideas as unknown[] | undefined;
  if (ideas?.length) return `${action}: generated ${ideas.length} ideas.`;
  const score = result?.score as { total_score?: number } | undefined;
  if (score?.total_score != null) {
    return `${action}: score ${score.total_score}/100 (${(score as { verdict?: string }).verdict || "done"}).`;
  }
  const eps = result?.episodes as unknown[] | undefined;
  if (eps?.length) return `${action}: ${eps.length} episodes listed.`;
  const ep = result?.episode_id as number | undefined;
  if (ep) return `${action}: episode #${ep} ready.`;
  const seqId = result?.sequence_id as number | undefined;
  if (seqId) {
    const exportPath = result?.export_path as string | undefined;
    const exportHint = exportPath ? ` Export via ${exportPath}.` : "";
    return `${action}: slideshow sequence #${seqId} ready.${exportHint}`;
  }
  const plan = result?.plan as { id?: string } | undefined;
  if (plan?.id) return `${action}: plan ${plan.id} created.`;
  const msg = result?.message as string | undefined;
  if (msg) return `${action}: ${msg}`;
  const wf = result?.workflow as { id?: number; name?: string } | undefined;
  if (wf?.id) return `${action}: workflow #${wf.id} "${wf.name || "saved"}".`;
  const analysis = result?.analysis as { summary?: string } | undefined;
  if (analysis?.summary) return `${action}: ${analysis.summary}`;
  const templates = result?.templates as unknown[] | undefined;
  if (templates?.length) return `${action}: ${templates.length} workflow template(s) available.`;
  const formats = result?.formats as unknown[] | undefined;
  if (formats?.length) return `${action}: ${formats.length} content format(s) listed.`;
  const scraped = result?.scraped_content as unknown[] | undefined;
  if (scraped?.length) return `${action}: ${scraped.length} scraped post(s).`;
  const scrapeCount = result?.count as number | undefined;
  if (scrapeCount != null && action?.includes("scrape")) {
    return `${action}: scraped ${scrapeCount} post(s).`;
  }
  const autonomy = result?.autonomy_mode as string | undefined;
  if (autonomy && action === "get_settings") {
    return `${action}: studio autonomy ${autonomy} (operator always autonomous).`;
  }
  return `Executed ${action} successfully.`;
}
