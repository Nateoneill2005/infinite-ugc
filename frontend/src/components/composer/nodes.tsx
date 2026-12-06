/** Custom node renderers for the Variant Composer canvas. */
import { useEffect, useState } from "react";
import { Handle, Position, type NodeProps, type Node } from "@xyflow/react";
import {
  User,
  Sparkles,
  AlignLeft,
  Megaphone,
  ShoppingBag,
  MapPin,
  Zap,
  X,
  ChevronDown,
} from "lucide-react";
import {
  apiMediaUrl,
  characters as charsApi,
  clones as clonesApi,
  type Character,
  type Clone,
} from "@/lib/api";
import {
  NODE_KINDS_META,
  type CharacterNodeData,
  type TextNodeData,
  type GenerateNodeData,
} from "@/lib/composer";
import { STUDIOS } from "@/lib/studios";
import { AI_MODELS, OUTPUT_FORMATS, findModel, findFormat } from "@/lib/formats";
import { cn } from "@/lib/cn";

// ── Shared chrome ──────────────────────────────────────────────

function NodeShell({
  kind,
  selected,
  children,
  onDelete,
  hasInput = true,
  hasOutput = true,
}: {
  kind: keyof typeof NODE_KINDS_META;
  selected: boolean;
  children: React.ReactNode;
  onDelete?: () => void;
  hasInput?: boolean;
  hasOutput?: boolean;
}) {
  const meta = NODE_KINDS_META[kind];
  return (
    <div
      className={cn(
        "group relative w-[260px] rounded-xl ring-1 ring-inset bg-ink-900/90 backdrop-blur-md shadow-lg shadow-black/20 transition",
        selected
          ? "ring-violet-500/60 shadow-glow-violet"
          : "ring-zinc-200",
      )}
    >
      {hasInput && (
        <Handle
          type="target"
          position={Position.Left}
          className="!w-3 !h-3 !bg-white/20 !border-2 !border-white/40 hover:!bg-white/40 !transition-colors"
        />
      )}
      {hasOutput && (
        <Handle
          type="source"
          position={Position.Right}
          className="!w-3 !h-3 !bg-violet-400 !border-2 !border-violet-300/50 !shadow-[0_0_8px_rgba(167,139,250,0.4)] hover:!bg-violet-300 !transition-colors"
        />
      )}

      {/* Header strip with gradient */}
      <div
        className={cn(
          "flex items-center gap-1.5 px-2.5 py-1.5 rounded-t-xl bg-gradient-to-r text-white",
          meta.accent,
        )}
      >
        <NodeIcon kind={kind} />
        <span className="text-[11px] uppercase tracking-wider font-semibold">
          {meta.label}
        </span>
        {onDelete && (
          <button
            onClick={(e) => {
              e.stopPropagation();
              onDelete();
            }}
            className="ml-auto p-0.5 rounded opacity-0 group-hover:opacity-100 hover:bg-white/20 transition"
            title="Delete"
          >
            <X className="h-3 w-3" />
          </button>
        )}
      </div>

      {children}
    </div>
  );
}

function NodeIcon({ kind }: { kind: keyof typeof NODE_KINDS_META }) {
  const map = {
    character: User,
    hook: Sparkles,
    body: AlignLeft,
    cta: Megaphone,
    product: ShoppingBag,
    setting: MapPin,
    generate: Zap,
  } as const;
  const Icon = map[kind];
  return <Icon className="h-3 w-3" strokeWidth={2.5} />;
}

// ── Character node ─────────────────────────────────────────────

