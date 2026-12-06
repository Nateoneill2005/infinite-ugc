/** /prompts — knowledge base browser.
 *
 * Two tabs:
 * 1. **Training Docs** — reads the .md/.txt training docs in prompts/
 *    (Kling Bible, Seedance Builder, viral styles, format templates, etc.)
 * 2. **Format Banks** — slot-fill explorer: pick a format, see hook/setting/CTA
 *    banks parsed from its template, copy any slot value or build a full prompt
 *    by combining them.
 */
import { useEffect, useMemo, useState } from "react";
import {
  BookOpen,
  Search,
  Copy,
  Sparkles,
  Library,
  Shuffle,
  FileText,
  Layers,
  Loader2,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  prompts as promptsApi,
  type KbDoc,
  type FormatBanks,
  type SlotFormat,
} from "@/lib/api";
import {
  Button,
  Card,
  EmptyState,
  Skeleton,
  Tabs,
  toast,
} from "@/components/ui";
import { GridPattern } from "@/components/magic";
import { cn } from "@/lib/cn";

const SLOT_FORMATS: {
  id: SlotFormat;
  label: string;
  description: string;
  example: string;
}[] = [
  {
    id: "phone_reveal",
    label: "Phone Reveal",
    description: "Excited girl-with-phone reveal — proven viral format",
    example: "Girl holding phone to camera, hyped monologue about discovery",
  },
  {
    id: "storytime_drama",
    label: "Storytime Drama",
    description: "Activity (makeup/skincare) + funny multi-beat drama story",
    example: "Doing makeup while telling a friend a viral group-chat story",
  },
  {
    id: "absurd_loop",
    label: "Absurd Loop",
    description: "Hard cuts + brainrot-tier chaos",
    example: "POV: your AI assistant develops a personality and demands rent",
  },
  {
    id: "meme_reaction",
    label: "Meme Reaction",
    description: "When-you / POV meme format with overlay punchline",
    example: "When the algorithm finally serves you the perfect product",
  },
];

export default function PromptsKB() {
  const [tab, setTab] = useState("docs");
  return (
    <div className="px-6 py-6 max-w-[1300px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-zinc-900 flex items-center gap-2">
          <BookOpen className="h-5 w-5 text-[#1e40af]" />
          Prompt Knowledge Base
        </h1>
        <p className="text-[13px] text-zinc-500 mt-1">
          1,500+ proven viral prompts + production training docs. Every script
          generation pulls from this.
        </p>
      </div>
      </BlurFade>

      <Tabs
        value={tab}
        onChange={setTab}
        options={[
          { id: "docs", label: "Training Docs" },
          { id: "banks", label: "Format Banks" },
        ]}
      />

      {tab === "docs" ? <TrainingDocsTab /> : <FormatBanksTab />}
    </div>
  );
}

// ── Tab 1: Training Docs ────────────────────────────────────────

