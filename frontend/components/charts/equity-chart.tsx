"use client";

import { useMemo } from "react";

import { CHART_BASE, COLORS, EChart, type EChartsOption } from "@/components/charts/echart";
import type { BacktestResponse } from "@/lib/api";
import { money } from "@/lib/format";

/** Equity histórica en el tiempo + drawdown, con la frontera IS/OOS marcada. */
export function EquityChart({ data }: { data: BacktestResponse }) {
  const option = useMemo<EChartsOption>(() => {
    const ec = data.equity_curve;
    const eq = ec.time.map((t, i) => [t, ec.equity[i]]);
    const dd = ec.time.map((t, i) => [t, ec.drawdown_pct[i]]);
    return {
      ...CHART_BASE,
      tooltip: { trigger: "axis" },
      axisPointer: { link: [{ xAxisIndex: "all" }] },
      grid: [
        { left: 70, right: 24, top: 20, height: "58%" },
        { left: 70, right: 24, top: "74%", height: "16%" },
      ],
      xAxis: [
        { type: "time", gridIndex: 0, axisLabel: { show: false } },
        { type: "time", gridIndex: 1, axisLabel: { color: "#94a3b8" } },
      ],
      yAxis: [
        {
          type: "value", gridIndex: 0, scale: true,
          axisLabel: { color: "#94a3b8", formatter: (v: number) => money(v) },
          splitLine: { lineStyle: { color: COLORS.grid } },
        },
        {
          type: "value", gridIndex: 1, max: 0,
          axisLabel: { color: "#94a3b8", formatter: "{value} %" },
          splitLine: { lineStyle: { color: COLORS.grid } },
        },
      ],
      dataZoom: [{ type: "inside", xAxisIndex: [0, 1] }],
      series: [
        {
          name: "Equity", type: "line", data: eq, symbol: "none", xAxisIndex: 0, yAxisIndex: 0,
          lineStyle: { color: COLORS.real, width: 1.8 },
          markLine: {
            silent: true, symbol: "none",
            label: { formatter: "IS | OOS", color: "#fbbf24", fontSize: 10 },
            lineStyle: { color: "#fbbf24", type: "dashed" },
            data: [{ xAxis: data.split_time }],
          },
        },
        {
          name: "Drawdown", type: "line", data: dd, symbol: "none", xAxisIndex: 1, yAxisIndex: 1,
          lineStyle: { color: COLORS.bad, width: 1 }, areaStyle: { color: "rgba(248,113,113,0.25)" },
        },
      ],
    } as EChartsOption;
  }, [data]);
  return <EChart option={option} className="h-[380px] w-full" />;
}
