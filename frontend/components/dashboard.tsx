"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, BarChart3, Info } from "lucide-react";
import { toast } from "sonner";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DrawdownHistogram } from "@/components/charts/drawdown-histogram";
import { EquityChart } from "@/components/charts/equity-chart";
import { MonteCarloFan } from "@/components/charts/montecarlo-fan";
import { ControlPanel } from "@/components/controls/control-panel";
import { KpiGrid } from "@/components/kpi/kpi-grid";
import { GridSearchTable } from "@/components/results/grid-search-table";
import { IsOosComparison } from "@/components/results/is-oos-comparison";
import { TradesTable } from "@/components/results/trades-table";
import {
  api,
  ApiError,
  type AssetsResponse,
  type BacktestRequest,
  type BacktestResponse,
  type GridIn,
  type GridRow,
  type JobOut,
  type LongTrigger,
  type ResolvedSymbol,
  type ShortTrigger,
} from "@/lib/api";
import { defaultGrid, defaultOptimizeSettings, defaultRequest, type OptimizeSettings } from "@/lib/defaults";
import { money, pctRaw, shortDate } from "@/lib/format";

export function Dashboard() {
  const [req, setReq] = useState<BacktestRequest>(defaultRequest);
  const [grid, setGrid] = useState<GridIn>(defaultGrid);
  const [opt, setOpt] = useState<OptimizeSettings>(defaultOptimizeSettings);
  const [assets, setAssets] = useState<AssetsResponse | null>(null);
  const [resolved, setResolved] = useState<ResolvedSymbol | null>(null);
  const [result, setResult] = useState<BacktestResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [job, setJob] = useState<JobOut | null>(null);
  const [tab, setTab] = useState("montecarlo");
  const poll = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    api
      .assets()
      .then(setAssets)
      .catch((e: ApiError) => toast.error(e.message));
    return () => {
      if (poll.current) clearInterval(poll.current);
    };
  }, []);

  const runBacktest = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.backtest(req);
      setResult(res);
      if (tab === "grid") setTab("montecarlo");
      toast.success(`Backtest completado: ${res.metrics.full.trades} operaciones`);
    } catch (e) {
      toast.error((e as ApiError).message);
    } finally {
      setLoading(false);
    }
  }, [req, tab]);

  const stopPolling = () => {
    if (poll.current) clearInterval(poll.current);
    poll.current = null;
  };

  const runOptimize = useCallback(async () => {
    try {
      const started = await api.startOptimize({ base: req, grid, ...opt });
      setJob(started);
      stopPolling();
      poll.current = setInterval(async () => {
        try {
          const j = await api.job(started.job_id);
          setJob(j);
          if (j.status === "done") {
            stopPolling();
            setTab("grid");
            toast.success(`Grid Search completado: ${j.result?.evaluated} combinaciones`);
          } else if (j.status === "error" || j.status === "cancelled") {
            stopPolling();
            if (j.status === "error") toast.error(j.message ?? "Error en la optimización");
          }
        } catch (e) {
          stopPolling();
          toast.error((e as ApiError).message);
        }
      }, 1000);
    } catch (e) {
      toast.error((e as ApiError).message);
    }
  }, [req, grid, opt]);

  const cancelOptimize = useCallback(async () => {
    if (!job) return;
    stopPolling();
    await api.cancelJob(job.job_id).catch(() => undefined);
    setJob(null);
    toast.info("Optimización cancelada");
  }, [job]);

  const applyRow = useCallback((row: GridRow) => {
    const p = row.params as {
      long_triggers: LongTrigger[];
      short_triggers: ShortTrigger[];
      atr_sl_mult: number;
      rr_ratio: number;
      exit_on_opposite: boolean;
      trend_filter: boolean;
      rsi_max: number | null;
      mfi_rising_bars: number;
    };
    setReq((r) => ({
      ...r,
      timeframe: row.timeframe as BacktestRequest["timeframe"],
      strategy: {
        ...r.strategy,
        long_triggers: p.long_triggers,
        short_triggers: p.short_triggers,
        filters: { ...r.strategy.filters, trend_filter: p.trend_filter, rsi_max: p.rsi_max, mfi_rising_bars: p.mfi_rising_bars },
      },
      exits: { ...r.exits, atr_sl_mult: p.atr_sl_mult, rr_ratio: p.rr_ratio, exit_on_opposite: p.exit_on_opposite },
    }));
    toast.info(`Parámetros de ${row.id} cargados. Pulsa "Ejecutar Backtest" para verlos en detalle.`);
  }, []);

  const optimizing = job !== null && (job.status === "queued" || job.status === "running");
  const gridResult = job?.status === "done" ? job.result : null;

  return (
    <div className="flex h-screen flex-col lg:flex-row">
      <div className="h-[55vh] shrink-0 lg:h-full">
        <ControlPanel
          req={req}
          setReq={setReq}
          grid={grid}
          setGrid={setGrid}
          opt={opt}
          setOpt={setOpt}
          assets={assets}
          resolved={resolved}
          onResolved={setResolved}
          onBacktest={runBacktest}
          onOptimize={runOptimize}
          onCancelOptimize={cancelOptimize}
          backtestLoading={loading}
          optimizeProgress={optimizing ? (job?.progress ?? 0) : null}
        />
      </div>

      <main className="min-w-0 flex-1 space-y-4 overflow-y-auto p-4">
        {result ? (
          <>
            <Header data={result} />
            <KpiGrid data={result} />
          </>
        ) : (
          <EmptyState />
        )}

        {(result || gridResult) && (
          <Tabs value={tab} onValueChange={(v) => setTab(String(v))}>
            <TabsList>
              <TabsTrigger value="montecarlo" disabled={!result}>Montecarlo</TabsTrigger>
              <TabsTrigger value="equity" disabled={!result}>Equity histórica</TabsTrigger>
              <TabsTrigger value="isoos" disabled={!result}>IS vs OOS</TabsTrigger>
              <TabsTrigger value="trades" disabled={!result}>Operaciones</TabsTrigger>
              <TabsTrigger value="grid" disabled={!gridResult}>Grid Search</TabsTrigger>
            </TabsList>

            {result && (
              <>
                <TabsContent value="montecarlo" className="space-y-4">
                  <MonteCarloPanel data={result} capital={req.risk.initial_capital} />
                </TabsContent>
                <TabsContent value="equity">
                  <Card>
                    <CardHeader>
                      <CardTitle className="text-sm">Curva de equity y drawdown (mark-to-market por vela)</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <EquityChart data={result} />
                    </CardContent>
                  </Card>
                </TabsContent>
                <TabsContent value="isoos">
                  <Card>
                    <CardContent className="pt-4">
                      <IsOosComparison data={result} />
                    </CardContent>
                  </Card>
                </TabsContent>
                <TabsContent value="trades">
                  <Card>
                    <CardContent className="pt-4">
                      <TradesTable trades={result.trades} />
                    </CardContent>
                  </Card>
                </TabsContent>
              </>
            )}
            {gridResult && (
              <TabsContent value="grid">
                <Card>
                  <CardContent className="pt-4">
                    <GridSearchTable result={gridResult} direction={req.strategy.direction} onApply={applyRow} />
                  </CardContent>
                </Card>
              </TabsContent>
            )}
          </Tabs>
        )}
      </main>
    </div>
  );
}

