/** MagicUI-inspired primitives bundle. */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { motion, useInView, useMotionValue, useSpring } from "motion/react";
import { cn } from "@/lib/cn";

export { AnimatedBeam } from "./AnimatedBeam";

// ── Animated Gradient Text ──────────────────────────────────────

export function AnimatedGradientText({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-block bg-clip-text text-transparent",
        "bg-[length:200%_auto] animate-gradient",
        "bg-gradient-to-r from-violet-300 via-fuchsia-300 to-cyan-300",
        className,
      )}
    >
      {children}
    </span>
  );
}

// ── Sparkles Text ───────────────────────────────────────────────

export function SparklesText({
  children,
  className,
  count = 8,
}: {
  children: ReactNode;
  className?: string;
  count?: number;
}) {
  return (
    <span className={cn("relative inline-block", className)}>
      <span className="relative z-10">{children}</span>
      <span className="absolute inset-0 pointer-events-none">
        {Array.from({ length: count }).map((_, i) => (
          <Sparkle key={i} delay={i * 0.4} />
        ))}
      </span>
    </span>
  );
}

function Sparkle({ delay }: { delay: number }) {
  const [pos] = useState(() => ({
    x: Math.random() * 100,
    y: Math.random() * 100,
    scale: 0.5 + Math.random() * 0.6,
  }));
  return (
    <motion.svg
      className="absolute h-3 w-3 text-violet-300"
      style={{ left: `${pos.x}%`, top: `${pos.y}%` }}
      viewBox="0 0 24 24"
      fill="currentColor"
      initial={{ opacity: 0, scale: 0 }}
      animate={{
        opacity: [0, 1, 0],
        scale: [0, pos.scale, 0],
        rotate: [0, 90, 180],
      }}
      transition={{
        duration: 2,
        delay,
        repeat: Infinity,
        repeatDelay: 1.5 + Math.random() * 2,
      }}
    >
      <path d="M12 0L13.5 8.5L22 10L13.5 11.5L12 20L10.5 11.5L2 10L10.5 8.5z" />
    </motion.svg>
  );
}

// ── Number Ticker ───────────────────────────────────────────────

export function NumberTicker({
  value,
  decimals = 0,
  prefix = "",
  suffix = "",
  className,
}: {
  value: number;
  decimals?: number;
  prefix?: string;
  suffix?: string;
  className?: string;
}) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, margin: "-50px" });
  const motionValue = useMotionValue(0);
  const spring = useSpring(motionValue, { damping: 60, stiffness: 100 });

  useEffect(() => {
    if (inView) motionValue.set(value);
  }, [inView, motionValue, value]);

  useEffect(() => {
    return spring.on("change", (latest) => {
      if (ref.current) {
        ref.current.textContent =
          prefix +
          latest.toLocaleString("en-US", {
            maximumFractionDigits: decimals,
            minimumFractionDigits: decimals,
          }) +
          suffix;
      }
    });
  }, [spring, decimals, prefix, suffix]);

  return (
    <span ref={ref} className={cn("tnum tabular-nums", className)}>
      {prefix}
      {(0).toFixed(decimals)}
      {suffix}
    </span>
  );
}

// ── Border Beam ─────────────────────────────────────────────────

export function BorderBeam({
  className,
  duration = 8,
  size = 200,
  colorFrom = "#a78bfa",
  colorTo = "#7c3aed",
}: {
  className?: string;
  duration?: number;
  size?: number;
  colorFrom?: string;
  colorTo?: string;
}) {
  return (
    <div
      style={
        {
          "--size": `${size}px`,
          "--duration": `${duration}s`,
          "--color-from": colorFrom,
          "--color-to": colorTo,
        } as React.CSSProperties
      }
      className={cn(
        "pointer-events-none absolute inset-0 rounded-[inherit]",
        "[background:linear-gradient(var(--color-from),var(--color-to))_border-box]",
        "[mask:linear-gradient(#fff_0_0)_padding-box,linear-gradient(#fff_0_0)]",
        "[mask-composite:exclude]",
        "[border:1.5px_solid_transparent]",
        "after:absolute after:aspect-square after:w-[var(--size)]",
        "after:animate-border-beam",
        "after:[background:linear-gradient(90deg,transparent,var(--color-from),var(--color-to),transparent)]",
        "after:[offset-anchor:90%_50%]",
        "after:[offset-path:rect(0_auto_auto_0_round_var(--size))]",
        className,
      )}
    />
  );
}

