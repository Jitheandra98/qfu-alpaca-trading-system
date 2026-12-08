"""
QUANTUM FLOW ULTIMATE — ALPACA DATA FEED + EXECUTION
Real-time market data from Alpaca (free tier)
+ paper trading order execution.

Supports:
  - Crypto: BTC/USD, ETH/USD, SOL/USD, etc. (no subscription, real-time)
  - Stocks: AAPL, SPY, TSLA, etc. (15-min delayed on free tier)
"""
import logging
import pandas as pd
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, List

from alpaca.data.historical import CryptoHistoricalDataClient, StockHistoricalDataClient
from alpaca.data.requests import CryptoBarsRequest, StockBarsRequest
from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import (
    MarketOrderRequest, LimitOrderRequest, StopLossRequest, TakeProfitRequest
)
from alpaca.trading.enums import OrderSide, TimeInForce, OrderClass
from alpaca.common.exceptions import APIError

logger = logging.getLogger(__name__)


def parse_timeframe(tf: str) -> TimeFrame:
    """Convert '5m', '15m', '1h', '1d' to Alpaca TimeFrame objects."""
    tf = tf.lower().strip()
    if tf.endswith("m"):
        n = int(tf[:-1])
        return TimeFrame(n, TimeFrameUnit.Minute)
    if tf.endswith("h"):
        n = int(tf[:-1])
        return TimeFrame(n, TimeFrameUnit.Hour)
    if tf.endswith("d"):
        return TimeFrame(1, TimeFrameUnit.Day)
    # Default to 5 min
    return TimeFrame(5, TimeFrameUnit.Minute)


class AlpacaFeed:
    """
    Unified feed that auto-routes to crypto or stock client
    based on symbol format.
    """

    def __init__(self, api_key: str = None, secret_key: str = None):
        self.api_key = api_key
        self.secret_key = secret_key

        # Crypto client — NO auth needed, always free real-time
        self.crypto_client = CryptoHistoricalDataClient()

        # Stock client — auth required
        self.stock_client = None
        if api_key and secret_key:
            try:
                self.stock_client = StockHistoricalDataClient(api_key, secret_key)
            except Exception as e:
                logger.warning(f"Stock client init failed: {e}")

    def is_crypto(self, symbol: str) -> bool:
        return "/" in symbol or any(k in symbol.upper() for k in
            ["BTC", "ETH", "SOL", "DOGE", "LTC", "AVAX", "MATIC", "USDT"])

    def get_historical(self, symbol: str, timeframe: str, days: int = 30) -> pd.DataFrame:
        """Fetch historical OHLCV bars and return a clean DataFrame."""
        try:
            tf = parse_timeframe(timeframe)

            # Free tier: stocks are 15-min delayed, so cap 'end' at 15 min ago
            end = datetime.now(timezone.utc)
            if not self.is_crypto(symbol):
                end -= timedelta(minutes=16)

            start = end - timedelta(days=days)

            if self.is_crypto(symbol):
                # Normalize: BTCUSD -> BTC/USD
                if "/" not in symbol and len(symbol) >= 6:
                    symbol = f"{symbol[:-3]}/{symbol[-3:]}"
                req = CryptoBarsRequest(
                    symbol_or_symbols=symbol,
                    timeframe=tf,
                    start=start,
                    end=end,
                )
                bars = self.crypto_client.get_crypto_bars(req)
            else:
                if not self.stock_client:
                    logger.error("Stock data requires API keys")
                    return pd.DataFrame()
                req = StockBarsRequest(
                    symbol_or_symbols=symbol,
                    timeframe=tf,
                    start=start,
                    end=end,
                )
                bars = self.stock_client.get_stock_bars(req)

            df = bars.df
            if df.empty:
                logger.warning(f"No data returned for {symbol}")
                return pd.DataFrame()

            # Flatten multi-index (symbol, timestamp) -> timestamp only
            if isinstance(df.index, pd.MultiIndex):
                df = df.reset_index(level=0, drop=True)

            # Standardize column names
            df = df.rename(columns={
                "open": "open", "high": "high", "low": "low",
                "close": "close", "volume": "volume"
            })

            # Remove tz for engine compatibility
            if df.index.tz is not None:
                df.index = df.index.tz_convert("UTC").tz_localize(None)

            logger.info(f"Fetched {len(df)} bars for {symbol} ({timeframe})")
            return df[["open", "high", "low", "close", "volume"]]

        except APIError as e:
            logger.error(f"Alpaca API error: {e}")
            return pd.DataFrame()
        except Exception as e:
            logger.error(f"Feed error: {e}")
            return pd.DataFrame()

    def get_latest_bar(self, symbol: str, timeframe: str) -> Optional[dict]:
        """Get just the most recent bar."""
        df = self.get_historical(symbol, timeframe, days=1)
        if df.empty:
            return None
        last = df.iloc[-1]
        return {
            "timestamp": df.index[-1],
            "open": float(last["open"]),
            "high": float(last["high"]),
            "low": float(last["low"]),
            "close": float(last["close"]),
            "volume": float(last.get("volume", 0)),
        }


