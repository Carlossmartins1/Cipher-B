"use client";

import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { Trade } from "@/lib/api";
import { money, num, shortDate } from "@/lib/format";

const PAGE = 50;
const REASON: Record<Trade["exit_reason"], string> = {
  stop_loss: "SL",
  take_profit: "TP",
  signal: "Señal",
  end_of_data: "Fin datos",
};

export function TradesTable({ trades }: { trades: Trade[] }) {
  const [page, setPage] = useState(0);
  const pages = Math.max(1, Math.ceil(trades.length / PAGE));
  const rows = trades.slice().reverse().slice(page * PAGE, page * PAGE + PAGE);
  return (
    <div className="space-y-2">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Señal (cierre t)</TableHead>
            <TableHead>Entrada (open t+1)</TableHead>
            <TableHead>Salida</TableHead>
            <TableHead>Dir.</TableHead>
            <TableHead className="text-right">Precio entrada</TableHead>
            <TableHead className="text-right">Precio salida</TableHead>
            <TableHead>Motivo</TableHead>
            <TableHead className="text-right">R</TableHead>
            <TableHead className="text-right">PnL neto</TableHead>
            <TableHead className="text-right">Costes</TableHead>
            <TableHead>Tramo</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((t) => (
            <TableRow key={t.entry_time + t.direction}>
              <TableCell className="font-mono text-xs">{shortDate(t.signal_time)}</TableCell>
              <TableCell className="font-mono text-xs">{shortDate(t.entry_time)}</TableCell>
              <TableCell className="font-mono text-xs">{shortDate(t.exit_time)}</TableCell>
              <TableCell>
                <Badge variant="outline" className={t.direction === "long" ? "text-emerald-400" : "text-red-400"}>
                  {t.direction === "long" ? "Largo" : "Corto"}
                </Badge>
              </TableCell>
              <TableCell className="text-right font-mono text-xs">{num(t.entry_price, 4)}</TableCell>
              <TableCell className="text-right font-mono text-xs">{num(t.exit_price, 4)}</TableCell>
              <TableCell className="text-xs">{REASON[t.exit_reason]}</TableCell>
              <TableCell className={`text-right font-mono text-xs ${t.r_multiple >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                {num(t.r_multiple)}
              </TableCell>
              <TableCell className={`text-right font-mono text-xs ${t.pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                {money(t.pnl, 2)}
              </TableCell>
              <TableCell className="text-right font-mono text-xs text-muted-foreground">
                {money(t.fees + t.funding + t.slippage_cost, 2)}
              </TableCell>
              <TableCell className="text-xs text-muted-foreground">{t.segment === "in_sample" ? "IS" : "OOS"}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <div className="flex items-center justify-end gap-2 text-xs text-muted-foreground">
        <span>
          {trades.length} operaciones · página {page + 1}/{pages}
        </span>
        <Button size="xs" variant="outline" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
          Anterior
        </Button>
        <Button size="xs" variant="outline" disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)}>
          Siguiente
        </Button>
      </div>
    </div>
  );
}