// ── Dot Pattern ─────────────────────────────────────────────────

export function DotPattern({
  width = 16,
  height = 16,
  className,
}: {
  width?: number;
  height?: number;
  className?: string;
}) {
  return (
    <svg
      aria-hidden="true"
      className={cn(
        "pointer-events-none absolute inset-0 h-full w-full fill-white/[0.04]",
        className,
      )}
    >
      <pattern
        id="dotpat"
        width={width}
        height={height}
        patternUnits="userSpaceOnUse"
      >
        <circle cx={1} cy={1} r={1} />
      </pattern>
      <rect width="100%" height="100%" fill="url(#dotpat)" />
    </svg>
  );
}

// ── Grid Pattern ────────────────────────────────────────────────

export function GridPattern({
  size = 32,
  className,
}: {
  size?: number;
  className?: string;
}) {
  return (
    <svg
      aria-hidden="true"
      className={cn(
        "pointer-events-none absolute inset-0 h-full w-full",
        "[mask-image:radial-gradient(circle_at_center,white,transparent_70%)]",
        className,
      )}
    >
      <defs>
        <pattern
          id="gridpat"
          width={size}
          height={size}
          patternUnits="userSpaceOnUse"
        >
          <path
            d={`M ${size} 0 L 0 0 0 ${size}`}
            fill="none"
            stroke="rgba(255,255,255,0.05)"
            strokeWidth="1"
          />
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill="url(#gridpat)" />
    </svg>
  );
}

// ── Marquee ─────────────────────────────────────────────────────

export function Marquee({
  children,
  className,
  pauseOnHover = false,
  reverse = false,
  speed = 30,
}: {
  children: ReactNode;
  className?: string;
  pauseOnHover?: boolean;
  reverse?: boolean;
  speed?: number;
}) {
  return (
    <div className={cn("group flex overflow-hidden", className)}>
      <div
        className={cn(
          "flex shrink-0 gap-4 pr-4",
          reverse ? "animate-marquee-reverse" : "animate-marquee",
          pauseOnHover && "group-hover:[animation-play-state:paused]",
        )}
        style={{ animationDuration: `${speed}s` }}
      >
        {children}
      </div>
      <div
        aria-hidden
        className={cn(
          "flex shrink-0 gap-4 pr-4",
          reverse ? "animate-marquee-reverse" : "animate-marquee",
          pauseOnHover && "group-hover:[animation-play-state:paused]",
        )}
        style={{ animationDuration: `${speed}s` }}
      >
        {children}
      </div>
    </div>
  );
}

// ── Shimmer Button ──────────────────────────────────────────────

export function ShimmerButton({
  children,
  className,
  onClick,
}: {
  children: ReactNode;
  className?: string;
  onClick?: () => void;
}) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "group relative inline-flex items-center justify-center gap-2 px-5 py-2.5 text-[13px] font-medium rounded-xl",
        "text-white",
        "bg-gradient-to-br from-violet-500 to-violet-700",
        "shadow-[0_0_0_1px_rgba(124,58,237,0.5),0_8px_24px_-8px_rgba(124,58,237,0.5)]",
        "hover:shadow-[0_0_0_1px_rgba(124,58,237,0.7),0_12px_32px_-8px_rgba(124,58,237,0.7)]",
        "transition-all hover:scale-[1.02] active:scale-[0.98]",
        "overflow-hidden",
        className,
      )}
    >
      <span className="absolute inset-0 -translate-x-full group-hover:translate-x-full transition-transform duration-1000 bg-gradient-to-r from-transparent via-white/20 to-transparent" />
      <span className="relative z-10 flex items-center gap-2">{children}</span>
    </button>
  );
}

// ── Pulse dot (animated status indicator) ───────────────────────

export function PulseDot({
  color = "violet",
  className,
}: {
  color?: "violet" | "emerald" | "rose" | "amber" | "blue";
  className?: string;
}) {
  const colorMap: Record<string, string> = {
    violet: "bg-violet-400",
    emerald: "bg-emerald-400",
    rose: "bg-rose-400",
    amber: "bg-amber-400",
    blue: "bg-blue-400",
  };
  return (
    <span className={cn("relative inline-flex h-2 w-2", className)}>
      <span
        className={cn(
          "absolute inline-flex h-full w-full rounded-full opacity-75 animate-pulse-ring",
          colorMap[color],
        )}
      />
      <span
        className={cn(
          "relative inline-flex rounded-full h-2 w-2",
          colorMap[color],
        )}
      />
    </span>
  );
}
