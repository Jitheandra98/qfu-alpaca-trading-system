# QFU System — How It's Built
**Read this before the QSentia call. This is YOUR code, described the way an interviewer wants to hear it.**

2,588 lines of Python across 8 modules, plus an HTML dashboard.

---

## THE 30-SECOND VERSION

> "It's a full-stack systematic trading system. FastAPI backend, WebSocket-driven
> dashboard, an ICT/Smart-Money-Concepts signal engine, an ML layer that scores
> setup quality, SQLite persistence, and Alpaca integration for market data and
> paper execution. About 2,600 lines."

---

## THE MODULE MAP

| File | Lines | Job |
|---|---|---|
| `qfu_engine.py` | 1095 | The strategy. Structure detection, signal generation. |
| `server.py` | 381 | FastAPI app — REST endpoints + WebSocket broadcast. |
| `alpaca_feed.py` | 266 | Broker adapter. Market data in, orders out. |
| `test_system.py` | 239 | Preflight checks before launch. |
| `ml_patterns.py` | 216 | Feature engineering + ML classifiers. |
| `config.py` | 174 | Instrument profiles and tunable parameters. |
| `database.py` | 156 | SQLite persistence. |
| `run.py` | 61 | Launcher. |
| `frontend/index.html` | — | Single-page dashboard. |

---

## HOW DATA FLOWS (the whole system in one path)

```
Alpaca API
    |
    v
AlpacaFeed.get_bars()          -> pandas DataFrame of OHLCV bars
    |
    v
QFUEngine.process()            -> detects structure, emits Signal objects
    |
    v
PatternClassifier.predict()    -> scores each signal's quality with ML
    |
    v
Database.save()                -> persists signals and trades to SQLite
    |
    v
AlpacaExecutor.place_order()   -> bracket order (entry + TP + SL) if auto-trade on
    |
    v
WebSocket /ws broadcast        -> dashboard updates live
```

**Say this out loud in the interview.** Being able to trace one bar from the
broker all the way to the screen is what separates someone who built a system
from someone who watched one get built.

---

## LAYER BY LAYER (and why each exists)

### `config.py` — instrument profiles

Holds `InstrumentProfile` dataclasses and a `PROFILES` dict, with
`detect_profile()` and `detect_asset_class()` picking the right one per symbol.

**Why it's separate:** gold futures, crypto, and equities behave differently —
tick size, volatility, session hours. Without profiles, those differences get
hardcoded into the strategy and you can only ever trade one thing. With them,
adding an instrument is a config entry, not a code change.

**Interview line:** "Instrument-specific parameters are data, not code, so
adding a market doesn't mean touching the engine."

### `qfu_engine.py` — the strategy

The biggest module, and structured around dataclasses that each represent one
market-structure concept: `PivotPoint`, `OrderBlock`, `FVG`, `LiqPool`,
`BreakerBlock`, `RetestZone`, `Signal`, `EngineState`. Underneath are vectorised
NumPy indicator helpers — `_sma`, `_ema`, `_rsi`, `_atr`, `_adx`, `_pivot_high`,
`_pivot_low`.

**Why dataclasses:** each one is a named thing with fields, not a loose dict.
`OrderBlock(high=..., low=..., index=...)` can't silently lose a key the way
`{"high": ..., "low": ...}` can, and your editor knows the fields exist.

**Why NumPy arrays instead of Python loops:** indicators run over every bar on
every update. A Python loop over 10,000 bars is slow enough to be felt; a NumPy
operation runs in compiled code underneath. This is a real answer to "how do you
handle performance."

**Why `EngineState` is its own class:** the engine has to remember what it saw on
previous bars — open order blocks, unfilled gaps, current bias. Bundling that
into one state object rather than scattering globals is what makes it testable.

### `ml_patterns.py` — the learning layer

`FeatureEngine` extracts features from each setup; `PatternClassifier` wraps
`GradientBoostingClassifier` and `RandomForestClassifier`, with `StandardScaler`
for normalisation and `TimeSeriesSplit` for validation.

