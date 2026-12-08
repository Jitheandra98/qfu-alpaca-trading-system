"""
QUANTUM FLOW ULTIMATE v16.1 — API SERVER
FastAPI backend + WebSocket + Alpaca integration.
"""
import asyncio
import json
import logging
import os
from typing import List, Optional
from contextlib import asynccontextmanager

import pandas as pd
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from config import QFUConfig, SystemConfig, PROFILES, detect_profile, detect_asset_class
from qfu_engine import QFUEngine, Signal
from ml_patterns import PatternClassifier
from database import Database
from alpaca_feed import AlpacaFeed, AlpacaExecutor

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ── Global state ──
engine: Optional[QFUEngine] = None
ml: Optional[PatternClassifier] = None
db: Optional[Database] = None
feed: Optional[AlpacaFeed] = None
executor: Optional[AlpacaExecutor] = None
cfg = SystemConfig()
data_buf: pd.DataFrame = pd.DataFrame()
ws_clients: List[WebSocket] = []
running = False


async def init_system():
    """Initialize engine, ML, DB, Alpaca feed/executor, and load historical data."""
    global engine, ml, db, feed, executor, data_buf, running

    # 1. Init engine
    profile_name = detect_profile(cfg.symbol)
    profile = PROFILES[profile_name]
    engine = QFUEngine(cfg.qfu, profile)
    ml = PatternClassifier()
    db = Database(cfg.db_path)

    # 2. Connect to Alpaca
    feed = AlpacaFeed(cfg.alpaca_api_key, cfg.alpaca_secret_key)
    executor = AlpacaExecutor(cfg.alpaca_api_key, cfg.alpaca_secret_key, paper=cfg.alpaca_paper)

    # 3. Load historical data
    logger.info(f"Loading {cfg.symbol} ({profile_name}) on {cfg.timeframe}...")
    df = feed.get_historical(cfg.symbol, cfg.timeframe, days=30)

    if not df.empty:
        data_buf = df
        sigs = engine.process_dataframe(df)
        logger.info(f"✓ Processed {len(df)} bars → {len(sigs)} signals")
        for s in sigs:
            db.log_signal(cfg.symbol, s.to_dict())
        if cfg.ml_enabled and len(df) > 200:
            try:
                result = ml.train(df)
                db.log_ml_training(result)
                logger.info(f"✓ ML: {result.get('status')} — CV {result.get('cv_accuracy', 0)}%")
            except Exception as e:
                logger.warning(f"ML training skipped: {e}")
    else:
        logger.warning(f"No data for {cfg.symbol} — check symbol format or internet")

    running = True


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_system()
    task = asyncio.create_task(feed_loop())
    yield
    global running
    running = False
    task.cancel()
    if db:
        db.close()


app = FastAPI(title="Quantum Flow Ultimate", version="16.1", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])


async def feed_loop():
    """Background task: poll Alpaca for new bars and push updates via WebSocket."""
    global data_buf
    while running:
        try:
            if feed is None:
                await asyncio.sleep(10)
                continue

            # Fetch last 2 days for incremental updates
            df_new = feed.get_historical(cfg.symbol, cfg.timeframe, days=2)
            if not df_new.empty:
                last_t = data_buf.index[-1] if not data_buf.empty else None
                fresh = df_new[df_new.index > last_t] if last_t is not None else df_new

                for ts, row in fresh.iterrows():
                    sig = engine.process_bar(
                        ts, row["open"], row["high"], row["low"],
                        row["close"], row.get("volume", 0)
                    )
                    if sig:
                        db.log_signal(cfg.symbol, sig.to_dict())
                        await broadcast({"type": "signal", "data": sig.to_dict()})
                        # Auto-execute HP signals if enabled
                        if cfg.auto_trade and sig.is_hp and executor and executor.connected:
                            await auto_execute(sig)

                if not fresh.empty:
                    data_buf = pd.concat([data_buf, fresh]).tail(2000)

                await broadcast({"type": "state", "data": get_full_state()})
        except Exception as e:
            logger.error(f"Feed loop error: {e}")

        tf_wait = {"1m": 60, "3m": 180, "5m": 300, "15m": 900, "1h": 3600}.get(cfg.timeframe, 300)
        await asyncio.sleep(tf_wait)


