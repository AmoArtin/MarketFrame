import { ReactNode, useEffect, useRef, useState } from 'react'
import ChartPanel from './ChartPanel'
import { api, post, applyTick, applyFrame, usePoll, useLive, iso, fmtBytes, TFS, Candle, Frame, SymInfo } from './api'

const Badge = ({ ok, on, off }: { ok: boolean; on: string; off: string }) =>
  <span className={'px-2 py-0.5 rounded text-xs ' + (ok ? 'bg-up/20 text-up' : 'bg-down/20 text-down')}>{ok ? on : off}</span>
const Stat = ({ k, v }: { k: string; v: ReactNode }) => <div className="card"><div className="text-slate-400 text-xs">{k}</div><div className="text-xl mt-1">{v}</div></div>
const Title = ({ children }: { children: ReactNode }) => <h2 className="text-lg font-semibold mb-3">{children}</h2>
const toC = (r: any): Candle => ({ t: r.t, o: r.o, h: r.h, l: r.l, c: r.c, v: r.v })
const TF_OPTS = Object.keys(TFS)

function Select({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: string[] }) {
  return <select className="inp" value={value} onChange={e => onChange(e.target.value)}>{options.map(o => <option key={o}>{o}</option>)}</select>
}

export function Overview() {
  const st = usePoll<any>('/status', 2000), q = usePoll<any>('/quality', 5000)
  if (!st) return <div className="text-down">Backend unreachable.</div>
  return <div>
    <Title>Overview</Title>
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-4">
      <Stat k="Recording" v={<Badge ok={st.recording} on="RECORDING" off="NOT RECORDING" />} />
      <Stat k="Records written" v={st.records_written.toLocaleString()} />
      <Stat k="Frames emitted" v={st.frames_emitted.toLocaleString()} />
      <Stat k="Open gaps" v={<span className={q?.open_gaps ? 'text-down' : 'text-up'}>{q?.open_gaps ?? '…'}</span>} />
    </div>
    <div className="card mb-4"><b>Data quality (trade-ID continuity)</b>
      <table className="w-full text-sm mt-2"><thead><tr><th>Symbol</th><th>Trades</th><th>Expected</th><th>Missing</th><th>From</th><th>To</th></tr></thead>
        <tbody>{q?.trades?.map((r: any) => <tr key={r.symbol}><td>{r.symbol}</td><td>{r.trades}</td><td>{r.expected_trades}</td>
          <td className={r.missing_trades ? 'text-down' : 'text-up'}>{r.missing_trades}</td><td>{r.first_ts?.slice(0, 19)}</td><td>{r.last_ts?.slice(0, 19)}</td></tr>)}</tbody></table>
      <div className="text-xs text-slate-500 mt-2">Missing &gt; 0 with an open gap means backfill is still running; forex (OANDA) has no trade IDs, so continuity is tracked via heartbeat/connection log.</div>
    </div>
  </div>
}

export function Markets({ kind }: { kind: 'all' | 'crypto' | 'forex' }) {
  const [syms, setSyms] = useState<SymInfo[]>([])
  const [symbol, setSymbol] = useState(''), [tf, setTf] = useState('1m')
  const arr = useRef<Candle[]>([]), ready = useRef(false)
  const [data, setData] = useState<Candle[]>([]), [upd, setUpd] = useState<Candle | null>(null)
  const [last, setLast] = useState<{ p: number; ts: number } | null>(null)
  const st = usePoll<any>('/status', 2000)
  useEffect(() => { api<SymInfo[]>('/symbols').then(s => { const f = s.filter(x => kind === 'all' || x.kind === kind); setSyms(f); setSymbol(f[0]?.symbol || '') }) }, [kind])
  useEffect(() => {
    if (!symbol) return
    ready.current = false; setLast(null)
    api<any[]>(`/candles?symbol=${symbol}&tf=${tf}&limit=1500`).then(r => { arr.current = r.map(toC); setData([...arr.current]); ready.current = true })
  }, [symbol, tf])
  const feed = useLive(m => {
    if (m.type !== 'tick' || m.sym !== symbol || !ready.current) return
    setUpd(applyTick(arr.current, TFS[tf], m.ts, m.p, m.q)); setLast({ p: m.p, ts: m.ts })
  })
  const info = syms.find(s => s.symbol === symbol)
  const src = info ? st?.sources?.[info.source] : null
  return <div>
    <Title>{kind === 'all' ? 'Live Markets' : kind === 'forex' ? 'Forex' : 'Crypto'}</Title>
    <div className="flex gap-2 items-center mb-3 flex-wrap">
      <Select value={symbol} onChange={setSymbol} options={syms.map(s => s.symbol)} />
      <Select value={tf} onChange={setTf} options={TF_OPTS} />
      <Badge ok={!!src?.recording && feed} on="LIVE" off={info && !info.enabled ? 'SOURCE DISABLED' : 'NO LIVE FEED'} />
      {last && <span className="text-xl ml-2">{last.p}</span>}
    </div>
    {info && !info.enabled && <div className="card mb-3 text-sm text-down">OANDA is not configured (set OANDA_API_KEY and OANDA_ACCOUNT_ID in .env). No forex data is recorded or simulated.</div>}
    {symbol && <ChartPanel symbol={symbol} tf={tf} tfSeconds={TFS[tf]} candles={data} update={upd} />}
  </div>
}

