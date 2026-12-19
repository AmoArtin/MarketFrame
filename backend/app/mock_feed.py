import asyncio
import json
import os
import random
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket

SYMBOLS = [s.strip().upper() for s in os.getenv("MOCK_SYMBOLS", "BTCUSDT,ETHUSDT,SOLUSDT").split(",")]
DROP = float(os.getenv("DROP_RATE", "0.02"))
BASE = {"BTCUSDT": 95000.0, "ETHUSDT": 3300.0, "SOLUSDT": 190.0}
history: dict[str, list[dict]] = {s: [] for s in SYMBOLS}
price = {s: BASE.get(s, 100.0) for s in SYMBOLS}
clients: set[asyncio.Queue] = set()
book_u = 0

def make_trade(sym: str) -> dict:
    price[sym] *= 1 + random.gauss(0, 0.0002)
    tid = len(history[sym]) + 1
    t = {"a": tid, "p": f"{price[sym]:.2f}", "q": f"{random.uniform(0.001, 2):.5f}", "f": tid, "l": tid,
         "T": int(time.time() * 1000), "m": random.random() < 0.5}
    history[sym].append(t)
    return t

def broadcast(msg: dict):
    for q in list(clients):
        if not q.full():
            q.put_nowait(msg)

async def generator():
    global book_u
    while True:
        for s in SYMBOLS:
            t = make_trade(s)
            if random.random() >= DROP:
                broadcast({"stream": f"{s.lower()}@aggTrade", "data": {
                    "e": "aggTrade", "E": t["T"], "s": s, "a": t["a"], "p": t["p"], "q": t["q"],
                    "f": t["f"], "l": t["l"], "T": t["T"], "m": t["m"]}})
            book_u += 1
            px = price[s]
            broadcast({"stream": f"{s.lower()}@bookTicker", "data": {
                "u": book_u, "s": s, "b": f"{px - 0.5:.2f}", "B": "1.0", "a": f"{px + 0.5:.2f}", "A": "1.0"}})
        await asyncio.sleep(0.05)

@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(generator())
    yield
    task.cancel()

app = FastAPI(lifespan=lifespan)

@app.websocket("/stream")
async def stream(ws: WebSocket):
    await ws.accept()
    wanted = set(ws.query_params.get("streams", "").split("/"))
    q: asyncio.Queue = asyncio.Queue(maxsize=20000)
    clients.add(q)
    try:
        while True:
            msg = await q.get()
            if msg["stream"] in wanted:
                await ws.send_text(json.dumps(msg))
    except Exception:
        pass
    finally:
        clients.discard(q)

@app.get("/api/v3/aggTrades")
async def agg_trades(symbol: str, fromId: int = 1, limit: int = 500):
    return history.get(symbol.upper(), [])[max(fromId - 1, 0):max(fromId - 1, 0) + limit]
