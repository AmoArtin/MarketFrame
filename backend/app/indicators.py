def sma(v, n):
    out, s = [None] * len(v), 0.0
    for i, x in enumerate(v):
        s += x
        if i >= n:
            s -= v[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out

def ema(v, n):
    out = [None] * len(v)
    if len(v) < n:
        return out
    prev = sum(v[:n]) / n
    out[n - 1] = prev
    k = 2 / (n + 1)
    for i in range(n, len(v)):
        prev = v[i] * k + prev * (1 - k)
        out[i] = prev
    return out

def rsi(v, n=14):
    out = [None] * len(v)
    if len(v) <= n:
        return out
    gains = [max(v[i] - v[i - 1], 0) for i in range(1, len(v))]
    losses = [max(v[i - 1] - v[i], 0) for i in range(1, len(v))]
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    out[n] = 100 if al == 0 else 100 - 100 / (1 + ag / al)
    for i in range(n, len(gains)):
        ag, al = (ag * (n - 1) + gains[i]) / n, (al * (n - 1) + losses[i]) / n
        out[i + 1] = 100 if al == 0 else 100 - 100 / (1 + ag / al)
    return out

def bollinger(v, n=20, k=2.0):
    mid = sma(v, n)
    up, lo = [None] * len(v), [None] * len(v)
    for i in range(n - 1, len(v)):
        w = v[i - n + 1:i + 1]
        sd = (sum((x - mid[i]) ** 2 for x in w) / n) ** 0.5
        up[i], lo[i] = mid[i] + k * sd, mid[i] - k * sd
    return {"mid": mid, "upper": up, "lower": lo}

def compute(name, closes, period):
    if name == "sma":
        return {"value": sma(closes, period)}
    if name == "ema":
        return {"value": ema(closes, period)}
    if name == "rsi":
        return {"value": rsi(closes, period)}
    if name == "bollinger":
        return bollinger(closes, period)
    raise ValueError("unknown indicator")
