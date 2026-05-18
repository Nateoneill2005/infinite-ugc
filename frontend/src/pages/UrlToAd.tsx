/** URL-to-Ad — paste a product URL, AI generates ad creative suggestions. */
import { useState } from "react";
import { Globe, Sparkles, Copy, Zap, Target, AlertCircle } from "lucide-react";
import { urlToAd, type UrlToAdResult } from "@/lib/api";
import { Button, Card, SectionHeader, toast } from "@/components/ui";

export default function UrlToAdPage() {
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<UrlToAdResult | null>(null);

  async function handleAnalyze() {
    if (!url.trim()) return;
    setLoading(true);
    setResult(null);
    try {
      const data = await urlToAd.analyze(url);
      setResult(data);
      toast({ title: "Analysis complete", tone: "emerald" });
    } catch {
      toast({ title: "Analysis failed", tone: "amber" });
    } finally {
      setLoading(false);
    }
  }

  function copyText(text: string) {
    navigator.clipboard.writeText(text);
    toast({ title: "Copied", tone: "emerald" });
  }

  return (
    <div className="px-6 py-6 max-w-[1000px] mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">
          URL &rarr; Ad
        </h1>
        <p className="text-[13px] text-zinc-500 mt-1">
          Paste any product URL — AI analyzes it and generates ad creative suggestions
        </p>
      </div>

      <Card className="p-4 space-y-3">
        <div className="flex gap-2">
          <div className="flex-1 relative">
            <Globe className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-zinc-500" />
            <input
              className="w-full pl-10 pr-3 py-2.5 rounded-lg bg-white/[0.04] border border-white/[0.06] text-zinc-100 text-[13px]"
              placeholder="https://example.com/product"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleAnalyze()}
            />
          </div>
          <Button onClick={handleAnalyze} disabled={loading || !url.trim()}>
            <Sparkles className="h-3.5 w-3.5 mr-1" />
            {loading ? "Analyzing..." : "Analyze"}
          </Button>
        </div>
      </Card>

      {result && (
        <div className="space-y-4">
          {/* Product overview */}
          <Card className="p-5 space-y-3">
            <SectionHeader
              title={result.product_name}
              description={result.product_description}
            />
            <div className="grid grid-cols-2 gap-4">
              <div>
                <Label>Target Audience</Label>
                <p className="text-[12px] text-zinc-300">{result.target_audience}</p>
              </div>
              <div>
                <Label>Suggested CTA</Label>
                <p className="text-[13px] text-emerald-400 font-semibold">
                  {result.suggested_cta}
                </p>
              </div>
            </div>
          </Card>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Benefits */}
            <Card className="p-4 space-y-2">
              <div className="flex items-center gap-2">
                <Zap className="h-4 w-4 text-emerald-400" />
                <h3 className="text-[13px] font-semibold text-zinc-100">Key Benefits</h3>
              </div>
              <ul className="space-y-1">
                {result.key_benefits?.map((b, i) => (
                  <li key={i} className="text-[12px] text-zinc-300 flex items-start gap-2">
                    <span className="text-emerald-400 mt-0.5">+</span> {b}
                  </li>
                ))}
              </ul>
            </Card>

            {/* Pain points */}
            <Card className="p-4 space-y-2">
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 text-red-400" />
                <h3 className="text-[13px] font-semibold text-zinc-100">Pain Points</h3>
              </div>
              <ul className="space-y-1">
                {result.pain_points?.map((p, i) => (
                  <li key={i} className="text-[12px] text-zinc-300 flex items-start gap-2">
                    <span className="text-red-400 mt-0.5">!</span> {p}
                  </li>
                ))}
              </ul>
            </Card>
          </div>

          {/* Hooks */}
          <Card className="p-4 space-y-3">
            <SectionHeader
              title="Generated Hooks"
              description="Different ad opening lines ready for testing"
            />
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {result.hooks?.map((hook, i) => (
                <div
                  key={i}
                  className="p-3 rounded-lg bg-white/[0.02] border border-white/[0.04] space-y-2"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-violet-500/20 text-violet-300 font-semibold uppercase">
                      {hook.type}
                    </span>
                    <button
                      onClick={() => copyText(hook.full_script)}
                      className="p-1 text-zinc-600 hover:text-zinc-300 transition"
                    >
                      <Copy className="h-3 w-3" />
                    </button>
                  </div>
                  <p className="text-[12px] text-zinc-200 font-medium">
                    &ldquo;{hook.hook_text}&rdquo;
                  </p>
                  <p className="text-[11px] text-zinc-500 line-clamp-3">{hook.full_script}</p>
                </div>
              ))}
            </div>
          </Card>

          {/* Platforms + Competitive angles */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Card className="p-4 space-y-2">
              <div className="flex items-center gap-2">
                <Target className="h-4 w-4 text-blue-400" />
                <h3 className="text-[13px] font-semibold text-zinc-100">
                  Suggested Platforms
                </h3>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {result.suggested_platforms?.map((p, i) => (
                  <span
                    key={i}
                    className="text-[11px] px-2 py-1 rounded-lg bg-blue-500/10 text-blue-300 font-medium"
                  >
                    {p}
                  </span>
                ))}
              </div>
            </Card>

            <Card className="p-4 space-y-2">
              <h3 className="text-[13px] font-semibold text-zinc-100">
                Competitive Angles
              </h3>
              <ul className="space-y-1">
                {result.competitor_angles?.map((a, i) => (
                  <li key={i} className="text-[12px] text-zinc-300 flex items-start gap-2">
                    <span className="text-purple-400 mt-0.5">&bull;</span> {a}
                  </li>
                ))}
              </ul>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}

function Label({ children }: { children: React.ReactNode }) {
  return (
    <span className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider block mb-1">
      {children}
    </span>
  );
}