async def auto_execute(sig: Signal):
    """Auto-place bracket order for high-probability signals."""
    try:
        # Position sizing: 1% of buying power, minimum fractional
        acc = executor.get_account()
        if not acc.get("connected"):
            return
        bp = acc.get("buying_power", 0)
        risk_amt = bp * (cfg.qfu.risk_per_trade_pct / 100)
        risk_per_share = abs(sig.entry_price - sig.sl)
        if risk_per_share <= 0:
            return
        qty = round(risk_amt / risk_per_share, 6 if "/" in cfg.symbol else 0)
        if qty <= 0:
            qty = 0.001 if "/" in cfg.symbol else 1

        side = "buy" if sig.direction > 0 else "sell"
        result = executor.place_bracket_order(cfg.symbol, qty, side, sig.tp1, sig.sl)
        logger.info(f"Auto-exec {side} {qty} {cfg.symbol}: {result.get('status')}")
        await broadcast({"type": "execution", "data": result})
    except Exception as e:
        logger.error(f"Auto-exec error: {e}")


def get_full_state() -> dict:
    """Build complete state including engine + ML + account."""
    state = engine.get_state_snapshot() if engine else {}
    if ml and ml.is_trained and not data_buf.empty:
        try:
            state["ml_prediction"] = ml.predict(data_buf)
            state["pattern_history"] = ml.pattern_history(data_buf)
        except Exception as e:
            logger.warning(f"ML prediction error: {e}")
    if executor:
        state["account"] = executor.get_account()
        state["positions"] = executor.get_positions()
    state["symbol"] = cfg.symbol
    state["timeframe"] = cfg.timeframe
    state["auto_trade"] = cfg.auto_trade
    return state


async def broadcast(msg: dict):
    text = json.dumps(msg, default=str)
    dead = []
    for ws in ws_clients[:]:
        try:
            await ws.send_text(text)
        except Exception:
            dead.append(ws)
    for ws in dead:
        if ws in ws_clients:
            ws_clients.remove(ws)


# ═══════════════════════════════════════════
# REST API
# ═══════════════════════════════════════════

class ConfigUpdate(BaseModel):
    symbol: Optional[str] = None
    timeframe: Optional[str] = None
    auto_trade: Optional[bool] = None
    zrs_thresh: Optional[int] = None
    hp_threshold: Optional[int] = None
    confluence_v2: Optional[bool] = None
    smart_tp: Optional[bool] = None
    chop_hard_gate: Optional[bool] = None
    loss_streak_max: Optional[int] = None


class ManualOrder(BaseModel):
    symbol: str
    side: str  # "buy" or "sell"
    qty: float
    tp: Optional[float] = None
    sl: Optional[float] = None


@app.get("/api/state")
async def get_state():
    if not engine:
        raise HTTPException(503, "Not initialized")
    return get_full_state()


@app.get("/api/signals")
async def get_signals(limit: int = Query(50, ge=1, le=500), hp_only: bool = False):
    if not engine:
        raise HTTPException(503, "Not initialized")
    if hp_only:
        return [s.to_dict() for s in engine.signals if s.is_hp][-limit:]
    return [s.to_dict() for s in engine.signals[-limit:]]


@app.get("/api/candles")
async def get_candles(limit: int = Query(200, ge=10, le=2000)):
    if data_buf.empty:
        raise HTTPException(503, "No data")
    df = data_buf.tail(limit).reset_index()
    df.columns = [str(c).lower() for c in df.columns]
    ts_col = next((c for c in df.columns if c in ("timestamp", "date", "datetime", "index")), df.columns[0])
    records = []
    for _, r in df.iterrows():
        records.append({
            "time": str(r[ts_col]),
            "open": float(r["open"]),
            "high": float(r["high"]),
            "low": float(r["low"]),
            "close": float(r["close"]),
            "volume": float(r.get("volume", 0)),
        })
    return records


