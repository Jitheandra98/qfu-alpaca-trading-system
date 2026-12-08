"""
QUANTUM FLOW ULTIMATE v16.1 — SYSTEM CONFIGURATION
All QFU parameters + system settings in one place.
"""
import os
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class InstrumentProfile:
    name: str
    displ_mult: float
    sweep_tol: float
    hp_thresh: int
    corr1: str
    corr2: str


PROFILES = {
    "GOLD":   InstrumentProfile("GOLD",    1.3, 0.10, 4, "DXY",   "TNX"),
    "NQ":     InstrumentProfile("NQ",      1.5, 0.08, 5, "ES",    "TNX"),
    "ES":     InstrumentProfile("ES",      1.2, 0.06, 4, "NQ",    "VIX"),
    "EURUSD": InstrumentProfile("EUR/USD", 1.4, 0.12, 4, "DXY",   "TNX"),
    "GBPUSD": InstrumentProfile("GBP/USD", 1.4, 0.12, 4, "DXY",   "TNX"),
    "USDJPY": InstrumentProfile("USD/JPY", 1.4, 0.12, 4, "EURUSD","TNX"),
    "BTC":    InstrumentProfile("BTC",     1.3, 0.10, 4, "ETH",   "TOTAL"),
    "ETH":    InstrumentProfile("ETH",     1.3, 0.10, 4, "BTC",   "TOTAL"),
    "STOCK":  InstrumentProfile("STOCK",   1.2, 0.06, 4, "SPY",   "VIX"),
}


@dataclass
class QFUConfig:
    """Mirrors every input from QFU v16.1 Pine Script."""

    # v16.1 Zone Mastery Engine
    use_zone_entry: bool = True
    pending_bars: int = 0
    zrs_thresh: int = 4
    hard_bias_gate: bool = True
    move_exhaust: bool = True
    move_atr_limit: float = 5.0
    sweep_reject: bool = True
    dir_cooldown: bool = True
    bos_retest: bool = True
    zone_mem_bars: int = 3
    sess_delay: int = 3
    struct_expire: bool = True
    confluence_v2: bool = True
    smart_tp: bool = True
    loss_breaker: bool = True
    loss_streak_max: int = 3
    chop_hard_gate: bool = True

    # HTF Bias
    bias_mode: str = "Daily/4H"
    htf_weight: int = 40
    ltf_weight: int = 60
    bias_neutral_ok: bool = False

    # Structure
    int_len: int = 5
    swing_len: int = 50

    # Signals
    cooldown: int = 6
    sess_filter: bool = False
    shift_body_mult: float = 0.0
    hp_threshold: int = 0

    # FVG / Liquidity
    max_fvg: int = 5
    liq_pvt_len: int = 10
    liq_max_pools: int = 10

    # Adaptive RSI
    arsi_len: int = 249
    arsi_lb: int = 43
    arsi_os_margin: float = 0.1
    arsi_ob_margin: float = 0.1

    # Divergence / SMT
    div_pvt_len: int = 5
    div_max_bars: int = 80
    smt_len: int = 8

    # Premium/Discount
    ext_prem_pct: int = 95
    ext_disc_pct: int = 5

    # Sessions (UTC)
    tokyo_session: str = "0000-0900"
    london_session: str = "0800-1630"
    ny_session: str = "1300-2200"
    sb_london: str = "0800-0900"
    sb_ny_am: str = "1500-1600"
    sb_ny_pm: str = "1900-2000"

    # Risk Management
    max_daily_loss_pct: float = 2.0
    max_position_size: int = 3
    risk_per_trade_pct: float = 1.0


@dataclass
class SystemConfig:
    """Top-level system configuration."""

    # ═══════════════════════════════════════════
    # ALPACA API — Paper Trading Keys
    # ═══════════════════════════════════════════
    # Keys can be set here, OR via environment variables:
    #   export ALPACA_API_KEY="..."
    #   export ALPACA_SECRET_KEY="..."
    alpaca_api_key: str = os.environ.get("ALPACA_API_KEY", "")
    alpaca_secret_key: str = os.environ.get("ALPACA_SECRET_KEY", "")
    alpaca_paper: bool = True  # True = paper trading (safe), False = live money

    # Data
    # Default to BTC/USD — crypto has free real-time data (no subscription needed)
    symbol: str = "BTC/USD"
    timeframe: str = "5m"
    asset_class: str = "crypto"  # crypto | stock

    # Execution
    auto_trade: bool = False  # Set to True to auto-execute HP signals
    paper_trading: bool = True
    paper_balance: float = 100000.0

    # ML
    ml_enabled: bool = True
    ml_retrain_hours: int = 24
    pattern_lookback: int = 500

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    # Database
    db_path: str = "data/qfu_trades.db"

    # QFU Engine
    qfu: QFUConfig = field(default_factory=QFUConfig)


def detect_profile(symbol: str) -> str:
    """Auto-detect instrument profile from symbol string."""
    sym = symbol.upper()
    if any(k in sym for k in ["XAU", "GOLD", "GC"]):
        return "GOLD"
    if any(k in sym for k in ["NQ", "MNQ"]):
        return "NQ"
    if any(k in sym for k in ["ES", "MES", "SPX"]):
        return "ES"
    if "BTC" in sym:
        return "BTC"
    if "ETH" in sym:
        return "ETH"
    if "EUR" in sym and "USD" in sym:
        return "EURUSD"
    if "GBP" in sym and "USD" in sym:
        return "GBPUSD"
    if "USD" in sym and "JPY" in sym:
        return "USDJPY"
    # Stock tickers
    return "STOCK"


def detect_asset_class(symbol: str) -> str:
    """Return 'crypto' or 'stock' based on symbol format."""
    if "/" in symbol or any(k in symbol.upper() for k in ["BTC", "ETH", "SOL", "DOGE", "LTC", "AVAX", "MATIC", "USDT"]):
        return "crypto"
    return "stock"
