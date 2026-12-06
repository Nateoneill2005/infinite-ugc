/** /generate — Create hub: routes to studio, drama, product, pipeline. */
import { useEffect } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  Sparkles,
  Clapperboard,
  User,
  ShoppingBag,
  Film,
  GitBranch,
  Bookmark,
  ChevronRight,
  Wand2,
} from "lucide-react";
import { AppPage } from "@/components/layout/AppPage";
import { Button, Card } from "@/components/ui";
import { STUDIOS } from "@/lib/studios";

const ROUTES: Record<string, string> = {
  ugc: "/studio",
  drama: "/drama",
  product: "/product-interactions",
  cinematic: "/pipeline",
};

const CREATE_CARDS = [
  {
    studioId: "ugc",
    to: "/studio",
    icon: Wand2,
    accent: "text-[#1e40af]",
  },
  {
    studioId: "drama",
    to: "/drama",
    icon: Clapperboard,
    accent: "text-zinc-900",
  },
  {
    studioId: "product",
    to: "/product-interactions",
    icon: ShoppingBag,
    accent: "text-emerald-700",
  },
  {
    studioId: "cinematic",
    to: "/pipeline",
    icon: GitBranch,
    accent: "text-zinc-700",
  },
] as const;

export default function Generate() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const mode = params.get("mode");

  useEffect(() => {
    if (!mode) return;
    const dest = ROUTES[mode];
    if (dest) {
      const preset = params.get("preset");
      const q = preset ? `?preset=${encodeURIComponent(preset)}` : "";
      navigate(`${dest}${q}`, { replace: true });
    }
  }, [mode, params, navigate]);

  if (mode && ROUTES[mode]) {
    return null;
  }

  return (
    <AppPage className="max-w-[900px] space-y-6">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-zinc-200 bg-zinc-50 text-zinc-900">
          <Sparkles className="h-4 w-4" />
        </div>
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">Create</h1>
          <p className="mt-0.5 text-[13px] text-zinc-600">
            Choose a studio — each opens the right workflow in the app
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {CREATE_CARDS.map(({ studioId, to, icon: Icon, accent }) => {
          const s = STUDIOS.find((x) => x.id === studioId)!;
          return (
            <button
              key={studioId}
              type="button"
              onClick={() => navigate(to)}
              className="group rounded-xl border border-zinc-200 bg-white p-5 text-left shadow-sm transition hover:border-zinc-300 hover:shadow-md"
            >
              <div className="mb-3 inline-flex rounded-lg border border-zinc-200 bg-zinc-50 p-2">
                <Icon className={`h-4 w-4 ${accent}`} strokeWidth={2} />
              </div>
              <div className="mb-1 flex items-center gap-1.5 text-[14px] font-semibold text-zinc-900">
                {s.label}
                <ChevronRight className="h-3.5 w-3.5 text-zinc-400 transition group-hover:translate-x-0.5 group-hover:text-zinc-700" />
              </div>
              <p className="mb-3 text-[12px] leading-relaxed text-zinc-600">{s.blurb}</p>
              <div className="flex items-center gap-2 text-[10.5px] text-zinc-500">
                <span>{s.estCost}</span>
                <span>·</span>
                <span>{s.estDuration}</span>
              </div>
            </button>
          );
        })}
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <HubLinkCard
          icon={Film}
          title="Recent episodes"
          description="Continue drafts or re-render"
          onClick={() => navigate("/episodes")}
        />
        <HubLinkCard
          icon={Bookmark}
          title="Saved workflows"
          description="Re-use past configs with a new concept"
          onClick={() => navigate("/workflows")}
          actionLabel="Browse workflows"
        />
      </div>

      <Card className="flex flex-wrap items-center justify-between gap-3 border-zinc-200 bg-zinc-50 p-4">
        <div>
          <div className="text-[13px] font-semibold text-zinc-900">Need UGC ads?</div>
          <div className="text-[11.5px] text-zinc-600">
            Infinite UGC Studio is the primary surface for talking-head and ad variants
          </div>
        </div>
        <Button
          variant="primary"
          size="sm"
          icon={<User className="h-3.5 w-3.5" />}
          onClick={() => navigate("/studio")}
        >
          Open UGC Studio
        </Button>
      </Card>
    </AppPage>
  );
}

function HubLinkCard({
  icon: Icon,
  title,
  description,
  onClick,
  actionLabel,
}: {
  icon: typeof Film;
  title: string;
  description: string;
  onClick: () => void;
  actionLabel?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex items-center gap-3 rounded-xl border border-zinc-200 bg-white p-4 text-left transition hover:border-zinc-300 hover:shadow-sm"
    >
      <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-2">
        <Icon className="h-3.5 w-3.5 text-zinc-600" />
      </div>
      <div className="min-w-0 flex-1">
        <div className="text-[13px] font-semibold text-zinc-900">{title}</div>
        <div className="text-[11.5px] text-zinc-600">{description}</div>
      </div>
      <span className="shrink-0 text-[12px] font-medium text-zinc-700">
        {actionLabel ?? "Open"}
        <ChevronRight className="ml-0.5 inline h-3 w-3" />
      </span>
    </button>
  );
}
