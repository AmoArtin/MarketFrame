from app.indicators import sma, ema, rsi, bollinger
from app.tools import positions

def test_sma():
    assert sma([1, 2, 3, 4], 2) == [None, 1.5, 2.5, 3.5]

def test_ema_seed_is_sma():
    assert ema([1, 2, 3, 4], 3)[2] == 2

def test_rsi_bounds():
    r = rsi(list(range(1, 40)), 14)
    assert r[-1] == 100

def test_bollinger_flat_has_zero_width():
    b = bollinger([5.0] * 30, 20)
    assert b["upper"][-1] == b["lower"][-1] == 5.0

def test_fib_positions():
    p = positions("fib", [{"time": 1, "price": 100.0}, {"time": 2, "price": 200.0}])
    assert p["levels"][0] == {"ratio": 0, "price": 200.0}
    assert p["levels"][-1]["price"] == 100.0

def test_trend_slope():
    p = positions("trendline", [{"time": 0, "price": 1.0}, {"time": 10, "price": 6.0}])
    assert p["slope_per_second"] == 0.5