export function CharacterNode({
  id,
  data,
  selected,
}: NodeProps<Node<CharacterNodeData>>) {
  const [chars, setChars] = useState<Character[] | null>(null);
  const [clonesList, setClonesList] = useState<Clone[] | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (open && !chars) {
      charsApi.list().then(setChars).catch(() => setChars([]));
      clonesApi.list().then(setClonesList).catch(() => setClonesList([]));
    }
  }, [open, chars]);

  function pick(c: Character) {
    window.dispatchEvent(
      new CustomEvent("composer-node-update", {
        detail: {
          id,
          data: {
            kind: "character",
            character_id: c.id,
            clone_id: undefined,
            name: c.name,
            thumbnail_path: c.reference_image_path ?? undefined,
          },
        },
      }),
    );
    setOpen(false);
  }

  function pickClone(cl: Clone) {
    const firstFace = cl.assets.find((a) => a.asset_type === "face");
    window.dispatchEvent(
      new CustomEvent("composer-node-update", {
        detail: {
          id,
          data: {
            kind: "character",
            character_id: undefined,
            clone_id: cl.id,
            name: cl.name,
            thumbnail_path: firstFace
              ? `/clones/${cl.id}/assets/${firstFace.id}/file`
              : undefined,
          },
        },
      }),
    );
    setOpen(false);
  }

  const isClone = !!data.clone_id;

  return (
    <NodeShell
      kind="character"
      selected={selected ?? false}
      hasInput={false}
      onDelete={() => emitDelete(id)}
    >
      <div className="p-3">
        {data.name ? (
          <div className="flex items-center gap-2">
            <div className={`h-10 w-10 rounded-lg bg-zinc-800 ring-1 overflow-hidden flex items-center justify-center text-zinc-600 ${
              isClone ? "ring-zinc-300" : "ring-zinc-200"
            }`}>
              {data.thumbnail_path ? (
                <img
                  src={apiMediaUrl(
                    `/api${data.thumbnail_path.startsWith("/") ? data.thumbnail_path : "/" + data.thumbnail_path}`,
                  )}
                  alt={data.name}
                  className="h-full w-full object-cover"
                />
              ) : (
                <User className="h-4 w-4" />
              )}
            </div>
            <div className="flex-1 min-w-0">
              <div className="text-[12px] font-semibold text-zinc-900 truncate">
                {data.name}
              </div>
              <div className="flex items-center gap-1.5">
                {isClone && (
                  <span className="text-[9px] px-1 py-px rounded bg-zinc-100 text-zinc-700 ring-1 ring-zinc-200">
                    Clone
                  </span>
                )}
                <button
                  onClick={() => setOpen(true)}
                  className="text-[10px] text-zinc-500 hover:text-zinc-800 transition"
                >
                  Change
                </button>
              </div>
            </div>
          </div>
        ) : (
          <button
            onClick={() => setOpen(true)}
            className="w-full text-[12px] text-zinc-400 hover:text-zinc-900 hover:bg-zinc-100 rounded-md py-2 transition flex items-center justify-center gap-1.5"
          >
            <ChevronDown className="h-3 w-3" />
            Pick a character
          </button>
        )}

        {open && (
          <div className="mt-2 max-h-52 overflow-y-auto space-y-0.5 nodrag">
            {chars === null ? (
              <div className="text-[10.5px] text-zinc-600 italic py-2 text-center">
                Loading...
              </div>
            ) : (
              <>
                {/* Clones section */}
                {clonesList && clonesList.length > 0 && (
                  <>
                    <div className="text-[9px] uppercase tracking-wider text-[#1e40af] font-semibold px-1.5 pt-1 pb-0.5">
                      Clones
                    </div>
                    {clonesList.map((cl) => {
                      const face = cl.assets.find((a) => a.asset_type === "face");
                      return (
                        <button
                          key={`clone-${cl.id}`}
                          onClick={() => pickClone(cl)}
                          className="w-full flex items-center gap-2 p-1.5 rounded-md hover:bg-zinc-900/[0.08] transition text-left"
                        >
                          <div className="h-6 w-6 rounded bg-zinc-800 ring-1 ring-zinc-200 shrink-0 overflow-hidden">
                            {face && (
                              <img
                                src={clonesApi.assetUrl(cl.id, face.id)}
                                alt={cl.name}
                                className="h-full w-full object-cover"
                              />
                            )}
                          </div>
                          <span className="text-[11px] text-zinc-700 truncate">
                            {cl.name}
                          </span>
                          <span className="text-[9px] px-1 py-px rounded bg-zinc-100 text-zinc-700 ml-auto shrink-0">
                            Clone
                          </span>
                        </button>
                      );
                    })}
                  </>
                )}

                {/* Characters section */}
                {chars.length > 0 && (
                  <>
                    <div className="text-[9px] uppercase tracking-wider text-zinc-500 font-semibold px-1.5 pt-1.5 pb-0.5">
                      Characters
                    </div>
                    {chars.map((c) => (
                      <button
                        key={`char-${c.id}`}
                        onClick={() => pick(c)}
                        className="w-full flex items-center gap-2 p-1.5 rounded-md hover:bg-zinc-100 transition text-left"
                      >
                        <div className="h-6 w-6 rounded bg-zinc-800 ring-1 ring-zinc-200 shrink-0 overflow-hidden">
                          {c.reference_image_path && (
                            <img
                              src={apiMediaUrl(`/api/${c.reference_image_path}`)}
                              alt={c.name}
                              className="h-full w-full object-cover"
                            />
                          )}
                        </div>
                        <span className="text-[11px] text-zinc-700 truncate">
                          {c.name}
                        </span>
                      </button>
                    ))}
                  </>
                )}

                {chars.length === 0 && (!clonesList || clonesList.length === 0) && (
                  <div className="text-[10.5px] text-zinc-600 italic py-2 text-center">
                    No characters or clones
                  </div>
                )}
              </>
            )}
          </div>
        )}
      </div>
    </NodeShell>
  );
}

// ── Text-based nodes (Hook, Body, CTA, Product, Setting) ───────

