/** Global Operator FAB + popup — Instaboost-style, all authenticated pages. */
import { useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import {
  Sparkles,
  X,
  Minimize2,
  Maximize2,
  ExternalLink,
} from "lucide-react";
import { cn } from "@/lib/cn";
import { OperatorPanel } from "@/components/OperatorPanel";
import { useOperatorPageContext } from "@/hooks/useOperatorPageContext";
import { studioNavigateTarget } from "@/lib/studioHandoff";

export function OperatorChatPopup() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const pageContext = useOperatorPageContext();

  // UGC Studio embeds Operator in-page — avoid duplicate FAB + panel.
  if (pathname.startsWith("/studio")) {
    return null;
  }

  return (
    <>
      {!open && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="fixed bottom-6 right-6 z-[90] flex h-14 w-14 items-center justify-center rounded-full bg-zinc-900 shadow-lg hover:scale-105 transition-all"
          title="Infinite UGC Operator"
          aria-label="Open Operator"
        >
          <Sparkles className="h-6 w-6 text-white" strokeWidth={2} />
        </button>
      )}

      {open && (
        <div
          className={cn(
            "fixed z-[90] flex flex-col overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-xl",
            expanded
              ? "inset-4 max-w-none"
              : "bottom-6 right-6 w-[min(420px,calc(100vw-32px))] max-h-[min(720px,calc(100vh-48px))]",
          )}
        >
          <OperatorPanel
            variant="popup"
            expanded={expanded}
            context={pageContext}
            onNavigate={(hint) => {
              const target = studioNavigateTarget(hint);
              navigate(target.path, target.state ? { state: target.state } : undefined);
            }}
            headerActions={
              <>
                <button
                  type="button"
                  onClick={() => setExpanded((v) => !v)}
                  className="rounded-md p-1.5 text-zinc-500 transition hover:bg-zinc-100 hover:text-zinc-900"
                  title={expanded ? "Restore size" : "Expand"}
                >
                  {expanded ? (
                    <Minimize2 className="h-4 w-4" />
                  ) : (
                    <Maximize2 className="h-4 w-4" />
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => navigate("/studio")}
                  className="rounded-md p-1.5 text-zinc-500 transition hover:bg-zinc-100 hover:text-zinc-900"
                  title="Open Infinite UGC Studio"
                >
                  <ExternalLink className="h-4 w-4" />
                </button>
              </>
            }
            onClose={() => setOpen(false)}
            className="flex-1 min-h-0"
          />
          <div className="flex shrink-0 justify-center border-t border-zinc-200 py-2">
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="rounded-full p-2 text-zinc-500 transition hover:bg-zinc-100 hover:text-zinc-900"
              aria-label="Close Operator"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}
    </>
  );
}
