// Every amount is written in XTS (the ISO 4217 code reserved for testing) after the figure: 1,234 XTS, 1.2m XTS.

export function money(x: number | null | undefined): string {
  if (x == null || !isFinite(x)) return "–";
  const s = Math.round(Math.abs(x)).toLocaleString("en-GB");
  return `${x < 0 ? "−" : ""}${s} XTS`;
}

export function moneyShort(x: number | null | undefined): string {
  if (x == null || !isFinite(x)) return "–";
  const a = Math.abs(x);
  const sign = x < 0 ? "−" : "";
  if (a >= 1e8) return `${sign}${Math.round(a / 1e6).toLocaleString("en-GB")}m XTS`;
  if (a >= 1e6) return `${sign}${(a / 1e6).toFixed(1)}m XTS`;
  if (a >= 1e3) return `${sign}${Math.round(a / 1e3)}k XTS`;
  return `${sign}${Math.round(a)} XTS`;
}

export function num(x: number | null | undefined): string {
  if (x == null) return "–";
  return Number.isInteger(x) ? x.toLocaleString("en-GB") : x.toLocaleString("en-GB", { maximumFractionDigits: 2 });
}

export function cell(v: string | number | null, col = ""): string {
  if (v == null || v === "") return "blank";
  if (/YEAR|MONTH/i.test(col)) return String(v);
  if (typeof v === "number") return num(v);
  return v;
}
