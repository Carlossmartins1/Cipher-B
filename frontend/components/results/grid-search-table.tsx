"use client";

import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { GridRow, JobOut } from "@/lib/api";
import { triggerSetLabel } from "@/lib/defaults";
import { num, pct } from "@/lib/format";

type SortKey =
  | "rank" | "is_pf" | "is_sharpe" | "is_trades" | "oos_pf" | "oos_sharpe" | "oos_trades" | "oos_return" | "degradation";

const getters: Record<SortKey, (r: GridRow) => number | null | undefined> = {
  rank: (r) => -r.rank,
  is_pf: (r) => r.in_sample.profit_factor as number | null,
  is_sharpe: (r) => r.in_sample.sharpe as number | null,
  is_trades: (r) => r.in_sample.trades as number | null,
  oos_pf: (r) => r.out_of_sample.profit_factor as number | null,
  oos_sharpe: (r) => r.out_of_sample.sharpe as number | null,
  oos_trades: (r) => r.out_of_sample.trades as number | null,
  oos_return: (r) => r.out_of_sample.total_return as number | null,
  degradation: (r) => r.degradation,
};

type Params = {
  long_triggers: string[];
  short_triggers: string[];
  atr_sl_mult: number;
  rr_ratio: number;
  exit_on_opposite: boolean;
  trend_filter: boolean;
  rsi_max: number | null;
  mfi_rising_bars: number;
};

export function GridSearchTable({
  result,
  direction,
  onApply,
}: {
  result: NonNullable<JobOut["result"]>;
  direction: "long" | "short" | "both";
  onApply: (row: GridRow) => void;
}) {
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: "rank", desc: true }) // selección honesta: por IS;
  const [onlyValid, setOnlyValid] = useState(true);

  const rows = useMemo(() => {
    const get = getters[sort.key];
    const val = (r: GridRow) => {
      const v = get(r);
      return v === null || v === undefined || Number.isNaN(v) ? -Infinity : v;
    };
    return result.rows
      .filter((r) => !onlyValid || r.valid)
      .slice()
      .sort((a, b) => (sort.desc ? val(b) - val(a) : val(a) - val(b)) || a.rank - b.rank)
      .slice(0, 300);
  }, [result, sort, onlyValid]);

  const header = (key: SortKey, label: string) => (
    <TableHead
      className="cursor-pointer select-none text-right hover:text-foreground"
      onClick={() => setSort((s) => ({ key, desc: s.key === key ? !s.desc : true }))}
    >
      <span className="inline-flex items-center gap-1">
        {label}
        {sort.key === key && (sort.desc ? <ArrowDown className="size-3" /> : <ArrowUp className="size-3" />)}
      </span>
    </TableHead>
  );

  const wf = result.walk_forward as { windows: { window: number; best_id: string; oos: Record<string, number | null> }[] } | null;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
        <span>
          {result.evaluated}/{result.total_combinations} combinaciones · objetivo IS: <b>{result.objective}</b> ·{" "}
          {result.wf_mode === "rolling" ? "Walk-Forward rolling" : "Holdout 70/30"}
        </span>
        <label className="flex items-center gap-2">
          <Switch checked={onlyValid} onCheckedChange={setOnlyValid} /> Solo con trades mínimos
        </label>
        <span>Orden por defecto: ranking IS (elegir por columnas OOS es sesgo de selección). Clic en una fila para cargar sus parámetros.</span>
      </div>

      {wf && (
        <div className="rounded-md border p-2 text-xs">
          <p className="mb-1 font-medium">Walk-Forward: mejor combinación por ventana (elegida en IS, medida en OOS)</p>
          <div className="grid gap-1 md:grid-cols-2">
            {wf.windows.map((w) => (
              <span key={w.window} className="font-mono">
                V{w.window + 1}: {w.best_id} → OOS PF {num(w.oos.profit_factor)} · ret {pct(w.oos.total_return, 1)} ·{" "}
                {w.oos.trades ?? 0} trades
              </span>
            ))}
          </div>
        </div>
      )}

      <Table>
        <TableHeader>
          <TableRow>
            {header("rank", "#")}
            <TableHead>TF</TableHead>
            <TableHead>Gatillos</TableHead>
            <TableHead className="text-right">SL×ATR</TableHead>
            <TableHead className="text-right">R:B</TableHead>
            <TableHead>Filtros / salida</TableHead>
            {header("is_trades", "IS trades")}
            {header("is_pf", "IS PF")}
            {header("is_sharpe", "IS Sharpe")}
            {header("oos_trades", "OOS trades")}
            {header("oos_pf", "OOS PF")}
            {header("oos_sharpe", "OOS Sharpe")}
            {header("oos_return", "OOS ret.")}
            {header("degradation", "OOS/IS")}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => {
            const p = r.params as Params;
            const triggers =
              direction === "short"
                ? triggerSetLabel(p.short_triggers)
                : direction === "long"
                  ? triggerSetLabel(p.long_triggers)
                  : `${triggerSetLabel(p.long_triggers)} / ${triggerSetLabel(p.short_triggers)}`;
            const oosPf = r.out_of_sample.profit_factor as number | null;
            const isProfitable = ((r.in_sample.profit_factor as number | null) ?? 0) > 1;
            return (
              <TableRow key={r.id} className="cursor-pointer" onClick={() => onApply(r)}>
                <TableCell className="text-right font-mono text-xs">{r.rank}</TableCell>
                <TableCell className="font-mono text-xs">{r.timeframe}</TableCell>
                <TableCell className="max-w-52 truncate text-xs" title={triggers}>
                  {triggers}
                </TableCell>
                <TableCell className="text-right font-mono text-xs">{num(p.atr_sl_mult, 1)}</TableCell>
                <TableCell className="text-right font-mono text-xs">{num(p.rr_ratio, 1)}</TableCell>
                <TableCell className="space-x-1 text-xs">
                  {p.trend_filter && <Badge variant="outline">EMA</Badge>}
                  {p.rsi_max !== null && <Badge variant="outline">RSI≤{p.rsi_max}</Badge>}
                  {p.mfi_rising_bars > 0 && <Badge variant="outline">MFI↑{p.mfi_rising_bars}</Badge>}
                  {p.exit_on_opposite && <Badge variant="outline">Contraria</Badge>}
                  {r.overfit && <Badge className="bg-amber-500/20 text-amber-300">overfit</Badge>}
                </TableCell>
                <TableCell className="text-right font-mono text-xs">{r.in_sample.trades}</TableCell>
                <TableCell className="text-right font-mono text-xs">{num(r.in_sample.profit_factor as number)}</TableCell>
                <TableCell className="text-right font-mono text-xs">{num(r.in_sample.sharpe as number)}</TableCell>
                <TableCell className="text-right font-mono text-xs">{r.out_of_sample.trades}</TableCell>
                <TableCell
                  className={`text-right font-mono text-xs ${oosPf == null ? "" : oosPf >= 1 ? "text-emerald-400" : "text-red-400"}`}
                >
                  {num(oosPf)}
                </TableCell>
                <TableCell className="text-right font-mono text-xs">{num(r.out_of_sample.sharpe as number)}</TableCell>
                <TableCell className="text-right font-mono text-xs">{pct(r.out_of_sample.total_return as number, 1)}</TableCell>
                <TableCell
                  className={`text-right font-mono text-xs ${r.degradation == null || !isProfitable ? "text-muted-foreground" : r.degradation >= 0.7 ? "text-emerald-400" : r.degradation >= 0.5 ? "text-amber-300" : "text-red-400"}`}
                >
                  {num(r.degradation)}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}
