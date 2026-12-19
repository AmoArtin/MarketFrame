import { useEffect, useRef, useState } from 'react'
import { createChart, IChartApi, ISeriesApi, UTCTimestamp, LineData } from 'lightweight-charts'
import { api, post, Candle, Drawing, Pt, iso } from './api'
import { sma, ema, bollinger } from './indicators'

type Props = { symbol: string; tf: string; tfSeconds: number; candles: Candle[]; update: Candle | null; resetKey?: string | number; height?: number }
const TOOL_LIST: [string, string][] = [['cursor', 'Cursor'], ['trendline', 'Trend'], ['ray', 'Ray'], ['hline', 'H-Line'], ['vline', 'V-Line'], ['rect', 'Rect'], ['fib', 'Fib']]
const NEED: Record<string, number> = { trendline: 2, ray: 2, rect: 2, fib: 2, hline: 1, vline: 1 }
const FIB = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1]
type XY = { x: number | null; y: number | null }

export default function ChartPanel({ symbol, tf, tfSeconds, candles, update, resetKey = 0, height = 520 }: Props) {
  const wrap = useRef<HTMLDivElement>(null)
  const cv = useRef<HTMLCanvasElement>(null)
  const chart = useRef<IChartApi>()
  const series = useRef<ISeriesApi<'Candlestick'>>()
  const vol = useRef<ISeriesApi<'Histogram'>>()
  const lines = useRef<Record<string, ISeriesApi<'Line'>>>({})
  const fitKey = useRef('')
  const drag = useRef<{ id: string; handle: number; sx: number; sy: number; orig: Pt[] } | null>(null)
  const [tool, setTool] = useState('cursor')
  const [drawings, setDrawings] = useState<Drawing[]>([])
  const [sel, setSel] = useState<string | null>(null)
  const [draft, setDraft] = useState<Pt[]>([])
  const [hover, setHover] = useState<Pt | null>(null)
  const [inds, setInds] = useState<string[]>([])
  const [color, setColor] = useState('#4da3ff')
  const S = useRef({ tool, drawings, sel, draft, hover, candles, tfSeconds, color })
  S.current = { tool, drawings, sel, draft, hover, candles, tfSeconds, color }

  useEffect(() => {
    const el = wrap.current!
    const ch = createChart(el, {
      height, width: el.clientWidth,
      layout: { background: { color: '#0b0e14' }, textColor: '#9aa4b2' },
      grid: { vertLines: { color: '#161b24' }, horzLines: { color: '#161b24' } },
      timeScale: { timeVisible: true, secondsVisible: true, borderColor: '#1f2630' },
      rightPriceScale: { borderColor: '#1f2630' }, crosshair: { mode: 0 },
    })
    const s = ch.addCandlestickSeries({ upColor: '#26a69a', downColor: '#ef5350', wickUpColor: '#26a69a', wickDownColor: '#ef5350', borderVisible: false })
    const v = ch.addHistogramSeries({ priceFormat: { type: 'volume' }, priceScaleId: 'vol' })
    ch.priceScale('vol').applyOptions({ scaleMargins: { top: 0.85, bottom: 0 } })
    chart.current = ch; series.current = s; vol.current = v
    const ro = new ResizeObserver(() => {
      ch.applyOptions({ width: el.clientWidth })
      const c = cv.current!, dpr = window.devicePixelRatio || 1
      c.width = el.clientWidth * dpr; c.height = height * dpr
    })
    ro.observe(el)
    let raf = 0
    const loop = () => { draw(); raf = requestAnimationFrame(loop) }
    loop()
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).tagName === 'INPUT') return
      if (e.key === 'Escape') { setDraft([]); setTool('cursor') }
      if ((e.key === 'Delete' || e.key === 'Backspace') && S.current.sel) remove(S.current.sel)
    }
    window.addEventListener('keydown', key)
    return () => { cancelAnimationFrame(raf); ro.disconnect(); window.removeEventListener('keydown', key); ch.remove() }

  }, [])

  useEffect(() => {
    if (!series.current) return
    series.current.setData(candles.map(c => ({ time: c.t as UTCTimestamp, open: c.o, high: c.h, low: c.l, close: c.c })))
    vol.current!.setData(candles.map(c => ({ time: c.t as UTCTimestamp, value: c.v, color: c.c >= c.o ? '#26a69a55' : '#ef535055' })))
    const k = `${symbol}|${tf}|${resetKey}`
    if (fitKey.current !== k && candles.length) { chart.current!.timeScale().fitContent(); fitKey.current = k }
    renderInds()

  }, [candles, inds])

  useEffect(() => {
    if (!update || !series.current) return
    series.current.update({ time: update.t as UTCTimestamp, open: update.o, high: update.h, low: update.l, close: update.c })
    vol.current!.update({ time: update.t as UTCTimestamp, value: update.v, color: update.c >= update.o ? '#26a69a55' : '#ef535055' })
    renderInds()

  }, [update])

  useEffect(() => { api<Drawing[]>(`/drawings?symbol=${symbol}`).then(setDrawings).catch(() => setDrawings([])); setSel(null); setDraft([]) }, [symbol])
  useEffect(() => { if (cv.current) { cv.current.style.pointerEvents = tool === 'cursor' ? 'none' : 'auto'; cv.current.style.cursor = tool === 'cursor' ? 'default' : 'crosshair' } }, [tool])

  function renderInds() {
    const cs = S.current.candles, closes = cs.map(c => c.c)
    const set = (key: string, vals: (number | null)[], col: string) => {
      let ls = lines.current[key]
      if (!ls) ls = lines.current[key] = chart.current!.addLineSeries({ color: col, lineWidth: 1, priceLineVisible: false, lastValueVisible: false })
      const data: LineData[] = []
      vals.forEach((x, i) => { if (x != null) data.push({ time: cs[i].t as UTCTimestamp, value: x }) })
      ls.setData(data)
    }
    const want: Record<string, () => void> = {
      'SMA20': () => set('SMA20', sma(closes, 20), '#f5a623'),
      'EMA50': () => set('EMA50', ema(closes, 50), '#b36bff'),
      'BB20': () => { const b = bollinger(closes, 20); set('BB20m', b.mid, '#6b7a90'); set('BB20u', b.up, '#4a90d9'); set('BB20l', b.lo, '#4a90d9') },
    }
    Object.keys(want).forEach(k => { if (inds.includes(k)) want[k]() })
    Object.keys(lines.current).forEach(key => {
      const base = key.startsWith('BB20') ? 'BB20' : key
      if (!inds.includes(base)) { chart.current!.removeSeries(lines.current[key]); delete lines.current[key] }
    })
  }

  const toXY = (p: Pt): XY => {
    const ch = chart.current, se = series.current, cs = S.current.candles
    if (!ch || !se) return { x: null, y: null }
    let x: number | null = null
    if (p.time != null) {
      x = ch.timeScale().timeToCoordinate(p.time as UTCTimestamp)
      if (x == null && cs.length) {
        const tfs = S.current.tfSeconds
        const idx = p.time > cs[cs.length - 1].t ? cs.length - 1 + (p.time - cs[cs.length - 1].t) / tfs : (p.time - cs[0].t) / tfs
        x = ch.timeScale().logicalToCoordinate(idx as any)
      }
    }
    return { x, y: p.price != null ? se.priceToCoordinate(p.price) : null }
  }
  const fromXY = (x: number, y: number): Pt | null => {
    const ch = chart.current, se = series.current, cs = S.current.candles
    if (!ch || !se || !cs.length) return null
    let t = ch.timeScale().coordinateToTime(x) as number | null
    if (t == null) {
      const lg = ch.timeScale().coordinateToLogical(x) as number | null
      if (lg == null) return null
      t = lg > cs.length - 1 ? cs[cs.length - 1].t + (lg - (cs.length - 1)) * S.current.tfSeconds : cs[0].t + lg * S.current.tfSeconds
    }
    const price = se.coordinateToPrice(y)
    return price == null ? null : { time: Math.round(t), price: Math.round(price * 1e8) / 1e8 }
  }

  function draw() {
    const c = cv.current
    if (!c || !chart.current || !series.current) return
    const ctx = c.getContext('2d')!, dpr = window.devicePixelRatio || 1
    const w = c.width / dpr, h = c.height / dpr
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h)
    const st = S.current
    const list: { d: Drawing; sel: boolean }[] = st.drawings.map(d => ({ d, sel: d.id === st.sel }))
    if (st.draft.length) list.push({ d: { id: 'draft', symbol, type: st.tool, points: st.hover ? [...st.draft, st.hover] : st.draft, style: { color: st.color } }, sel: false })
    for (const { d, sel: sl } of list) renderOne(ctx, d, sl, w, h)
  }
  function renderOne(ctx: CanvasRenderingContext2D, d: Drawing, sl: boolean, w: number, h: number) {
    const col = d.style.color || '#4da3ff'
    ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = (d.style.width || 1.5) + (sl ? 1 : 0); ctx.font = '11px sans-serif'
    const P = d.points.map(toXY)
    const ok = (p?: XY): p is { x: number; y: number } => !!p && p.x != null && p.y != null
    const seg = (x1: number, y1: number, x2: number, y2: number) => { ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke() }
    if (d.type === 'hline' && P[0]?.y != null) { seg(0, P[0].y!, w, P[0].y!); ctx.fillText(String(d.points[0].price), 6, P[0].y! - 4) }
    else if (d.type === 'vline' && P[0]?.x != null) seg(P[0].x!, 0, P[0].x!, h)
    else if (ok(P[0]) && ok(P[1])) {
      const [a, b] = [P[0], P[1]]
      if (d.type === 'trendline') seg(a.x, a.y, b.x, b.y)
      else if (d.type === 'ray') {
        const dx = b.x - a.x, dy = b.y - a.y
        const k = dx === 0 ? 1e4 : dx > 0 ? (w - a.x) / dx : (0 - a.x) / dx
        seg(a.x, a.y, a.x + dx * k, a.y + dy * k)
      } else if (d.type === 'rect') {
        ctx.globalAlpha = 0.12; ctx.fillRect(a.x, a.y, b.x - a.x, b.y - a.y); ctx.globalAlpha = 1
        ctx.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y)
      } else if (d.type === 'fib') {
        const p1 = d.points[0].price!, p2 = d.points[1].price!
        for (const r of FIB) {
          const pr = p2 - (p2 - p1) * r, y = series.current!.priceToCoordinate(pr)
          if (y == null) continue
          seg(Math.min(a.x, b.x), y, Math.max(a.x, b.x), y)
          ctx.fillText(`${r} (${pr.toFixed(4)})`, Math.max(a.x, b.x) + 4, y + 3)
        }
      }
    }
    if (sl) P.forEach(p => { const x = p.x ?? w / 2, y = p.y ?? h / 2; ctx.fillStyle = '#fff'; ctx.fillRect(x - 4, y - 4, 8, 8); ctx.strokeRect(x - 4, y - 4, 8, 8) })
  }

  function dist(px: number, py: number, x1: number, y1: number, x2: number, y2: number) {
    const dx = x2 - x1, dy = y2 - y1, l2 = dx * dx + dy * dy
    const t = l2 ? Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / l2)) : 0
    return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))
  }
  function hitTest(mx: number, my: number): { id: string; handle: number } | null {
    const ds = S.current.drawings
    for (let i = ds.length - 1; i >= 0; i--) {
      const d = ds[i], P = d.points.map(toXY)
      for (let k = 0; k < P.length; k++) if (P[k].x != null && P[k].y != null && Math.hypot(mx - P[k].x!, my - P[k].y!) < 9 && d.id === S.current.sel) return { id: d.id, handle: k }
      if (d.type === 'hline' && P[0].y != null && Math.abs(my - P[0].y!) < 6) return { id: d.id, handle: -1 }
      if (d.type === 'vline' && P[0].x != null && Math.abs(mx - P[0].x!) < 6) return { id: d.id, handle: -1 }
      if (P.length === 2 && P[0].x != null && P[0].y != null && P[1].x != null && P[1].y != null) {
        const [a, b] = [P[0] as { x: number; y: number }, P[1] as { x: number; y: number }]
        if (d.type === 'trendline' || d.type === 'ray') { if (dist(mx, my, a.x, a.y, b.x, b.y) < 6) return { id: d.id, handle: -1 } }
        else if (mx >= Math.min(a.x, b.x) && mx <= Math.max(a.x, b.x) && my >= Math.min(a.y, b.y) - 4 && my <= Math.max(a.y, b.y) + 4) return { id: d.id, handle: -1 }
      }
    }
    return null
  }
  const pos = (e: React.MouseEvent) => { const r = cv.current!.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top } }

  const onWrapMove = (e: React.MouseEvent) => {
    if (S.current.tool !== 'cursor' || drag.current || !cv.current) return
    const r = cv.current.getBoundingClientRect(), hit = hitTest(e.clientX - r.left, e.clientY - r.top)
    cv.current.style.pointerEvents = hit ? 'auto' : 'none'; cv.current.style.cursor = hit ? 'move' : 'default'
  }
  async function create(type: string, points: Pt[]) {
    try {
      const d = await post<Drawing>('/drawings', { symbol, type, points, style: { color: S.current.color, width: 1.5 } })
      setDrawings(x => [...x, d]); setSel(d.id)
    } catch (e) { alert(String(e)) }
    setTool('cursor')
  }
  const onDown = (e: React.MouseEvent) => {
    const { x, y } = pos(e), t = S.current.tool
    if (t !== 'cursor') {
      const p = fromXY(x, y); if (!p) return
      if (NEED[t] === 1) return void create(t, [t === 'hline' ? { price: p.price } : { time: p.time }])
      if (!S.current.draft.length) setDraft([p])
      else { const first = S.current.draft[0]; setDraft([]); setHover(null); create(t, [first, p]) }
      return
    }
    const hit = hitTest(x, y)
    if (!hit) { setSel(null); return }
    setSel(hit.id)
    const d = S.current.drawings.find(z => z.id === hit.id)!
    drag.current = { id: hit.id, handle: hit.handle, sx: x, sy: y, orig: d.points.map(p => ({ ...p })) }
  }
  const onMove = (e: React.MouseEvent) => {
    const { x, y } = pos(e)
    if (S.current.tool !== 'cursor' && S.current.draft.length) { setHover(fromXY(x, y)); return }
    const dg = drag.current; if (!dg) return
    const d = S.current.drawings.find(z => z.id === dg.id)!
    const pts = dg.orig.map((p, i) => {
      if (dg.handle !== -1 && dg.handle !== i) return p
      const o = toXY(p), np = fromXY((o.x ?? x) + (x - dg.sx), (o.y ?? y) + (y - dg.sy))
      if (!np) return p
      return d.type === 'hline' ? { price: np.price } : d.type === 'vline' ? { time: np.time } : np
    })
    setDrawings(ds => ds.map(z => z.id === dg.id ? { ...z, points: pts } : z))
  }
  const onUp = async () => {
    const dg = drag.current; drag.current = null; if (!dg) return
    const d = S.current.drawings.find(z => z.id === dg.id); if (d) save(d)
  }
  async function save(d: Drawing) {
    try { const r = await post<Drawing>(`/drawings/${d.id}`, { symbol: d.symbol, type: d.type, points: d.points, style: d.style }, 'PUT'); setDrawings(x => x.map(z => z.id === r.id ? r : z)) } catch (e) { alert(String(e)) }
  }
  async function remove(id: string) { await api(`/drawings/${id}`, { method: 'DELETE' }); setDrawings(x => x.filter(z => z.id !== id)); setSel(null) }
  function setPrice(d: Drawing, i: number, v: string) {
    const n = parseFloat(v); if (isNaN(n)) return
    save({ ...d, points: d.points.map((p, k) => k === i ? { ...p, price: n } : p) })
  }

  return (
    <div className="flex gap-3">
      <div className="flex-1 min-w-0">
        <div className="flex flex-wrap gap-1 mb-2 items-center">
          {TOOL_LIST.map(([k, l]) => <button key={k} className={'btn ' + (tool === k ? 'btn-on' : '')} onClick={() => { setTool(k); setDraft([]) }}>{l}</button>)}
          <input type="color" value={color} onChange={e => setColor(e.target.value)} className="w-8 h-8 bg-transparent" title="Drawing color" />
          <span className="mx-2 text-slate-600">|</span>
          {['SMA20', 'EMA50', 'BB20'].map(k => <button key={k} className={'btn ' + (inds.includes(k) ? 'btn-on' : '')} onClick={() => setInds(i => i.includes(k) ? i.filter(z => z !== k) : [...i, k])}>{k}</button>)}
          <span className="ml-auto text-xs text-slate-500">{tool !== 'cursor' ? `Click chart to place ${tool} (Esc cancels)` : 'Select a drawing to move/edit; Del removes'}</span>
        </div>
        <div ref={wrap} className="relative border border-line rounded" style={{ height }} onMouseMove={onWrapMove}>
          <canvas ref={cv} className="absolute left-0 top-0 z-10" style={{ width: '100%', height, pointerEvents: 'none' }}
            onMouseDown={onDown} onMouseMove={onMove} onMouseUp={onUp} onMouseLeave={onUp} />
        </div>
      </div>
      <div className="w-72 shrink-0 card text-xs overflow-auto" style={{ maxHeight: height + 40 }}>
        <div className="flex items-center justify-between mb-2"><b className="text-sm">Drawings &amp; positions</b></div>
        <div className="flex gap-2 mb-3">
          <a className="btn" href={`/api/drawings-export?symbol=${symbol}&format=json`} target="_blank">JSON</a>
          <a className="btn" href={`/api/drawings-export?symbol=${symbol}&format=csv`}>CSV</a>
          <a className="btn" href="/api/tools/schema" target="_blank">Tools schema</a>
        </div>
        {!drawings.length && <div className="text-slate-500">No drawings for {symbol}.</div>}
        {drawings.map(d => (
          <div key={d.id} className={'mb-2 p-2 rounded border ' + (d.id === sel ? 'border-accent' : 'border-line')} onClick={() => setSel(d.id)}>
            <div className="flex justify-between"><b style={{ color: d.style.color }}>{d.type}</b><button className="text-down" onClick={e => { e.stopPropagation(); remove(d.id) }}>delete</button></div>
            {d.points.map((p, i) => (
              <div key={i} className="mt-1">#{i + 1} {p.time != null && <span className="text-slate-400">{iso(p.time)}</span>}
                {p.price != null && <input className="inp w-24 ml-1" defaultValue={p.price} key={p.price} onBlur={e => setPrice(d, i, e.target.value)} />}</div>
            ))}
            {d.positions && <pre className="mt-1 text-slate-400 whitespace-pre-wrap">{JSON.stringify(d.positions, (k, v) => k === 'start' || k === 'end' ? undefined : v)}</pre>}
          </div>
        ))}
      </div>
    </div>
  )
}