export function FrameRecorder() {
  const sum = usePoll<any>('/frames/summary', 3000)
  const [sym, setSym] = useState('BTCUSDT'), [iv, setIv] = useState('1000')
  const rows = usePoll<Frame[]>(`/frames?symbol=${sym}&interval_ms=${iv}&limit=20`, 2000)
  return <div>
    <Title>Frame Recorder</Title>
    <div className="grid grid-cols-3 gap-3 mb-4">
      <Stat k="Intervals (ms)" v={sum?.engine.intervals_ms.join(', ')} />
      <Stat k="Frames emitted" v={sum?.engine.emitted} />
      <Stat k="Late ticks (excluded from frames, kept in trades)" v={<span className={sum?.engine.late_ticks ? 'text-down' : 'text-up'}>{sum?.engine.late_ticks}</span>} />
    </div>
    <div className="card mb-4"><table className="w-full text-sm"><thead><tr><th>Symbol</th><th>Interval</th><th>Frames</th><th>Last frame ID</th><th>From</th><th>To</th></tr></thead>
      <tbody>{sum?.rows.map((r: any) => <tr key={r.symbol + r.interval_ms}><td>{r.symbol}</td><td>{r.interval_ms} ms</td><td>{r.frames}</td><td>{r.last_frame_id}</td><td>{r.first_ts?.slice(0, 23)}</td><td>{r.last_ts?.slice(0, 23)}</td></tr>)}</tbody></table></div>
    <div className="flex gap-2 mb-2"><input className="inp" value={sym} onChange={e => setSym(e.target.value.toUpperCase())} /><input className="inp w-24" value={iv} onChange={e => setIv(e.target.value)} /></div>
    <div className="card"><table className="w-full text-sm"><thead><tr><th>Frame</th><th>Time (UTC)</th><th>O</th><th>H</th><th>L</th><th>C</th><th>Vol</th><th>Ticks</th><th>Bid</th><th>Ask</th></tr></thead>
      <tbody>{rows?.map(f => <tr key={f.fid}><td>{f.fid}</td><td>{new Date(f.ts).toISOString().slice(11, 23)}</td><td>{f.o}</td><td>{f.h}</td><td>{f.l}</td><td>{f.c}</td><td>{f.v}</td><td>{f.n}</td><td>{f.bid}</td><td>{f.ask}</td></tr>)}</tbody></table></div>
  </div>
}