@app.get("/api/performance")
async def get_performance(days: int = Query(30, ge=1, le=365)):
    if not db:
        raise HTTPException(503, "DB not ready")
    return db.get_performance(days)


@app.get("/api/ml/predict")
async def ml_predict():
    if not ml or not ml.is_trained:
        raise HTTPException(503, "ML not trained")
    if data_buf.empty:
        raise HTTPException(503, "No data")
    return {"prediction": ml.predict(data_buf), "pattern_history": ml.pattern_history(data_buf)}


@app.post("/api/ml/retrain")
async def retrain():
    if not ml or data_buf.empty:
        raise HTTPException(503, "Not ready")
    result = ml.train(data_buf)
    if db:
        db.log_ml_training(result)
    return result


@app.post("/api/config")
async def update_config(update: ConfigUpdate):
    global cfg
    reload = False
    if update.symbol and update.symbol != cfg.symbol:
        cfg.symbol = update.symbol
        cfg.asset_class = detect_asset_class(update.symbol)
        reload = True
    if update.timeframe and update.timeframe != cfg.timeframe:
        cfg.timeframe = update.timeframe
        reload = True
    if update.auto_trade is not None:
        cfg.auto_trade = update.auto_trade
    for fld in ["zrs_thresh", "hp_threshold", "confluence_v2", "smart_tp",
                "chop_hard_gate", "loss_streak_max"]:
        v = getattr(update, fld, None)
        if v is not None:
            setattr(cfg.qfu, fld, v)
    if reload:
        await init_system()
    return {"status": "updated", "symbol": cfg.symbol, "timeframe": cfg.timeframe,
            "auto_trade": cfg.auto_trade, "reloaded": reload}


@app.get("/api/account")
async def get_account():
    if not executor:
        raise HTTPException(503, "Executor not ready")
    return executor.get_account()


@app.get("/api/positions")
async def get_positions():
    if not executor:
        raise HTTPException(503, "Executor not ready")
    return executor.get_positions()


@app.post("/api/order")
async def place_order(order: ManualOrder):
    if not executor or not executor.connected:
        raise HTTPException(503, "Broker not connected")
    tp = order.tp or 0
    sl = order.sl or 0
    if tp == 0 or sl == 0:
        # Use current price +/- ATR defaults
        if not data_buf.empty:
            last = data_buf.iloc[-1]
            price = float(last["close"])
            atr_est = float(last["high"] - last["low"])
            if order.side == "buy":
                tp = tp or price + atr_est * 2
                sl = sl or price - atr_est
            else:
                tp = tp or price - atr_est * 2
                sl = sl or price + atr_est
    return executor.place_bracket_order(order.symbol, order.qty, order.side, tp, sl)


@app.post("/api/close/{symbol:path}")
async def close_position(symbol: str):
    if not executor:
        raise HTTPException(503, "Executor not ready")
    return executor.close_position(symbol)


@app.get("/api/health")
async def health():
    return {
        "status": "running" if running else "stopped",
        "symbol": cfg.symbol,
        "timeframe": cfg.timeframe,
        "bars_loaded": len(data_buf),
        "total_signals": len(engine.signals) if engine else 0,
        "hp_signals": sum(1 for s in engine.signals if s.is_hp) if engine else 0,
        "ml_trained": ml.is_trained if ml else False,
        "broker_connected": executor.connected if executor else False,
        "auto_trade": cfg.auto_trade,
    }


# ═══════════════════════════════════════════
# WEBSOCKET
# ═══════════════════════════════════════════

@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    await websocket.accept()
    ws_clients.append(websocket)
    try:
        if engine:
            await websocket.send_text(json.dumps({
                "type": "state", "data": get_full_state()
            }, default=str))
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)
            if msg.get("type") == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        if websocket in ws_clients:
            ws_clients.remove(websocket)


# ═══════════════════════════════════════════
# SERVE FRONTEND
# ═══════════════════════════════════════════
if os.path.exists("frontend"):
    app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
