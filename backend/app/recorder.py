import asyncio
import hashlib
import json
import logging
import os
import time
from datetime import datetime, timezone
from decimal import Decimal

import httpx
import websockets

from .config import settings
from .frames import FrameEngine
from .gaps import classify
from .oanda import OandaSource

log = logging.getLogger("recorder")

def now_ms() -> int:
    return int(time.time() * 1000)

def fl(x):
    return None if x is None else float(x)

class Recorder:
    def __init__(self, pool):
        self.pool = pool
        self.queue: asyncio.Queue = asyncio.Queue()
        self.symbols = [s.strip().upper() for s in settings.symbols.split(",") if s.strip()]
        ivs = {int(x) for x in settings.frame_intervals.split(",") if x.strip()} | {1000}
        self.frames = FrameEngine(self._emit_frame, ivs, settings.frame_grace_ms)
        self.oanda = OandaSource(self)
        self.last_id: dict[str, int] = {}
        self.stats: dict = {s: {"events": 0, "trades": 0, "last_event_ms": None} for s in self.symbols}
        self.connected = False
        self.last_msg_ms: int | None = None
        self.reconnects = 0
        self.written = 0
        self.db_errors = 0
        self.session_id = None
        self.subs: set[asyncio.Queue] = set()
        self.tasks: list[asyncio.Task] = []
        self.writer_task = None

    def subscribe(self):
        q = asyncio.Queue(maxsize=2000)
        self.subs.add(q)
        return q

    def unsubscribe(self, q):
        self.subs.discard(q)

    def publish(self, msg):
        for q in list(self.subs):
            if q.full():
                q.get_nowait()
            q.put_nowait(msg)

    def _emit_frame(self, rec):
        self.queue.put_nowait(rec)
        self.publish({"type": "frame", "sym": rec["sym"], "iv": rec["iv"], "fid": rec["fid"], "ts": rec["ts"],
                      "o": float(rec["o"]), "h": float(rec["h"]), "l": float(rec["l"]), "c": float(rec["c"]),
                      "v": float(rec["v"]), "n": rec["n"]})

    async def start(self):
        try:
            n = await self.replay_wal(all_files=False)
            log.info("WAL replay at startup: %s records re-applied (idempotent)", n)
        except Exception as e:
            log.error("WAL replay failed: %r", e)
        for r in await self.pool.fetch("SELECT symbol, max(trade_id) AS m FROM trades GROUP BY symbol"):
            self.last_id[r["symbol"]] = r["m"]
        for r in await self.pool.fetch(
                "SELECT symbol, interval_ms, max(frame_id) AS m FROM frames GROUP BY symbol, interval_ms"):
            self.frames.seed(r["symbol"], r["interval_ms"], r["m"])
        self.session_id = await self.pool.execute(
            "INSERT INTO sessions(started_at, symbols, frame_intervals) VALUES(?,?,?)",
            now_ms(), ",".join(self.symbols + self.oanda.instruments), settings.frame_intervals)
        gaps = await self.pool.fetch("SELECT symbol, from_id, to_id FROM gaps WHERE status='open' AND source='binance'")
        self.writer_task = asyncio.create_task(self._writer())
        self.tasks += [asyncio.create_task(self._ws_loop()), asyncio.create_task(self._frame_ticker()),
                       asyncio.create_task(self.oanda.run())]
        for g in gaps:
            self.tasks.append(asyncio.create_task(self._backfill(g["symbol"], g["from_id"], g["to_id"])))

    async def stop(self):
        for t in self.tasks:
            t.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        try:
            await asyncio.wait_for(self.queue.join(), 10)
        except asyncio.TimeoutError:
            log.error("queue not drained at shutdown; WAL still holds written records")
        if self.writer_task:
            self.writer_task.cancel()
        if self.session_id:
            await self.pool.execute("UPDATE sessions SET ended_at=? WHERE id=?", now_ms(), self.session_id)

    async def _frame_ticker(self):
        while True:
            await asyncio.sleep(0.1)
            self.frames.flush(now_ms())

    async def _ws_loop(self):
        streams = "/".join(f"{s.lower()}@aggTrade/{s.lower()}@bookTicker" for s in self.symbols)
        url = f"{settings.binance_ws_url}/stream?streams={streams}"
        backoff = 1
        while True:
            try:
                async with websockets.connect(url, ping_interval=20, ping_timeout=20, max_queue=None) as ws:
                    self.connected, backoff = True, 1
                    await self._conn_log("connected", url)
                    while True:
                        msg = await asyncio.wait_for(ws.recv(), timeout=settings.stale_seconds)
                        await self._on_message(msg)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.connected = False
                self.reconnects += 1
                log.warning("ws down: %r", e)
                await self._conn_log("disconnected", repr(e))
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)

    async def _conn_log(self, event: str, detail: str, source: str = "binance"):
        try:
            await self.pool.execute(
                "INSERT INTO connection_log(source,event,detail,at) VALUES(?,?,?,?)", source, event, detail[:500], now_ms())
        except Exception as e:
            log.error("conn_log failed: %r", e)

    async def _on_message(self, msg: str):
        recv = now_ms()
        self.last_msg_ms = recv
        m = json.loads(msg)
        stream, d = m["stream"], m["data"]
        sym = (d.get("s") or stream.split("@")[0]).upper()
        is_trade = stream.endswith("@aggTrade")
        self.queue.put_nowait({"t": "raw", "src": "binance", "sym": sym, "stream": stream,
                               "ev": d.get("T") if is_trade else recv, "recv": recv,
                               "seq": d.get("a") if is_trade else d.get("u"), "payload": msg})
        st = self.stats.setdefault(sym, {"events": 0, "trades": 0, "last_event_ms": None})
        st["events"] += 1
        st["last_event_ms"] = recv
        if not is_trade:
            self.frames.on_book(sym, Decimal(d["b"]), Decimal(d["a"]), recv)
            return
        tid = d["a"]
        kind, f, t = classify(self.last_id.get(sym), tid)
        if kind == "dup":
            return
        if kind == "gap":
            log.info("gap %s %s..%s", sym, f, t)
            self.queue.put_nowait({"t": "gap", "sym": sym, "from": f, "to": t})
            self.tasks.append(asyncio.create_task(self._backfill(sym, f, t)))
        self.last_id[sym] = tid
        st["trades"] += 1
        self.queue.put_nowait({"t": "trade", "sym": sym, "id": tid, "ts": d["T"], "p": d["p"], "q": d["q"],
                               "m": d["m"], "recv": recv, "bf": False})
        self.frames.on_tick(sym, d["T"], Decimal(d["p"]), Decimal(d["q"]))
        self.publish({"type": "tick", "sym": sym, "ts": d["T"], "p": float(d["p"]), "q": float(d["q"])})

    async def _backfill(self, sym: str, f: int, t: int):
        for attempt in range(10):
            try:
                if await self._fetch_range(sym, f, t):
                    break
            except Exception as e:
                log.warning("backfill %s %s..%s failed: %r", sym, f, t, e)
            await asyncio.sleep(min(5 * (attempt + 1), 60))
        else:
            log.error("backfill gave up (gap stays open): %s %s..%s", sym, f, t)
            return
        try:
            await asyncio.wait_for(self.queue.join(), 30)
        except asyncio.TimeoutError:
            pass
        await self.pool.execute(
            "UPDATE gaps SET status='filled', filled_at=? "
            "WHERE source='binance' AND symbol=? AND from_id=? AND to_id=? AND status='open'", now_ms(), sym, f, t)

    async def _fetch_range(self, sym: str, f: int, t: int) -> bool:
        cur = f
        async with httpx.AsyncClient(timeout=15) as c:
            while cur <= t:
                r = await c.get(f"{settings.binance_rest_url}/api/v3/aggTrades",
                                params={"symbol": sym, "fromId": cur, "limit": 1000})
                r.raise_for_status()
                rows = r.json()
                if not rows:
                    return False
                for x in rows:
                    if x["a"] > t:
                        return True
                    if x["a"] != cur:
                        raise ValueError(f"non-contiguous ids: expected {cur} got {x['a']}")
                    self.queue.put_nowait({"t": "trade", "sym": sym, "id": x["a"], "ts": x["T"], "p": x["p"],
                                           "q": x["q"], "m": x["m"], "recv": now_ms(), "bf": True})
                    cur += 1
        return True

    async def _writer(self):
        loop = asyncio.get_running_loop()
        while True:
            batch = [await self.queue.get()]
            deadline = loop.time() + settings.flush_interval
            while len(batch) < settings.batch_size:
                left = deadline - loop.time()
                if left <= 0:
                    break
                try:
                    batch.append(await asyncio.wait_for(self.queue.get(), left))
                except asyncio.TimeoutError:
                    break
            await loop.run_in_executor(None, self._wal_write, batch)
            while True:
                try:
                    await self._db_write(batch)
                    break
                except Exception as e:
                    self.db_errors += 1
                    log.error("db write failed, retrying: %r", e)
                    await asyncio.sleep(2)
            self.written += len(batch)
            for _ in batch:
                self.queue.task_done()

    def _wal_write(self, batch):
        os.makedirs(settings.wal_dir, exist_ok=True)
        path = os.path.join(settings.wal_dir, datetime.now(timezone.utc).strftime("%Y%m%d") + ".jsonl")
        with open(path, "a", encoding="utf-8") as fh:
            for rec in batch:
                fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
            fh.flush()
            os.fsync(fh.fileno())

    async def _db_write(self, batch):
        raws, trades, frames, gaps = [], [], [], []
        for r in batch:
            k = r["t"]
            if k == "raw":
                raws.append((r["src"], r["sym"], r["stream"], r["ev"], r["recv"], r["seq"], r["payload"],
                             hashlib.md5(r["payload"].encode()).hexdigest()))
            elif k == "trade":
                trades.append((r["sym"], r["id"], r["ts"], float(r["p"]), float(r["q"]), 1 if r["m"] else 0,
                               r["recv"], 1 if r["bf"] else 0))
            elif k == "frame":
                frames.append((r["sym"], r["iv"], r["fid"], r["ts"], float(r["o"]), float(r["h"]), float(r["l"]),
                               float(r["c"]), float(r["v"]), r["n"], fl(r["bid"]), fl(r["ask"])))
            elif k == "gap":
                gaps.append((r["sym"], r["from"], r["to"], now_ms()))
        ops = []
        if raws:
            ops.append(("INSERT OR IGNORE INTO raw_events(source,symbol,stream,event_time,recv_time,seq,payload,payload_hash) "
                        "VALUES(?,?,?,?,?,?,?,?)", raws))
        if trades:
            ops.append(("INSERT OR IGNORE INTO trades(symbol,trade_id,ts,price,qty,is_buyer_maker,recv_time,backfilled) "
                        "VALUES(?,?,?,?,?,?,?,?)", trades))
        if frames:
            ops.append(("INSERT OR IGNORE INTO frames(symbol,interval_ms,frame_id,ts,o,h,l,c,v,n,bid,ask) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", frames))
        if gaps:
            ops.append(("INSERT OR IGNORE INTO gaps(source,symbol,from_id,to_id,detected_at) VALUES('binance',?,?,?,?)", gaps))
        if ops:
            await self.pool.write_many(ops)

    async def replay_wal(self, all_files: bool = False) -> int:
        if not os.path.isdir(settings.wal_dir):
            return 0
        files = sorted(f for f in os.listdir(settings.wal_dir) if f.endswith(".jsonl"))
        if not all_files:
            files = files[-2:]
        total = 0
        for f in files:
            batch = []
            with open(os.path.join(settings.wal_dir, f), encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        batch.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
                    if len(batch) >= 2000:
                        await self._db_write(batch)
                        total += len(batch)
                        batch = []
            if batch:
                await self._db_write(batch)
                total += len(batch)
        return total

    def status(self):
        def live(connected, last):
            age = None if last is None else (now_ms() - last) / 1000
            return {"connected": connected, "seconds_since_last_message": age,
                    "recording": bool(connected and age is not None and age < settings.stale_seconds)}
        b = live(self.connected, self.last_msg_ms)
        b.update({"enabled": True, "reconnects": self.reconnects})
        o = live(self.oanda.connected, self.oanda.last_msg_ms)
        o.update({"enabled": self.oanda.enabled, "reconnects": self.oanda.reconnects})
        return {
            "recording": b["recording"] or o["recording"],
            "sources": {"binance": b, "oanda": o},
            "queue_size": self.queue.qsize(), "records_written": self.written, "db_errors": self.db_errors,
            "frames_emitted": self.frames.emitted, "late_ticks": self.frames.late,
            "session_id": self.session_id, "symbols": self.stats, "last_trade_id": self.last_id,
        }
