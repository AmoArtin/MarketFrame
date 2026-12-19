FIB_LEVELS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1]
STYLE = {"color": "hex string, default #4da3ff", "width": "number, default 1.5"}

TOOLS = {
    "trendline": {"label": "Trend line", "points": 2, "point_fields": ["time", "price"], "style": STYLE,
                  "derived": ["price_change", "duration_seconds", "slope_per_second"]},
    "ray": {"label": "Ray", "points": 2, "point_fields": ["time", "price"], "style": STYLE,
            "derived": ["price_change", "duration_seconds", "slope_per_second"]},
    "hline": {"label": "Horizontal line", "points": 1, "point_fields": ["price"], "style": STYLE, "derived": ["price"]},
    "vline": {"label": "Vertical line", "points": 1, "point_fields": ["time"], "style": STYLE, "derived": ["time"]},
    "rect": {"label": "Rectangle", "points": 2, "point_fields": ["time", "price"], "style": STYLE,
             "derived": ["top", "bottom", "left", "right"]},
    "fib": {"label": "Fibonacci retracement", "points": 2, "point_fields": ["time", "price"], "style": STYLE,
            "levels": FIB_LEVELS, "derived": ["levels[ratio, price]"]},
}

def positions(t, pts, style=None):
    try:
        if t in ("trendline", "ray"):
            (a, b) = pts
            dt, dp = b["time"] - a["time"], b["price"] - a["price"]
            return {"start": a, "end": b, "price_change": dp, "duration_seconds": dt,
                    "slope_per_second": dp / dt if dt else None}
        if t == "hline":
            return {"price": pts[0]["price"]}
        if t == "vline":
            return {"time": pts[0]["time"]}
        if t == "rect":
            (a, b) = pts
            return {"top": max(a["price"], b["price"]), "bottom": min(a["price"], b["price"]),
                    "left": min(a["time"], b["time"]), "right": max(a["time"], b["time"])}
        if t == "fib":
            (a, b) = pts
            return {"levels": [{"ratio": r, "price": b["price"] - (b["price"] - a["price"]) * r} for r in FIB_LEVELS]}
    except (KeyError, TypeError, ValueError):
        pass
    return {}
