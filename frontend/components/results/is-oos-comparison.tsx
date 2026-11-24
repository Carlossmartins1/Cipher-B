import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { BacktestResponse } from "@/lib/api";
import { money, num, pct } from "@/lib/format";

const ROWS: { key: string; label: string; fmt: (v: number | null | undefined) => string }[] = [
  { key: "trades", label: "Operaciones", fmt: (v) => num(v, 0) },
  { key: "win_rate", label: "Win rate", fmt: (v) => pct(v, 1) },
  { key: "profit_factor", label: "Profit factor", fmt: (v) => num(v) },
  { key: "expectancy_r", label: "Esperanza (R)", fmt: (v) => num(v, 3) },
  { key: "expectancy", label: "Esperanza ($)", fmt: (v) => money(v, 2) },
  { key: "total_return", label: "Retorno total", fmt: (v) => pct(v, 1) },
  { key: "cagr", label: "CAGR", fmt: (v) => pct(v, 1) },
  { key: "max_drawdown", label: "Max drawdown", fmt: (v) => pct(v, 1) },
  { key: "sharpe", label: "Sharpe", fmt: (v) => num(v) },
  { key: "sortino", label: "Sortino", fmt: (v) => num(v) },
  { key: "exposure", label: "Exposición", fmt: (v) => pct(v, 1) },
  { key: "avg_bars_held", label: "Velas medias en trade", fmt: (v) => num(v, 1) },
  { key: "total_fees", label: "Comisiones", fmt: (v) => money(v) },
  { key: "total_slippage", label: "Slippage", fmt: (v) => money(v) },
  { key: "total_funding", label: "Funding / swap", fmt: (v) => money(v) },
];

export function IsOosComparison({ data }: { data: BacktestResponse }) {
  const cols = [
    { key: "full", label: "Completo" },
    { key: "in_sample", label: "In-Sample (70%)" },
    { key: "out_of_sample", label: "Out-of-Sample (30%)" },
  ] as const;
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted-foreground">
        Corte IS/OOS: {data.split_time.slice(0, 10)}. IS y OOS se simulan de forma independiente, cada uno desde el
        capital inicial y con cierre forzado en su límite.
      </p>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Métrica</TableHead>
            {cols.map((c) => (
              <TableHead key={c.key} className="text-right">
                {c.label}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {ROWS.map((r) => (
            <TableRow key={r.key}>
              <TableCell className="text-muted-foreground">{r.label}</TableCell>
              {cols.map((c) => (
                <TableCell key={c.key} className="text-right font-mono">
                  {r.fmt(data.metrics[c.key][r.key] as number | null)}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
