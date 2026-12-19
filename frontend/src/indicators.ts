export const sma = (v: number[], n: number) => v.map((_, i) => i < n - 1 ? null : v.slice(i - n + 1, i + 1).reduce((a, b) => a + b, 0) / n)
export function ema(v: number[], n: number) {
  const out: (number | null)[] = v.map(() => null)
  if (v.length < n) return out
  let prev = v.slice(0, n).reduce((a, b) => a + b, 0) / n
  out[n - 1] = prev
  const k = 2 / (n + 1)
  for (let i = n; i < v.length; i++) { prev = v[i] * k + prev * (1 - k); out[i] = prev }
  return out
}
export function bollinger(v: number[], n: number, k = 2) {
  const mid = sma(v, n)
  const up = mid.map((m, i) => { if (m == null) return null; const w = v.slice(i - n + 1, i + 1); return m + k * Math.sqrt(w.reduce((a, x) => a + (x - m) ** 2, 0) / n) })
  const lo = mid.map((m, i) => m == null || up[i] == null ? null : 2 * m - (up[i] as number))
  return { mid, up, lo }
}
