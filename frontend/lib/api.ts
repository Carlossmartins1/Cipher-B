import type { components } from "@/lib/api-types";

type S = components["schemas"];

export type BacktestRequest = S["BacktestRequest"];
export type BacktestResponse = S["BacktestResponse"];
export type OptimizeRequest = S["OptimizeRequest"];
export type GridIn = S["GridIn"];
export type GridRow = S["GridRowOut"];
export type JobOut = S["JobOut"];
export type ResolvedSymbol = S["ResolvedOut"];
export type AssetsResponse = S["AssetsResponse"];
export type MonteCarloOut = S["MonteCarloOut"];
export type Trade = S["TradeOut"];
export type Metrics = BacktestResponse["metrics"][string];
export type Timeframe = BacktestRequest["timeframe"];
export type LongTrigger = S["StrategyIn"]["long_triggers"][number];
export type ShortTrigger = S["StrategyIn"]["short_triggers"][number];

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public suggestions: string[] = [],
  ) {
    super(message);
  }
}

function describeDetail(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => `${(d.loc ?? []).slice(1).join(".")}: ${d.msg ?? ""}`)
      .join(" · ");
  }
  return "Error desconocido";
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError(`No se puede conectar con el backend en ${API_URL}. ¿Está arrancado uvicorn?`, 0);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError(describeDetail(body.detail), res.status, body.suggestions ?? []);
  }
  return res.json() as Promise<T>;
}

export const api = {
  assets: () => request<AssetsResponse>("/api/assets"),
  resolve: (ticker: string, signal?: AbortSignal) =>
    request<ResolvedSymbol>(`/api/symbols/resolve?ticker=${encodeURIComponent(ticker)}`, { signal }),
  backtest: (body: BacktestRequest) =>
    request<BacktestResponse>("/api/backtest", { method: "POST", body: JSON.stringify(body) }),
  startOptimize: (body: OptimizeRequest) =>
    request<JobOut>("/api/optimize", { method: "POST", body: JSON.stringify(body) }),
  job: (id: string) => request<JobOut>(`/api/optimize/${id}`),
  cancelJob: (id: string) => request<JobOut>(`/api/optimize/${id}`, { method: "DELETE" }),
};
