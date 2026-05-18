/** Animated SVG beam connecting two refs — MagicUI pattern. */
import { useEffect, useId, useState, type RefObject } from "react";
import { motion } from "motion/react";
import { cn } from "@/lib/cn";

interface Props {
  containerRef: RefObject<HTMLElement | null>;
  fromRef: RefObject<HTMLElement | null>;
  toRef: RefObject<HTMLElement | null>;
  curvature?: number;
  reverse?: boolean;
  duration?: number;
  delay?: number;
  pathColor?: string;
  pathWidth?: number;
  pathOpacity?: number;
  gradientStartColor?: string;
  gradientStopColor?: string;
  className?: string;
}

export function AnimatedBeam({
  containerRef,
  fromRef,
  toRef,
  curvature = 0,
  reverse = false,
  duration = 5,
  delay = 0,
  pathColor = "rgba(255,255,255,0.08)",
  pathWidth = 2,
  pathOpacity = 0.6,
  gradientStartColor = "#a78bfa",
  gradientStopColor = "#7c3aed",
  className,
}: Props) {
  const id = useId();
  const [path, setPath] = useState<{ d: string; w: number; h: number }>({
    d: "",
    w: 0,
    h: 0,
  });

  useEffect(() => {
    function update() {
      if (!containerRef.current || !fromRef.current || !toRef.current) return;
      const c = containerRef.current.getBoundingClientRect();
      const a = fromRef.current.getBoundingClientRect();
      const b = toRef.current.getBoundingClientRect();
      const ax = a.left - c.left + a.width / 2;
      const ay = a.top - c.top + a.height / 2;
      const bx = b.left - c.left + b.width / 2;
      const by = b.top - c.top + b.height / 2;
      const cx = (ax + bx) / 2;
      const cy = (ay + by) / 2 - curvature;
      setPath({
        d: `M ${ax},${ay} Q ${cx},${cy} ${bx},${by}`,
        w: c.width,
        h: c.height,
      });
    }
    update();
    const ro = new ResizeObserver(update);
    if (containerRef.current) ro.observe(containerRef.current);
    window.addEventListener("resize", update);
    return () => {
      ro.disconnect();
      window.removeEventListener("resize", update);
    };
  }, [containerRef, fromRef, toRef, curvature]);

  return (
    <svg
      width={path.w}
      height={path.h}
      className={cn("pointer-events-none absolute inset-0", className)}
    >
      <path
        d={path.d}
        stroke={pathColor}
        strokeWidth={pathWidth}
        strokeOpacity={pathOpacity}
        fill="none"
      />
      <path
        d={path.d}
        stroke={`url(#${id})`}
        strokeWidth={pathWidth}
        fill="none"
        strokeLinecap="round"
      />
      <defs>
        <motion.linearGradient
          id={id}
          gradientUnits="userSpaceOnUse"
          initial={{
            x1: "0%",
            x2: "0%",
            y1: "0%",
            y2: "0%",
          }}
          animate={
            reverse
              ? { x1: ["100%", "0%"], x2: ["110%", "10%"] }
              : { x1: ["0%", "100%"], x2: ["10%", "110%"] }
          }
          transition={{
            delay,
            duration,
            repeat: Infinity,
            ease: "linear",
          }}
        >
          <stop stopColor={gradientStartColor} stopOpacity="0" />
          <stop offset="32.5%" stopColor={gradientStartColor} />
          <stop offset="50%" stopColor={gradientStopColor} />
          <stop offset="67.5%" stopColor={gradientStartColor} />
          <stop offset="100%" stopColor={gradientStopColor} stopOpacity="0" />
        </motion.linearGradient>
      </defs>
    </svg>
  );
}