export function Replay() {
  const [syms, setSyms] = useState<string[]>([]), [symbol, setSymbol] = useState(''), [iv, setIv] = useState('1000'), [tf, setTf] = useState('1s')
  const [range, setRange] = useState<any>(null)
  const frames = useRef<Frame[]>([]), idx = useRef(0), simMs = useRef(0), wall = useRef(0), startMs = useRef(0)
  const arr = useRef<Candle[]>([]), base = useRef<Candle[]>([]), fetching = useRef(false), speedRef = useRef(1)
  const [data, setData] = useState<Candle[]>([]), [upd, setUpd] = useState<Candle | null>(null), [rk, setRk] = useState(0)
  const [playing, setPlaying] = useState(false), [speed, setSpeed] = useState('1'), [cur, setCur] = useState<{ fid: number; ts: number } | null>(null)
  const [msg, setMsg] = useState('')
  useEffect(() => { api<SymInfo[]>('/symbols').then(s => { setSyms(s.map(x => x.symbol)); setSymbol(s[0]?.symbol || '') }) }, [])
  useEffect(() => { speedRef.current = parseFloat(speed) }, [speed])
  useEffect(() => { if (symbol) api(`/replay/range?symbol=${symbol}&interval_ms=${iv}`).then(r => { setRange(r); if (r.count) seek(r.first_ms) })  }, [symbol, iv, tf])

  async function seek(ms: number) {
    setPlaying(false); setMsg('')
    startMs.current = ms
    const hist = await api<any[]>(`/candles?symbol=${symbol}&tf=${tf}&before=${ms / 1000}&limit=300`)
    base.current = hist.map(toC); arr.current = base.current.map(c => ({ ...c })); setData([...arr.current]); setRk(k => k + 1)
    frames.current = await api<Frame[]>(`/replay/frames?symbol=${symbol}&interval_ms=${iv}&from_ms=${Math.floor(ms)}&limit=5000`)
    idx.current = 0; simMs.current = ms; setCur(null)
  }
  async function more() {
    if (fetching.current || !frames.current.length) return
    fetching.current = true
    const after = frames.current[frames.current.length - 1].fid
    const nx = await api<Frame[]>(`/replay/frames?symbol=${symbol}&interval_ms=${iv}&after_id=${after}&limit=5000`)
    fetching.current = false
    if (!nx.length) { setPlaying(false); setMsg('End of recorded data'); return }
    frames.current = frames.current.concat(nx)
  }
  function stepOne() {
    const f = frames.current[idx.current]
    if (!f) { more(); return false }
    idx.current++; simMs.current = Math.max(simMs.current, f.ts)
    setUpd(applyFrame(arr.current, TFS[tf], f)); setCur({ fid: f.fid, ts: f.ts }); return true
  }
  function rebuild(n: number) {
    arr.current = base.current.map(c => ({ ...c }))
    for (let i = 0; i < n; i++) applyFrame(arr.current, TFS[tf], frames.current[i])
    idx.current = n; setData([...arr.current]); const f = frames.current[n - 1]; setCur(f ? { fid: f.fid, ts: f.ts } : null)
    if (f) simMs.current = f.ts
  }
  useEffect(() => {
    if (!playing) return
    wall.current = performance.now()
    const id = setInterval(() => {
      const now = performance.now(); simMs.current += (now - wall.current) * speedRef.current; wall.current = now
      const nx = frames.current[idx.current]
      if (nx && nx.ts - simMs.current > 3000) simMs.current = nx.ts - 500
      let guard = 0
      while (frames.current[idx.current] && frames.current[idx.current].ts <= simMs.current && guard++ < 500) stepOne()
      if (idx.current >= frames.current.length - 200) more()
    }, 40)
    return () => clearInterval(id)

  }, [playing])

  return <div>
    <Title>Market Replay</Title>
    <div className="flex gap-2 items-center mb-3 flex-wrap">
      <Select value={symbol} onChange={setSymbol} options={syms} />
      <span className="text-xs text-slate-400">frame interval</span><Select value={iv} onChange={setIv} options={['100', '250', '500', '1000', '5000']} />
      <span className="text-xs text-slate-400">chart tf</span><Select value={tf} onChange={setTf} options={['1s', '5s', '15s', '1m', '5m']} />
      <button className={'btn ' + (playing ? 'btn-on' : '')} onClick={() => setPlaying(p => !p)}>{playing ? 'Pause' : 'Play'}</button>
      <button className="btn" onClick={() => { setPlaying(false); if (idx.current > 0) rebuild(idx.current - 1) }}>◀ Frame</button>
      <button className="btn" onClick={() => { setPlaying(false); stepOne() }}>Frame ▶</button>
      <button className="btn" onClick={() => seek(startMs.current)}>Stop</button>
      <Select value={speed} onChange={setSpeed} options={['0.25', '0.5', '1', '2', '4', '8', '16']} /><span className="text-xs">x</span>
    </div>
    {range?.count ? <div className="flex gap-3 items-center mb-3 text-sm">
      <input type="range" className="flex-1" min={range.first_ms} max={range.last_ms} defaultValue={range.first_ms} onMouseUp={e => seek(+(e.target as HTMLInputElement).value)} onTouchEnd={e => seek(+(e.target as HTMLInputElement).value)} />
      <span>{iso(range.first_ms / 1000)} → {iso(range.last_ms / 1000)} ({range.count} frames)</span>
    </div> : <div className="card mb-3 text-slate-400 text-sm">No frames recorded yet for {symbol} @ {iv} ms.</div>}
    <div className="text-sm mb-2 text-slate-300">Frame #{cur?.fid ?? '—'} · {cur ? new Date(cur.ts).toISOString().replace('T', ' ').slice(0, 23) : '—'} UTC {msg && <span className="text-down ml-2">{msg}</span>}</div>
    {symbol && <ChartPanel symbol={symbol} tf={tf} tfSeconds={TFS[tf]} candles={data} update={upd} resetKey={rk} />}
  </div>
}

