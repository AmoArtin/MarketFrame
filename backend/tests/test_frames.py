from decimal import Decimal as D
from app.frames import FrameEngine

def make(iv=1000):
    out = []
    return FrameEngine(out.append, [iv], 300), out

def test_ohlc_and_sequential_ids():
    e, out = make()
    for ts, p, q in [(1000, "10", "1"), (1400, "12", "2"), (1900, "9", "1"), (2100, "11", "1")]:
        e.on_tick("X", ts, D(p), D(q))
    e.on_tick("X", 3400, D("11"), D("1"))
    e.flush(0)
    f = out[0]
    assert (f["o"], f["h"], f["l"], f["c"], f["v"], f["n"]) == ("10", "12", "9", "9", "4", 3)
    assert f["fid"] == 1 and f["ts"] == 1000
    assert out[1]["fid"] == 2 and out[1]["ts"] == 2000

def test_late_tick_counted_not_silent():
    e, out = make()
    e.on_tick("X", 1000, D("10"), D("1"))
    e.on_tick("X", 3500, D("10"), D("1"))
    e.flush(0)
    e.on_tick("X", 1500, D("10"), D("1"))
    assert e.late == 1

def test_event_frames_and_book():
    out = []
    e = FrameEngine(out.append, [0], 300)
    e.on_book("X", D("9.9"), D("10.1"), 0)
    e.on_tick("X", 5, D("10"), D("1"))
    assert out[0]["iv"] == 0 and out[0]["bid"] == "9.9"

def test_seed_continues_ids():
    e, out = make()
    e.seed("X", 1000, 41)
    e.on_tick("X", 1000, D("1"), D("1"))
    e.on_tick("X", 4000, D("1"), D("1"))
    e.flush(0)
    assert out[0]["fid"] == 42
