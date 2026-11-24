"use client";

import { FlaskConical, Loader2, Play, Square } from "lucide-react";

import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { AssetPicker } from "@/components/controls/asset-picker";
import {
  CheckList,
  FieldLabel,
  NumberField,
  NumberListField,
  OptionalNumberField,
  SelectField,
  SliderField,
  SwitchField,
} from "@/components/controls/fields";
import type { AssetsResponse, BacktestRequest, GridIn, LongTrigger, ResolvedSymbol, ShortTrigger } from "@/lib/api";
import {
  countCombinations,
  LONG_TRIGGER_LABELS,
  LONG_TRIGGER_SETS,
  SHORT_TRIGGER_LABELS,
  SHORT_TRIGGER_SETS,
  TIMEFRAMES,
  triggerSetLabel,
  type OptimizeSettings,
} from "@/lib/defaults";
import { components } from "@/lib/api-types";

type S = components["schemas"];

const BOOL_GRID = [
  { value: "no", label: "No" },
  { value: "yes", label: "Sí" },
  { value: "both", label: "Probar ambos" },
] as const;
type BoolGrid = (typeof BOOL_GRID)[number]["value"];
const toBoolGrid = (v: boolean[]): BoolGrid => (v.length === 2 ? "both" : v[0] ? "yes" : "no");
const fromBoolGrid = (v: BoolGrid): boolean[] => (v === "both" ? [false, true] : [v === "yes"]);

export interface ControlPanelProps {
  req: BacktestRequest;
  setReq: (fn: (r: BacktestRequest) => BacktestRequest) => void;
  grid: GridIn;
  setGrid: (fn: (g: GridIn) => GridIn) => void;
  opt: OptimizeSettings;
  setOpt: (fn: (o: OptimizeSettings) => OptimizeSettings) => void;
  assets: AssetsResponse | null;
  resolved: ResolvedSymbol | null;
  onResolved: (r: ResolvedSymbol | null) => void;
  onBacktest: () => void;
  onOptimize: () => void;
  onCancelOptimize: () => void;
  backtestLoading: boolean;
  optimizeProgress: number | null;
}

