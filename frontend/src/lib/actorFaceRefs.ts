import { apiMediaUrl, avatarImageUrl, type Character } from "@/lib/api";
import type { StudioFaceReferenceMedia } from "@/components/ugc-studio/types";

export type FacePick =
  | { kind: "character"; id: number; ref: StudioFaceReferenceMedia }
  | { kind: "generated"; id: string; ref: StudioFaceReferenceMedia };

export function characterFaceRef(ch: Character): StudioFaceReferenceMedia | null {
  if (!ch.reference_image_path) return null;
  return {
    type: "avatar",
    label: ch.name,
    url: apiMediaUrl(`/api/characters/${ch.id}/image`),
    server_path: ch.reference_image_path,
  };
}

export function generatedFaceRef(item: {
  id: string;
  url: string;
  filename: string;
  label?: string;
  source?: string;
}): StudioFaceReferenceMedia {
  const isBuiltin = item.source === "builtin";
  return {
    type: "avatar",
    label: item.label || item.filename || "Avatar",
    url: item.url,
    server_path: isBuiltin
      ? `data/avatars/builtin/${item.filename}`
      : `data/avatars/${item.filename}`,
  };
}

export function builtinFaceRef(item: {
  id: string;
  url: string;
  filename: string;
  label?: string;
}): StudioFaceReferenceMedia {
  return generatedFaceRef({ ...item, source: "builtin" });
}

export function facePickImageSrc(ref: StudioFaceReferenceMedia): string {
  if (
    ref.server_path?.startsWith("data/avatars/") ||
    ref.server_path?.startsWith("data/avatars/builtin/")
  ) {
    return avatarImageUrl(ref.url);
  }
  return ref.url;
}