**The most important detail in this file: `TimeSeriesSplit`.** Normal
cross-validation shuffles data randomly. On time series that's lookahead bias —
you end up training on the future and testing on the past, and your model looks
brilliant right up until it loses money. `TimeSeriesSplit` only ever trains on
data that came before the test window.

**Say this in the interview.** It's the single sharpest signal that you
understand ML on financial data rather than just calling `.fit()`.

**Why two models:** they fail differently. Gradient boosting corrects its own
errors sequentially and fits tightly; random forest averages many independent
trees and is more stable. Agreement between them is more trustworthy than either
alone.

**Why the scaler is pickled alongside the models:** the exact same scaling used
at training must be applied at prediction. Save one without the other and every
prediction is quietly wrong.

### `database.py` — persistence

Plain `sqlite3`, no ORM. All SQL lives here.

**Why one module owns it:** the same rule from the layered service — when you
outgrow SQLite and move to PostgreSQL, this file changes and nothing else does.

**Why persistence matters at all:** without it, a restart loses every signal and
trade, and you can never analyse your own history. The database is what makes
the track record real.

### `alpaca_feed.py` — the broker adapter

`AlpacaFeed` pulls bars; `AlpacaExecutor` places orders. `parse_timeframe()`
translates your string format into Alpaca's `TimeFrame` objects.

**Why data and execution are separate classes:** reading is safe, ordering is
not. Keeping them apart means backtesting or paper analysis can use the feed
with no path to accidentally sending a live order.

**Why it's an adapter at all:** every Alpaca-specific detail is contained here.
Switching brokers means writing one new file with the same two classes. The
engine never learns which broker it's using.

**Bracket orders:** entry, take-profit, and stop-loss submitted as one unit, so
protection exists from the moment the fill happens. If you send the entry first
and the stop second, a crash between the two leaves an unprotected position.

### `server.py` — the API

FastAPI with an `asynccontextmanager` lifespan handler, CORS middleware, static
file mounting, Pydantic models (`ConfigUpdate`, `ManualOrder`), REST endpoints
under `/api/*`, and a WebSocket at `/ws`.

Endpoints: `/api/state`, `/api/signals`, `/api/candles`, `/api/performance`,
`/api/ml/predict`, `/api/ml/retrain`, `/api/config`, `/api/account`,
`/api/positions`, `/api/order`, `/api/close/{symbol}`, `/api/health`.

**Why WebSocket rather than polling:** the dashboard needs live updates. Polling
every second means constant requests that mostly return nothing new. A WebSocket
holds one connection open and pushes only when something changes.

**Why `/api/health` exists:** monitoring and load balancers need an unauthenticated
way to ask whether the service is alive. Every production service has one.

**Why the lifespan handler:** startup work (connecting to Alpaca, loading models,
opening the database) and shutdown work belong in one place, so what you open is
visibly closed.

**Why Pydantic on inputs:** `ManualOrder` validates an order before any of your
code runs. An order request with a negative quantity is rejected at the door.

---

## WHAT YOU'D FIX (have this ready — they will ask)

Being able to critique your own system is worth more than the system.

1. **Secrets are hardcoded.** `config.py` line 116-117 has Alpaca keys as
   inline defaults behind `os.environ.get()`. They should be environment-only,
   with the process refusing to start if they're missing.
2. **No walk-forward out-of-sample validation.** The known gap. `TimeSeriesSplit`
   helps inside training, but a true forward test on unseen data is the missing
   proof.
3. **No automated test suite.** `test_system.py` is a preflight check, not unit
   tests. The risk and sizing logic deserves real tests most.
4. **SQLite won't scale.** Fine for one user; PostgreSQL the moment there are
   several, or concurrent writes.
5. **Single-process.** No queue, so a slow broker call blocks the loop. A real
   deployment separates ingestion, decision, and execution.
6. **No idempotency on orders.** A retry after a network drop could double-fill.

---

## THE HONEST HEADLINE

> "I built this, ran a two-year backtest with commissions modeled, and found the
> returns were mostly long-gold beta rather than real two-sided edge. So I built
> an ablation harness to test each component in isolation. Most weren't
> contributing. I kept that result instead of tuning until it looked good."

That is the strongest thing you can say tomorrow. QSentia sells an evidence
layer. You are the candidate who applied one to himself.