class AlpacaExecutor:
    """Paper trading order execution via Alpaca."""

    def __init__(self, api_key: str, secret_key: str, paper: bool = True):
        self.api_key = api_key
        self.secret_key = secret_key
        self.paper = paper
        self.client = None
        self.connected = False
        try:
            self.client = TradingClient(api_key, secret_key, paper=paper)
            acc = self.client.get_account()
            self.connected = True
            logger.info(f"✓ Alpaca connected — {'PAPER' if paper else 'LIVE'} — "
                        f"Buying power: ${acc.buying_power}")
        except Exception as e:
            logger.error(f"Alpaca trading connection failed: {e}")

    def get_account(self) -> dict:
        if not self.connected:
            return {"connected": False}
        try:
            a = self.client.get_account()
            return {
                "connected": True,
                "paper": self.paper,
                "buying_power": float(a.buying_power),
                "cash": float(a.cash),
                "equity": float(a.equity),
                "portfolio_value": float(a.portfolio_value),
                "status": str(a.status),
            }
        except Exception as e:
            return {"connected": False, "error": str(e)}

    def get_positions(self) -> List[dict]:
        if not self.connected:
            return []
        try:
            positions = self.client.get_all_positions()
            return [{
                "symbol": p.symbol,
                "qty": float(p.qty),
                "avg_price": float(p.avg_entry_price),
                "current_price": float(p.current_price or 0),
                "market_value": float(p.market_value or 0),
                "pnl": float(p.unrealized_pl or 0),
                "pnl_pct": float(p.unrealized_plpc or 0) * 100,
                "side": "long" if float(p.qty) > 0 else "short",
            } for p in positions]
        except Exception as e:
            logger.error(f"get_positions error: {e}")
            return []

    def place_bracket_order(self, symbol: str, qty: float, side: str,
                            tp_price: float, sl_price: float) -> dict:
        """
        Place a bracket order: market entry + TP + SL.
        Works for stocks. Crypto brackets handled differently.
        """
        if not self.connected:
            return {"status": "error", "message": "Not connected"}

        try:
            # Crypto: separate orders (Alpaca crypto doesn't support brackets natively)
            if "/" in symbol or any(k in symbol.upper() for k in ["BTC", "ETH", "SOL"]):
                return self._place_crypto_order(symbol, qty, side)

            # Stocks: use bracket order
            order_side = OrderSide.BUY if side.lower() in ("buy", "long") else OrderSide.SELL
            req = MarketOrderRequest(
                symbol=symbol,
                qty=qty,
                side=order_side,
                time_in_force=TimeInForce.DAY,
                order_class=OrderClass.BRACKET,
                take_profit=TakeProfitRequest(limit_price=round(tp_price, 2)),
                stop_loss=StopLossRequest(stop_price=round(sl_price, 2)),
            )
            order = self.client.submit_order(req)
            logger.info(f"✓ Order placed: {side} {qty} {symbol} TP={tp_price} SL={sl_price}")
            return {
                "status": "submitted",
                "order_id": str(order.id),
                "symbol": symbol,
                "qty": qty,
                "side": side,
            }
        except Exception as e:
            logger.error(f"Order error: {e}")
            return {"status": "error", "message": str(e)}

    def _place_crypto_order(self, symbol: str, qty: float, side: str) -> dict:
        """Place crypto market order (no brackets — manage TP/SL manually)."""
        order_side = OrderSide.BUY if side.lower() in ("buy", "long") else OrderSide.SELL
        req = MarketOrderRequest(
            symbol=symbol,
            qty=qty,
            side=order_side,
            time_in_force=TimeInForce.GTC,
        )
        order = self.client.submit_order(req)
        return {
            "status": "submitted",
            "order_id": str(order.id),
            "symbol": symbol,
            "qty": qty,
            "side": side,
            "note": "Crypto order placed (TP/SL managed by system)",
        }

    def close_position(self, symbol: str) -> dict:
        if not self.connected:
            return {"status": "error", "message": "Not connected"}
        try:
            self.client.close_position(symbol)
            return {"status": "closed", "symbol": symbol}
        except Exception as e:
            return {"status": "error", "message": str(e)}
