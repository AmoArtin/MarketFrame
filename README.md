<p align="center"><img src="logo/logo-horizontal.png" width="520" alt="MarketFrame"></p>
# MarketFrame

**Real-time forex and crypto market recorder with frame-by-frame replay and a TradingView-style chart.**

[فارسی](README.fa.md) · [Structure notes](docs/STRUCTURE.md)

MarketFrame connects to live market feeds, stores every raw event it receives, and turns the stream into numbered **frames**, like the frames of a video, so you can replay the market later exactly as it happened. A browser UI gives you a professional chart with drawing tools, indicators, a replay player, and data-quality dashboards.

It runs fully locally on Windows with a double-click (no Docker, no database server) and works on Linux/macOS with a few commands.

> MarketFrame records and displays market data. It does **not** generate trading signals and is not financial advice.

---

## Table of contents
1. [Features](#features)
2. [Quick start (Windows)](#quick-start-windows)
3. [Run manually (any OS)](#run-manually-any-os)
4. [How it works](#how-it-works)
5. [Frames explained](#frames-explained)
6. [Data safety: what is guaranteed and what is not](#data-safety-what-is-guaranteed-and-what-is-not)
7. [The UI](#the-ui)
8. [Chart drawing tools and line positions](#chart-drawing-tools-and-line-positions)
9. [Configuration](#configuration)
10. [HTTP and WebSocket API](#http-and-websocket-api)
11. [Database schema](#database-schema)
12. [Testing](#testing)
13. [Project layout](#project-layout)
14. [Known limitations](#known-limitations)
15. [Roadmap](#roadmap)

---

## Features

- **Live recording** of crypto trades and best bid/ask from Binance, and forex prices from OANDA.
- **Lossless raw log**: every message is appended to a write-ahead log (WAL, fsync) before it is written to the database.
- **Frame engine**: ticks are converted into fixed-interval frames (default 250 ms, 1 s, 5 s; 100 ms, 500 ms or one frame per event are optional). Each frame has OHLC, volume, tick count, last bid/ask and a sequential frame ID.
- **Gap detection and automatic repair** for Binance trades (sequence IDs are checked; missing ranges are fetched from the REST API).
- **Replay player**: play/pause, step forward/backward frame by frame, speed from 0.25x to 16x, seek anywhere in the recorded range.
- **TradingView-style chart** (Lightweight Charts): candlesticks + volume, timeframes from 1 s to 1 d, live updates, SMA / EMA / Bollinger Bands.
- **Drawing tools** (trend line, ray, horizontal line, vertical line, rectangle, Fibonacci retracement) that can be moved, edited, deleted and are stored in the database. The exact time/price position of every line is visible and exportable (JSON/CSV).
- **Data-quality dashboards**: missing trades, open gaps, connection log, queue size, write errors, disk usage.
- **Offline demo mode** with a built-in Binance look-alike feed that deliberately drops messages, so you can watch gap detection and repair work without internet access to Binance.

## Quick start (Windows)

1. Download or clone this repository and extract it.
2. Double-click **`START-DEMO.bat`** (simulated data, no Binance needed) or **`START-LIVE.bat`** (real Binance data).
3. First run only: Python (if missing) and the Python packages are installed automatically. This needs an internet connection and may take a few minutes.
4. Your browser opens `http://127.0.0.1:8000`.
5. Close the black window to stop. All data stays in the `data/` folder.

| File | Purpose |
|---|---|
| `START-DEMO.bat` | Runs the app against the built-in simulated feed (2% of trades are intentionally dropped to demonstrate gap repair). |
| `START-LIVE.bat` | Runs the app against real Binance (and OANDA if credentials are set). |
| `RUN-TESTS.bat` | Runs the automated unit tests. |
| `settings.bat` | Symbols, OANDA credentials, frame intervals. |

The built UI is committed in `frontend/dist`, so **Node.js is not required** to run the app.

## Run manually (any OS)

```bash
python -m venv .venv
.venv/bin/pip install -r backend/requirements.txt      # Windows: .venv\Scripts\pip
cd backend
../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. Interactive API docs are at <http://127.0.0.1:8000/docs>.

Demo feed (second terminal):

```bash
cd backend
DROP_RATE=0.02 ../.venv/bin/uvicorn app.mock_feed:app --port 9443
# then start the app with:
BINANCE_WS_URL=ws://127.0.0.1:9443 BINANCE_REST_URL=http://127.0.0.1:9443 \
  ../.venv/bin/uvicorn app.main:app --port 8000
```

Frontend development (optional): `cd frontend && npm install && npm run dev` (proxy to port 8000), `npm run build` to refresh `frontend/dist`.

## How it works

```mermaid
flowchart LR
    BWS[Binance WebSocket<br/>aggTrade + bookTicker] --> REC[Recorder]
    OAN[OANDA price stream] --> REC
    REC --> Q[(Write queue)]
    REC --> FE[Frame Engine]
    FE --> Q
    Q --> WAL[WAL file<br/>JSONL + fsync]
    WAL --> DB[(SQLite)]
    REC -. live ticks/frames .-> WS[/WebSocket /ws/live/]
    DB --> API[FastAPI REST]
    API --> UI[React UI + chart]
    WS --> UI
    REST[Binance REST<br/>aggTrades] -. backfill gaps .-> REC
```

**1. Ingestion (`recorder.py`, `oanda.py`).** The recorder keeps a WebSocket connection to Binance's combined stream (`aggTrade` and `bookTicker` for each symbol). If the connection drops or goes silent for `STALE_SECONDS`, it reconnects with exponential backoff (1 s up to 30 s) and logs the event. OANDA is consumed through its HTTP streaming price endpoint; heartbeats prove the link is alive.

**2. Durable write path.** Every message becomes a record on an in-memory queue. A single writer task takes batches from the queue and:
1. appends the batch to `data/wal/YYYYMMDD.jsonl` and calls `fsync`,
2. inserts it into SQLite in one transaction (`INSERT OR IGNORE`, so replays are idempotent),
3. if the database write fails, retries the same batch until it succeeds (the WAL already holds it).

**3. Gap detection.** Binance `aggTrade` IDs are sequential per symbol. The recorder remembers the last ID (and reloads it from the database after a restart). If a new ID skips ahead, a **gap** record `(from_id, to_id)` is stored and a backfill task downloads the missing trades from the REST `aggTrades` endpoint, verifies they are contiguous, inserts them, and marks the gap `filled`. Gaps that could not be repaired stay `open` and are retried at the next start.

**4. Frame engine (`frames.py`).** Ticks are bucketed by exchange timestamp into the configured intervals. See [Frames explained](#frames-explained).

**5. Serving.** FastAPI exposes REST endpoints for candles, frames, replay, quality reports, drawings and exports, plus a WebSocket that pushes live ticks and closed frames to the browser. The same server also serves the built UI.

**6. Startup recovery.** On start, the last two WAL files are re-applied to the database (safe because writes are idempotent), the next frame IDs are restored, and any open gaps are retried. A full re-apply is available from **Settings -> Replay WAL** or `POST /api/wal/replay`.

## Frames explained

A **frame** is a snapshot of one symbol over one fixed time window, like a video frame of the market.

| Field | Meaning |
|---|---|
| `symbol`, `interval_ms` | What and how long the window is (e.g. `BTCUSDT`, `1000`). |
| `frame_id` | Sequential number per `(symbol, interval_ms)`. Gaps in this sequence would reveal missing frames. |
| `ts` | Window start (UTC, ms). |
| `o h l c` | First, highest, lowest, last price in the window. |
| `v`, `n` | Traded volume (0 for forex) and number of ticks. |
| `bid`, `ask` | Last known best bid/ask at the time the frame closed. |

Rules:
- A frame is emitted only for windows that contained at least one tick (no filler frames).
- A window closes after `FRAME_GRACE_MS` (default 300 ms) of exchange-time progress, so slightly late messages still land in the right frame.
- A tick arriving after its window has closed is counted in `late_ticks` (visible in the UI). It is **not lost**: it is still stored in `trades` and `raw_events`; only that frame misses it.
- Interval `0` produces one frame per event.
- Frames are derived data. The raw events and trades remain the source of truth.

## Data safety: what is guaranteed and what is not

| Situation | What MarketFrame does |
|---|---|
| App crashes after writing the WAL but before the DB commit | WAL is re-applied at the next start. |
| Database write error (disk busy/locked) | The batch is retried until it succeeds; the error counter is shown in System Monitoring. |
| Binance WebSocket drops | Reconnect with backoff; first message after reconnect reveals the gap; REST backfill repairs it. |
| Server skips/never sends some trades | Detected through ID continuity and repaired from REST. |
| Duplicate delivery | Ignored (primary key on `(symbol, trade_id)`). |
| UI status | `recording` is `true` only if a real message arrived within `STALE_SECONDS`. |

Not guaranteed, and reported honestly:
- **Absolute zero loss is impossible** if the exchange itself is unreachable. Every hole is recorded and visible; holes that cannot be repaired stay `open`.
- **Forex has no trade IDs.** Continuity is monitored through heartbeats and the connection log only; there is no automatic forex backfill.
- A frame still open when the app is closed is not saved (its ticks are in `trades`/`raw_events`).

## The UI

| Page | What you get |
|---|---|
| **Overview** | Recording status, counters, trade-ID continuity table (expected vs. stored vs. missing). |
| **Live Markets** | Live chart for any symbol with all drawing tools. |
| **Forex / Crypto** | Same chart filtered by market type. |
| **Frame Recorder** | Frame counts per symbol and interval, engine stats, latest frames table. |
| **Market Replay** | Replay player on the chart: play, pause, frame step, speed, seek. |
| **Historical Data** | Candles table and chart for any timeframe (including 100/250/500 ms), CSV/JSON download. |
| **Recording Sessions** | Session history, gaps (open/filled), connection log. |
| **Data Sources** | State of Binance and OANDA (connected, last message, reconnects, why disabled). |
| **System Monitoring** | Queue size, write errors, DB size, WAL size, free disk, per-symbol counters. |
| **Settings** | Active configuration, WAL replay button, full chart-tool schema. |

If OANDA credentials are missing, the forex page clearly says the source is disabled. **No data is ever simulated in live mode.**

## Chart drawing tools and line positions

Tools: **Trend line, Ray, Horizontal line, Vertical line, Rectangle, Fibonacci retracement.**

- Pick a tool, click the chart to place points (Esc cancels). With the cursor tool, click a drawing to select it, drag a handle to reshape it or drag the line to move it, press Delete to remove it.
- Every drawing is saved immediately (`drawings` table) and reloaded with the symbol.
- The side panel lists each drawing with the exact **time (UTC) and price of every point**. Prices can be edited by hand.
- Derived positions are computed by the server: price change, duration and slope of lines; top/bottom/left/right of rectangles; the price of every Fibonacci level (0, 0.236, 0.382, 0.5, 0.618, 0.786, 1).
- Export: `GET /api/drawings-export?format=json|csv`.
- The complete tool structure (fields, point counts, style, derived values) is machine-readable at `GET /api/tools/schema` and shown in **Settings**.

Indicators on the chart: SMA(20), EMA(50), Bollinger(20, 2). Server-side values (SMA, EMA, RSI, Bollinger) are available at `GET /api/indicators`.

Chart timeframes: `1s 5s 15s 30s 1m 5m 15m 1h 4h 1d`, built from the 1-second frames. Sub-second frames (`100ms`, `250ms`, `500ms`) are available in replay and the historical API.

## Configuration

Windows: edit `settings.bat`. Other systems: set the same names as environment variables.

| Variable | Default | Meaning |
|---|---|---|
| `SYMBOLS` | `BTCUSDT,ETHUSDT,SOLUSDT` | Binance spot symbols to record. |
| `FOREX_SYMBOLS` | `EUR_USD,GBP_USD,USD_JPY,XAU_USD` | OANDA instruments. |
| `OANDA_API_KEY`, `OANDA_ACCOUNT_ID` | empty | Required to enable forex. |
| `OANDA_STREAM_URL` | `https://stream-fxpractice.oanda.com` | Use `https://stream-fxtrade.oanda.com` for a live account. |
| `BINANCE_WS_URL` | `wss://stream.binance.com:9443` | Alternative if blocked: `wss://data-stream.binance.vision`. |
| `BINANCE_REST_URL` | `https://api.binance.com` | Alternative if blocked: `https://data-api.binance.vision`. |
| `FRAME_INTERVALS` | `250,1000,5000` | Frame sizes in ms (`1000` is always added; `0` = per event). |
| `FRAME_GRACE_MS` | `300` | Lateness tolerated before a frame closes. |
| `STALE_SECONDS` | `15` | Silence after which a feed is considered down. |
| `DB_PATH` | `./data/marketframe.db` | SQLite file. |
| `WAL_DIR` | `./data/wal` | Raw-event log directory. |
| `BATCH_SIZE`, `FLUSH_INTERVAL` | `500`, `0.5` | Writer batching. |

## HTTP and WebSocket API

Interactive documentation: `/docs`. Main endpoints:

| Endpoint | Description |
|---|---|
| `GET /api/status` | Live health: per-source `recording`, queue size, counters. |
| `GET /api/symbols`, `/api/sources`, `/api/settings`, `/api/system` | Metadata, source state, configuration, disk/DB/WAL sizes. |
| `GET /api/quality` | Per-symbol expected vs. stored trades, missing count, raw event counts, open gaps. |
| `GET /api/gaps?status=open` | Detected gaps and repair status. |
| `GET /api/trades?symbol=` | Latest stored trades. |
| `GET /api/frames?symbol=&interval_ms=`, `/api/frames/summary` | Recent frames and per-series statistics. |
| `GET /api/candles?symbol=&tf=&limit=&before=` | OHLCV candles (`tf`: `100ms 250ms 500ms 1s ... 1d`). |
| `GET /api/replay/range`, `/api/replay/frames` | Range metadata and frame paging (`from_ms` or `after_id`). |
| `GET /api/indicators?symbol=&name=&period=` | `sma`, `ema`, `rsi`, `bollinger`. |
| `GET /api/history/export?symbol=&tf=&format=csv|json` | Download candles. |
| `GET/POST/PUT/DELETE /api/drawings` | Drawing CRUD. |
| `GET /api/drawings-export`, `/api/tools/schema` | Drawing export and tool structure. |
| `GET /api/sessions`, `/api/connection-log` | Recording history and connection events. |
| `POST /api/wal/replay` | Re-apply WAL files to the database. |
| `WS /ws/live` | Pushes `{"type":"tick"}` and `{"type":"frame"}` messages. |

## Database schema

SQLite (WAL journal mode). Times are stored as Unix milliseconds.

| Table | Purpose |
|---|---|
| `raw_events` | Every message exactly as received (`payload`), with a hash for de-duplication. |
| `trades` | Parsed Binance trades, primary key `(symbol, trade_id)`; `backfilled` marks repaired rows. |
| `frames` | `(symbol, interval_ms, frame_id)` -> OHLC, volume, ticks, bid, ask. |
| `gaps` | Missing trade-ID ranges and their status (`open`/`filled`). |
| `connection_log` | Connect/disconnect events per source. |
| `sessions` | One row per app run (start, end, symbols, frame intervals). |
| `drawings` | Chart drawings with points (JSON) and style. |

## Testing

```bash
cd backend && python -m pytest -q tests      # or RUN-TESTS.bat on Windows
```

The 15 unit tests cover frame OHLC and numbering, late-tick accounting, event frames, gap classification, a dropped-message pipeline scenario, indicators, Fibonacci/line position math.

The built-in demo feed provides an end-to-end check: with `START-DEMO.bat` the **Overview** page should show `missing = 0` and the **Recording Sessions** page should list gaps that move from `open` to `filled`.

## Project layout

```
backend/
  app/
    main.py        FastAPI app, lifespan, serves the UI
    api.py         REST + WebSocket endpoints
    recorder.py    Binance ingestion, queue, WAL, DB writer, gap backfill
    oanda.py       OANDA streaming source
    frames.py      Frame engine
    gaps.py        Sequence gap classification
    indicators.py  SMA / EMA / RSI / Bollinger
    tools.py       Drawing tool schema and derived positions
    db.py          Small async SQLite wrapper
    schema.sql     Database schema
    mock_feed.py   Offline Binance look-alike (WebSocket + REST)
  tests/
frontend/          React + TypeScript + Vite + Tailwind (built output in dist/)
docs/STRUCTURE.md  Architecture notes (Persian)
*.bat              Windows launchers
data/              Database and WAL (git-ignored)
```

Stack: Python 3 · FastAPI · SQLite · websockets/httpx · React 18 · TypeScript · Vite · Tailwind · TradingView Lightweight Charts.

## Known limitations

- Ingestion is written in Python. For very high tick rates a Rust ingester would be faster; the recorder is isolated so it can be replaced.
- SQLite is ideal for one machine and one writer; for multi-user or long-term large-scale storage use a server database such as TimescaleDB.
- Prices are stored as 64-bit floats.
- Forex: no volume, no trade IDs, no automatic backfill.
- No authentication; run it on localhost or behind your own access control.
- Binance may be blocked in some countries; use the alternative endpoints or the demo feed.
- The chart cannot show sub-second candles (its time axis has 1 s resolution); use Replay or the historical API for 100/250/500 ms frames.

## Roadmap

- Rust ingestion service.
- Automatic frame rebuild from stored trades (to include late ticks and partial frames).
- Forex historical backfill from OANDA candles.
- Order-book depth recording.
- Authentication and multi-user mode.

## License

Add a license of your choice (for example MIT) before publishing.
