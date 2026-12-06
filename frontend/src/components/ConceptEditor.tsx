/** Notion-style concept editor — Tiptap. Replaces plain textarea. */
import { useEffect, useRef, useState } from "react";
import { EditorContent, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import Placeholder from "@tiptap/extension-placeholder";
import { Sparkles, Hash, AtSign, Wand2 } from "lucide-react";
import { cn } from "@/lib/cn";

interface Props {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  className?: string;
  /** Optional slash-command suggestions (hooks, character names, beat markers). */
  slashItems?: SlashItem[];
}

export interface SlashItem {
  label: string;
  description?: string;
  icon?: React.ReactNode;
  /** Text to insert (plain). */
  insert: string;
}

const DEFAULT_SLASH: SlashItem[] = [
  {
    label: "Hook",
    description: "Open with a scroll-stopping line",
    icon: <Sparkles className="h-3 w-3" />,
    insert: "[HOOK] ",
  },
  {
    label: "Scene",
    description: "New scene marker",
    icon: <Hash className="h-3 w-3" />,
    insert: "[SCENE] ",
  },
  {
    label: "Character",
    description: "Tag a character beat",
    icon: <AtSign className="h-3 w-3" />,
    insert: "@",
  },
  {
    label: "CTA",
    description: "Call-to-action at the end",
    icon: <Wand2 className="h-3 w-3" />,
    insert: "[CTA] ",
  },
];

export function ConceptEditor({
  value,
  onChange,
  placeholder = "Start typing your concept...",
  className,
  slashItems = DEFAULT_SLASH,
}: Props) {
  const [showSlash, setShowSlash] = useState(false);
  const [slashIdx, setSlashIdx] = useState(0);
  const wrapRef = useRef<HTMLDivElement>(null);

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        bold: false,
        italic: false,
        strike: false,
        code: false,
        blockquote: false,
        codeBlock: false,
        heading: false,
        horizontalRule: false,
      }),
      Placeholder.configure({
        placeholder,
        emptyEditorClass:
          "before:content-[attr(data-placeholder)] before:absolute before:text-zinc-600 before:pointer-events-none before:text-[14px]",
      }),
    ],
    content: value,
    onUpdate: ({ editor }) => {
      const text = editor.getText();
      onChange(text);
      // Check for "/" to open slash menu
      const lastChar = text.slice(-1);
      if (lastChar === "/") {
        setShowSlash(true);
        setSlashIdx(0);
      } else if (showSlash && !text.endsWith("/")) {
        setShowSlash(false);
      }
    },
    editorProps: {
      attributes: {
        class:
          "prose prose-invert max-w-none focus:outline-none min-h-[100px] text-[14px] leading-relaxed text-zinc-800",
      },
    },
  });

  // Sync external value updates
  useEffect(() => {
    if (editor && value !== editor.getText()) {
      editor.commands.setContent(value);
    }
  }, [editor, value]);

  // Keyboard handler for slash menu
  useEffect(() => {
    if (!showSlash) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setSlashIdx((i) => Math.min(i + 1, slashItems.length - 1));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setSlashIdx((i) => Math.max(0, i - 1));
      } else if (e.key === "Enter") {
        e.preventDefault();
        insertSlash(slashItems[slashIdx]);
      } else if (e.key === "Escape") {
        setShowSlash(false);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [showSlash, slashIdx, slashItems]);

  function insertSlash(item: SlashItem) {
    if (!editor) return;
    // Remove trailing "/" then insert item
    const text = editor.getText();
    if (text.endsWith("/")) {
      editor.commands.setContent(text.slice(0, -1) + item.insert);
    } else {
      editor.commands.insertContent(item.insert);
    }
    editor.commands.focus("end");
    setShowSlash(false);
  }

  const wordCount = editor?.getText().split(/\s+/).filter(Boolean).length ?? 0;
  const tokenEstimate = Math.ceil(wordCount * 1.3);

  return (
    <div className={cn("relative", className)} ref={wrapRef}>
      <div className="input min-h-[100px] py-2.5">
        <EditorContent editor={editor} />
      </div>

      {/* Footer bar */}
      <div className="flex items-center justify-between mt-1.5 px-1 text-[10.5px] text-zinc-600">
        <div className="flex items-center gap-3">
          <kbd className="kbd">/</kbd>
          <span>commands</span>
        </div>
        <div className="flex items-center gap-3 tnum">
          <span>{wordCount} words</span>
          <span>·</span>
          <span>~{tokenEstimate} tokens</span>
        </div>
      </div>

      {/* Slash menu */}
      {showSlash && (
        <div className="absolute z-30 mt-1 left-2 glass-strong rounded-xl shadow-xl overflow-hidden ring-1 ring-zinc-200 min-w-[220px]">
          <div className="px-3 py-1.5 text-[10px] uppercase tracking-wider text-zinc-600 font-semibold border-b border-white/[0.04]">
            Insert
          </div>
          {slashItems.map((it, i) => (
            <button
              key={it.label}
              onMouseEnter={() => setSlashIdx(i)}
              onClick={() => insertSlash(it)}
              className={cn(
                "w-full flex items-center gap-3 px-3 py-2 text-left transition",
                i === slashIdx
                  ? "bg-zinc-900/[0.12] text-zinc-800"
                  : "text-zinc-700 hover:bg-zinc-100",
              )}
            >
              <span className="text-zinc-400">{it.icon}</span>
              <div className="flex-1 min-w-0">
                <div className="text-[12.5px] font-medium">{it.label}</div>
                {it.description && (
                  <div className="text-[10.5px] text-zinc-500 truncate">
                    {it.description}
                  </div>
                )}
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
