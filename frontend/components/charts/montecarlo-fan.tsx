"use client";

import { useMemo } from "react";

import { CHART_BASE, COLORS, EChart, type EChartsOption } from "@/components/charts/echart";
import type { MonteCarloOut } from "@/lib/api";
import { money } from "@/lib/format";

/** Abanico de equity: curvas simuladas + bandas P5–P95 / P25–P75 + mediana + curva histórica. */
export function MonteCarloFan({ mc, capital }: { mc: MonteCarloOut; capital: number }) {
  const option = useMemo<EChartsOption>(() => {
    const x = mc.x.map(String);
    const b = mc.bands;
    const diff = (hi: number[], lo: number[]) => hi.map((v, i) => v - lo[i]);
    const ruinLevel = capital * (1 - (mc.ruin_threshold_pct ?? 30) / 100);

    const samples = mc.sample_curves.map((data, i) => ({
      name: `sim-${i}`,
      type: "line" as const,
      data,
      symbol: "none",
      silent: true,
      lineStyle: { width: 0.6, color: COLORS.sample },
      emphasis: { disabled: true },
      z: 1,
    }));
    const band = (name: string, lo: number[], hi: number[], color: string, stack: string) => [
      { name: `${name}-base`, type: "line" as const, data: lo, stack, symbol: "none", silent: true,
        lineStyle: { opacity: 0 }, z: 2 },
      { name, type: "line" as const, data: diff(hi, lo), stack, symbol: "none", silent: true,
        lineStyle: { opacity: 0 }, areaStyle: { color }, itemStyle: { color: color.replace(/[\d.]+\)$/, "0.6)") },
        z: 2 },
    ];

    return {
      ...CHART_BASE,
      grid: { left: 70, right: 24, top: 36, bottom: 60 },
      legend: {
        top: 4,
        data: ["Histórico", "P50", "P5–P95", "P25–P75"],
        textStyle: { color: "#cbd5e1", fontSize: 11 },
      },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "line" },
        formatter: (params: unknown) => {
          const i = (params as { dataIndex: number }[])[0]?.dataIndex ?? 0;
          return [
            `<b>Trade #${mc.x[i]}</b>`,
            `Histórico: ${money(mc.real_curve[i])}`,
            `P95: ${money(b.p95[i])}`,
            `P75: ${money(b.p75[i])}`,
            `P50: ${money(b.p50[i])}`,
            `P25: ${money(b.p25[i])}`,
            `P5: ${money(b.p5[i])}`,
          ].join("<br/>");
        },
      },
      xAxis: {
        type: "category",
        data: x,
        name: "Nº de trade",
        nameLocation: "middle",
        nameGap: 28,
        boundaryGap: false,
        axisLabel: { color: "#94a3b8" },
      },
      yAxis: {
        type: "value",
        scale: true,
        axisLabel: { color: "#94a3b8", formatter: (v: number) => money(v) },
        splitLine: { lineStyle: { color: COLORS.grid } },
      },
      dataZoom: [{ type: "inside" }, { type: "slider", height: 16, bottom: 6 }],
      series: [
        ...samples,
        ...band("P5–P95", b.p5, b.p95, COLORS.outer, "outer"),
        ...band("P25–P75", b.p25, b.p75, COLORS.inner, "inner"),
        {
          name: "P50",
          type: "line",
          data: b.p50,
          symbol: "none",
          lineStyle: { color: COLORS.p50, width: 1.5, type: "dashed" },
          itemStyle: { color: COLORS.p50 },
          z: 3,
        },
        {
          name: "Histórico",
          type: "line",
          data: mc.real_curve,
          symbol: "none",
          lineStyle: { color: COLORS.real, width: 2.5 },
          itemStyle: { color: COLORS.real },
          z: 4,
          markLine: {
            silent: true,
            symbol: "none",
            label: { formatter: `Ruina (−${mc.ruin_threshold_pct}%)`, color: COLORS.ruin, fontSize: 10 },
            lineStyle: { color: COLORS.ruin, type: "dotted" },
            data: [{ yAxis: ruinLevel }],
          },
        },
      ],
    } as EChartsOption;
  }, [mc, capital]);

  return <EChart option={option} className="h-[440px] w-full" />;
}
