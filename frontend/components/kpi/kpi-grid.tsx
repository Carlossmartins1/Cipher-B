import type { ReactNode } from "react";

import { Card, CardContent } from "@/components/ui/card";
import type { BacktestResponse } from "@/lib/api";
import { money, num, pct, pctRaw } from "@/lib/format";

type Tone = "good" | "warn" | "bad" | "neutral";
const TONE: Record<Tone, string> = {
  good: "text-emerald-400",
  warn: "text-amber-300",
  bad: "text-red-400",
  neutral: "text-foreground",
};

function KpiCard({ title, value, tone = "neutral", sub }: { title: string; value: ReactNode; tone?: Tone; sub?: ReactNode }) {
  return (
    <Card size="sm" className="gap-1 py-3">
      <CardContent className="space-y-1 px-3">
        <p className="text-[11px] uppercase tracking-wide text-muted-foreground">{title}</p>
        <p className={`font-mono text-lg font-semibold whitespace-nowrap ${TONE[tone]}`}>{value}</p>
        {sub && <p className="text-[11px] text-muted-foreground">{sub}</p>}
      </CardContent>
    </Card>
  );
}

const tonePF = (v: number | null | undefined): Tone =>
  v == null ? "neutral" : v >= 1.3 ? "good" : v >= 1 ? "warn" : "bad";

export function KpiGrid({ data }: { data: BacktestResponse }) {
  const m = data.metrics.full;
  const is = data.metrics.in_sample;
  const oos = data.metrics.out_of_sample;
  const mc = data.montecarlo;
  const n = (k: string, src = m) => src[k] as number | null | undefined;
  const ruin = mc.available ? mc.probability_of_ruin_pct : null;
  const pf = m.profit_factor_infinite ? "∞" : num(n("profit_factor"));

  return (
    <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
      <KpiCard
        title="Win Rate"
        value={pct(n("win_rate"), 1)}
        sub={<>IS {pct(n("win_rate", is), 1)} · OOS {pct(n("win_rate", oos), 1)}</>}
      />
      <KpiCard
        title="Profit Factor"
        value={pf}
        tone={tonePF(n("profit_factor"))}
        sub={<>IS {num(n("profit_factor", is))} · OOS {num(n("profit_factor", oos))}</>}
      />
      <KpiCard
        title="Esperanza / trade"
        value={`${num(n("expectancy_r"), 2)} R`}
        tone={(n("expectancy_r") ?? 0) > 0 ? "good" : "bad"}
        sub={<>{money(n("expectancy"), 2)} · {n("trades")} trades</>}
      />
      <KpiCard
        title="Retorno total"
        value={pct(n("total_return"), 1)}
        tone={(n("total_return") ?? 0) > 0 ? "good" : "bad"}
        sub={<>CAGR {pct(n("cagr"), 1)} · Sharpe {num(n("sharpe"))}</>}
      />
      <KpiCard
        title="Max DD hist. vs P95 MC"
        value={
          <>
            {pct(n("max_drawdown"), 1)}
            <span className="text-sm text-muted-foreground"> / </span>
            <span className="text-red-400">{mc.available ? `−${pctRaw(mc.max_drawdown_pct?.p95, 1)}` : "—"}</span>
          </>
        }
        sub={mc.available ? `P50 MC −${pctRaw(mc.max_drawdown_pct?.p50, 1)}` : "Montecarlo desactivado"}
      />
      <KpiCard
        title="Prob. de ruina"
        value={pctRaw(ruin, 1)}
        tone={ruin == null ? "neutral" : ruin < 5 ? "good" : ruin < 20 ? "warn" : "bad"}
        sub={mc.available ? `Equity ≤ −${mc.ruin_threshold_pct}% · ${mc.n_sims} sims (${mc.method})` : undefined}
      />
    </div>
  );
}