export function ControlPanel(p: ControlPanelProps) {
  const { req, setReq, grid, setGrid, opt, setOpt, resolved } = p;
  const s = req.strategy;
  const f = s.filters;
  const x = req.exits;
  const mc = req.montecarlo;
  const costs = req.costs ?? resolved?.cost_defaults ?? null;

  const updStrategy = (patch: Partial<S["StrategyIn"]>) => setReq((r) => ({ ...r, strategy: { ...r.strategy, ...patch } }));
  const updFilters = (patch: Partial<S["FiltersIn"]>) =>
    setReq((r) => ({ ...r, strategy: { ...r.strategy, filters: { ...r.strategy.filters, ...patch } } }));
  const updExits = (patch: Partial<S["ExitsIn"]>) => setReq((r) => ({ ...r, exits: { ...r.exits, ...patch } }));
  const updRisk = (patch: Partial<S["RiskIn"]>) => setReq((r) => ({ ...r, risk: { ...r.risk, ...patch } }));
  const updMC = (patch: Partial<S["MonteCarloIn"]>) => setReq((r) => ({ ...r, montecarlo: { ...r.montecarlo, ...patch } }));
  const updCosts = (patch: Partial<S["CostsIn"]>) =>
    setReq((r) => ({ ...r, costs: { ...(r.costs ?? resolved?.cost_defaults ?? defaultsFallback), ...patch } }));

  const combos = countCombinations(grid);
  const showLong = s.direction !== "short";
  const showShort = s.direction !== "long";
  const optimizing = p.optimizeProgress !== null;

  return (
    <aside className="flex h-full w-full flex-col border-r bg-card/40 lg:w-[360px]">
      <div className="flex items-center gap-2 border-b px-4 py-3">
        <FlaskConical className="size-5 text-sky-400" />
        <div>
          <h1 className="text-sm font-semibold">Cipher-B Quant Lab</h1>
          <p className="text-[11px] text-muted-foreground">VuManChu Cipher B · Backtest · WFA · Montecarlo</p>
        </div>
      </div>

      <ScrollArea className="min-h-0 flex-1">
        <Accordion multiple defaultValue={["asset", "risk", "entry", "exit"]} className="px-4">
          <AccordionItem value="asset">
            <AccordionTrigger>Activo y periodo</AccordionTrigger>
            <AccordionContent className="space-y-3">
              <AssetPicker
                ticker={req.ticker}
                favorites={p.assets?.favorites ?? []}
                onChange={(ticker) => setReq((r) => ({ ...r, ticker }))}
                onResolved={p.onResolved}
              />
              <div className="space-y-1">
                <FieldLabel hint="2h y 3h se resamplean desde 1h cuando el proveedor no los ofrece de forma nativa.">
                  Temporalidad
                </FieldLabel>
                <div className="grid grid-cols-5 gap-1">
                  {TIMEFRAMES.map((tf) => (
                    <Button
                      key={tf}
                      size="sm"
                      variant={req.timeframe === tf ? "default" : "outline"}
                      onClick={() => setReq((r) => ({ ...r, timeframe: tf }))}
                    >
                      {tf}
                    </Button>
                  ))}
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div className="space-y-1">
                  <FieldLabel>Desde</FieldLabel>
                  <Input
                    type="date"
                    className="h-8 text-sm"
                    value={req.start ?? ""}
                    onChange={(e) => setReq((r) => ({ ...r, start: e.target.value || null }))}
                  />
                </div>
                <div className="space-y-1">
                  <FieldLabel>Hasta</FieldLabel>
                  <Input
                    type="date"
                    className="h-8 text-sm"
                    value={req.end ?? ""}
                    onChange={(e) => setReq((r) => ({ ...r, end: e.target.value || null }))}
                  />
                </div>
              </div>
            </AccordionContent>
          </AccordionItem>

          <AccordionItem value="risk">
            <AccordionTrigger>Capital, riesgo y costes</AccordionTrigger>
            <AccordionContent className="space-y-3">
              <div className="grid grid-cols-2 gap-2">
                <NumberField
                  label="Capital inicial"
                  value={req.risk.initial_capital}
                  min={1}
                  onChange={(v) => updRisk({ initial_capital: v })}
                  suffix="$"
                />
                <NumberField
                  label="Apalancamiento máx."
                  hint="Tope del nocional: equity × apalancamiento."
                  value={req.risk.max_leverage}
                  min={0.1}
                  max={200}
                  onChange={(v) => updRisk({ max_leverage: v })}
                  suffix="x"
                />
              </div>
              <SliderField
                label="Riesgo por operación"
                hint="Porcentaje del equity actual que se pierde si salta el stop (tamaño = riesgo / distancia al SL, incluyendo costes)."
                value={req.risk.risk_pct}
                min={0.1}
                max={10}
                step={0.1}
                suffix="%"
                onChange={(v) => updRisk({ risk_pct: v })}
              />
              <Separator />
              <SwitchField
                label="Costes por defecto del activo"
                hint="Usa la comisión, slippage y swap típicos de la clase de activo detectada."
                checked={req.costs === null}
                onChange={(useDefault) =>
                  setReq((r) => ({ ...r, costs: useDefault ? null : { ...(resolved?.cost_defaults ?? defaultsFallback) } }))
                }
              />
              {costs && (
                <div className="grid grid-cols-2 gap-2">
                  <CostInput label="Comisión / lado" value={costs.commission_pct} disabled={req.costs === null}
                    onChange={(v) => updCosts({ commission_pct: v })} />
                  <CostInput label="Slippage / ejecución" value={costs.slippage_pct} disabled={req.costs === null}
                    onChange={(v) => updCosts({ slippage_pct: v })} />
                  <CostInput label="Funding/swap largo · día" value={costs.swap_long_daily_pct}
                    disabled={req.costs === null} onChange={(v) => updCosts({ swap_long_daily_pct: v })} />
                  <CostInput label="Funding/swap corto · día" value={costs.swap_short_daily_pct}
                    disabled={req.costs === null} onChange={(v) => updCosts({ swap_short_daily_pct: v })} />
                </div>
              )}
              <p className="text-[11px] text-muted-foreground">
                El funding/swap se cobra por cada día completo solo si la operación supera las 24 h.
              </p>
            </AccordionContent>
          </AccordionItem>

          <AccordionItem value="entry">
            <AccordionTrigger>Reglas de entrada (Cipher B)</AccordionTrigger>
            <AccordionContent className="space-y-3">
              <SelectField
                label="Dirección"
                value={s.direction}
                options={[
                  { value: "long", label: "Solo largos" },
                  { value: "short", label: "Solo cortos" },
                  { value: "both", label: "Largos y cortos" },
                ]}
                onChange={(direction) => updStrategy({ direction })}
              />
              {showLong && (
                <div className="space-y-1.5">
                  <FieldLabel hint="Señales confirmadas al cierre de la vela; entrada al open siguiente. Divergencias y punto dorado se confirman 2 velas después del pivote.">
                    Gatillos de largo
                  </FieldLabel>
                  <CheckList<LongTrigger>
                    options={Object.entries(LONG_TRIGGER_LABELS).map(([value, label]) => ({
                      value: value as LongTrigger,
                      label,
                    }))}
                    value={s.long_triggers}
                    onChange={(long_triggers) => updStrategy({ long_triggers })}
                  />
                </div>
              )}
              {showShort && (
                <div className="space-y-1.5">
                  <FieldLabel>Gatillos de corto</FieldLabel>
                  <CheckList<ShortTrigger>
                    options={Object.entries(SHORT_TRIGGER_LABELS).map(([value, label]) => ({
                      value: value as ShortTrigger,
                      label,
                    }))}
                    value={s.short_triggers}
                    onChange={(short_triggers) => updStrategy({ short_triggers })}
                  />
                </div>
              )}
              <div className="grid grid-cols-2 gap-2">
                <SelectField
                  label="Combinación"
                  hint="Cualquiera (OR) o todos (AND). Con AND, cada gatillo debe haber ocurrido dentro de la ventana de confluencia."
                  value={s.trigger_mode}
                  options={[
                    { value: "any", label: "Cualquiera (OR)" },
                    { value: "all", label: "Todos (AND)" },
                  ]}
                  onChange={(trigger_mode) => updStrategy({ trigger_mode })}
                />
                <NumberField
                  label="Ventana confluencia"
                  hint="Velas hacia atrás en las que deben coincidir los gatillos en modo AND (0 = misma vela)."
                  value={s.confluence_window}
                  min={0}
                  max={50}
                  onChange={(v) => updStrategy({ confluence_window: Math.round(v) })}
                  suffix="velas"
                />
              </div>
              <Separator />
              <p className="text-[11px] text-muted-foreground">
                Filtros (definidos para largos; en cortos se aplican en espejo si está activado).
              </p>
              <OptionalNumberField label="RSI mínimo" value={f.rsi_min} defaultValue={20} min={0} max={100}
                onChange={(v) => updFilters({ rsi_min: v })} />
              <OptionalNumberField label="RSI máximo" value={f.rsi_max} defaultValue={40} min={0} max={100}
                onChange={(v) => updFilters({ rsi_max: v })} />
              <OptionalNumberField label="Stoch K mínimo" value={f.stoch_k_min} defaultValue={0} min={0} max={100}
                onChange={(v) => updFilters({ stoch_k_min: v })} />
              <OptionalNumberField label="Stoch K máximo" value={f.stoch_k_max} defaultValue={20} min={0} max={100}
                onChange={(v) => updFilters({ stoch_k_max: v })} />
              <OptionalNumberField label="MFI mínimo" hint="Área RSI+MFI de Cipher B (verde > 0, roja < 0)."
                value={f.mfi_min} defaultValue={0} onChange={(v) => updFilters({ mfi_min: v })} />
              <OptionalNumberField label="MFI máximo" value={f.mfi_max} defaultValue={0}
                onChange={(v) => updFilters({ mfi_max: v })} />
              <NumberField
                label="MFI ascendente (N velas)"
                hint="rsiMFI[t] > rsiMFI[t-N]. 0 = desactivado."
                value={f.mfi_rising_bars}
                min={0}
                max={50}
                onChange={(v) => updFilters({ mfi_rising_bars: Math.round(v) })}
              />
              <SwitchField label={`Filtro de tendencia (close > EMA ${f.trend_ema_len})`} checked={f.trend_filter}
                onChange={(trend_filter) => updFilters({ trend_filter })} />
              {showShort && (
                <SwitchField label="Filtros en espejo para cortos" checked={f.mirror_for_short}
                  hint="RSI/Stoch → 100−x, MFI → −x, EMA invertida."
                  onChange={(mirror_for_short) => updFilters({ mirror_for_short })} />
              )}
            </AccordionContent>
          </AccordionItem>

          <AccordionItem value="exit">
            <AccordionTrigger>Reglas de salida</AccordionTrigger>
            <AccordionContent className="space-y-3">
              <SliderField
                label="Stop-Loss (× ATR 14)"
                value={x.atr_sl_mult}
                min={0.5}
                max={6}
                step={0.1}
                onChange={(atr_sl_mult) => updExits({ atr_sl_mult })}
              />
              <SwitchField label="Take-Profit por ratio R:B" checked={x.use_take_profit}
                onChange={(use_take_profit) => updExits({ use_take_profit })} />
              {x.use_take_profit && (
                <SliderField label="Ratio riesgo/beneficio" value={x.rr_ratio} min={0.5} max={6} step={0.1}
                  onChange={(rr_ratio) => updExits({ rr_ratio })} />
              )}
              <SwitchField
                label="Cerrar por señal contraria"
                hint="Largos se cierran con el punto rojo (sellSignal) y cortos con el verde; ejecución al open siguiente."
                checked={x.exit_on_opposite}
                onChange={(exit_on_opposite) => updExits({ exit_on_opposite })}
              />
            </AccordionContent>
          </AccordionItem>

          <AccordionItem value="mc">
            <AccordionTrigger>Montecarlo</AccordionTrigger>
            <AccordionContent className="space-y-3">
              <SliderField label="Simulaciones" value={mc.n_sims} min={500} max={5000} step={100}
                onChange={(n) => updMC({ n_sims: Math.round(n) })} />
              <div className="grid grid-cols-2 gap-2">
                <SelectField
                  label="Método"
                  hint="Permutación conserva el capital final (solo cambia el camino/drawdown). Bootstrap remuestrea con reemplazo y varía también el capital final."
                  value={mc.method}
                  options={[
                    { value: "bootstrap", label: "Bootstrap" },
                    { value: "permutation", label: "Permutación" },
                  ]}
                  onChange={(method) => updMC({ method })}
                />
                <SelectField
                  label="Trades de origen"
                  value={mc.source}
                  options={[
                    { value: "full", label: "Todo el periodo" },
                    { value: "out_of_sample", label: "Solo OOS" },
                  ]}
                  onChange={(source) => updMC({ source })}
                />
              </div>
              <SliderField label="Umbral de ruina" hint="Ruina = el equity toca −X% del capital inicial en algún momento."
                value={mc.ruin_threshold_pct} min={5} max={90} step={1} suffix="%"
                onChange={(v) => updMC({ ruin_threshold_pct: v })} />
              <SliderField label="Prob. de omitir trade" hint="Estrés adicional: cada trade se omite con esta probabilidad."
                value={mc.skip_prob * 100} min={0} max={50} step={1} suffix="%"
                onChange={(v) => updMC({ skip_prob: v / 100 })} />
            </AccordionContent>
          </AccordionItem>

          <AccordionItem value="grid">
            <AccordionTrigger>Grid Search / Walk-Forward</AccordionTrigger>
            <AccordionContent className="space-y-3">
              <div className="space-y-1.5">
                <FieldLabel>Temporalidades</FieldLabel>
                <div className="flex flex-wrap gap-3">
                  <CheckList
                    options={TIMEFRAMES.map((t) => ({ value: t, label: t }))}
                    value={grid.timeframes}
                    onChange={(timeframes) => setGrid((g) => ({ ...g, timeframes }))}
                  />
                </div>
              </div>
              {showLong && (
                <TriggerSets
                  label="Conjuntos de gatillos (largo)"
                  sets={LONG_TRIGGER_SETS}
                  value={grid.long_trigger_sets}
                  onChange={(long_trigger_sets) => setGrid((g) => ({ ...g, long_trigger_sets }))}
                />
              )}
              {showShort && (
                <TriggerSets
                  label="Conjuntos de gatillos (corto)"
                  sets={SHORT_TRIGGER_SETS}
                  value={grid.short_trigger_sets}
                  onChange={(short_trigger_sets) => setGrid((g) => ({ ...g, short_trigger_sets }))}
                />
              )}
              <div className="grid grid-cols-2 gap-2">
                <NumberListField label="SL (× ATR)" value={grid.atr_sl_mult}
                  onChange={(atr_sl_mult) => setGrid((g) => ({ ...g, atr_sl_mult }))} />
                <NumberListField label="Ratio R:B" value={grid.rr_ratio}
                  onChange={(rr_ratio) => setGrid((g) => ({ ...g, rr_ratio }))} />
                <NumberListField label="MFI ascendente N" value={grid.mfi_rising_bars}
                  onChange={(v) => setGrid((g) => ({ ...g, mfi_rising_bars: v.map(Math.round) }))} />
                <RsiMaxList value={grid.rsi_max} onChange={(rsi_max) => setGrid((g) => ({ ...g, rsi_max }))} />
                <SelectField label="Salida contraria" value={toBoolGrid(grid.exit_on_opposite)} options={[...BOOL_GRID]}
                  onChange={(v) => setGrid((g) => ({ ...g, exit_on_opposite: fromBoolGrid(v) }))} />
                <SelectField label="Filtro EMA" value={toBoolGrid(grid.trend_filter)} options={[...BOOL_GRID]}
                  onChange={(v) => setGrid((g) => ({ ...g, trend_filter: fromBoolGrid(v) }))} />
              </div>
              <Separator />
              <div className="grid grid-cols-2 gap-2">
                <SelectField
                  label="Objetivo (IS)"
                  value={opt.objective}
                  options={[
                    { value: "profit_factor", label: "Profit Factor" },
                    { value: "sharpe", label: "Sharpe" },
                    { value: "expectancy_r", label: "Esperanza (R)" },
                    { value: "total_return", label: "Retorno total" },
                  ]}
                  onChange={(objective) => setOpt((o) => ({ ...o, objective }))}
                />
                <NumberField label="Trades mínimos IS" value={opt.min_trades} min={1}
                  onChange={(v) => setOpt((o) => ({ ...o, min_trades: Math.round(v) }))} />
                <SelectField
                  label="Validación"
                  hint="Holdout: un corte 70% IS / 30% OOS. Rolling: N ventanas consecutivas, cada una 70/30."
                  value={opt.wf_mode}
                  options={[
                    { value: "holdout", label: "Holdout 70/30" },
                    { value: "rolling", label: "Walk-Forward rolling" },
                  ]}
                  onChange={(wf_mode) => setOpt((o) => ({ ...o, wf_mode }))}
                />
                {opt.wf_mode === "rolling" && (
                  <NumberField label="Ventanas" value={opt.n_windows} min={2} max={12}
                    onChange={(v) => setOpt((o) => ({ ...o, n_windows: Math.round(v) }))} />
                )}
              </div>
              <p className={`text-xs ${combos > 5000 ? "text-destructive" : "text-muted-foreground"}`}>
                {combos.toLocaleString("es-ES")} combinaciones {combos > 5000 && "(máx. 5.000)"}
              </p>
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      </ScrollArea>

      <div className="space-y-2 border-t p-3">
        <Button className="w-full" onClick={p.onBacktest} disabled={p.backtestLoading || !p.resolved}>
          {p.backtestLoading ? <Loader2 className="animate-spin" /> : <Play />}
          Ejecutar Backtest + Montecarlo
        </Button>
        {optimizing ? (
          <div className="space-y-1">
            <Progress value={(p.optimizeProgress ?? 0) * 100} />
            <Button variant="outline" className="w-full" onClick={p.onCancelOptimize}>
              <Square /> Cancelar optimización ({Math.round((p.optimizeProgress ?? 0) * 100)} %)
            </Button>
          </div>
        ) : (
          <Button
            variant="secondary"
            className="w-full"
            onClick={p.onOptimize}
            disabled={!p.resolved || combos > 5000 || grid.timeframes.length === 0}
          >
            <FlaskConical /> Ejecutar Grid Search (Optimizar)
          </Button>
        )}
      </div>
    </aside>
  );
}

