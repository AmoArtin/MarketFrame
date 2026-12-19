import { useEffect, useState } from 'react'
import { usePoll } from './api'
import { Overview, Markets, FrameRecorder, Replay, Historical, Sessions, DataSources, Monitoring, Settings } from './pages'

const NAV: [string, string][] = [['overview', 'Overview'], ['live', 'Live Markets'], ['forex', 'Forex'], ['crypto', 'Crypto'], ['frames', 'Frame Recorder'],
  ['replay', 'Market Replay'], ['history', 'Historical Data'], ['sessions', 'Recording Sessions'], ['sources', 'Data Sources'], ['monitor', 'System Monitoring'], ['settings', 'Settings']]

export default function App() {
  const [page, setPage] = useState(location.hash.slice(1) || 'overview')
  useEffect(() => { const h = () => setPage(location.hash.slice(1) || 'overview'); window.addEventListener('hashchange', h); return () => window.removeEventListener('hashchange', h) }, [])
  const st = usePoll<any>('/status', 2000)
  const view = {
    overview: <Overview />, live: <Markets kind="all" />, forex: <Markets kind="forex" />, crypto: <Markets kind="crypto" />, frames: <FrameRecorder />,
    replay: <Replay />, history: <Historical />, sessions: <Sessions />, sources: <DataSources />, monitor: <Monitoring />, settings: <Settings />,
  }[page] ?? <Overview />
  return <div className="flex min-h-screen">
    <aside className="w-52 shrink-0 bg-panel border-r border-line p-3">
      <div className="text-lg font-bold mb-1">MarketFrame</div>
      <div className={'text-xs mb-4 ' + (st?.recording ? 'text-up' : 'text-down')}>● {st ? (st.recording ? 'recording' : 'NOT recording') : 'backend offline'}</div>
      {NAV.map(([k, l]) => <a key={k} href={'#' + k} className={'block px-3 py-2 rounded text-sm mb-1 ' + (page === k ? 'bg-accent text-white' : 'hover:bg-line text-slate-300')}>{l}</a>)}
    </aside>
    <main className="flex-1 p-5 min-w-0">{view}</main>
  </div>
}
