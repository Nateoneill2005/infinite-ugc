import { useRef, useState } from "react";
import { toast } from "@/components/ui";
import { operatorApi, type OperatorAttachmentRef } from "@/lib/api";

export function useOperatorAttachments() {
  const [attachments, setAttachments] = useState<OperatorAttachmentRef[]>([]);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  async function uploadFile(file: File) {
    setUploading(true);
    try {
      const meta = await operatorApi.uploadAttachment(file);
      setAttachments((prev) => [
        ...prev,
        {
          id: meta.attachment_id,
          filename: meta.filename,
          text_preview: meta.text_preview,
          char_count: meta.char_count,
          kind: meta.kind,
          public_url: meta.public_url,
          actor_profile_id: meta.actor_profile_id,
        },
      ]);
      const kindLabel =
        meta.kind === "image" ? "Avatar attached" : meta.kind === "video" ? "Video ref attached" : "File attached";
      toast({ title: kindLabel, description: meta.filename, tone: "emerald" });
    } catch (err) {
      toast({ title: "Upload failed", description: String(err), tone: "rose" });
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  function removeAttachment(id: string) {
    setAttachments((prev) => prev.filter((a) => a.id !== id));
  }

  function clearAttachments() {
    setAttachments([]);
  }

  return {
    attachments,
    uploading,
    fileRef,
    uploadFile,
    removeAttachment,
    clearAttachments,
    hasAttachments: attachments.length > 0,
  };
}
