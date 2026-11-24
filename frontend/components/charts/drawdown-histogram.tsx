"use client";

import { useMemo } from "react";

import { CHART_BASE, COLORS, EChart, type EChartsOption } from "@/components/charts/echart";
import type { MonteCarloOut } from "@/lib/api";

/** Distribución del Max Drawdown simulado con la marca del histórico y del P95. */
export function DrawdownHistogram({ mc }: { mc: MonteCarloOut }) {
  const option = useMemo<EChartsOption>(() => {
    const h = mc.drawdown_histogram;
    if (!h) return {};
    const centers = h.counts.map((_, i) => ((h.edges[i] + h.edges[i + 1]) / 2).toFixed(1));
    const nearest = (v: number | null | undefined) => {
      if (v === null || v === undefined) return centers[0];
      let best = 0;
      centers.forEach((c, i) => {
        if (Math.abs(Number(c) - v) < Math.abs(Number(centers[best]) - v)) best = i;
      });
      return centers[best];
    };
    return {
      ...CHART_BASE,
      grid: { left: 50, right: 16, top: 30, bottom: 40 },
      tooltip: { trigger: "axis" },
      xAxis: {
        type: "category", data: centers, name: "Max DD %", nameLocation: "middle", nameGap: 26,
        axisLabel: { color: "#94a3b8" },
      },
      yAxis: { type: "value", axisLabel: { color: "#94a3b8" }, splitLine: { lineStyle: { color: COLORS.grid } } },
      series: [
        {
          type: "bar", data: h.counts, itemStyle: { color: "rgba(148,163,184,0.55)" }, barCategoryGap: "8%",
          markLine: {
            silent: true, symbol: "none", label: { fontSize: 10 },
            data: [
              { xAxis: nearest(mc.real_max_drawdown_pct), lineStyle: { color: COLORS.real },
                label: { formatter: "Histórico", color: COLORS.real } },
              { xAxis: nearest(mc.max_drawdown_pct?.p95), lineStyle: { color: COLORS.bad },
                label: { formatter: "P95", color: COLORS.bad } },
            ],
          },
        },
      ],
    } as EChartsOption;
  }, [mc]);
  return <EChart option={option} className="h-[240px] w-full" />;
}
