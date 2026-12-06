/** Resolve Meta Ad Library creative preview URL for <img> / <video>. */
import { withAccessToken } from "@/lib/api";

export type MetaAdPreviewFields = {
  ad_id?: string;
  preview_url?: string | null;
  thumbnail_url?: string | null;
  media_url?: string | null;
  media_type?: string;
  has_media?: boolean;
};

export function metaAdHasMedia(ad: MetaAdPreviewFields): boolean {
  if (ad.has_media === true) return true;
  return Boolean(ad.preview_url || ad.thumbnail_url || ad.media_url);
}

/** Best src for creative preview — prefers same-origin proxy over fbcdn hotlink. */
export function metaAdPreviewSrc(ad: MetaAdPreviewFields): string | null {
  if (ad.preview_url) {
    return withAccessToken(ad.preview_url);
  }
  const remote = ad.thumbnail_url || ad.media_url;
  if (!remote) return null;
  if (ad.ad_id) {
    const q = encodeURIComponent(remote);
    return withAccessToken(`/api/competitor-ads/media/${encodeURIComponent(ad.ad_id)}?url=${q}`);
  }
  return remote;
}

export function metaAdIsVideo(ad: MetaAdPreviewFields): boolean {
  const mt = (ad.media_type || "").toLowerCase();
  if (mt === "video") return true;
  const url = (ad.media_url || "").toLowerCase();
  return Boolean(url && (url.includes(".mp4") || url.includes("video")));
}
