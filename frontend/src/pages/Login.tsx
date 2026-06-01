/**
 * Login / Register page — dark themed, gradient accents.
 */
import { useState } from "react";
import { useAuth } from "../hooks/useAuth";
import Balancer from "react-wrap-balancer";
import { DotPattern, BorderBeam } from "@/components/magic";

type Mode = "login" | "register";

export default function Login() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register(email, password, name);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center bg-zinc-950 px-4 overflow-hidden">
      <DotPattern className="[mask-image:radial-gradient(circle_at_center,white,transparent_70%)]" />
      <div className="relative w-full max-w-sm space-y-6 rounded-2xl border border-white/[0.06] bg-zinc-950/80 p-8 backdrop-blur-xl overflow-hidden">
        <BorderBeam size={160} duration={10} />
        {/* Logo / title */}
        <div className="text-center">
          <h1 className="bg-gradient-to-r from-[#667eea] to-[#764ba2] bg-clip-text text-3xl font-bold text-transparent">
            <Balancer>Drama Studio</Balancer>
          </h1>
          <p className="mt-1 text-sm text-zinc-400">
            <Balancer>{mode === "login" ? "Sign in to continue" : "Create your account"}</Balancer>
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "register" && (
            <input
              type="text"
              placeholder="Name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-xl border border-zinc-700 bg-zinc-900 px-4 py-2.5 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-[#667eea] focus:outline-none focus:ring-1 focus:ring-[#667eea]"
            />
          )}
          <input
            type="email"
            placeholder="Email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded-xl border border-zinc-700 bg-zinc-900 px-4 py-2.5 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-[#667eea] focus:outline-none focus:ring-1 focus:ring-[#667eea]"
          />
          <input
            type="password"
            placeholder="Password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full rounded-xl border border-zinc-700 bg-zinc-900 px-4 py-2.5 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-[#667eea] focus:outline-none focus:ring-1 focus:ring-[#667eea]"
          />

                  {import.meta.env.DEV ? (
          <p className="rounded-md border border-zinc-200 bg-zinc-50 px-3 py-2 text-xs text-zinc-600">
            Local dev login: <span className="font-medium text-zinc-800">dev@localhost.local</span> /{" "}
            <span className="font-medium text-zinc-800">dev-local-only</span>
          </p>
        ) : null}

        {error && (
            <p className="text-sm text-red-400">{error}</p>
          )}

          <button
            type="submit"
            disabled={busy}
            className="group relative w-full rounded-xl bg-gradient-to-r from-[#667eea] to-[#764ba2] px-4 py-2.5 text-sm font-medium text-white shadow-md transition-all hover:scale-105 hover:shadow-[0_0_24px_-4px_rgba(102,126,234,0.5)] disabled:opacity-50 overflow-hidden"
          >
            <span className="absolute inset-0 -translate-x-full group-hover:translate-x-full transition-transform duration-1000 bg-gradient-to-r from-transparent via-white/20 to-transparent" />
            <span className="relative">
              {busy
                ? "Please wait…"
                : mode === "login"
                  ? "Sign In"
                  : "Create Account"}
            </span>
          </button>
        </form>

        <p className="text-center text-sm text-zinc-500">
          {mode === "login" ? (
            <>
              No account?{" "}
              <button
                onClick={() => { setMode("register"); setError(""); }}
                className="text-[#667eea] hover:underline"
              >
                Register
              </button>
            </>
          ) : (
            <>
              Have an account?{" "}
              <button
                onClick={() => { setMode("login"); setError(""); }}
                className="text-[#667eea] hover:underline"
              >
                Sign in
              </button>
            </>
          )}
        </p>
      </div>
    </div>
  );
}