const defaultsFallback = { commission_pct: 0.04, slippage_pct: 0.02, swap_long_daily_pct: 0.03, swap_short_daily_pct: 0.03 };

function CostInput({ label, value, onChange, disabled }: {
  label: string; value: number; onChange: (v: number) => void; disabled: boolean;
}) {
  return (
    <div className="space-y-1">
      <FieldLabel>{label}</FieldLabel>
      <div className="flex items-center gap-1">
        <Input
          type="number"
          step={0.01}
          className="h-8 font-mono text-sm"
          value={value}
          disabled={disabled}
          onChange={(e) => e.target.value !== "" && onChange(Number(e.target.value))}
        />
        <span className="text-xs text-muted-foreground">%</span>
      </div>
    </div>
  );
}

function TriggerSets<T extends string>({ label, sets, value, onChange }: {
  label: string; sets: T[][]; value: T[][]; onChange: (v: T[][]) => void;
}) {
  const key = (s: T[]) => s.join("+");
  const selected = new Set(value.map(key));
  return (
    <div className="space-y-1.5">
      <FieldLabel>{label}</FieldLabel>
      <CheckList
        options={sets.map((s) => ({ value: key(s), label: triggerSetLabel(s) }))}
        value={[...selected]}
        onChange={(keys) => onChange(sets.filter((s) => keys.includes(key(s))))}
      />
    </div>
  );
}

function RsiMaxList({ value, onChange }: { value: (number | null)[]; onChange: (v: (number | null)[]) => void }) {
  const text = value.map((v) => (v === null ? "off" : v)).join(", ");
  return (
    <div className="space-y-1">
      <FieldLabel hint="Lista de umbrales de RSI máximo; 'off' = sin filtro.">RSI máximo</FieldLabel>
      <Input
        key={text}
        className="h-8 font-mono text-sm"
        defaultValue={text}
        onBlur={(e) => {
          const parsed = e.target.value
            .split(",")
            .map((t) => t.trim().toLowerCase())
            .filter(Boolean)
            .map((t) => (t === "off" ? null : Number(t)))
            .filter((v) => v === null || Number.isFinite(v)) as (number | null)[];
          onChange(parsed.length ? parsed : [null]);
        }}
      />
    </div>
  );
}
