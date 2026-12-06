/** Hook A/B variants generator — surfaced under Generate concept editor.
 *
 * Uses /api/scripts/hook_variants which leverages the prompt KB
 * (Kling Bible, viral 2026 styles, slot-fillable format templates).
 */
import { useState } from "react";
import { Wand2, Copy, TrendingUp, Loader2, Sparkles } from "lucide-react";
import { hooks as hooksApi, type HookVariant } from "@/lib/api";
import { Button, toast } from "@/components/ui";
import { cn } from "@/lib/cn";

interface Props {
  concept: string;
  studio: string;
  onPick?: (hook: string) => void;
}

export function HookVariants({ concept, studio, onPick }: Props) {
  const [variants, setVariants] = useState<HookVariant[] | null>(null);
  const [busy, setBusy] = useState(false);

  async function generate() {
    if (!concept.trim()) {
      toast({
        title: "Need a concept first",
        description: "Write your idea above, then we'll write 5 hooks for it.",
        tone: "amber",
      });
      return;
    }
    setBusy(true);
    try {
      const r = await hooksApi.variants(concept, { n: 5, studio });
      // Sort by heuristic score
      const sorted = [...r.variants].sort(
        (a, b) => b.score_estimate - a.score_estimate,
      );
      setVariants(sorted);
    } catch (e) {
      toast({
        title: "Couldn't generate hooks",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  function copy(h: string) {
    navigator.clipboard.writeText(h);
    toast({ title: "Hook copied", tone: "emerald" });
  }

  if (!variants) {
    return (
      <Button
        variant="ghost"
        size="sm"
        icon={busy ? <Loader2 className="h-3 w-3 animate-spin" /> : <Wand2 className="h-3 w-3" />}
        onClick={generate}
        disabled={busy || !concept.trim()}
      >
        {busy ? "Writing 5 hooks..." : "Suggest 5 hooks (A/B)"}
      </Button>
    );
  }

  return (
    <div className="mt-3 p-3 rounded-xl bg-zinc-50 ring-1 ring-inset ring-white/[0.04]">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-zinc-500 font-semibold">
          <Sparkles className="h-3 w-3 text-[#1e40af]" />
          Hook A/B variants
        </div>
        <button
          onClick={generate}
          className="text-[10.5px] text-zinc-500 hover:text-zinc-800 transition"
          disabled={busy}
        >
          {busy ? "..." : "Regenerate"}
        </button>
      </div>

      <div className="space-y-1.5">
        {variants.map((v, i) => (
          <HookRow
            key={i}
            variant={v}
            isTop={i === 0}
            onCopy={() => copy(v.hook)}
            onPick={onPick ? () => onPick(v.hook) : undefined}
          />
        ))}
      </div>

      <div className="mt-3 pt-2 border-t border-white/[0.04] text-[10.5px] text-zinc-600">
        Scores are heuristic estimates. Length 8-15 words, curiosity words, and
        numbers boost the score.
      </div>
    </div>
  );
}

function HookRow({
  variant,
  isTop,
  onCopy,
  onPick,
}: {
  variant: HookVariant;
  isTop: boolean;
  onCopy: () => void;
  onPick?: () => void;
}) {
  const score = variant.score_estimate;
  const tone =
    score >= 75
      ? "emerald"
      : score >= 60
        ? "violet"
        : score >= 45
          ? "amber"
          : "rose";

  const toneClass: Record<string, string> = {
    emerald: "text-emerald-400 bg-emerald-500/[0.08]",
    violet: "text-[#1e40af] bg-zinc-900/[0.08]",
    amber: "text-amber-400 bg-amber-500/[0.08]",
    rose: "text-rose-400 bg-rose-500/[0.08]",
  };

  return (
    <div
      className={cn(
        "group flex items-start gap-3 p-2.5 rounded-lg transition",
        isTop
          ? "bg-zinc-100 ring-1 ring-inset ring-zinc-300"
          : "bg-zinc-50 hover:bg-zinc-100",
      )}
    >
      {/* Score chip */}
      <div
        className={cn(
          "shrink-0 px-2 h-6 rounded-md text-[11px] font-semibold tabular-nums flex items-center gap-1",
          toneClass[tone],
        )}
        title="Heuristic hook score"
      >
        <TrendingUp className="h-2.5 w-2.5" />
        {score}
      </div>

      {/* Hook text */}
      <div className="flex-1 min-w-0 text-[12.5px] leading-snug text-zinc-800">
        {variant.hook}
        {isTop && (
          <span className="ml-2 text-[9.5px] uppercase tracking-wider text-[#1e40af] font-semibold">
            top
          </span>
        )}
      </div>

      {/* Actions */}
      <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition shrink-0">
        {onPick && (
          <button
            onClick={onPick}
            title="Use this hook"
            className="px-2 h-6 rounded-md bg-zinc-100 hover:bg-zinc-200 text-zinc-800 text-[10.5px] font-medium transition"
          >
            Use
          </button>
        )}
        <button
          onClick={onCopy}
          title="Copy"
          className="p-1 rounded-md text-zinc-500 hover:text-zinc-800 hover:bg-zinc-100 transition"
        >
          <Copy className="h-3 w-3" />
        </button>
      </div>
    </div>
  );
}
