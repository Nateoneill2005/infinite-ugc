import { Paperclip, X } from "lucide-react";
import { cn } from "@/lib/utils";
import type { OperatorAttachmentRef } from "@/lib/api";

export function OperatorAttachmentBar({
  attachments,
  uploading,
  fileRef,
  onSelectFile,
  onRemove,
  disabled,
  className,
}: {
  attachments: OperatorAttachmentRef[];
  uploading: boolean;
  fileRef: React.RefObject<HTMLInputElement | null>;
  onSelectFile: (file: File) => void;
  onRemove: (id: string) => void;
  disabled?: boolean;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-wrap items-center gap-1.5", className)}>
      <input
        ref={fileRef}
        type="file"
        accept=".txt,.md,.json,.csv,.pdf,.png,.jpg,.jpeg,.webp,.mp4,.mov,.webm"
        className="hidden"
        disabled={disabled || uploading}
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onSelectFile(f);
        }}
      />
      <button
        type="button"
        disabled={disabled || uploading}
        onClick={() => fileRef.current?.click()}
        className="p-2 rounded-lg text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100 disabled:opacity-40 transition"
        title="Attach brief, avatar image, or video reference"
      >
        <Paperclip className={cn("h-4 w-4", uploading && "animate-pulse")} />
      </button>
      {attachments.map((att) => (
        <span
          key={att.id}
          className="inline-flex items-center gap-1 max-w-[200px] rounded-full bg-zinc-100 ring-1 ring-zinc-200 px-2 py-0.5 text-[10px] text-zinc-700"
          title={att.kind === "image" ? `Avatar: ${att.filename}` : att.kind === "video" ? `Video: ${att.filename}` : att.text_preview || att.filename}
        >
          <span className="truncate">
            {att.kind === "image" ? "🖼 " : att.kind === "video" ? "🎬 " : ""}
            {att.filename}
          </span>
          <button
            type="button"
            onClick={() => onRemove(att.id)}
            className="text-zinc-400 hover:text-zinc-800"
            aria-label={`Remove ${att.filename}`}
          >
            <X className="h-3 w-3" />
          </button>
        </span>
      ))}
    </div>
  );
}
