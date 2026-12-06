/**
 * Shared layout for public legal pages (Terms, Privacy, Refund).
 */
import { Link } from "react-router-dom";
import { Clapperboard } from "lucide-react";

const BRAND = "Infinite UGC";

export interface LegalPageLayoutProps {
  title: string;
  effectiveDate: string;
  children: React.ReactNode;
}

export function LegalPageLayout({ title, effectiveDate, children }: LegalPageLayoutProps) {
  return (
    <div className="min-h-screen bg-[#fafaf9] text-zinc-900">
      <header className="border-b border-zinc-200 bg-white">
        <div className="mx-auto flex max-w-3xl items-center justify-between px-6 py-5">
          <Link to="/" className="inline-flex items-center gap-2.5 text-zinc-900">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-zinc-900 text-white">
              <Clapperboard className="h-4 w-4" strokeWidth={2.25} />
            </span>
            <span className="font-semibold tracking-tight">{BRAND}</span>
          </Link>
          <nav className="flex items-center gap-4 text-sm text-zinc-600">
            <Link to="/login" className="hover:text-zinc-900">
              Log in
            </Link>
            <Link
              to="/signup"
              className="rounded-full bg-zinc-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-zinc-800"
            >
              Sign up
            </Link>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-3xl px-6 py-12">
        <p className="text-sm text-zinc-500">Effective {effectiveDate}</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight text-zinc-900">{title}</h1>
        <article className="prose-legal mt-10 space-y-8 text-[15px] leading-relaxed text-zinc-700">
          {children}
        </article>
      </main>

      <footer className="border-t border-zinc-200 py-10">
        <div className="mx-auto flex max-w-3xl flex-col items-center justify-between gap-4 px-6 sm:flex-row">
          <p className="text-xs text-zinc-500">
            &copy; {new Date().getFullYear()} {BRAND}. All rights reserved.
          </p>
          <nav className="flex flex-wrap items-center justify-center gap-x-5 gap-y-1 text-sm text-zinc-600">
            <Link to="/terms" className="hover:text-zinc-900">
              Terms of Service
            </Link>
            <Link to="/privacy" className="hover:text-zinc-900">
              Privacy Policy
            </Link>
            <Link to="/refund-policy" className="hover:text-zinc-900">
              Refund Policy
            </Link>
            <Link to="/" className="hover:text-zinc-900">
              Home
            </Link>
          </nav>
        </div>
      </footer>
    </div>
  );
}

export function LegalSection({
  id,
  title,
  children,
}: {
  id?: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section id={id} className="scroll-mt-8">
      <h2 className="text-lg font-semibold text-zinc-900">{title}</h2>
      <div className="mt-3 space-y-3">{children}</div>
    </section>
  );
}
