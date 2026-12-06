/** Canvas tile model for Infinite UGC Studio commander console. */

export type CanvasTileStatus =
  | "about_to_start"
  | "running"
  | "completed"
  | "stopped"
  | "failed";

export type CanvasTileKind =
  | "episode"
  | "operator_run"
  | "batch"
  | "idea"
  | "local";

export interface CanvasTile {
  id: string;
  kind: CanvasTileKind;
  title: string;
  subtitle?: string;
  status: CanvasTileStatus;
  thumbnailUrl?: string;
  href?: string;
  createdAt: number;
  sourceId?: number | string;
  meta?: string;
  studioMode?: string;
}

/** Genre-based music pick from /api/music/suggest */
export interface MusicSelection {
  genres: string[];
  track_id: string;
  title: string;
  artist: string;
  segment_start_s: number;
  segment_end_s: number;
  segment_duration_s: number;
  segment_label?: string;
  segment_reason?: string;
  source: "curated" | "spotify" | "itunes" | "tiktok";
  source_label?: string;
  local_file?: string | null;
  preview_url?: string | null;
  spotify_id?: string;
  popularity?: number;
  vibe_match_score?: number | null;
  mux_note?: string;
  preview_limited?: boolean;
  full_track_resolved?: boolean;
  full_track_path?: string | null;
  youtube_url?: string | null;
  auto_volume?: boolean;
  music_volume?: number;
  recommended_volume?: number;
  volume_reason?: string;
  has_speech?: boolean;
  measured_lufs?: number | null;
  tiktok_video_id?: string;
  tiktok_music_id?: string;
  tiktok_url?: string;
}

export interface MusicVibeHints {
  mood?: string;
  energy?: number;
  pace?: string;
  hook_text?: string;
  visual_vibe?: string;
}

/** Face ref for @image_1 / Seedance dual-ref (Clone Reel → Studio handoff). */
export interface StudioFaceReferenceMedia {
  type: "avatar" | "image";
  label: string;
  url: string;
  server_path?: string;
  library_image_id?: number;
}

export interface StudioMediaRef {
  id: string;
  type: "avatar" | "image" | "video" | "audio";
  label: string;
  url: string;
  /** Server-relative path for music vibe/volume (data/uploads/...) */
  serverPath?: string;
  libraryImageId?: number;
  musicSelection?: MusicSelection;
  /** face_cutout = Replicate [Image2]; product = URL-to-Ad product still */
  role?: "face_cutout" | "product";
}