function TrainingDocsTab() {
  const [docs, setDocs] = useState<KbDoc[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [content, setContent] = useState<string>("");
  const [loadingContent, setLoadingContent] = useState(false);
  const [q, setQ] = useState("");

  useEffect(() => {
    promptsApi.kb().then((all) => {
      setDocs(all);
      if (all.length > 0 && !selected) {
        const first = all.find((d) => d.kind === "training") ?? all[0];
        setSelected(first.filename);
      }
    });
  }, []);

  useEffect(() => {
    if (!selected) return;
    setLoadingContent(true);
    promptsApi
      .doc(selected)
      .then((d) => setContent(d.content))
      .catch(() => setContent("Failed to load doc."))
      .finally(() => setLoadingContent(false));
  }, [selected]);

  const filtered = useMemo(() => {
    if (!docs) return [];
    return q
      ? docs.filter(
          (d) =>
            d.filename.toLowerCase().includes(q.toLowerCase()) ||
            d.title.toLowerCase().includes(q.toLowerCase()),
        )
      : docs;
  }, [docs, q]);

  const training = filtered.filter((d) => d.kind === "training");
  const libraries = filtered.filter((d) => d.kind === "prompt_library");

  if (!docs) {
    return (
      <div className="grid grid-cols-[300px_1fr] gap-4">
        <Skeleton className="h-96" />
        <Skeleton className="h-96" />
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[320px_1fr] gap-4">
      {/* Sidebar list */}
      <div className="space-y-2">
        <div className="relative">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-zinc-500" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search docs..."
            className="input pl-8"
          />
        </div>

        {training.length > 0 && (
          <div>
            <div className="px-2 py-1.5 text-[10px] uppercase tracking-wider text-zinc-500 font-semibold flex items-center gap-1.5">
              <FileText className="h-2.5 w-2.5" /> Training Docs
              <span className="ml-auto text-zinc-700 tnum">
                {training.length}
              </span>
            </div>
            <div className="space-y-0.5">
              {training.map((d) => (
                <DocRow
                  key={d.filename}
                  doc={d}
                  active={d.filename === selected}
                  onSelect={() => setSelected(d.filename)}
                />
              ))}
            </div>
          </div>
        )}

        {libraries.length > 0 && (
          <div className="mt-3">
            <div className="px-2 py-1.5 text-[10px] uppercase tracking-wider text-zinc-500 font-semibold flex items-center gap-1.5">
              <Library className="h-2.5 w-2.5" /> Prompt Libraries
              <span className="ml-auto text-zinc-700 tnum">
                {libraries.length}
              </span>
            </div>
            <div className="space-y-0.5">
              {libraries.map((d) => (
                <DocRow
                  key={d.filename}
                  doc={d}
                  active={d.filename === selected}
                  onSelect={() => setSelected(d.filename)}
                />
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Reader */}
      <Card className="p-0 overflow-hidden min-h-[600px] flex flex-col">
        {selected && (
          <div className="flex items-center gap-2 px-4 h-11 border-b border-zinc-200 shrink-0">
            <FileText className="h-3.5 w-3.5 text-zinc-500" />
            <div className="text-[12.5px] font-medium text-zinc-800 truncate flex-1">
              {selected}
            </div>
            <button
              onClick={() => {
                navigator.clipboard.writeText(content);
                toast({ title: "Doc copied", tone: "emerald" });
              }}
              className="p-1.5 rounded-md text-zinc-500 hover:text-zinc-800 hover:bg-zinc-100 transition"
              title="Copy entire doc"
            >
              <Copy className="h-3 w-3" />
            </button>
          </div>
        )}
        <div className="flex-1 overflow-y-auto p-5">
          {loadingContent ? (
            <Skeleton className="h-96" />
          ) : (
            <pre className="text-[12px] leading-relaxed text-zinc-700 whitespace-pre-wrap font-mono text-pretty">
              {content}
            </pre>
          )}
        </div>
      </Card>
    </div>
  );
}

function DocRow({
  doc,
  active,
  onSelect,
}: {
  doc: KbDoc;
  active: boolean;
  onSelect: () => void;
}) {
  return (
    <button
      onClick={onSelect}
      className={cn(
        "w-full text-left px-2 py-1.5 rounded-md transition group",
        active
          ? "bg-zinc-900/[0.1] text-zinc-900"
          : "text-zinc-400 hover:bg-zinc-100 hover:text-zinc-800",
      )}
    >
      <div className="text-[12px] font-medium truncate">
        {prettyTitle(doc.filename, doc.title)}
      </div>
      <div className="flex items-center gap-2 mt-0.5 text-[10px] text-zinc-600 tnum">
        <span>{doc.size_kb} KB</span>
        <span>·</span>
        <span className="font-mono">{doc.filename}</span>
      </div>
    </button>
  );
}

function prettyTitle(filename: string, title: string): string {
  // Strip leading numeric/special chars + use filename if title unhelpful
  const cleaned = title.replace(/^[0-9# ]+/, "").trim();
  if (cleaned.length < 5) {
    return filename.replace(/\.(md|txt)$/, "").replace(/_/g, " ");
  }
  return cleaned;
}

// ── Tab 2: Format Banks (slot fillers) ──────────────────────────

function FormatBanksTab() {
  const [format, setFormat] = useState<SlotFormat>("phone_reveal");
  const [banks, setBanks] = useState<FormatBanks | null>(null);
  const [loading, setLoading] = useState(false);

  // Selected slots
  const [hook, setHook] = useState<string | null>(null);
  const [setting, setSetting] = useState<string | null>(null);
  const [cta, setCta] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setBanks(null);
    setHook(null);
    setSetting(null);
    setCta(null);
    promptsApi
      .formatBanks(format)
      .then(setBanks)
      .finally(() => setLoading(false));
  }, [format]);

  function randomize() {
    if (!banks) return;
    const pick = <T,>(arr: T[]) =>
      arr.length > 0 ? arr[Math.floor(Math.random() * arr.length)] : null;
    setHook(pick(banks.hooks));
    setSetting(pick(banks.settings.length ? banks.settings : banks.activities));
    setCta(pick(banks.ctas));
  }

  const composed = useMemo(() => {
    const parts: string[] = [];
    if (setting) parts.push(`Setting: ${setting}`);
    if (hook) parts.push(`Hook: "${hook}"`);
    parts.push("[middle: 3-4 sentences of escalating story / excitement]");
    if (cta) parts.push(`CTA: "${cta}"`);
    return parts.join("\n\n");
  }, [hook, setting, cta]);

  const activeFormat = SLOT_FORMATS.find((f) => f.id === format)!;

  return (
    <div className="space-y-4">
      {/* Format picker */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {SLOT_FORMATS.map((f) => (
          <button
            key={f.id}
            onClick={() => setFormat(f.id)}
            className={cn(
              "relative text-left p-4 rounded-xl ring-1 transition overflow-hidden",
              format === f.id
                ? "bg-zinc-900/[0.08] ring-zinc-400"
                : "bg-ink-900/40 hover:bg-ink-900/60 ring-zinc-200",
            )}
          >
            {format === f.id && <GridPattern className="opacity-30" />}
            <div className="relative">
              <div className="text-[13px] font-semibold text-zinc-900">
                {f.label}
              </div>
              <div className="text-[11.5px] text-zinc-500 mt-1 line-clamp-2">
                {f.description}
              </div>
            </div>
          </button>
        ))}
      </div>

      {/* Banks + composition */}
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_360px] gap-4">
        {/* Left: 3 columns of slots */}
        {loading || !banks ? (
          <Card className="p-5">
            <Skeleton className="h-80" />
          </Card>
        ) : (
          <Card className="p-0 overflow-hidden">
            <div className="px-4 h-11 flex items-center gap-2 border-b border-zinc-200">
              <Layers className="h-3.5 w-3.5 text-[#1e40af]" />
              <div className="text-[12.5px] font-semibold text-zinc-800">
                {activeFormat.label} — Slot Banks
              </div>
              <span className="text-[11px] text-zinc-500 ml-1">
                ({banks.hooks.length + banks.settings.length + banks.activities.length + banks.ctas.length} options)
              </span>
              <div className="flex-1" />
              <Button
                variant="secondary"
                size="sm"
                icon={<Shuffle className="h-3 w-3" />}
                onClick={randomize}
              >
                Randomize
              </Button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 divide-x divide-zinc-100">
              <SlotColumn
                label="Hooks"
                count={banks.hooks.length}
                items={banks.hooks}
                value={hook}
                onPick={setHook}
              />
              <SlotColumn
                label={banks.settings.length ? "Settings" : "Activities"}
                count={banks.settings.length || banks.activities.length}
                items={banks.settings.length ? banks.settings : banks.activities}
                value={setting}
                onPick={setSetting}
              />
              <SlotColumn
                label="CTAs"
                count={banks.ctas.length}
                items={banks.ctas}
                value={cta}
                onPick={setCta}
              />
            </div>
          </Card>
        )}

        {/* Right: composed prompt panel */}
        <Card className="p-4 sticky top-4 self-start">
          <div className="flex items-center gap-2 mb-3">
            <Sparkles className="h-3.5 w-3.5 text-[#1e40af]" />
            <div className="text-[12.5px] font-semibold text-zinc-800">
              Composed prompt
            </div>
          </div>
          <div className="text-[11.5px] text-zinc-500 mb-3">
            Pick a hook, setting, and CTA to build a slot-filled prompt.
          </div>
          {composed ? (
            <pre className="text-[12px] leading-relaxed text-zinc-800 whitespace-pre-wrap p-3 rounded-lg bg-black/30 ring-1 ring-inset ring-white/[0.04] font-mono">
              {composed}
            </pre>
          ) : (
            <div className="text-[12px] text-zinc-600 italic py-6 text-center">
              Make picks on the left
            </div>
          )}
          <div className="flex items-center gap-2 mt-3">
            <Button
              variant="primary"
              size="sm"
              icon={<Copy className="h-3 w-3" />}
              onClick={() => {
                if (!composed) return;
                navigator.clipboard.writeText(composed);
                toast({ title: "Copied to clipboard", tone: "emerald" });
              }}
              disabled={!hook && !setting && !cta}
            >
              Copy
            </Button>
            {(hook || setting || cta) && (
              <button
                onClick={() => {
                  setHook(null);
                  setSetting(null);
                  setCta(null);
                }}
                className="text-[11px] text-zinc-500 hover:text-zinc-800 transition"
              >
                Clear
              </button>
            )}
          </div>

          <div className="mt-4 pt-3 border-t border-white/[0.04] text-[10.5px] text-zinc-600">
            Tip: drop the composed prompt into Generate → Concept and we'll
            expand it into a full scene-by-scene script.
          </div>
        </Card>
      </div>

      {/* Empty state when banks are empty */}
      {banks && banks.hooks.length === 0 && banks.ctas.length === 0 && (
        <Card className="p-0">
          <EmptyState
            icon={<Loader2 className="h-6 w-6" />}
            title="No banks parsed yet"
            description="This format's template is missing or unstructured. Check the corresponding _template.md file."
          />
        </Card>
      )}
    </div>
  );
}

function SlotColumn({
  label,
  count,
  items,
  value,
  onPick,
}: {
  label: string;
  count: number;
  items: string[];
  value: string | null;
  onPick: (v: string) => void;
}) {
  return (
    <div className="p-3">
      <div className="px-1 py-1.5 text-[10px] uppercase tracking-wider text-zinc-500 font-semibold flex items-center justify-between">
        <span>{label}</span>
        <span className="text-zinc-700 tnum">{count}</span>
      </div>
      <div className="space-y-1 max-h-[480px] overflow-y-auto pr-1">
        {items.length === 0 ? (
          <div className="text-[11px] text-zinc-700 italic py-3 px-1">
            No {label.toLowerCase()} parsed.
          </div>
        ) : (
          items.map((it, i) => (
            <button
              key={i}
              onClick={() => onPick(it)}
              className={cn(
                "w-full text-left p-2 rounded-md text-[11.5px] leading-snug transition",
                value === it
                  ? "bg-zinc-900/[0.12] text-zinc-900 ring-1 ring-inset ring-zinc-300"
                  : "text-zinc-700 hover:bg-zinc-100",
              )}
            >
              {it}
            </button>
          ))
        )}
      </div>
    </div>
  );
}