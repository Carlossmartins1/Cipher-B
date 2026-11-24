import type { BacktestRequest, GridIn, LongTrigger, OptimizeRequest, ShortTrigger, Timeframe } from "@/lib/api";

export const TIMEFRAMES: Timeframe[] = ["1h", "2h", "3h", "4h", "1d"];

export const LONG_TRIGGER_LABELS: Record<LongTrigger, string> = {
  buySignal: "Punto verde",
  wtGoldBuy: "Punto dorado",
  wtBullDiv: "Divergencia alcista",
  wtBullDiv_add: "Divergencia alcista (2º rango)",
  buySignalDiv: "Punto verde + div.",
};

export const SHORT_TRIGGER_LABELS: Record<ShortTrigger, string> = {
  sellSignal: "Punto rojo",
  wtBearDiv: "Divergencia bajista",
  wtBearDiv_add: "Divergencia bajista (2º rango)",
  sellSignalDiv: "Punto rojo + div.",
};

export function defaultRequest(): BacktestRequest {
  return {
    ticker: "BINANCE:BTCUSDT",
    timeframe: "4h",
    start: "2021-01-01",
    end: null,
    strategy: {
      direction: "long",
      long_triggers: ["buySignal"],
      short_triggers: ["sellSignal"],
      trigger_mode: "any",
      confluence_window: 0,
      filters: {
        rsi_min: null,
        rsi_max: null,
        stoch_k_min: null,
        stoch_k_max: null,
        mfi_min: null,
        mfi_max: null,
        mfi_rising_bars: 0,
        trend_filter: false,
        trend_ema_len: 200,
        mirror_for_short: true,
      },
    },
    exits: {
      atr_len: 14,
      atr_sl_mult: 1.5,
      use_take_profit: true,
      rr_ratio: 2,
      exit_on_opposite: false,
      exit_long_on: ["sellSignal"],
      exit_short_on: ["buySignal"],
    },
    costs: null,
    risk: { initial_capital: 10000, risk_pct: 1, max_leverage: 10 },
    montecarlo: {
      enabled: true,
      n_sims: 1000,
      method: "bootstrap",
      ruin_threshold_pct: 30,
      skip_prob: 0,
      seed: 42,
      source: "full",
    },
    mfi_zero_range: "nan",
  };
}

export function defaultGrid(): GridIn {
  return {
    timeframes: ["1h", "4h", "1d"],
    long_trigger_sets: [["buySignal"], ["wtGoldBuy"], ["wtBullDiv"]],
    short_trigger_sets: [["sellSignal"]],
    atr_sl_mult: [1, 1.5, 2],
    rr_ratio: [1.5, 2, 3],
    exit_on_opposite: [false],
    trend_filter: [false, true],
    rsi_max: [null],
    mfi_rising_bars: [0],
  };
}

export type OptimizeSettings = Omit<OptimizeRequest, "base" | "grid">;

export function defaultOptimizeSettings(): OptimizeSettings {
  return { objective: "profit_factor", min_trades: 10, wf_mode: "holdout", n_windows: 4 };
}

export const LONG_TRIGGER_SETS: LongTrigger[][] = [
  ["buySignal"],
  ["wtGoldBuy"],
  ["wtBullDiv"],
  ["wtBullDiv_add"],
  ["buySignal", "wtBullDiv"],
  ["buySignal", "wtGoldBuy"],
  ["buySignalDiv"],
];

export const SHORT_TRIGGER_SETS: ShortTrigger[][] = [
  ["sellSignal"],
  ["wtBearDiv"],
  ["wtBearDiv_add"],
  ["sellSignal", "wtBearDiv"],
  ["sellSignalDiv"],
];

export function triggerSetLabel(set: string[]): string {
  const labels: Record<string, string> = { ...LONG_TRIGGER_LABELS, ...SHORT_TRIGGER_LABELS };
  return set.map((t) => labels[t] ?? t).join(" + ");
}

export function countCombinations(g: GridIn): number {
  return [
    g.timeframes,
    g.long_trigger_sets,
    g.short_trigger_sets,
    g.atr_sl_mult,
    g.rr_ratio,
    g.exit_on_opposite,
    g.trend_filter,
    g.rsi_max,
    g.mfi_rising_bars,
  ].reduce((acc, arr) => acc * Math.max(arr?.length ?? 1, 1), 1);
}
