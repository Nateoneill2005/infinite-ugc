/** Meta Ad Library creative preview with proxy fallback and caption-only badge. */
import { useState } from "react";
import { ImageOff } from "lucide-react";
import {
  metaAdHasMedia,
  metaAdIsVideo,
  metaAdPreviewSrc,
  type MetaAdPreviewFields,
} from "@/lib/metaAdPreview";
import { cn } from "@/lib/utils";

type Props = {
  ad: MetaAdPreviewFields;
  alt?: string;
  className?: string;
};

export function MetaAdCreativePreview({ ad, alt = "Ad creative", className }: Props) {
  const [failed, setFailed] = useState(false);
  const hasMedia = metaAdHasMedia(ad);
  const src = metaAdPreviewSrc(ad);
  const isVideo = metaAdIsVideo(ad);

  return (
    <div
      className={cn(
        "rounded-lg overflow-hidden bg-zinc-100 border border-zinc-200 aspect-video relative",
        className,
      )}
    >
      {!hasMedia || failed || !src ? (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-1 text-zinc-500 p-2">
          <ImageOff className="h-5 w-5 opacity-60" />
          <span className="text-[10px] font-medium uppercase tracking-wide">
            Caption only
          </span>
        </div>
      ) : isVideo && ad.media_url && !ad.preview_url && !ad.thumbnail_url ? (
        <video
          src={src}
          className="w-full h-full object-cover"
          muted
          playsInline
          preload="metadata"
          onError={() => setFailed(true)}
        />
      ) : (
        <img
          src={src}
          alt={alt}
          className="w-full h-full object-cover"
          loading="lazy"
          referrerPolicy="no-referrer"
          onError={() => setFailed(true)}
        />
      )}
      {hasMedia && !failed && src && (
        <span className="absolute top-1.5 right-1.5 text-[9px] px-1.5 py-0.5 rounded bg-black/50 text-white font-medium">
          {isVideo ? "Video" : "Image"}
        </span>
      )}
    </div>
  );
}
