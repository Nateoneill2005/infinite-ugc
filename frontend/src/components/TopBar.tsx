/** Top bar — search, credits, command palette trigger. */
import { useEffect, useState } from "react";
import { Search, Zap, Bell } from "lucide-react";
import { system } from "@/lib/api";

export function TopBar() {
  const [spend, setSpend] = useState(0);

  useEffect(() => {
    system.costs().then((c) => setSpend(c.total_usd)).catch(() => {});
    const id = setInterval(() => {
      system.costs().then((c) => setSpend(c.total_usd)).catch(() => {});
    }, 10000);
    return () => clearInterval(id);
  }, []);

  return (
    <header className="h-14 border-b border-white/[0.06] flex items-center px-5 gap-3 bg-ink-950/40 backdrop-blur-xl">
      {/* Search/Cmd-K trigger */}
      <button
        onClick={() => {
          const ev = new KeyboardEvent("keydown", { key: "k", metaKey: true });
          window.dispatchEvent(ev);
        }}
        className="flex items-center gap-2 h-8 px-3 rounded-lg bg-white/[0.02] ring-1 ring-inset ring-white/[0.06] text-zinc-500 hover:text-zinc-300 hover:bg-white/[0.04] transition w-72"
      >
        <Search className="h-3.5 w-3.5" />
        <span className="text-[12.5px] flex-1 text-left">Search or jump to...</span>
        <kbd className="kbd">⌘K</kbd>
      </button>

      <div className="flex-1" />

      {/* Spend pill */}
      <div className="flex items-center gap-2 h-8 px-3 rounded-lg bg-white/[0.02] ring-1 ring-inset ring-white/[0.06]">
        <Zap className="h-3.5 w-3.5 text-amber-400" />
        <span className="text-[12px] text-zinc-400 font-medium">Spend</span>
        <span className="text-[13px] text-zinc-100 tnum font-semibold">
          ${spend.toFixed(2)}
        </span>
      </div>

      {/* Notifications */}
      <button className="h-8 w-8 inline-flex items-center justify-center rounded-lg hover:bg-white/[0.04] text-zinc-400 hover:text-zinc-100 transition relative">
        <Bell className="h-4 w-4" />
      </button>

      {/* Avatar */}
      <div className="h-8 w-8 rounded-full bg-gradient-to-br from-violet-500 to-violet-700 ring-2 ring-white/[0.08] flex items-center justify-center text-[11px] font-semibold text-white">
        AD
      </div>
    </header>
  );
}