function Header({ data }: { data: BacktestResponse }) {
  const c = data.coverage;
  const r = data.resolved;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h2 className="text-lg font-semibold">{r.display_name}</h2>
        <span className="font-mono text-xs text-muted-foreground">
          {c.ticker} → {c.provider_symbol} · {c.source} · {c.timeframe}
          {c.resampled && ` (resampleado desde ${c.native_timeframe})`}
        </span>
        <span className="font-mono text-xs text-muted-foreground">
          {shortDate(c.first)} → {shortDate(c.last)} · {c.bars.toLocaleString("es-ES")} velas
        </span>
      </div>
      {c.warnings.length > 0 && (
        <div className="space-y-0.5 rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
          {c.warnings.map((w) => (
            <p key={w} className="flex items-start gap-1.5">
              <AlertTriangle className="mt-0.5 size-3 shrink-0" /> {w}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

function MonteCarloPanel({ data, capital }: { data: BacktestResponse; capital: number }) {
  const mc = data.montecarlo;
  if (!mc.available) {
    return (
      <Card>
        <CardContent className="py-6 text-sm text-muted-foreground">{mc.reason ?? "Montecarlo no disponible"}</CardContent>
      </Card>
    );
  }
  const fe = mc.final_equity!;
  const dd = mc.max_drawdown_pct!;
  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_340px]">
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Abanico de equity — {mc.n_sims} simulaciones ({mc.method})</CardTitle>
          <CardDescription className="text-xs">
            Curva histórica en azul, mediana discontinua, bandas P5–P95 y P25–P75, 150 curvas de muestra.{" "}
            {mc.source === "out_of_sample" ? "Origen: trades OOS." : "Origen: todos los trades."}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <MonteCarloFan mc={mc} capital={capital} />
        </CardContent>
      </Card>
      <div className="space-y-4">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Percentiles</CardTitle>
          </CardHeader>
          <CardContent>
            <table className="w-full text-xs">
              <thead className="text-muted-foreground">
                <tr>
                  <th className="text-left font-normal">Pct.</th>
                  <th className="text-right font-normal">Capital final</th>
                  <th className="text-right font-normal">Max DD</th>
                </tr>
              </thead>
              <tbody className="font-mono">
                {(["p5", "p25", "p50", "p75", "p95"] as const).map((k) => (
                  <tr key={k}>
                    <td className="py-0.5 uppercase text-muted-foreground">{k}</td>
                    <td className="text-right">{money(fe[k])}</td>
                    <td className="text-right text-red-300">−{pctRaw(dd[k], 1)}</td>
                  </tr>
                ))}
                <tr className="border-t">
                  <td className="py-0.5 text-sky-400">Real</td>
                  <td className="text-right text-sky-400">{money(mc.real_final_equity)}</td>
                  <td className="text-right text-sky-400">−{pctRaw(mc.real_max_drawdown_pct, 1)}</td>
                </tr>
              </tbody>
            </table>
            <p className="mt-2 text-[11px] text-muted-foreground">
              Capital final: P5 = peor escenario. Drawdown: P95 = peor escenario. Prob. de pérdida:{" "}
              {pctRaw(mc.probability_of_loss_pct, 1)}.
            </p>
            {mc.final_equity_invariant && (
              <p className="mt-2 flex gap-1 text-[11px] text-amber-300">
                <Info className="mt-0.5 size-3 shrink-0" />
                Con permutación pura el capital final es idéntico en todas las simulaciones (el producto de retornos
                no depende del orden); usa bootstrap para dispersión del capital final.
              </p>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Distribución del Max Drawdown</CardTitle>
          </CardHeader>
          <CardContent>
            <DrawdownHistogram mc={mc} />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function EmptyState() {
  return (
    <Card className="border-dashed">
      <CardContent className="flex flex-col items-center gap-2 py-16 text-center text-sm text-muted-foreground">
        <BarChart3 className="size-8 text-sky-400" />
        <p className="font-medium text-foreground">Configura la estrategia y pulsa «Ejecutar Backtest + Montecarlo»</p>
        <p className="max-w-lg text-xs">
          Señales confirmadas al cierre de la vela t y ejecutadas al open de t+1. Divergencias y punto dorado se
          confirman 2 velas después del pivote. La primera descarga de un activo puede tardar unos segundos; después se
          usa la caché Parquet local.
        </p>
      </CardContent>
    </Card>
  );
}
