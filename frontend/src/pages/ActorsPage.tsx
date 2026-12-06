/** /avatars — unified Actors hub: library, cast & clones, bulk generation. */
import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";
import { UsersRound } from "lucide-react";
import { cn } from "@/lib/cn";
import AvatarMarketplace from "./AvatarMarketplace";
import Characters from "./Characters";
import BulkAvatarsPage from "./BulkAvatars";

export type ActorsTab = "library" | "cast" | "bulk";

const TABS: { id: ActorsTab; label: string }[] = [
  { id: "library", label: "Actor Library" },
  { id: "cast", label: "Cast & Clones" },
  { id: "bulk", label: "Bulk Avatars" },
];

function parseTab(raw: string | null): ActorsTab {
  if (raw === "cast" || raw === "bulk") return raw;
  return "library";
}

export default function ActorsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const tab = parseTab(searchParams.get("tab"));

  const setTab = useCallback(
    (next: ActorsTab) => {
      if (next === "library") {
        setSearchParams({}, { replace: true });
      } else {
        setSearchParams({ tab: next }, { replace: true });
      }
    },
    [setSearchParams],
  );

  return (
    <div className="flex h-full flex-col overflow-hidden bg-[#fafaf9]">
      <div className="shrink-0 border-b border-zinc-200 bg-white px-4 py-3 sm:px-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-zinc-100 to-zinc-50 ring-1 ring-zinc-200 text-[#1e40af]">
              <UsersRound className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-lg font-semibold tracking-tight text-zinc-900">Actors</h1>
              <p className="text-[12px] text-zinc-500">
                Browse actors, manage cast & clones, or generate in bulk
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1 rounded-lg bg-zinc-50 p-0.5 ring-1 ring-zinc-200 w-fit">
            {TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={cn(
                  "rounded-md px-3 py-1.5 text-[12px] font-medium transition",
                  tab === t.id
                    ? "bg-white text-zinc-900 shadow-sm ring-1 ring-zinc-200"
                    : "text-zinc-500 hover:text-zinc-800",
                )}
              >
                {t.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-hidden">
        {tab === "library" && <AvatarMarketplace embedded />}
        {tab === "cast" && <Characters embedded />}
        {tab === "bulk" && <BulkAvatarsPage embedded />}
      </div>
    </div>
  );
}
