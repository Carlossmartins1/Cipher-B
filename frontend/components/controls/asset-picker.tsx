"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { FieldLabel } from "@/components/controls/fields";
import { api, ApiError, type AssetsResponse, type ResolvedSymbol } from "@/lib/api";

type ResolveState =
  | { status: "idle" | "loading" }
  | { status: "ok"; data: ResolvedSymbol }
  | { status: "error"; message: string; suggestions: string[] };

export function AssetPicker({
  ticker,
  favorites,
  onChange,
  onResolved,
}: {
  ticker: string;
  favorites: AssetsResponse["favorites"];
  onChange: (ticker: string) => void;
  onResolved: (r: ResolvedSymbol | null) => void;
}) {
  const [draft, setDraft] = useState(ticker);
  const [syncedTicker, setSyncedTicker] = useState(ticker);
  const [state, setState] = useState<ResolveState>({ status: "idle" });
  if (syncedTicker !== ticker) {
    // El ticker cambió desde fuera (p. ej. al aplicar una fila del grid)
    setSyncedTicker(ticker);
    setDraft(ticker);
  }
  const view: ResolveState = draft.trim() ? state : { status: "idle" };

  // Resolución con debounce para previsualizar el enrutado del ticker
  useEffect(() => {
    const value = draft.trim();
    if (!value) {
      onResolved(null);
      return;
    }
    const ctrl = new AbortController();
    const id = setTimeout(async () => {
      setState({ status: "loading" });
      try {
        const data = await api.resolve(value, ctrl.signal);
        setState({ status: "ok", data });
        onResolved(data);
        if (value !== ticker) onChange(value);
      } catch (e) {
        if (ctrl.signal.aborted) return;
        const err = e as ApiError;
        setState({ status: "error", message: err.message, suggestions: err.suggestions ?? [] });
        onResolved(null);
      }
    }, 350);
    return () => {
      clearTimeout(id);
      ctrl.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft]);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-1">
        {favorites.map((f) => (
          <Button
            key={f.ticker}
            size="xs"
            variant={f.ticker === ticker ? "default" : "outline"}
            className="h-6 px-2 text-[11px]"
            onClick={() => setDraft(f.ticker)}
            title={`${f.ticker} → ${f.resolved.provider_symbol}`}
          >
            {f.label}
          </Button>
        ))}
      </div>
      <div className="space-y-1">
        <FieldLabel hint="Pega cualquier símbolo copiado de TradingView: BINANCE:BTCUSDT, BYBIT:LINKUSDT.P, FX:EURUSD, OANDA:XAUUSD, TVC:GOLD, ICEUS:CC1!, NASDAQ:AAPL… o una URL de TradingView.">
          Ticker de TradingView
        </FieldLabel>
        <Input
          className="h-8 font-mono text-sm uppercase"
          value={draft}
          placeholder="BINANCE:BTCUSDT"
          onChange={(e) => setDraft(e.target.value)}
          spellCheck={false}
        />
      </div>
      <ResolveBadge state={view} onPick={setDraft} />
    </div>
  );
}

function ResolveBadge({ state, onPick }: { state: ResolveState; onPick: (t: string) => void }) {
  if (state.status === "loading")
    return (
      <p className="flex items-center gap-1 text-xs text-muted-foreground">
        <Loader2 className="size-3 animate-spin" /> Resolviendo…
      </p>
    );
  if (state.status === "error")
    return (
      <div className="space-y-1 rounded-md border border-destructive/40 bg-destructive/10 p-2 text-xs">
        <p className="flex items-center gap-1 text-destructive">
          <AlertTriangle className="size-3" /> {state.message}
        </p>
        {state.suggestions.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {state.suggestions.map((s) => (
              <button key={s} className="font-mono underline-offset-2 hover:underline" onClick={() => onPick(s)}>
                {s}
              </button>
            ))}
          </div>
        )}
      </div>
    );
  if (state.status !== "ok") return null;
  const r = state.data;
  return (
    <div className="space-y-1 rounded-md border bg-muted/30 p-2 text-xs">
      <div className="flex flex-wrap items-center gap-1">
        <CheckCircle2 className="size-3 text-emerald-400" />
        <span className="font-medium">{r.display_name}</span>
        <Badge variant="secondary" className="font-mono text-[10px]">
          {r.provider === "ccxt" ? `ccxt:${r.exchange_id}` : "yfinance"}
        </Badge>
        <Badge variant="outline" className="font-mono text-[10px]">
          {r.provider_symbol}
        </Badge>
        <Badge variant="outline" className="text-[10px]">
          {r.asset_class} · {r.market_type}
        </Badge>
        {r.is_proxy && (
          <Badge className="bg-amber-500/20 text-[10px] text-amber-300" variant="outline">
            proxy
          </Badge>
        )}
      </div>
      {r.notes.map((n) => (
        <p key={n} className="text-muted-foreground">
          {n}
        </p>
      ))}
    </div>
  );
}
