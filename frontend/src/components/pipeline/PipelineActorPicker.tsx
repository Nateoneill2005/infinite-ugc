/** Compact actor picker for pipeline nodes — cast, library, or upload. */
import { useEffect, useRef, useState } from "react";
import { Check, Loader2, Upload, User } from "lucide-react";
import {
  avatars,
  characters as charApi,
  type Character,
} from "@/lib/api";
import { useClientContext } from "@/hooks/useClientContext";
import { Button, toast } from "@/components/ui";
import {
  characterFaceRef,
  facePickImageSrc,
  generatedFaceRef,
  type FacePick,
} from "@/lib/actorFaceRefs";
import { cn } from "@/lib/cn";

export type ActorPickParams = {
  source: string;
  label: string;
  url: string;
  server_path: string;
  preview_url: string;
  voice_id: string;
  character_id: number | null;
  avatar_id: string;
};

type Props = {
  params: ActorPickParams;
  onChange: (params: ActorPickParams) => void;
};

function facePickToParams(pick: FacePick): ActorPickParams {
  const ref = pick.ref;
  return {
    source: pick.kind,
    label: ref.label || "Actor",
    url: ref.url,
    server_path: ref.server_path || "",
    preview_url: facePickImageSrc(ref),
    voice_id: pick.kind === "character" ? "" : "",
    character_id: pick.kind === "character" ? pick.id : null,
    avatar_id: pick.kind === "generated" ? pick.id : "",
  };
}

export function PipelineActorPicker({ params, onChange }: Props) {
  const { clientId } = useClientContext();
  const fileRef = useRef<HTMLInputElement>(null);
  const [castChars, setCastChars] = useState<Character[]>([]);
  const [genAvatars, setGenAvatars] = useState<
    { id: string; url: string; filename: string; label?: string; source?: string }[]
  >([]);
  const [builtinAvatars, setBuiltinAvatars] = useState<
    { id: string; url: string; filename: string; label?: string; source?: string }[]
  >([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);

  useEffect(() => {
    setLoading(true);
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
      .finally(() => setLoading(false));
  }, [clientId]);

  async function handleUpload(files: FileList | null) {
    if (!files?.length) return;
    const images = Array.from(files).filter((f) => f.type.startsWith("image/"));
    if (!images.length) {
      toast({ title: "Choose a photo (PNG, JPG, or WebP)", tone: "amber" });
      return;
    }
    setUploading(true);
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
        onChange(facePickToParams({
          kind: "generated",
          id: first.id,
          ref: generatedFaceRef(first),
        }));
      }
      toast({
        title: `${res.count} photo${res.count > 1 ? "s" : ""} uploaded`,
        tone: "emerald",
      });
    } catch (e) {
      toast({
        title: "Upload failed",
        description: e instanceof Error ? e.message : String(e),
        tone: "rose",
      });
    } finally {
      setUploading(false);
    }
  }

  function isSelected(kind: "character" | "generated", id: number | string) {
    if (kind === "character") return params.source === "character" && params.character_id === id;
    return params.source === "generated" && params.avatar_id === id;
  }

  return (
    <div className="space-y-2">
      <input
        ref={fileRef}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        className="hidden"
        onChange={(e) => {
          void handleUpload(e.target.files);
          e.target.value = "";
        }}
      />
      <Button
        type="button"
        variant="secondary"
        size="sm"
        disabled={uploading}
        className="w-full h-7 text-[10px]"
        onClick={() => fileRef.current?.click()}
      >
        {uploading ? (
          <Loader2 className="h-3 w-3 mr-1 animate-spin" />
        ) : (
          <Upload className="h-3 w-3 mr-1" />
        )}
        Upload photo
      </Button>

      {loading ? (
        <p className="text-[10px] text-zinc-500">Loading actors…</p>
      ) : castChars.length === 0 && genAvatars.length === 0 && builtinAvatars.length === 0 ? (
        <p className="text-[10px] text-zinc-500">
          No actors yet — upload a photo or add Cast characters.
        </p>
      ) : (
        <div className="grid grid-cols-4 gap-1 max-h-28 overflow-y-auto">
          {builtinAvatars.map((av) => {
            const ref = generatedFaceRef({ ...av, source: "builtin" });
            const selected = isSelected("generated", av.id);
            return (
              <button
                key={`builtin-${av.id}`}
                type="button"
                title={av.label || "Built-in"}
                onClick={() =>
                  onChange(facePickToParams({ kind: "generated", id: av.id, ref }))
                }
                className={cn(
                  "relative aspect-[3/4] rounded overflow-hidden ring-1 transition",
                  selected
                    ? "ring-violet-400 ring-2"
                    : "ring-white/10 hover:ring-white/30",
                )}
              >
                <img
                  src={facePickImageSrc(ref)}
                  alt={av.label || "Built-in"}
                  className="w-full h-full object-cover"
                />
                <span className="absolute bottom-0 inset-x-0 bg-emerald-800/80 text-[7px] text-white text-center py-0.5">
                  Built-in
                </span>
                {selected && (
                  <span className="absolute top-0.5 right-0.5 bg-violet-500 rounded-full p-0.5">
                    <Check className="h-2 w-2 text-white" />
                  </span>
                )}
              </button>
            );
          })}
          {castChars.map((ch) => {
            const ref = characterFaceRef(ch);
            if (!ref) return null;
            const selected = isSelected("character", ch.id);
            return (
              <button
                key={`cast-${ch.id}`}
                type="button"
                title={ch.name}
                onClick={() =>
                  onChange({
                    ...facePickToParams({ kind: "character", id: ch.id, ref }),
                    voice_id: ch.voice_id || "",
                  })
                }
                className={cn(
                  "relative aspect-[3/4] rounded overflow-hidden ring-1 transition",
                  selected
                    ? "ring-violet-400 ring-2"
                    : "ring-white/10 hover:ring-white/30",
                )}
              >
                <img
                  src={facePickImageSrc(ref)}
                  alt={ch.name}
                  className="w-full h-full object-cover"
                />
                {selected && (
                  <span className="absolute top-0.5 right-0.5 bg-violet-500 rounded-full p-0.5">
                    <Check className="h-2 w-2 text-white" />
                  </span>
                )}
              </button>
            );
          })}
          {genAvatars.map((av) => {
            const ref = generatedFaceRef(av);
            const selected = isSelected("generated", av.id);
            return (
              <button
                key={`gen-${av.id}`}
                type="button"
                title={av.filename}
                onClick={() =>
                  onChange(facePickToParams({ kind: "generated", id: av.id, ref }))
                }
                className={cn(
                  "relative aspect-[3/4] rounded overflow-hidden ring-1 transition",
                  selected
                    ? "ring-violet-400 ring-2"
                    : "ring-white/10 hover:ring-white/30",
                )}
              >
                <img
                  src={facePickImageSrc(ref)}
                  alt={av.filename}
                  className="w-full h-full object-cover"
                />
                {selected && (
                  <span className="absolute top-0.5 right-0.5 bg-violet-500 rounded-full p-0.5">
                    <Check className="h-2 w-2 text-white" />
                  </span>
                )}
              </button>
            );
          })}
        </div>
      )}

      {params.label && (
        <div className="flex items-center gap-1.5 text-[10px] text-zinc-400">
          <User className="h-3 w-3 shrink-0" />
          <span className="truncate">{params.label}</span>
        </div>
      )}
    </div>
  );
}
