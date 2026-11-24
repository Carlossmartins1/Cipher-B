const nf = (digits: number) =>
  new Intl.NumberFormat("es-ES", { minimumFractionDigits: digits, maximumFractionDigits: digits });

export function num(v: number | null | undefined, digits = 2): string {
  return v === null || v === undefined || Number.isNaN(v) ? "—" : nf(digits).format(v);
}

/** Fracción (0.123) -> "12,30 %" */
export function pct(v: number | null | undefined, digits = 2): string {
  return v === null || v === undefined || Number.isNaN(v) ? "—" : `${nf(digits).format(v * 100)} %`;
}

/** Valor ya en porcentaje (12.3) -> "12,30 %" */
export function pctRaw(v: number | null | undefined, digits = 2): string {
  return v === null || v === undefined || Number.isNaN(v) ? "—" : `${nf(digits).format(v)} %`;
}

export function money(v: number | null | undefined, digits = 0): string {
  return v === null || v === undefined || Number.isNaN(v)
    ? "—"
    : new Intl.NumberFormat("es-ES", { style: "currency", currency: "USD", maximumFractionDigits: digits }).format(v);
}

export function shortDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  return iso.slice(0, 16).replace("T", " ");
}

/** "1, 1.5, 2" -> [1, 1.5, 2]; admite coma decimal española con ';' como separador. */
export function parseNumberList(text: string): number[] {
  const sep = text.includes(";") ? ";" : ",";
  return text
    .split(sep)
    .map((s) => s.trim().replace(",", "."))
    .filter(Boolean)
    .map(Number)
    .filter((n) => Number.isFinite(n));
}
