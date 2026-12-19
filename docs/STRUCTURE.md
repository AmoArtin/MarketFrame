# MarketFrame — ساختار و ابزارها

## Stack
Python 3.12 · FastAPI · websockets/httpx · SQLite (WAL mode) · React 18 + TypeScript + Vite + Tailwind · TradingView Lightweight Charts 4.2 · فایل‌های .bat (اجرای لوکال)

## جریان داده
Binance WS / OANDA stream → `recorder.py` → queue → **WAL (jsonl + fsync)** → SQLite
raw_events (خام) · trades · **frames** (ترتیب‌دار با frame_id) · gaps · connection_log · sessions · drawings
Frame Engine (`frames.py`) هر تیک را در بازه‌های FRAME_INTERVALS به فریم تبدیل می‌کند.

## جدول‌ها
raw_events, trades, frames(symbol, interval_ms, frame_id, ts, o,h,l,c,v,n,bid,ask), gaps, connection_log, sessions, drawings

## API (همه در /docs هم هست)
status, symbols, sources, settings, system, quality, gaps, trades, frames, frames/summary, candles, replay/range, replay/frames,
sessions, connection-log, indicators, history/export, drawings (CRUD), drawings-export, tools/schema, wal/replay, ws/live

## ابزارهای چارت (/api/tools/schema)
trendline, ray, hline, vline, rect, fib — هر کدام: نقاط (time=unix ثانیه UTC, price)، style {color,width}، و positions محاسبه‌شده
(قیمت‌های سطوح فیبوناچی، شیب، بالا/پایین/چپ/راست مستطیل، …). اندیکاتورها: SMA, EMA, RSI, Bollinger (`/api/indicators`).

## محدودیت‌های شناخته‌شده
- فریم نیمه‌کاره هنگام خاموش شدن برنامه ذخیره نمی‌شود (تیک‌ها در trades/raw می‌مانند).
- تیک دیرهنگام (بعد از grace) در فریم نمی‌آید ولی در trades هست و در `late_ticks` شمرده می‌شود.
- فارکس تیک-ID ندارد؛ پیوستگی فقط با heartbeat و لاگ اتصال بررسی می‌شود و backfill خودکار ندارد.
- ingestion با Python است؛ ماژول recorder قابل جایگزینی با Rust است.
