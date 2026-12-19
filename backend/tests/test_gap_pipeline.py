import asyncio
import json

from app import mock_feed
from app.recorder import Recorder

def msg(sym, t):
    return json.dumps({"stream": f"{sym.lower()}@aggTrade", "data": {
        "e": "aggTrade", "E": t["T"], "s": sym, "a": t["a"], "p": t["p"], "q": t["q"], "f": t["f"], "l": t["l"],
        "T": t["T"], "m": t["m"]}})

def test_dropped_messages_become_gap_records():
    async def run():
        rec = Recorder(pool=None)

        async def noop(*a, **k):
            return None
        rec._backfill = noop
        trades = [mock_feed.make_trade("BTCUSDT") for _ in range(10)]
        for i, t in enumerate(trades):
            if i in (4, 5, 6):
                continue
            await rec._on_message(msg("BTCUSDT", t))
        items = []
        while not rec.queue.empty():
            items.append(rec.queue.get_nowait())
        gaps = [x for x in items if x["t"] == "gap"]
        assert len(gaps) == 1 and (gaps[0]["from"], gaps[0]["to"]) == (trades[4]["a"], trades[6]["a"])
        assert [x["id"] for x in items if x["t"] == "trade"] == [1, 2, 3, 4, 8, 9, 10]
        await rec._on_message(msg("BTCUSDT", trades[9]))
        assert rec.queue.qsize() == 1
    asyncio.run(run())
