/**
 * Shared auth shell — split brand panel + form (SaaS-quality, light theme).
 */
import { Link } from "react-router-dom";
import { Clapperboard } from "lucide-react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useWhiteLabel } from "@/hooks/useWhiteLabel";

const DEFAULT_BRAND = "Infinite UGC";
const TAGLINE = "AI UGC ads for DTC and performance teams — scripts, hooks, and video in one studio.";

export interface AuthLayoutProps {
  title: string;
  description?: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}

export function AuthLayout({ title, description, children, footer }: AuthLayoutProps) {
  const { brandName, config: wlConfig, brandAccent } = useWhiteLabel();
  const brand = brandName || DEFAULT_BRAND;

  return (
    <div className="flex min-h-screen bg-zinc-50 text-zinc-900">
      {/* Brand panel — desktop only */}
      <aside className="relative hidden w-[44%] max-w-xl flex-col justify-between border-r border-zinc-200 bg-white p-10 lg:flex xl:max-w-2xl">
        <div>
          <Link to="/" className="inline-flex items-center gap-2.5 text-zinc-900">
            {wlConfig?.logo_url ? (
              <img src={wlConfig.logo_url} alt="" className="h-9 w-9 rounded-lg object-contain" />
            ) : (
              <span
                className="flex h-9 w-9 items-center justify-center rounded-lg text-white"
                style={{ background: brandAccent }}
              >
                <Clapperboard className="h-4 w-4" strokeWidth={2.25} />
              </span>
            )}
            <span className="text-lg font-semibold tracking-tight">{brand}</span>
          </Link>
          <p className="mt-8 max-w-sm text-[15px] leading-relaxed text-zinc-600">
            {TAGLINE}
          </p>
        </div>
        <ul className="space-y-3 text-sm text-zinc-600">
          <li className="flex gap-2">
            <span className="font-medium text-zinc-900">•</span>
            Ship UGC-style ads without a creator roster
          </li>
          <li className="flex gap-2">
            <span className="font-medium text-zinc-900">•</span>
            Hooks, scripts, and video generation in one workflow
          </li>
          <li className="flex gap-2">
            <span className="font-medium text-zinc-900">•</span>
            Built for Meta, TikTok, and Shopify performance teams
          </li>
        </ul>
        <p className="text-xs text-zinc-500">
          © {new Date().getFullYear()} {brand}. All rights reserved.
        </p>
      </aside>

      {/* Form column */}
      <main className="flex flex-1 flex-col">
        <header className="flex items-center justify-between px-6 py-5 lg:hidden">
          <Link to="/" className="inline-flex items-center gap-2 text-zinc-900">
            {wlConfig?.logo_url ? (
              <img src={wlConfig.logo_url} alt="" className="h-8 w-8 rounded-lg object-contain" />
            ) : (
              <span
                className="flex h-8 w-8 items-center justify-center rounded-lg text-white"
                style={{ background: brandAccent }}
              >
                <Clapperboard className="h-4 w-4" strokeWidth={2.25} />
              </span>
            )}
            <span className="font-semibold">{brand}</span>
          </Link>
        </header>

        <div className="flex flex-1 items-center justify-center px-4 py-8 sm:px-6">
          <div className="w-full max-w-[400px]">
            <Card className="border-zinc-200 bg-white shadow-sm ring-zinc-200/80">
              <CardHeader className="space-y-1 pb-2">
                <CardTitle className="text-xl font-semibold tracking-tight text-zinc-900">
                  {title}
                </CardTitle>
                {description ? (
                  <CardDescription className="text-zinc-600">
                    {description}
                  </CardDescription>
                ) : null}
              </CardHeader>
              <CardContent className="space-y-4">{children}</CardContent>
            </Card>
            {footer ? (
              <div className="mt-6 text-center text-sm text-zinc-600">{footer}</div>
            ) : null}
          </div>
        </div>

        <footer className="border-t border-zinc-200 px-6 py-4 text-center text-xs text-zinc-500">
          <nav className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1">
            <Link to="/terms" className="hover:text-zinc-800">
              Terms
            </Link>
            <Link to="/privacy" className="hover:text-zinc-800">
              Privacy
            </Link>
            <Link to="/refund-policy" className="hover:text-zinc-800">
              Refund policy
            </Link>
            <Link to="/" className="hover:text-zinc-800">
              Home
            </Link>
          </nav>
        </footer>
      </main>
    </div>
  );
}
