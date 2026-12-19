from decimal import Decimal

class Bucket:
    __slots__ = ("o", "h", "l", "c", "v", "n", "bid", "ask")

    def __init__(self, price, bid, ask):
        self.o = self.h = self.l = self.c = price
        self.v = Decimal(0)
        self.n = 0
        self.bid, self.ask = bid, ask

class FrameEngine:
    def __init__(self, emit, intervals, grace_ms=300):
        self.emit = emit
        self.intervals = sorted(set(intervals))
        self.grace = grace_ms
        self.open: dict = {}
        self.closed_upto: dict = {}
        self.next_id: dict = {}
        self.book: dict = {}
        self.wm: dict = {}
        self.late = 0
        self.emitted = 0

    def seed(self, sym, iv, last_id):
        self.next_id[(sym, iv)] = last_id + 1

    def _frame(self, sym, iv, start, b):
        fid = self.next_id.get((sym, iv), 1)
        self.next_id[(sym, iv)] = fid + 1
        self.emitted += 1
        self.emit({"t": "frame", "sym": sym, "iv": iv, "fid": fid, "ts": start,
                   "o": str(b.o), "h": str(b.h), "l": str(b.l), "c": str(b.c), "v": str(b.v), "n": b.n,
                   "bid": None if b.bid is None else str(b.bid), "ask": None if b.ask is None else str(b.ask)})

    def on_book(self, sym, bid, ask, ts):
        self.book[sym] = (bid, ask)
        for iv in self.intervals:
            if iv:
                b = self.open.get((sym, iv, ts - ts % iv))
                if b:
                    b.bid, b.ask = bid, ask

    def on_tick(self, sym, ts, price, qty, bid=None, ask=None):
        if bid is not None:
            self.book[sym] = (bid, ask)
        self.wm[sym] = max(self.wm.get(sym, 0), ts)
        bk = self.book.get(sym, (None, None))
        for iv in self.intervals:
            if iv == 0:
                b = Bucket(price, *bk)
                b.v, b.n = qty, 1
                self._frame(sym, 0, ts, b)
                continue
            start = ts - ts % iv
            if start < self.closed_upto.get((sym, iv), 0):
                self.late += 1
                continue
            k = (sym, iv, start)
            b = self.open.get(k)
            if b is None:
                b = self.open[k] = Bucket(price, *bk)
            else:
                b.h, b.l, b.c = max(b.h, price), min(b.l, price), price
            b.v += qty
            b.n += 1

    def flush(self, now_ms):
        local_cut = now_ms - self.grace - 2000
        done = [k for k in self.open
                if k[2] + k[1] <= max(self.wm.get(k[0], 0) - self.grace, local_cut)]
        for k in sorted(done):
            b = self.open.pop(k)
            self.closed_upto[(k[0], k[1])] = max(self.closed_upto.get((k[0], k[1]), 0), k[2] + k[1])
            self._frame(k[0], k[1], k[2], b)
