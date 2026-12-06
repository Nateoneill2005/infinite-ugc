/** Caption Styles — browse, preview, and customize subtitle styles for video generation. */
import { useState } from "react";
import { Check, Copy } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  CAPTION_STYLES,
  CAPTION_CATEGORIES,
  type CaptionStyle,
  type CaptionPosition,
} from "@/lib/captions";
import { Card, SectionHeader, toast } from "@/components/ui";

type CategoryFilter = CaptionStyle["category"] | "all";

export default function CaptionStylesPage() {
  const [filter, setFilter] = useState<CategoryFilter>("all");
  const [selected, setSelected] = useState<string | null>(null);

  const styles =
    filter === "all"
      ? CAPTION_STYLES
      : CAPTION_STYLES.filter((s) => s.category === filter);

  function handleCopy(style: CaptionStyle) {
    navigator.clipboard.writeText(JSON.stringify(style, null, 2));
    toast({ title: `Copied "${style.label}" config`, tone: "emerald" });
  }

  return (
    <div className="px-6 py-6 max-w-[1200px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Caption Styles
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            {CAPTION_STYLES.length} styles across {CAPTION_CATEGORIES.length}{" "}
            categories — pick a style for your video captions
          </p>
        </div>
      </div>
      </BlurFade>

      {/* Category filter */}
      <div className="flex items-center gap-1.5 flex-wrap">
        <button
          onClick={() => setFilter("all")}
          className={`px-3 py-1.5 rounded-lg text-[11px] font-semibold transition ${
            filter === "all"
              ? "bg-zinc-100 text-zinc-700 ring-1 ring-zinc-300"
              : "bg-zinc-100 text-zinc-400 hover:bg-zinc-100"
          }`}
        >
          All ({CAPTION_STYLES.length})
        </button>
        {CAPTION_CATEGORIES.map((cat) => {
          const count = CAPTION_STYLES.filter(
            (s) => s.category === cat.id,
          ).length;
          return (
            <button
              key={cat.id}
              onClick={() => setFilter(cat.id)}
              className={`px-3 py-1.5 rounded-lg text-[11px] font-semibold transition ${
                filter === cat.id
                  ? "bg-zinc-100 text-zinc-700 ring-1 ring-zinc-300"
                  : "bg-zinc-100 text-zinc-400 hover:bg-zinc-100"
              }`}
            >
              {cat.label} ({count})
            </button>
          );
        })}
      </div>

      {/* Style grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
        {styles.map((style) => {
          const isSelected = selected === style.id;
          return (
            <div
              key={style.id}
              role="button"
              tabIndex={0}
              onClick={() => setSelected(isSelected ? null : style.id)}
              onKeyDown={(e) => e.key === "Enter" && setSelected(isSelected ? null : style.id)}
              className={`surface overflow-hidden cursor-pointer transition ${
                isSelected ? "ring-2 ring-violet-500" : "hover:ring-1 hover:ring-white/[0.1]"
              }`}
            >
              {/* Preview phone mockup */}
              <div className="relative w-full aspect-[9/16] bg-gradient-to-b from-zinc-900 to-zinc-950 overflow-hidden">
                {/* Simulated video background */}
                <div className="absolute inset-0 bg-gradient-to-br from-zinc-800/50 to-zinc-900/80" />

                {/* Caption preview */}
                <CaptionPreview style={style} />

                {/* Category badge */}
                <div className="absolute top-2 left-2">
                  <span className="text-[8px] px-1.5 py-0.5 rounded-full bg-black/60 text-zinc-700 font-semibold uppercase tracking-wider">
                    {style.category}
                  </span>
                </div>

                {/* Selection check */}
                {isSelected && (
                  <div className="absolute top-2 right-2 p-1 rounded-full bg-zinc-900">
                    <Check className="h-3 w-3 text-white" />
                  </div>
                )}
              </div>

              {/* Info */}
              <div className="p-3 space-y-1.5">
                <div className="flex items-center justify-between">
                  <h3 className="text-[12px] font-semibold text-zinc-900">
                    {style.label}
                  </h3>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      handleCopy(style);
                    }}
                    className="p-1 text-zinc-600 hover:text-zinc-700 transition"
                  >
                    <Copy className="h-3 w-3" />
                  </button>
                </div>
                <div className="flex flex-wrap gap-1">
                  <Tag>{style.font}</Tag>
                  <Tag>{style.fontSize}px</Tag>
                  <Tag>{style.position}</Tag>
                  {style.animation !== "none" && <Tag>{style.animation}</Tag>}
                  {style.uppercase && <Tag>UPPERCASE</Tag>}
                  {style.bgBox && <Tag>bg box</Tag>}
                  {style.highlightColor && <Tag>highlight</Tag>}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Customizer panel */}
      {selected && (
        <Card className="p-5 space-y-4">
          <SectionHeader
            title="Style Details"
            description="Full config for the selected caption style"
          />
          {(() => {
            const s = CAPTION_STYLES.find((x) => x.id === selected);
            if (!s) return null;
            return (
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                <DetailRow label="Font" value={s.font} />
                <DetailRow label="Size" value={`${s.fontSize}px`} />
                <DetailRow label="Position" value={s.position} />
                <DetailRow label="Animation" value={s.animation} />
                <DetailRow label="Primary" value={s.primaryColor} color={s.primaryColor} />
                <DetailRow label="Outline" value={s.outlineColor} color={s.outlineColor} />
                <DetailRow label="Outline Width" value={`${s.outlineWidth}px`} />
                <DetailRow label="Shadow" value={`${s.shadowDepth}px`} />
                <DetailRow label="Bold" value={s.bold ? "Yes" : "No"} />
                <DetailRow label="Italic" value={s.italic ? "Yes" : "No"} />
                <DetailRow label="Uppercase" value={s.uppercase ? "Yes" : "No"} />
                <DetailRow label="Words/Group" value={String(s.wordsPerGroup)} />
                <DetailRow label="Letter Spacing" value={`${s.letterSpacing}px`} />
                {s.highlightColor && (
                  <DetailRow label="Highlight" value={s.highlightColor} color={s.highlightColor} />
                )}
                {s.bgBox && s.bgColor && (
                  <DetailRow label="BG Color" value={s.bgColor} />
                )}
              </div>
            );
          })()}
        </Card>
      )}
    </div>
  );
}

