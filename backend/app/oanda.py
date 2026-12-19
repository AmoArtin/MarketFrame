import asyncio
import json
import logging
from decimal import Decimal

import httpx

from .config import settings

log = logging.getLogger("oanda")

def parse_time_ms(s: str) -> int:
    from datetime import datetime, timezone
    base, _, frac = s.rstrip("Z").partition(".")
    dtm = datetime.strptime(base, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    return int(dtm.timestamp() * 1000) + int((frac + "000")[:3])

class OandaSource:
    def __init__(self, rec):
        self.rec = rec
        self.instruments = [s.strip().upper() for s in settings.forex_symbols.split(",") if s.strip()]
        self.enabled = bool(settings.oanda_api_key and settings.oanda_account_id)
        self.connected = False
        self.last_msg_ms = None
        self.reconnects = 0

    async def run(self):
        if not self.enabled:
            return
        url = f"{settings.oanda_stream_url}/v3/accounts/{settings.oanda_account_id}/pricing/stream"
        headers = {"Authorization": f"Bearer {settings.oanda_api_key}"}
        backoff = 1
        while True:
            try:
                async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=15)) as c:
                    async with c.stream("GET", url, headers=headers,
                                        params={"instruments": ",".join(self.instruments)}) as r:
                        r.raise_for_status()
                        self.connected, backoff = True, 1
                        await self.rec._conn_log("connected", url, "oanda")
                        it = r.aiter_lines().__aiter__()
                        while True:
                            line = await asyncio.wait_for(it.__anext__(), settings.stale_seconds)
                            if line.strip():
                                self._on_line(line)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.connected = False
                self.reconnects += 1
                log.warning("oanda down: %r", e)
                await self.rec._conn_log("disconnected", repr(e), "oanda")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)

    def _on_line(self, line: str):
        from .recorder import now_ms
        recv = now_ms()
        self.last_msg_ms = recv
        d = json.loads(line)
        if d.get("type") != "PRICE":
            return
        sym = d["instrument"]
        ts = parse_time_ms(d["time"])
        bid, ask = Decimal(d["bids"][0]["price"]), Decimal(d["asks"][0]["price"])
        mid = (bid + ask) / 2
        self.rec.queue.put_nowait({"t": "raw", "src": "oanda", "sym": sym, "stream": "oanda@price",
                                   "ev": ts, "recv": recv, "seq": None, "payload": line})
        st = self.rec.stats.setdefault(sym, {"events": 0, "trades": 0, "last_event_ms": None})
        st["events"] += 1
        st["trades"] += 1
        st["last_event_ms"] = recv
        self.rec.frames.on_tick(sym, ts, mid, Decimal(0), bid, ask)
        self.rec.publish({"type": "tick", "sym": sym, "ts": ts, "p": float(mid), "q": 0.0})
