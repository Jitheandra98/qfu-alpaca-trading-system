# ◈ QUANTUM FLOW ULTIMATE v16.1 — Alpaca Edition

> **Status:** paper-trading only. API keys are read from the `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` environment variables; none are stored in this repository. Trained model files (`models/*.pkl`) and the trade database are not included — run the training step to create them. No trading edge has been validated.

Full AI-powered trading system built on QFU v16.1, integrated with **Alpaca Markets** for real market data and paper trading execution.

## What you get

- **Real-time crypto data** (BTC/USD, ETH/USD, SOL/USD...) — 24/7, no subscription
- **Stock data** (SPY, AAPL, TSLA...) — 15-min delayed on free tier
- **Paper trading execution** — $200k virtual account, real market mechanics
- **Auto-trade mode** — auto-executes A+ signals with bracket orders (TP+SL)
- **ML pattern recognition** — learns which setups win, trained on real Alpaca data
- **Live dashboard** — account balance, positions, signals, charts, ML predictions

## Quick Start

```bash
cd qfu_system

# 1. TEST — verifies everything before launch
python test_system.py

# 2. LAUNCH
python run.py

# 3. Open browser to http://localhost:8000
```

The test script will install dependencies automatically if they're missing.

## Your Alpaca Keys Are Pre-Configured

Your paper trading keys are already set in `config.py`. The system defaults to:
- **Paper trading ON** (no real money risk)
- **BTC/USD on 5-minute** (free real-time crypto)
- **Auto-trade OFF** (manual approval by default)

Change any of these from the dashboard Config tab.

## Features

### Live Account Display
Dashboard shows:
- Paper buying power ($200k default)
- Open positions with live P&L
- One-click position close

### Manual Trading
Trade tab lets you place orders by hand:
- Symbol + quantity
- BUY/SELL buttons
- Automatic bracket orders (TP/SL) based on ATR

### Auto-Trade Mode
Flip the toggle and the system auto-executes every HP (★) signal:
- Position sized to 1% account risk
- Bracket order with smart liquidity TP + ATR SL
- Alerts on every order

### ML Pattern Recognition
- 40+ features extracted per bar
- GBM + Random Forest ensemble
- Pattern history matching (cosine similarity)
- Retrain on-demand from Config tab

## File Structure

```
qfu_system/
├── run.py              ← python run.py to start
├── test_system.py      ← python test_system.py to verify
├── config.py           ← Alpaca keys + QFU params
├── qfu_engine.py       ← Complete Pine Script v16.1 port
├── alpaca_feed.py      ← Alpaca data + execution
├── ml_patterns.py      ← ML pattern recognition
├── database.py         ← SQLite logging
├── server.py           ← FastAPI backend
├── requirements.txt    ← Python deps
├── frontend/
│   └── index.html      ← Live dashboard
└── data/ models/ logs/
```

## API Endpoints

| Endpoint | Description |
|---|---|
| `GET /api/state` | Full system state |
| `GET /api/signals` | Signal history |
| `GET /api/candles` | OHLCV data |
| `GET /api/account` | Alpaca account info |
| `GET /api/positions` | Open positions |
| `POST /api/order` | Place manual order |
| `POST /api/close/{symbol}` | Close position |
| `POST /api/config` | Update config |
| `POST /api/ml/retrain` | Retrain ML |
| `GET /api/health` | Health check |
| `WS /ws` | Real-time updates |
| `GET /docs` | Interactive API docs |

## Security

⚠️ **Important**: Your API keys are in `config.py` as defaults. If you share this folder or push to git, either:
1. Remove the keys from `config.py`
2. Set them via environment variables:
   ```bash
   export ALPACA_API_KEY="..."
   export ALPACA_SECRET_KEY="..."
   ```

**Paper trading cannot lose real money**, but keys can be rotated anytime at alpaca.markets → Paper Trading → API Keys.

## Supported Symbols

### Crypto (real-time, free, 24/7)
`BTC/USD`, `ETH/USD`, `SOL/USD`, `DOGE/USD`, `AVAX/USD`, `LTC/USD`, `MATIC/USD`, and more

### Stocks (15-min delayed on free tier)
`SPY`, `QQQ`, `AAPL`, `TSLA`, `NVDA`, `MSFT`, `GOOGL`, `AMZN`, and 8000+ others

## Going Live (Real Money)

When you're ready to trade with real funds:
1. Open a live account at alpaca.markets
2. Get live API keys (separate from paper keys)
3. In `config.py`: set `alpaca_paper: bool = False`
4. Replace paper keys with live keys
5. Start with tiny size and `auto_trade: False`

**Paper trading first. Always.**


## Trade journal on PostgreSQL

`database.py` uses SQLAlchemy Core, so the same code runs on **PostgreSQL** in production and SQLite locally:

```bash
export DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/qfu    # unset → sqlite:///data/qfu_trades.db
pytest -q tests                                                        # SQLite; add TEST_DATABASE_URL for PostgreSQL
```
GitHub Actions starts a real PostgreSQL 16 server and runs the journal tests against both databases, and fails the
build if anything that looks like an Alpaca key is committed (keys load only from environment variables).

## About

Built by Jitheandra Subramaniam with AI coding agents, directed and reviewed by me. Part of my portfolio: [github.com/Jitheandra98](https://github.com/Jitheandra98).

© 2026 Jitheandra Subramaniam. All rights reserved. This code is shared for viewing; no license to copy, modify or redistribute it is granted.
