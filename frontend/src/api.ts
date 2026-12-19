import { useEffect, useRef, useState } from 'react'

export async function api<T = any>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch('/api' + path, init)
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}
export const post = <T = any,>(p: string, body: unknown, method = 'POST') =>
  api<T>(p, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export type Candle = { t: number; o: number; h: number; l: number; c: number; v: number }
export type Pt = { time?: number; price?: number }
export type Drawing = { id: string; symbol: string; type: string; points: Pt[]; style: { color?: string; width?: number }; positions?: any }
export type Frame = { fid: number; ts: number; o: number; h: number; l: number; c: number; v: number; n: number; bid: number | null; ask: number | null }
export type SymInfo = { symbol: string; kind: 'crypto' | 'forex'; source: string; enabled: boolean }

export const TFS: Record<string, number> = { '1s': 1, '5s': 5, '15s': 15, '30s': 30, '1m': 60, '5m': 300, '15m': 900, '1h': 3600, '4h': 14400, '1d': 86400 }

export function applyTick(arr: Candle[], tfSec: number, tsMs: number, price: number, qty: number): Candle {
  const t = Math.floor(tsMs / 1000 / tfSec) * tfSec
  const last = arr[arr.length - 1]
  if (last && last.t === t) {
    last.h = Math.max(last.h, price); last.l = Math.min(last.l, price); last.c = price; last.v += qty
    return { ...last }
  }
  if (last && t < last.t) return { ...last }
  const c = { t, o: price, h: price, l: price, c: price, v: qty }
  arr.push(c)
  return { ...c }
}
export function applyFrame(arr: Candle[], tfSec: number, f: Frame): Candle {
  const t = Math.floor(f.ts / 1000 / tfSec) * tfSec
  const last = arr[arr.length - 1]
  if (last && last.t === t) {
    last.h = Math.max(last.h, f.h); last.l = Math.min(last.l, f.l); last.c = f.c; last.v += f.v
    return { ...last }
  }
  const c = { t, o: f.o, h: f.h, l: f.l, c: f.c, v: f.v }
  arr.push(c)
  return { ...c }
}

export function useLive(onMsg: (m: any) => void) {
  const cb = useRef(onMsg); cb.current = onMsg
  const [ok, setOk] = useState(false)
  useEffect(() => {
    let ws: WebSocket | null = null, stop = false, timer: any
    const connect = () => {
      ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/live`)
      ws.onopen = () => setOk(true)
      ws.onclose = () => { setOk(false); if (!stop) timer = setTimeout(connect, 2000) }
      ws.onmessage = e => cb.current(JSON.parse(e.data))
    }
    connect()
    return () => { stop = true; clearTimeout(timer); ws?.close() }
  }, [])
  return ok
}

export function usePoll<T>(path: string, ms: number): T | null {
  const [d, setD] = useState<T | null>(null)
  useEffect(() => {
    let alive = true
    const go = () => api<T>(path).then(x => alive && setD(x)).catch(() => alive && setD(null))
    go(); const id = setInterval(go, ms)
    return () => { alive = false; clearInterval(id) }
  }, [path, ms])
  return d
}
export const iso = (sec: number) => new Date(sec * 1000).toISOString().replace('T', ' ').slice(0, 19)
export const fmtBytes = (n: number) => n > 1e9 ? (n / 1e9).toFixed(2) + ' GB' : n > 1e6 ? (n / 1e6).toFixed(1) + ' MB' : (n / 1e3).toFixed(1) + ' KB'