export function TextNode({
  id,
  data,
  selected,
}: NodeProps<Node<TextNodeData>>) {
  function update(text: string) {
    window.dispatchEvent(
      new CustomEvent("composer-node-update", {
        detail: { id, data: { ...data, text } },
      }),
    );
  }

  const rows = data.kind === "body" ? 4 : data.kind === "hook" ? 2 : 2;

  return (
    <NodeShell
      kind={data.kind}
      selected={selected ?? false}
      onDelete={() => emitDelete(id)}
    >
      <div className="p-2">
        <textarea
          value={data.text}
          onChange={(e) => update(e.target.value)}
          rows={rows}
          className="w-full bg-transparent text-[11.5px] text-zinc-800 focus:outline-none resize-none placeholder-zinc-600 nodrag leading-snug"
          placeholder="Type here..."
        />
        <div className="mt-1 flex items-center justify-between text-[10px] text-zinc-600 tnum">
          <span>{data.text.length} chars</span>
          <span>{data.text.split(/\s+/).filter(Boolean).length} words</span>
        </div>
      </div>
    </NodeShell>
  );
}

// ── Generate sink node ─────────────────────────────────────────

export function GenerateNode({
  id,
  data,
  selected,
}: NodeProps<Node<GenerateNodeData>>) {
  function update(patch: Partial<GenerateNodeData>) {
    window.dispatchEvent(
      new CustomEvent("composer-node-update", {
        detail: { id, data: { ...data, ...patch } },
      }),
    );
  }

  const studio = STUDIOS.find((s) => s.id === data.studio);
  const model = findModel(data.model);
  const format = findFormat(data.format);

  return (
    <NodeShell
      kind="generate"
      selected={selected ?? false}
      hasOutput={false}
      onDelete={() => emitDelete(id)}
    >
      <div className="p-3 space-y-2 nodrag">
        {/* Studio */}
        <div>
          <label className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">
            Studio
          </label>
          <select
            value={data.studio}
            onChange={(e) => update({ studio: e.target.value })}
            className="mt-0.5 w-full bg-zinc-100 text-[11.5px] text-zinc-800 rounded-md px-2 py-1 ring-1 ring-inset ring-zinc-200 focus:outline-none focus:ring-zinc-900/10"
          >
            {STUDIOS.map((s) => (
              <option key={s.id} value={s.id}>
                {s.label}
              </option>
            ))}
          </select>
          {studio && (
            <div className="text-[10px] text-zinc-600 mt-1 tnum">
              {studio.estCost} · {studio.estDuration}
            </div>
          )}
        </div>

        {/* AI Model */}
        <div>
          <label className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">
            AI Model
          </label>
          <select
            value={data.model}
            onChange={(e) => update({ model: e.target.value })}
            className="mt-0.5 w-full bg-zinc-100 text-[11.5px] text-zinc-800 rounded-md px-2 py-1 ring-1 ring-inset ring-zinc-200 focus:outline-none focus:ring-zinc-900/10"
          >
            {AI_MODELS.map((m) => (
              <option key={m.id} value={m.id}>
                {m.label}
              </option>
            ))}
          </select>
          {model && (
            <div className="text-[10px] text-zinc-600 mt-0.5 tnum">
              {model.cost} · {model.description}
            </div>
          )}
        </div>

        {/* Output Format */}
        <div>
          <label className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">
            Format
          </label>
          <select
            value={data.format}
            onChange={(e) => update({ format: e.target.value })}
            className="mt-0.5 w-full bg-zinc-100 text-[11.5px] text-zinc-800 rounded-md px-2 py-1 ring-1 ring-inset ring-zinc-200 focus:outline-none focus:ring-zinc-900/10"
          >
            {OUTPUT_FORMATS.map((f) => (
              <option key={f.id} value={f.id}>
                {f.label} ({f.aspect})
              </option>
            ))}
          </select>
          {format && (
            <div className="text-[10px] text-zinc-600 mt-0.5">
              {format.aspect} · {format.duration} · {format.output}
            </div>
          )}
        </div>

        <label className="flex items-center justify-between gap-2 p-1.5 rounded-md bg-zinc-50 cursor-pointer">
          <span className="text-[10.5px] text-zinc-700">Auto-render</span>
          <input
            type="checkbox"
            checked={data.auto_render}
            onChange={(e) => update({ auto_render: e.target.checked })}
            className="h-3 w-3 accent-violet-500"
          />
        </label>
      </div>
    </NodeShell>
  );
}

function emitDelete(id: string) {
  window.dispatchEvent(
    new CustomEvent("composer-node-delete", { detail: { id } }),
  );
}

// ── Map node-kind → component ──────────────────────────────────

export const nodeTypes = {
  character: CharacterNode,
  hook: TextNode,
  body: TextNode,
  cta: TextNode,
  product: TextNode,
  setting: TextNode,
  generate: GenerateNode,
};