export function Historical() {
  const [symbol, setSymbol] = useState('BTCUSDT'), [tf, setTf] = useState('1m'), [rows, setRows] = useState<Candle[]>([])
  const [err, setErr] = useState('')
  const load = () => api<any[]>(`/candles?symbol=${symbol}&tf=${tf}&limit=1500`).then(r => { setRows(r.map(toC)); setErr('') }).catch(e => setErr(String(e)))
  useEffect(() => { load()  }, [symbol, tf])
  return <div>
    <Title>Historical Data</Title>
    <div className="flex gap-2 mb-3 items-center"><input className="inp" value={symbol} onChange={e => setSymbol(e.target.value.toUpperCase())} />
      <Select value={tf} onChange={setTf} options={['100ms', '250ms', '500ms', ...TF_OPTS]} />
      <a className="btn" href={`/api/history/export?symbol=${symbol}&tf=${tf}&format=csv`}>Download CSV</a>
      <a className="btn" href={`/api/history/export?symbol=${symbol}&tf=${tf}&format=json`} target="_blank">JSON</a></div>
    {err && <div className="text-down">{err}</div>}
    {!['100ms', '250ms', '500ms'].includes(tf) && <ChartPanel symbol={symbol} tf={tf} tfSeconds={TFS[tf]} candles={rows} update={null} height={420} />}
    <div className="card mt-3 max-h-96 overflow-auto"><table className="w-full text-sm"><thead><tr><th>Time (UTC)</th><th>O</th><th>H</th><th>L</th><th>C</th><th>Vol</th></tr></thead>
      <tbody>{[...rows].reverse().slice(0, 300).map(c => <tr key={c.t}><td>{iso(c.t)}</td><td>{c.o}</td><td>{c.h}</td><td>{c.l}</td><td>{c.c}</td><td>{c.v}</td></tr>)}</tbody></table></div>
  </div>
}

export function Sessions() {
  const s = usePoll<any[]>('/sessions', 5000), l = usePoll<any[]>('/connection-log?limit=100', 5000), g = usePoll<any[]>('/gaps?limit=100', 5000)
  return <div><Title>Recording Sessions</Title>
    <div className="card mb-4"><table className="w-full text-sm"><thead><tr><th>#</th><th>Started</th><th>Ended</th><th>Symbols</th><th>Frame intervals</th></tr></thead>
      <tbody>{s?.map(r => <tr key={r.id}><td>{r.id}</td><td>{r.started_at?.slice(0, 19)}</td><td>{r.ended_at?.slice(0, 19) ?? <span className="text-up">running / unclean stop</span>}</td><td>{r.symbols}</td><td>{r.frame_intervals}</td></tr>)}</tbody></table></div>
    <b>Gaps</b><div className="card mb-4 mt-1"><table className="w-full text-sm"><thead><tr><th>Symbol</th><th>IDs</th><th>Detected</th><th>Status</th><th>Filled</th></tr></thead>
      <tbody>{g?.map(r => <tr key={r.id}><td>{r.symbol}</td><td>{r.from_id}–{r.to_id}</td><td>{r.detected_at?.slice(0, 19)}</td><td className={r.status === 'open' ? 'text-down' : 'text-up'}>{r.status}</td><td>{r.filled_at?.slice(0, 19)}</td></tr>)}</tbody></table></div>
    <b>Connection log</b><div className="card mt-1"><table className="w-full text-sm"><thead><tr><th>Time</th><th>Source</th><th>Event</th><th>Detail</th></tr></thead>
      <tbody>{l?.map(r => <tr key={r.id}><td>{r.at?.slice(0, 19)}</td><td>{r.source}</td><td>{r.event}</td><td className="text-slate-400 break-all">{r.detail}</td></tr>)}</tbody></table></div>
  </div>
}

