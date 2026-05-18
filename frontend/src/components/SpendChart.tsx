/** Spend area chart — Recharts. */
import { useMemo } from "react";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import type { CostItem } from "@/lib/api";

interface Props {
  items: CostItem[];
  /** Number of days to bucket (default 7). */
  days?: number;
}

export function SpendChart({ items, days = 7 }: Props) {
  const data = useMemo(() => {
    const now = Date.now();
    const dayMs = 86400 * 1000;
    const start = now - days * dayMs;

    // Bucket items per day
    const buckets = new Map<string, number>();
    for (let i = days - 1; i >= 0; i--) {
      const d = new Date(now - i * dayMs);
      const key = d.toISOString().slice(0, 10); // YYYY-MM-DD
      buckets.set(key, 0);
    }

    for (const it of items) {
      if (it.created_at * 1000 < start) continue;
      const key = new Date(it.created_at * 1000).toISOString().slice(0, 10);
      buckets.set(key, (buckets.get(key) ?? 0) + it.cost_usd);
    }

    return Array.from(buckets.entries()).map(([date, cost]) => ({
      date,
      cost: Math.round(cost * 100) / 100,
      label: new Date(date).toLocaleDateString(undefined, {
        month: "short",
        day: "numeric",
      }),
    }));
  }, [items, days]);

  if (data.every((d) => d.cost === 0)) {
    return (
      <div className="h-48 flex items-center justify-center text-[12.5px] text-zinc-500">
        No spend in the last {days} days
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={200}>
      <AreaChart data={data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
        <defs>
          <linearGradient id="spendGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#a78bfa" stopOpacity={0.5} />
            <stop offset="100%" stopColor="#a78bfa" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid
          strokeDasharray="3 3"
          stroke="rgba(255,255,255,0.04)"
          vertical={false}
        />
        <XAxis
          dataKey="label"
          tick={{ fill: "rgb(82, 82, 91)", fontSize: 10 }}
          tickLine={false}
          axisLine={false}
        />
        <YAxis
          tick={{ fill: "rgb(82, 82, 91)", fontSize: 10 }}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v) => `$${v}`}
          width={40}
        />
        <Tooltip
          contentStyle={{
            background: "rgba(24, 24, 27, 0.9)",
            backdropFilter: "blur(12px)",
            border: "1px solid rgba(255,255,255,0.08)",
            borderRadius: 8,
            fontSize: 12,
            padding: "6px 10px",
          }}
          labelStyle={{ color: "#a1a1aa", fontSize: 10 }}
          itemStyle={{ color: "#fafafa" }}
          formatter={(value) => [
            `$${Number(value ?? 0).toFixed(2)}`,
            "Spend",
          ]}
        />
        <Area
          type="monotone"
          dataKey="cost"
          stroke="#a78bfa"
          strokeWidth={1.5}
          fill="url(#spendGrad)"
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
