/** Confirmation dialog for destructive actions — prevents accidental deletes. */
import { useEffect, useRef } from "react";
import { AlertTriangle, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: "danger" | "warning";
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Delete",
  cancelLabel = "Cancel",
  variant = "danger",
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const cancelRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (open) cancelRef.current?.focus();
  }, [open]);

  useEffect(() => {
    if (!open) return;
    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape") onCancel();
    }
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [open, onCancel]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-zinc-900/40 backdrop-blur-sm" onClick={onCancel} aria-hidden />
      <div
        className="relative mx-4 w-full max-w-sm overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-xl"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="confirm-title"
        aria-describedby={description ? "confirm-desc" : undefined}
      >
        <button
          type="button"
          onClick={onCancel}
          className="absolute top-3 right-3 rounded-lg p-1 text-zinc-400 transition hover:bg-zinc-100 hover:text-zinc-700"
          aria-label="Close"
        >
          <X className="h-4 w-4" />
        </button>

        <div className="flex flex-col items-center px-6 pt-6 pb-2 text-center">
          <div
            className={cn(
              "mb-3 rounded-2xl p-3 ring-1",
              variant === "danger"
                ? "bg-rose-50 ring-rose-200 text-rose-600"
                : "bg-amber-50 ring-amber-200 text-amber-600",
            )}
          >
            <AlertTriangle className="h-6 w-6" />
          </div>
          <h3 id="confirm-title" className="text-base font-semibold text-zinc-900">
            {title}
          </h3>
          {description && (
            <p id="confirm-desc" className="mt-1.5 max-w-xs text-sm text-zinc-600">
              {description}
            </p>
          )}
        </div>

        <div className="flex gap-3 px-6 pb-6 pt-4">
          <button
            ref={cancelRef}
            type="button"
            onClick={onCancel}
            className="flex-1 rounded-lg border border-zinc-200 bg-white px-4 py-2 text-sm font-medium text-zinc-700 transition hover:bg-zinc-50"
          >
            {cancelLabel}
          </button>
          <Button
            variant={variant === "danger" ? "destructive" : "brand"}
            className="flex-1"
            onClick={onConfirm}
          >
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}