function CaptionPreview({ style }: { style: CaptionStyle }) {
  const positionClasses: Record<CaptionPosition, string> = {
    "bottom-center": "bottom-4 left-1/2 -translate-x-1/2 text-center",
    center: "top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 text-center",
    "top-center": "top-4 left-1/2 -translate-x-1/2 text-center",
    "bottom-left": "bottom-4 left-3",
    "bottom-right": "bottom-4 right-3",
    "top-left": "top-4 left-3",
    "top-right": "top-4 right-3",
  };

  const scale = 0.45;
  const fontSize = Math.round(style.fontSize * scale);
  const outlineW = Math.max(1, Math.round(style.outlineWidth * scale));
  const shadow = style.shadowDepth
    ? `${style.shadowDepth}px ${style.shadowDepth}px ${style.shadowDepth * 2}px rgba(0,0,0,0.8)`
    : "none";

  const textStyle: React.CSSProperties = {
    fontSize: `${fontSize}px`,
    fontWeight: style.bold ? 900 : 400,
    fontStyle: style.italic ? "italic" : "normal",
    letterSpacing: `${style.letterSpacing * scale}px`,
    color: style.highlightColor || style.primaryColor,
    WebkitTextStroke: `${outlineW}px ${style.outlineColor}`,
    textShadow: shadow,
    lineHeight: 1.2,
    paintOrder: "stroke fill",
    maxWidth: "90%",
  };

  const wrapperStyle: React.CSSProperties = style.bgBox && style.bgColor
    ? {
        background: style.bgColor,
        padding: "4px 10px",
        borderRadius: "6px",
      }
    : {};

  const text = style.uppercase
    ? style.preview.toUpperCase()
    : style.preview;

  return (
    <div className={`absolute ${positionClasses[style.position]}`}>
      <div style={wrapperStyle}>
        <span style={textStyle}>{text}</span>
      </div>
    </div>
  );
}

function Tag({ children }: { children: React.ReactNode }) {
  return (
    <span className="text-[8px] px-1.5 py-0.5 rounded bg-zinc-100 text-zinc-500 font-medium">
      {children}
    </span>
  );
}

function DetailRow({
  label,
  value,
  color,
}: {
  label: string;
  value: string;
  color?: string;
}) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider w-20 shrink-0">
        {label}
      </span>
      <div className="flex items-center gap-1.5">
        {color && (
          <div
            className="w-3 h-3 rounded-sm ring-1 ring-white/[0.1]"
            style={{ backgroundColor: color }}
          />
        )}
        <span className="text-[11px] text-zinc-700 font-mono">{value}</span>
      </div>
    </div>
  );
}