export function DataSources() {
  const s = usePoll<any[]>('/sources', 3000)
  return <div><Title>Data Sources</Title><div className="grid lg:grid-cols-2 gap-3">
    {s?.map(x => <div key={x.name} className="card"><div className="flex justify-between"><b>{x.name} <span className="text-slate-400 font-normal">({x.kind})</span></b>
      <Badge ok={x.recording} on="RECORDING" off={x.enabled ? 'DOWN' : 'DISABLED'} /></div>
      <div className="text-sm mt-2 text-slate-300 space-y-1"><div>Stream: {x.stream}</div><div>Endpoint: {x.url}</div><div>Symbols: {x.symbols.join(', ')}</div>
        <div>Last message: {x.seconds_since_last_message == null ? '—' : x.seconds_since_last_message.toFixed(1) + ' s ago'} · Reconnects: {x.reconnects}</div>
        {x.reason && <div className="text-down">{x.reason}</div>}</div></div>)}</div></div>
}

export function Monitoring() {
  const st = usePoll<any>('/status', 1000), sys = usePoll<any>('/system', 5000)
  if (!st) return <div className="text-down">Backend unreachable.</div>
  return <div><Title>System Monitoring</Title>
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-4">
      <Stat k="Write queue" v={st.queue_size} /><Stat k="DB write errors (retried)" v={<span className={st.db_errors ? 'text-down' : 'text-up'}>{st.db_errors}</span>} />
      <Stat k="Database size" v={sys ? fmtBytes(sys.db_bytes) : '…'} /><Stat k="WAL size" v={sys ? fmtBytes(sys.wal_bytes) : '…'} />
      <Stat k="Disk free" v={sys ? fmtBytes(sys.disk_free_bytes) : '…'} /><Stat k="Late ticks" v={st.late_ticks} />
      <Stat k="Binance last msg" v={st.sources.binance.seconds_since_last_message?.toFixed(1) ?? '—'} /><Stat k="Session" v={'#' + st.session_id} /></div>
    <div className="card"><table className="w-full text-sm"><thead><tr><th>Symbol</th><th>Events</th><th>Trades/ticks</th><th>Last trade ID</th><th>Last event</th></tr></thead>
      <tbody>{Object.entries<any>(st.symbols).map(([k, v]) => <tr key={k}><td>{k}</td><td>{v.events}</td><td>{v.trades}</td><td>{st.last_trade_id[k] ?? '—'}</td><td>{v.last_event_ms ? new Date(v.last_event_ms).toISOString().slice(11, 23) : '—'}</td></tr>)}</tbody></table></div>
  </div>
}

export function Settings() {
  const s = usePoll<any>('/settings', 60000), t = usePoll<any>('/tools/schema', 60000)
  const [out, setOut] = useState('')
  return <div><Title>Settings</Title>
    <div className="grid lg:grid-cols-2 gap-3">
      <div className="card"><b>Runtime configuration (edit .env, then restart)</b><pre className="text-xs mt-2 text-slate-300">{JSON.stringify(s, null, 2)}</pre></div>
      <div className="card"><b>Maintenance</b>
        <div className="mt-2"><button className="btn" onClick={async () => { setOut('running…'); try { setOut(JSON.stringify(await post('/wal/replay?all_files=true', {}))) } catch (e) { setOut(String(e)) } }}>Replay all WAL files into DB</button>
          <span className="text-xs ml-2 text-slate-400">{out}</span></div>
        <div className="mt-3 text-sm space-x-2"><a className="btn" href="/docs" target="_blank">API docs</a><a className="btn" href="/api/drawings-export?format=csv">All drawings CSV</a></div></div>
      <div className="card lg:col-span-2"><b>Chart tools &amp; structure (/api/tools/schema)</b><pre className="text-xs mt-2 text-slate-300 overflow-auto max-h-96">{JSON.stringify(t, null, 2)}</pre></div>
    </div></div>
}
