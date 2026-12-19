import asyncio
import csv
import io
import json
import os
import shutil
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, Request, WebSocket
from fastapi.responses import Response
from pydantic import BaseModel

from .config import settings
from .indicators import compute
from .tools import TOOLS, positions

router = APIRouter()
TF = {"1s": 1, "5s": 5, "15s": 15, "30s": 30, "1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
SUB = {"100ms": 100, "250ms": 250, "500ms": 500}

def P(r: Request):
    return r.app.state.pool

def R(r: Request):
    return r.app.state.rec

def f(x):
    return None if x is None else float(x)


def iso(ms):
    return None if ms is None else datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def now_ms():
    return int(datetime.now(timezone.utc).timestamp() * 1000)

async def fetch_candles(p, symbol, tf, limit=1500, before=None):
    symbol = symbol.upper()
    bms = None if before is None else int(before * 1000)
    if tf in SUB:
        rows = await p.fetch(
            "SELECT ts,o,h,l,c,v FROM frames WHERE symbol=? AND interval_ms=? AND (? IS NULL OR ts < ?) "
            "ORDER BY ts DESC LIMIT ?", symbol, SUB[tf], bms, bms, limit)
        return [{"t": r["ts"] / 1000, "o": r["o"], "h": r["h"], "l": r["l"], "c": r["c"], "v": r["v"]}
                for r in reversed(rows)]
    if tf not in TF:
        raise HTTPException(400, f"unknown tf; use one of {list(SUB) + list(TF)}")
    sec = TF[tf]
    rows = await p.fetch(
        "SELECT ts,o,h,l,c,v FROM frames WHERE symbol=? AND interval_ms=1000 AND (? IS NULL OR ts < ?) "
        "ORDER BY ts DESC LIMIT ?", symbol, bms, bms, min(limit * sec, 300000))
    buckets = {}
    for r in reversed(rows):
        b = (r["ts"] // 1000 // sec) * sec
        c = buckets.get(b)
        if c is None:
            buckets[b] = {"t": b, "o": r["o"], "h": r["h"], "l": r["l"], "c": r["c"], "v": r["v"]}
        else:
            c["h"] = max(c["h"], r["h"])
            c["l"] = min(c["l"], r["l"])
            c["c"] = r["c"]
            c["v"] += r["v"]
    return list(buckets.values())[-limit:]


@router.get("/health")
async def health():
    return {"ok": True}

@router.get("/api/status")
async def status(request: Request):
    return R(request).status()

@router.get("/api/symbols")
async def symbols(request: Request):
    rec = R(request)
    out = [{"symbol": s, "kind": "crypto", "source": "binance", "enabled": True} for s in rec.symbols]
    out += [{"symbol": s, "kind": "forex", "source": "oanda", "enabled": rec.oanda.enabled}
            for s in rec.oanda.instruments]
    return out

@router.get("/api/sources")
async def sources(request: Request):
    rec, st = R(request), R(request).status()["sources"]
    return [
        {"name": "Binance", "kind": "crypto", "enabled": True, "url": settings.binance_ws_url,
         "symbols": rec.symbols, "stream": "aggTrade + bookTicker", **st["binance"]},
        {"name": "OANDA", "kind": "forex", "url": settings.oanda_stream_url, "symbols": rec.oanda.instruments,
         "stream": "pricing/stream (bid/ask, no volume)", "reason": None if rec.oanda.enabled else
         "OANDA_API_KEY / OANDA_ACCOUNT_ID not set; no forex data is being recorded", **st["oanda"]},
    ]

@router.get("/api/settings")
async def get_settings():
    return {"symbols": settings.symbols, "forex_symbols": settings.forex_symbols,
            "frame_intervals_ms": settings.frame_intervals, "frame_grace_ms": settings.frame_grace_ms,
            "stale_seconds": settings.stale_seconds, "wal_dir": settings.wal_dir,
            "db_path": settings.db_path, "batch_size": settings.batch_size, "flush_interval_s": settings.flush_interval}

@router.get("/api/system")
async def system(request: Request):
    files = []
    if os.path.isdir(settings.wal_dir):
        files = [{"file": n, "bytes": os.path.getsize(os.path.join(settings.wal_dir, n))}
                 for n in sorted(os.listdir(settings.wal_dir))]
    db_bytes = sum(os.path.getsize(x) for x in (settings.db_path, settings.db_path + "-wal") if os.path.exists(x))
    du = shutil.disk_usage(settings.wal_dir if os.path.isdir(settings.wal_dir) else ".")
    return {"db_bytes": db_bytes, "wal_files": files, "wal_bytes": sum(x["bytes"] for x in files),
            "disk_free_bytes": du.free, "disk_total_bytes": du.total}


@router.get("/api/gaps")
async def gaps(request: Request, status: str | None = None, limit: int = Query(100, le=1000)):
    rows = await P(request).fetch(
        "SELECT * FROM gaps WHERE (? IS NULL OR status=?) ORDER BY id DESC LIMIT ?", status, status, limit)
    return [{**r, "detected_at": iso(r["detected_at"]), "filled_at": iso(r["filled_at"])} for r in rows]


@router.get("/api/trades")
async def trades(request: Request, symbol: str, limit: int = Query(100, le=5000)):
    rows = await P(request).fetch(
        "SELECT symbol, trade_id, ts, price, qty, is_buyer_maker, backfilled FROM trades "
        "WHERE symbol=? ORDER BY ts DESC, trade_id DESC LIMIT ?", symbol.upper(), limit)
    return [{"symbol": r["symbol"], "trade_id": r["trade_id"], "ts": iso(r["ts"]), "price": str(r["price"]),
             "qty": str(r["qty"]), "is_buyer_maker": bool(r["is_buyer_maker"]), "backfilled": bool(r["backfilled"])}
            for r in rows]


@router.get("/api/quality")
async def quality(request: Request):
    p = P(request)
    out = []
    for r in await p.fetch(
            "SELECT symbol, count(*) AS trades, min(trade_id) AS first_id, max(trade_id) AS last_id, "
            "min(ts) AS first_ts, max(ts) AS last_ts FROM trades GROUP BY symbol ORDER BY symbol"):
        r["expected_trades"] = r["last_id"] - r["first_id"] + 1
        r["missing_trades"] = r["expected_trades"] - r["trades"]
        r["first_ts"], r["last_ts"] = iso(r["first_ts"]), iso(r["last_ts"])
        out.append(r)
    raw = await p.fetch("SELECT source, stream, count(*) AS n FROM raw_events GROUP BY source, stream ORDER BY source, stream")
    return {"trades": out, "raw_events": raw,
            "open_gaps": await p.fetchval("SELECT count(*) FROM gaps WHERE status='open'")}


@router.get("/api/frames/summary")
async def frames_summary(request: Request):
    rows = await P(request).fetch(
        "SELECT symbol, interval_ms, count(*) AS frames, max(frame_id) AS last_frame_id, "
        "min(ts) AS first_ts, max(ts) AS last_ts FROM frames GROUP BY symbol, interval_ms ORDER BY symbol, interval_ms")
    rec = R(request)
    return {"rows": [{**r, "first_ts": iso(r["first_ts"]), "last_ts": iso(r["last_ts"])} for r in rows],
            "engine": {"intervals_ms": rec.frames.intervals, "emitted": rec.frames.emitted,
                       "late_ticks": rec.frames.late, "open_buckets": len(rec.frames.open)}}


def frame_row(r):
    return {"fid": r["frame_id"], "ts": int(r["ts"]), "o": f(r["o"]), "h": f(r["h"]), "l": f(r["l"]),
            "c": f(r["c"]), "v": f(r["v"]), "n": r["n"], "bid": f(r["bid"]), "ask": f(r["ask"])}

@router.get("/api/frames")
async def frames(request: Request, symbol: str, interval_ms: int = 1000, limit: int = Query(50, le=1000)):
    rows = await P(request).fetch(
        "SELECT frame_id, ts, o,h,l,c,v,n,bid,ask FROM frames WHERE symbol=? AND interval_ms=? "
        "ORDER BY frame_id DESC LIMIT ?", symbol.upper(), interval_ms, limit)
    return [frame_row(r) for r in rows]


@router.get("/api/candles")
async def candles(request: Request, symbol: str, tf: str = "1m", limit: int = Query(1500, le=5000),
                  before: float | None = None):
    return await fetch_candles(P(request), symbol, tf, limit, before)

@router.get("/api/replay/range")
async def replay_range(request: Request, symbol: str, interval_ms: int = 1000):
    return await P(request).fetchrow(
        "SELECT count(*) AS count, min(frame_id) AS first_id, max(frame_id) AS last_id, "
        "min(ts) AS first_ms, max(ts) AS last_ms FROM frames WHERE symbol=? AND interval_ms=?",
        symbol.upper(), interval_ms)


@router.get("/api/replay/frames")
async def replay_frames(request: Request, symbol: str, interval_ms: int = 1000, from_ms: int | None = None,
                        after_id: int | None = None, limit: int = Query(2000, le=20000)):
    cols = "frame_id, ts, o,h,l,c,v,n,bid,ask"
    if after_id is not None:
        rows = await P(request).fetch(
            f"SELECT {cols} FROM frames WHERE symbol=? AND interval_ms=? AND frame_id>? ORDER BY frame_id LIMIT ?",
            symbol.upper(), interval_ms, after_id, limit)
    else:
        rows = await P(request).fetch(
            f"SELECT {cols} FROM frames WHERE symbol=? AND interval_ms=? AND ts>=? ORDER BY frame_id LIMIT ?",
            symbol.upper(), interval_ms, from_ms or 0, limit)
    return [frame_row(r) for r in rows]


@router.get("/api/sessions")
async def sessions(request: Request):
    rows = await P(request).fetch("SELECT * FROM sessions ORDER BY id DESC LIMIT 200")
    return [{**r, "started_at": iso(r["started_at"]), "ended_at": iso(r["ended_at"])} for r in rows]


@router.get("/api/connection-log")
async def connection_log(request: Request, limit: int = Query(100, le=1000)):
    rows = await P(request).fetch("SELECT * FROM connection_log ORDER BY id DESC LIMIT ?", limit)
    return [{**r, "at": iso(r["at"])} for r in rows]


@router.post("/api/wal/replay")
async def wal_replay(request: Request, all_files: bool = True):
    return {"records_reapplied": await R(request).replay_wal(all_files)}

@router.get("/api/indicators")
async def indicators(request: Request, symbol: str, name: str, tf: str = "1m", period: int = 14,
                     limit: int = Query(500, le=5000)):
    cs = await fetch_candles(P(request), symbol, tf, limit)
    try:
        res = compute(name, [c["c"] for c in cs], period)
    except ValueError:
        raise HTTPException(400, "indicator must be sma, ema, rsi or bollinger")
    return {"times": [c["t"] for c in cs], "series": res}

@router.get("/api/history/export")
async def history_export(request: Request, symbol: str, tf: str = "1m", limit: int = Query(5000, le=50000),
                         format: str = "csv"):
    cs = await fetch_candles(P(request), symbol, tf, min(limit, 5000))
    if format == "json":
        return cs
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["time_utc", "open", "high", "low", "close", "volume"])
    for c in cs:
        w.writerow([datetime.fromtimestamp(c["t"], tz=timezone.utc).isoformat(), c["o"], c["h"], c["l"], c["c"], c["v"]])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{symbol}_{tf}.csv"'})

class Pt(BaseModel):
    time: int | None = None
    price: float | None = None

class DrawingIn(BaseModel):
    symbol: str
    type: str
    points: list[Pt]
    style: dict = {}

def validate(d: DrawingIn):
    spec = TOOLS.get(d.type)
    if not spec:
        raise HTTPException(400, f"unknown tool; use one of {list(TOOLS)}")
    if len(d.points) != spec["points"]:
        raise HTTPException(400, f"{d.type} needs {spec['points']} point(s)")
    for pt in d.points:
        for fld in spec["point_fields"]:
            if getattr(pt, fld) is None:
                raise HTTPException(400, f"point needs {fld}")

def drow(r):
    pts, style = json.loads(r["points"]), json.loads(r["style"])
    return {"id": r["id"], "symbol": r["symbol"], "type": r["type"], "points": pts, "style": style,
            "positions": positions(r["type"], pts, style), "created_at": iso(r["created_at"]),
            "updated_at": iso(r["updated_at"])}


@router.get("/api/tools/schema")
async def tools_schema():
    return {"tools": TOOLS, "timeframes": list(SUB) + list(TF),
            "indicators": {"sma": "period", "ema": "period", "rsi": "period (14)", "bollinger": "period (20), k=2"},
            "drawing_format": {"time": "unix seconds UTC", "price": "float", "style": "{color,width}"}}

@router.get("/api/drawings")
async def list_drawings(request: Request, symbol: str | None = None):
    sym = symbol.upper() if symbol else None
    rows = await P(request).fetch(
        "SELECT * FROM drawings WHERE deleted=0 AND (? IS NULL OR symbol=?) ORDER BY created_at, rowid", sym, sym)
    return [drow(r) for r in rows]


@router.post("/api/drawings")
async def create_drawing(request: Request, d: DrawingIn):
    validate(d)
    did, t = uuid.uuid4().hex, now_ms()
    await P(request).execute(
        "INSERT INTO drawings(id,symbol,type,points,style,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
        did, d.symbol.upper(), d.type, json.dumps([p.model_dump() for p in d.points]), json.dumps(d.style), t, t)
    return drow(await P(request).fetchrow("SELECT * FROM drawings WHERE id=?", did))


@router.put("/api/drawings/{did}")
async def update_drawing(request: Request, did: str, d: DrawingIn):
    validate(d)
    await P(request).execute(
        "UPDATE drawings SET points=?, style=?, updated_at=? WHERE id=? AND deleted=0",
        json.dumps([p.model_dump() for p in d.points]), json.dumps(d.style), now_ms(), did)
    r = await P(request).fetchrow("SELECT * FROM drawings WHERE id=? AND deleted=0", did)
    if not r:
        raise HTTPException(404, "not found")
    return drow(r)


@router.delete("/api/drawings/{did}")
async def delete_drawing(request: Request, did: str):
    await P(request).execute("UPDATE drawings SET deleted=1, updated_at=? WHERE id=?", now_ms(), did)
    return {"deleted": did}


@router.get("/api/drawings-export")
async def export_drawings(request: Request, symbol: str | None = None, format: str = "json"):
    items = await list_drawings(request, symbol)
    if format == "json":
        return items
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "symbol", "type", "point_index", "time_utc", "price", "color"])
    for it in items:
        for i, pt in enumerate(it["points"]):
            t = pt.get("time")
            w.writerow([it["id"], it["symbol"], it["type"], i,
                        datetime.fromtimestamp(t, tz=timezone.utc).isoformat() if t else "", pt.get("price", ""),
                        it["style"].get("color", "")])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="drawings.csv"'})

@router.websocket("/ws/live")
async def ws_live(ws: WebSocket):
    await ws.accept()
    rec = ws.app.state.rec
    q = rec.subscribe()
    recv = asyncio.create_task(ws.receive_text())
    try:
        while True:
            get = asyncio.create_task(q.get())
            done, _ = await asyncio.wait({recv, get}, return_when=asyncio.FIRST_COMPLETED)
            if recv in done:
                get.cancel()
                break
            await ws.send_text(json.dumps(get.result()))
    except Exception:
        pass
    finally:
        recv.cancel()
        rec.unsubscribe(q)
