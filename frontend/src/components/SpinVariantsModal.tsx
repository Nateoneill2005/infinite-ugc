/** Modal to spin hook/angle/format/episode variants from a winning ad. */
import { useState } from "react";
import { Loader2, Sparkles, X } from "lucide-react";
import { winningAds, type WinningAd } from "@/lib/api";
import { Button, toast } from "@/components/ui";
import { cn } from "@/lib/cn";

const COUNT_OPTIONS = [5, 10, 20] as const;
const DIMENSIONS = [
  { id: "hook", label: "Hooks" },
  { id: "angle", label: "Angles" },
  { id: "format", label: "Formats" },
  { id: "episode", label: "Episodes" },
] as const;

export type SpinVariantsModalProps = {
  winning: WinningAd | null;
  open: boolean;
  onClose: () => void;
  onComplete?: () => void;
};

export function SpinVariantsModal({
  winning,
  open,
  onClose,
  onComplete,
}: SpinVariantsModalProps) {
  const [count, setCount] = useState<number>(10);
  const [dims, setDims] = useState<string[]>(["hook", "angle", "format"]);
  const [autoGenerate, setAutoGenerate] = useState(true);
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<
    Array<{ variant_type: string; dimension_value: string | null }>
  >([]);

  if (!open || !winning) return null;

  function toggleDim(id: string) {
    setDims((prev) =>
      prev.includes(id) ? prev.filter((d) => d !== id) : [...prev, id],
    );
  }

  async function handleSpin() {
    if (!winning) return;
    if (dims.length === 0) {
      toast({ title: "Pick at least one dimension", tone: "amber" });
      return;
    }
    setBusy(true);
    setPreview([]);
    try {
      const res = await winningAds.spinVariants(winning.id, {
        count,
        dimensions: dims,
        auto_generate: autoGenerate,
      });
      setPreview(
        res.variants.map((v) => ({
          variant_type: v.variant_type,
          dimension_value: v.dimension_value,
        })),
      );
      toast({
        title: `${res.variant_count} variants ${autoGenerate ? "created" : "previewed"}`,
        tone: "emerald",
      });
      onComplete?.();
    } catch (e) {
      toast({
        title: "Spin failed",
        description: e instanceof Error ? e.message : String(e),
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm">
      <div className="w-full max-w-lg rounded-2xl border border-zinc-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between px-5 py-4 border-b border-zinc-200">
          <div>
            <h2 className="text-[15px] font-semibold text-zinc-900">Spin variants</h2>
            <p className="text-[11px] text-zinc-500 mt-0.5 truncate max-w-[320px]">
              From: {winning.title}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-md text-zinc-500 hover:text-zinc-800 hover:bg-zinc-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="px-5 py-4 space-y-4">
          <div>
            <div className="text-[11px] font-medium text-zinc-400 mb-2">Variant count</div>
            <div className="flex gap-2">
              {COUNT_OPTIONS.map((n) => (
                <button
                  key={n}
                  type="button"
                  onClick={() => setCount(n)}
                  className={cn(
                    "flex-1 py-2 rounded-lg text-[12px] font-medium border transition",
                    count === n
                      ? "border-violet-500/50 bg-zinc-100 text-zinc-800"
                      : "border-zinc-200 text-zinc-400 hover:text-zinc-800",
                  )}
                >
                  {n}
                </button>
              ))}
            </div>
          </div>

          <div>
            <div className="text-[11px] font-medium text-zinc-400 mb-2">Dimensions</div>
            <div className="flex flex-wrap gap-2">
              {DIMENSIONS.map((d) => (
                <button
                  key={d.id}
                  type="button"
                  onClick={() => toggleDim(d.id)}
                  className={cn(
                    "px-3 py-1.5 rounded-lg text-[11px] font-medium border transition",
                    dims.includes(d.id)
                      ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                      : "border-zinc-200 text-zinc-500",
                  )}
                >
                  {d.label}
                </button>
              ))}
            </div>
          </div>

          <label className="flex items-center gap-2 text-[12px] text-zinc-700 cursor-pointer">
            <input
              type="checkbox"
              checked={autoGenerate}
              onChange={(e) => setAutoGenerate(e.target.checked)}
              className="rounded border-white/20"
            />
            Auto-create hooks, creatives, or episode drafts
          </label>

          {preview.length > 0 && (
            <div className="max-h-40 overflow-y-auto rounded-lg border border-zinc-200 bg-zinc-50 p-3 space-y-1.5">
              {preview.map((p, i) => (
                <div key={i} className="text-[11px] text-zinc-400">
                  <span className="text-zinc-700 uppercase text-[10px]">{p.variant_type}</span>
                  {" — "}
                  <span className="text-zinc-700">{p.dimension_value || "—"}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="flex justify-end gap-2 px-5 py-4 border-t border-zinc-200">
          <Button variant="ghost" size="sm" onClick={onClose}>
            Close
          </Button>
          <Button
            variant="primary"
            size="sm"
            loading={busy}
            icon={!busy ? <Sparkles className="h-3.5 w-3.5" /> : <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            onClick={handleSpin}
          >
            Spin {count} variants
          </Button>
        </div>
      </div>
    </div>
  );
}
