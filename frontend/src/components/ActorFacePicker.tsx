/** Cast + Actor Library face picker for Clone Reel, URL-to-Ad, etc. */
import { useEffect, useRef, useState } from "react";
import { Check, Upload, User } from "lucide-react";
import {
  avatars,
  characters as charApi,
  type Character,
} from "@/lib/api";
import { useClientContext } from "@/hooks/useClientContext";
import type { StudioFaceReferenceMedia } from "@/components/ugc-studio/types";
import { Button, SectionHeader, toast } from "@/components/ui";
import {
  characterFaceRef,
  facePickImageSrc,
  generatedFaceRef,
  type FacePick,
} from "@/lib/actorFaceRefs";
import { cn } from "@/lib/utils";

type Props = {
  facePick: FacePick | null;
  onFacePick: (pick: FacePick | null) => void;
  className?: string;
};

export function ActorFacePicker({ facePick, onFacePick, className }: Props) {
  const { clientId } = useClientContext();
  const actorPhotoRef = useRef<HTMLInputElement>(null);
  const [castChars, setCastChars] = useState<Character[]>([]);
  const [genAvatars, setGenAvatars] = useState<
    { id: string; url: string; filename: string; label?: string; source?: string }[]
  >([]);
  const [builtinAvatars, setBuiltinAvatars] = useState<
    { id: string; url: string; filename: string; label?: string; source?: string }[]
  >([]);
  const [avatarsLoading, setAvatarsLoading] = useState(false);
  const [avatarUploading, setAvatarUploading] = useState(false);

  useEffect(() => {
    setAvatarsLoading(true);
    Promise.all([
      charApi.list(clientId).catch(() => [] as Character[]),
      avatars.listGenerated().catch(() => []),
      avatars.listBuiltin().catch(() => ({ actors: [], count: 0 })),
    ])
      .then(([chars, generated, builtinRes]) => {
        setCastChars(chars.filter((c) => c.reference_image_path));
        setGenAvatars(generated);
        setBuiltinAvatars(
          (builtinRes.actors || []).map((a) => ({
            id: a.id,
            url: a.url,
            filename: a.filename,
            label: a.label,
            source: "builtin" as const,
          })),
        );
      })
      .finally(() => setAvatarsLoading(false));
  }, [clientId]);

  async function handleActorPhotoUpload(files: FileList | null) {
    if (!files?.length) return;
    const images = Array.from(files).filter((f) => f.type.startsWith("image/"));
    if (!images.length) {
      toast({ title: "Choose a photo (PNG, JPG, or WebP)", tone: "amber" });
      return;
    }
    setAvatarUploading(true);
    try {
      const res = await avatars.uploadPhotos(images);
      const added = res.avatars.map((a) => ({
        id: a.id,
        url: a.url,
        filename: a.filename,
      }));
      setGenAvatars((prev) => {
        const seen = new Set(prev.map((p) => p.id));
        return [...added.filter((a) => !seen.has(a.id)), ...prev];
      });
      const first = added[0];
      if (first) {
        onFacePick({
          kind: "generated",
          id: first.id,
          ref: generatedFaceRef(first),
        });
      }
      toast({
        title: `${res.count} actor photo${res.count > 1 ? "s" : ""} uploaded`,
        tone: "emerald",
      });
    } catch (e) {
      toast({
        title: "Upload failed",
        description: e instanceof Error ? e.message : String(e),
        tone: "rose",
      });
    } finally {
      setAvatarUploading(false);
    }
  }

  return (
    <div className={cn("space-y-3", className)}>
      <SectionHeader
        title="Your avatar (@image_1)"
        description="Cast Library characters or Actor Library — used as face reference when you build in Studio"
      />
      {avatarsLoading ? (
        <p className="text-[11px] text-zinc-500">Loading avatars…</p>
      ) : castChars.length === 0 && genAvatars.length === 0 && builtinAvatars.length === 0 ? (
        <div className="space-y-3">
          <p className="text-[11px] text-zinc-500">
            Upload your own actor photo, add a Cast character, or generate faces in
            Actor Library.
          </p>
          <input
            ref={actorPhotoRef}
            type="file"
            accept="image/png,image/jpeg,image/webp"
            multiple
            className="hidden"
            onChange={(e) => {
              void handleActorPhotoUpload(e.target.files);
              e.target.value = "";
            }}
          />
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={avatarUploading}
            onClick={() => actorPhotoRef.current?.click()}
          >
            <Upload className="h-3.5 w-3.5 mr-1" />
            {avatarUploading ? "Uploading…" : "Upload your actor"}
          </Button>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <input
              ref={actorPhotoRef}
              type="file"
              accept="image/png,image/jpeg,image/webp"
              multiple
              className="hidden"
              onChange={(e) => {
                void handleActorPhotoUpload(e.target.files);
                e.target.value = "";
              }}
            />
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={avatarUploading}
              onClick={() => actorPhotoRef.current?.click()}
            >
              <Upload className="h-3.5 w-3.5 mr-1" />
              {avatarUploading ? "Uploading…" : "Upload your actor"}
            </Button>
            <span className="text-[10px] text-zinc-500">PNG, JPG, or WebP — up to 12MB</span>
          </div>
          {castChars.length > 0 && (
            <div>
              <h3 className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-2 flex items-center gap-1.5">
                <User className="h-3.5 w-3.5" />
                Cast characters
              </h3>
              <div className="grid grid-cols-4 sm:grid-cols-6 md:grid-cols-8 gap-2">
                {castChars.map((ch) => {
                  const ref = characterFaceRef(ch)!;
                  const sel = facePick?.kind === "character" && facePick.id === ch.id;
                  return (
                    <button
                      key={ch.id}
                      type="button"
                      title={ch.name}
                      onClick={() => onFacePick({ kind: "character", id: ch.id, ref })}
                      className={cn(
                        "relative aspect-square rounded-lg overflow-hidden ring-2 transition",
                        sel ? "ring-emerald-600" : "ring-transparent hover:ring-zinc-300",
                      )}
                    >
                      <img
                        src={ref.url}
                        alt={ch.name}
                        className="h-full w-full object-cover"
                      />
                      {sel && (
                        <span className="absolute top-1 right-1 rounded-full bg-emerald-600 p-0.5">
                          <Check className="h-3 w-3 text-white" />
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
          {builtinAvatars.length > 0 && (
            <div>
              <h3 className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-2">
                Built-in library
              </h3>
              <div className="grid grid-cols-4 sm:grid-cols-6 md:grid-cols-8 gap-2">
                {builtinAvatars.map((a) => {
                  const ref = generatedFaceRef({ ...a, source: "builtin" });
                  const sel = facePick?.kind === "generated" && facePick.id === a.id;
                  return (
                    <button
                      key={`bi-${a.id}`}
                      type="button"
                      title={a.label || "Built-in"}
                      onClick={() => onFacePick({ kind: "generated", id: a.id, ref })}
                      className={cn(
                        "relative aspect-square rounded-lg overflow-hidden ring-2 transition",
                        sel ? "ring-emerald-600" : "ring-transparent hover:ring-zinc-300",
                      )}
                    >
                      <img
                        src={facePickImageSrc(ref)}
                        alt=""
                        className="h-full w-full object-cover"
                      />
                      <span className="absolute bottom-0 inset-x-0 bg-emerald-800/85 text-[8px] text-white text-center py-0.5">
                        Built-in
                      </span>
                      {sel && (
                        <span className="absolute top-1 right-1 rounded-full bg-emerald-600 p-0.5">
                          <Check className="h-3 w-3 text-white" />
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
          {genAvatars.length > 0 && (
            <div>
              <h3 className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold mb-2">
                Your library
              </h3>
              <div className="grid grid-cols-4 sm:grid-cols-6 md:grid-cols-8 gap-2">
                {genAvatars.map((a) => {
                  const ref = generatedFaceRef(a);
                  const sel = facePick?.kind === "generated" && facePick.id === a.id;
                  return (
                    <button
                      key={a.id}
                      type="button"
                      title={a.filename}
                      onClick={() => onFacePick({ kind: "generated", id: a.id, ref })}
                      className={cn(
                        "relative aspect-square rounded-lg overflow-hidden ring-2 transition",
                        sel ? "ring-emerald-600" : "ring-transparent hover:ring-zinc-300",
                      )}
                    >
                      <img
                        src={facePickImageSrc(ref)}
                        alt=""
                        className="h-full w-full object-cover"
                      />
                      {sel && (
                        <span className="absolute top-1 right-1 rounded-full bg-emerald-600 p-0.5">
                          <Check className="h-3 w-3 text-white" />
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}
      {facePick && (
        <p className="text-[11px] text-emerald-700 font-medium">
          Selected: {facePick.ref.label} — will attach as @image_1 face reference in Studio
        </p>
      )}
    </div>
  );
}
