"use client";

import { useEffect, useRef } from "react";
import * as echarts from "echarts";

export type EChartsOption = echarts.EChartsOption;

/** Wrapper mínimo de ECharts (canvas) con resize automático. */
export function EChart({ option, className }: { option: EChartsOption; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!ref.current) return;
    const instance = echarts.init(ref.current, "dark", { renderer: "canvas" });
    chart.current = instance;
    const ro = new ResizeObserver(() => instance.resize());
    ro.observe(ref.current);
    return () => {
      ro.disconnect();
      instance.dispose();
      chart.current = null;
    };
  }, []);

  useEffect(() => {
    chart.current?.setOption(option, { notMerge: true, lazyUpdate: true });
  }, [option]);

  return <div ref={ref} className={className ?? "h-[420px] w-full"} />;
}

export const CHART_BASE: EChartsOption = {
  backgroundColor: "transparent",
  animation: false,
  textStyle: { fontFamily: "var(--font-geist-sans), sans-serif" },
};

export const COLORS = {
  real: "#38bdf8",
  p50: "#e5e7eb",
  outer: "rgba(148, 163, 184, 0.14)",
  inner: "rgba(148, 163, 184, 0.24)",
  sample: "rgba(148, 163, 184, 0.10)",
  ruin: "#f87171",
  good: "#34d399",
  bad: "#f87171",
  grid: "rgba(255,255,255,0.06)",
};
