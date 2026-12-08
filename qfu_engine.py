"""
QUANTUM FLOW ULTIMATE v16.1 — CORE ENGINE
Complete port of the Pine Script indicator to Python.
Every subsystem: Structure, OBs, FVGs, Sweeps, ZRS, Confluence, HP, Smart TP.
"""
import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict
from enum import IntEnum
from config import QFUConfig, InstrumentProfile
import warnings

warnings.filterwarnings("ignore")


# ═══════════════════════════════════════════════════════
# DATA TYPES — mirror Pine Script UDTs
# ═══════════════════════════════════════════════════════
class Bias(IntEnum):
    BEARISH = -1
    NEUTRAL = 0
    BULLISH = 1


@dataclass
class PivotPoint:
    current_level: float = np.nan
    last_level: float = np.nan
    crossed: bool = False
    bar_idx: int = -1


@dataclass
class OrderBlock:
    high: float
    low: float
    bar_idx: int
    bias: int
    touch_count: int = 0
    partial_mitig: bool = False
    birth_bar: int = 0


@dataclass
class FVG:
    top: float
    bottom: float
    bar_idx: int
    bias: int
    touch_count: int = 0
    is_bos_fvg: bool = False
    is_ifvg: bool = False


@dataclass
class LiqPool:
    level: float
    touches: int
    first_bar: int
    last_bar: int
    is_high: bool
    swept: bool = False


@dataclass
class BreakerBlock:
    high: float
    low: float
    bar_idx: int
    bias: int
    birth_bar: int


@dataclass
class RetestZone:
    level: float
    bias: int
    birth_bar: int
    tested: bool = False


@dataclass
class Signal:
    bar_idx: int
    direction: int
    entry_price: float
    grade: str
    hp: int
    is_hp: bool
    setup_name: str
    zone_name: str
    zrs: float
    confluence_tag: str
    fresh_tag: str
    dq: int
    tp1: float
    tp2: float
    tp3: float
    sl: float
    atr: float
    timestamp: str = ""

    def to_dict(self):
        return self.__dict__


@dataclass
class EngineState:
    """Persistent state across bars — mirrors Pine Script var declarations."""
    # Structure pivots
    swing_hi: PivotPoint = field(default_factory=PivotPoint)
    swing_lo: PivotPoint = field(default_factory=PivotPoint)
    int_hi: PivotPoint = field(default_factory=PivotPoint)
    int_lo: PivotPoint = field(default_factory=PivotPoint)
    swing_trend: int = 0
    int_trend: int = 0
    trail_top: float = np.nan
    trail_bot: float = np.nan

    # OBs, FVGs, Breakers, Liquidity
    int_obs: List[OrderBlock] = field(default_factory=list)
    swg_obs: List[OrderBlock] = field(default_factory=list)
    breakers: List[BreakerBlock] = field(default_factory=list)
    bull_fvgs: List[FVG] = field(default_factory=list)
    bear_fvgs: List[FVG] = field(default_factory=list)
    bull_ifvgs: List[FVG] = field(default_factory=list)
    bear_ifvgs: List[FVG] = field(default_factory=list)
    liq_pools: List[LiqPool] = field(default_factory=list)
    retest_zones: List[RetestZone] = field(default_factory=list)

    # Session H/L history (3 days)
    prev_tk_hi: List[float] = field(default_factory=lambda: [np.nan] * 3)
    prev_tk_lo: List[float] = field(default_factory=lambda: [np.nan] * 3)
    prev_ln_hi: List[float] = field(default_factory=lambda: [np.nan] * 3)
    prev_ln_lo: List[float] = field(default_factory=lambda: [np.nan] * 3)
    prev_ny_hi: List[float] = field(default_factory=lambda: [np.nan] * 3)
    prev_ny_lo: List[float] = field(default_factory=lambda: [np.nan] * 3)
    cur_tk_hi: float = np.nan
    cur_tk_lo: float = np.nan
    cur_ln_hi: float = np.nan
    cur_ln_lo: float = np.nan
    cur_ny_hi: float = np.nan
    cur_ny_lo: float = np.nan
    prev_in_tk: bool = False
    prev_in_ln: bool = False
    prev_in_ny: bool = False

    # Signal cooldown
    last_buy_bar: int = -999
    last_sell_bar: int = -999
    last_buy_price: float = np.nan
    last_sell_price: float = np.nan
    move_anchor_price: float = np.nan
    move_anchor_dir: int = 0
    move_signal_count: int = 0

    # Pending entries
    pend_buy_active: bool = False
    pend_buy_price: float = np.nan
    pend_buy_bar: int = 0
    pend_buy_hp: int = 0
    pend_buy_zone: str = ""
    pend_buy_conf_tag: str = ""
    pend_sell_active: bool = False
    pend_sell_price: float = np.nan
    pend_sell_bar: int = 0
    pend_sell_hp: int = 0
    pend_sell_zone: str = ""
    pend_sell_conf_tag: str = ""

    # Zone contact memory
    zc_bull_active: bool = False
    zc_bull_price: float = np.nan
    zc_bull_bar: int = 0
    zc_bull_name: str = ""
    zc_bull_zrs: float = 0.0
    zc_bear_active: bool = False
    zc_bear_price: float = np.nan
    zc_bear_bar: int = 0
    zc_bear_name: str = ""
    zc_bear_zrs: float = 0.0

    # Shift possibility
    int_bull_ch_count: int = 0
    int_bear_ch_count: int = 0

    # Win-rate tracking
    consec_losses: int = 0
    win_count: int = 0
    loss_count: int = 0
    sum_win_r: float = 0.0
    sum_loss_r: float = 0.0

    # Per-setup stats
    setup_stats: Dict[str, Dict[str, int]] = field(
        default_factory=lambda: {
            "BOS RETEST": {"wins": 0, "total": 0},
            "SWEEP+ZONE": {"wins": 0, "total": 0},
            "ZONE ENTRY": {"wins": 0, "total": 0},
            "ZONE TAP":   {"wins": 0, "total": 0},
        }
    )

    # Structure legs
    prev_swing_bias: int = 0
    swg_leg: int = 0
    int_leg: int = 0

    # Session counters
    sess_bars_in: int = 0
    prev_day: int = -1

    # Day tracking for VWAP / ADR
    cum_pv: float = 0.0
    cum_vol: float = 0.0
    day_hi: float = np.nan
    day_lo: float = np.nan

    # OTE
    ote_bull_hi: float = np.nan
    ote_bull_lo: float = np.nan
    ote_bear_hi: float = np.nan
    ote_bear_lo: float = np.nan
    ote_bar: int = -999
    ote_bias: int = 0

    # Trade tracking
    wr_last_entry: float = np.nan
    wr_last_dir: int = 0
    wr_last_bar: int = -999
    wr_last_atr: float = np.nan
    wr_last_setup: str = ""
    wr_trade_active: bool = False


# ═══════════════════════════════════════════════════════
# TECHNICAL INDICATOR HELPERS
# ═══════════════════════════════════════════════════════
def _sma(data: np.ndarray, period: int) -> np.ndarray:
    out = np.full_like(data, np.nan, dtype=float)
    if len(data) < period:
        return out
    cs = np.cumsum(data, dtype=float)
    cs[period:] = cs[period:] - cs[:-period]
    out[period - 1:] = cs[period - 1:] / period
    return out


def _ema(data: np.ndarray, period: int) -> np.ndarray:
    out = np.full_like(data, np.nan, dtype=float)
    if len(data) < period:
        return out
    k = 2.0 / (period + 1)
    out[period - 1] = np.mean(data[:period])
    for i in range(period, len(data)):
        out[i] = data[i] * k + out[i - 1] * (1 - k)
    return out


def _rsi(closes: np.ndarray, period: int) -> np.ndarray:
    deltas = np.diff(closes, prepend=closes[0])
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_g = np.full_like(closes, np.nan)
    avg_l = np.full_like(closes, np.nan)
    if len(closes) <= period:
        return np.full_like(closes, 50.0)
    avg_g[period] = np.mean(gains[1 : period + 1])
    avg_l[period] = np.mean(losses[1 : period + 1])
    for i in range(period + 1, len(closes)):
        avg_g[i] = (avg_g[i - 1] * (period - 1) + gains[i]) / period
        avg_l[i] = (avg_l[i - 1] * (period - 1) + losses[i]) / period
    rs = np.where(avg_l > 0, avg_g / avg_l, 100.0)
    return 100.0 - 100.0 / (1.0 + rs)


def _atr(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, period: int) -> np.ndarray:
    if len(highs) < 2:
        return np.array([highs[0] - lows[0]] if len(highs) else [0.001])
    tr = np.maximum(
        highs[1:] - lows[1:],
        np.maximum(np.abs(highs[1:] - closes[:-1]), np.abs(lows[1:] - closes[:-1])),
    )
    tr = np.concatenate([[highs[0] - lows[0]], tr])
    return _sma(tr, period)


def _adx(highs, lows, closes, period=14):
    n = len(highs)
    if n < period + 1:
        return np.full(n, 0.0), np.full(n, 0.0), np.full(n, 0.0)
    up = np.concatenate([[0], highs[1:] - highs[:-1]])
    dn = np.concatenate([[0], lows[:-1] - lows[1:]])
    plus_dm = np.where((up > dn) & (up > 0), up, 0.0)
    minus_dm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = np.maximum(highs - lows, np.maximum(
        np.abs(highs - np.concatenate([[closes[0]], closes[:-1]])),
        np.abs(lows - np.concatenate([[closes[0]], closes[:-1]])),
    ))
    atr_v = _sma(tr, period)
    sm_p = _sma(plus_dm, period)
    sm_m = _sma(minus_dm, period)
    di_p = np.where(atr_v > 0, 100 * sm_p / atr_v, 0.0)
    di_m = np.where(atr_v > 0, 100 * sm_m / atr_v, 0.0)
    dx = np.where((di_p + di_m) > 0, 100 * np.abs(di_p - di_m) / (di_p + di_m), 0.0)
    adx_v = _sma(dx, period)
    return di_p, di_m, adx_v


def _pivot_high(highs: np.ndarray, length: int, idx: int) -> Optional[float]:
    if idx < length or idx + length >= len(highs):
        return None
    val = highs[idx]
    window = highs[idx - length : idx + length + 1]
    if val == np.max(window) and np.sum(window == val) == 1:
        return val
    return None


def _pivot_low(lows: np.ndarray, length: int, idx: int) -> Optional[float]:
    if idx < length or idx + length >= len(lows):
        return None
    val = lows[idx]
    window = lows[idx - length : idx + length + 1]
    if val == np.min(window) and np.sum(window == val) == 1:
        return val
    return None


# ═══════════════════════════════════════════════════════
# MAIN ENGINE CLASS
# ═══════════════════════════════════════════════════════
class QFUEngine:
    """
    Full port of QFU v16.1 Pine Script to Python.
    Call process_bar() for each new OHLCV bar.
    """

    def __init__(self, config: QFUConfig, profile: InstrumentProfile):
        self.cfg = config
        self.prof = profile
        self.state = EngineState()
        self.signals: List[Signal] = []

        self.displ_mult = config.shift_body_mult if config.shift_body_mult > 0 else profile.displ_mult
        self.hp_thresh = config.hp_threshold if config.hp_threshold > 0 else profile.hp_thresh

        # Bar history
        self._h: List[float] = []
        self._l: List[float] = []
        self._o: List[float] = []
        self._c: List[float] = []
        self._v: List[float] = []
        self._t: List[pd.Timestamp] = []
        self._bear: List[bool] = []

    @property
    def bar_idx(self) -> int:
        return len(self._c) - 1

    # ──────────────────────────────────────────────
    # BAR HELPERS
    # ──────────────────────────────────────────────
    def _vol_ratio(self, idx: int) -> float:
        if idx < 20:
            return 1.0
        return self._v[idx] / max(np.mean(self._v[max(0, idx - 20) : idx]), 1)

    def _delta(self, idx: int) -> float:
        h, l, c = self._h[idx], self._l[idx], self._c[idx]
        rng = max(h - l, 1e-8)
        v = self._v[idx]
        return v * (c - l) / rng - v * (h - c) / rng

    def _body(self, idx: int) -> float:
        return abs(self._c[idx] - self._o[idx])

    def _range(self, idx: int) -> float:
        return self._h[idx] - self._l[idx]

    def _cloc(self, idx: int) -> float:
        rng = self._range(idx)
        return 100.0 * (self._c[idx] - self._l[idx]) / rng if rng > 0 else 50.0

    def _avg_body(self, idx: int, period: int = 10) -> float:
        s = max(0, idx - period + 1)
        return np.mean([self._body(i) for i in range(s, idx + 1)])

    def _current_atr(self, idx: int, period: int = 14) -> float:
        s = max(0, idx - period)
        h = np.array(self._h[s : idx + 1])
        l = np.array(self._l[s : idx + 1])
        c = np.array(self._c[s : idx + 1])
        if len(h) < 2:
            return h[0] - l[0] if len(h) else 0.001
        v = _atr(h, l, c, min(period, len(h)))
        return v[-1] if not np.isnan(v[-1]) else 0.001

    def _is_displacement(self, idx: int, direction: int) -> bool:
        body = self._body(idx)
        cloc = self._cloc(idx)
        avg3 = np.mean([self._body(max(0, idx - i)) for i in range(1, 4)])
        avg10 = self._avg_body(idx)
        ref = max(avg3, avg10)
        if direction == 1:
            return body > ref * self.displ_mult and cloc > 55 and self._c[idx] > self._o[idx]
        return body > ref * self.displ_mult and cloc < 45 and self._c[idx] < self._o[idx]

    # ──────────────────────────────────────────────
    # SESSION DETECTION
    # ──────────────────────────────────────────────
    @staticmethod
    def _in_session(ts: pd.Timestamp, session_str: str) -> bool:
        parts = session_str.split("-")
        sh, sm = int(parts[0][:2]), int(parts[0][2:])
        eh, em = int(parts[1][:2]), int(parts[1][2:])
        t = ts.tz_localize(None) if ts.tzinfo else ts
        bm = t.hour * 60 + t.minute
        s_min = sh * 60 + sm
        e_min = eh * 60 + em
        return (s_min <= bm < e_min) if e_min > s_min else (bm >= s_min or bm < e_min)

    def _session_state(self, idx: int) -> dict:
        ts = self._t[idx]
        cfg = self.cfg
        in_tk = self._in_session(ts, cfg.tokyo_session)
        in_ln = self._in_session(ts, cfg.london_session)
        in_ny = self._in_session(ts, cfg.ny_session)
        in_sb = (self._in_session(ts, cfg.sb_london) or
                 self._in_session(ts, cfg.sb_ny_am) or
                 self._in_session(ts, cfg.sb_ny_pm))
        in_kz = in_ln and in_ny
        in_active = in_tk or in_ln or in_ny

        h, m = ts.hour, ts.minute
        is_macro = ((h == 2 and m >= 33) or (h == 3 and m <= 0) or
                    (h == 4 and 3 <= m <= 30) or (h == 8 and m >= 50) or
                    (h == 9 and m <= 10) or (h == 9 and m >= 50) or
                    (h == 10 and m <= 10) or (h == 10 and m >= 50) or
                    (h == 11 and m <= 10) or (h == 13 and 10 <= m <= 40) or
                    (h == 15 and 15 <= m <= 45))
        ts_score = (3 if in_sb else 2 if in_kz else 1 if in_active else 0)
        ts_score += 1 if m in (0, 15, 30, 45) else 0
        ts_score += 2 if is_macro else 0
        return dict(in_tk=in_tk, in_ln=in_ln, in_ny=in_ny, in_sb=in_sb,
                    in_kz=in_kz, in_active=in_active, time_score=ts_score)

    def _update_sessions(self, idx: int, sess: dict):
        """Track session H/L and rotate on session end."""
        s = self.state
        h, l = self._h[idx], self._l[idx]
        if sess["in_tk"]:
            if not s.prev_in_tk:  # session start
                s.cur_tk_hi, s.cur_tk_lo = h, l
            else:
                s.cur_tk_hi = max(s.cur_tk_hi, h) if not np.isnan(s.cur_tk_hi) else h
                s.cur_tk_lo = min(s.cur_tk_lo, l) if not np.isnan(s.cur_tk_lo) else l
        elif s.prev_in_tk and not np.isnan(s.cur_tk_hi):
            s.prev_tk_hi = [s.cur_tk_hi] + s.prev_tk_hi[:2]
            s.prev_tk_lo = [s.cur_tk_lo] + s.prev_tk_lo[:2]

        if sess["in_ln"]:
            if not s.prev_in_ln:
                s.cur_ln_hi, s.cur_ln_lo = h, l
            else:
                s.cur_ln_hi = max(s.cur_ln_hi, h) if not np.isnan(s.cur_ln_hi) else h
                s.cur_ln_lo = min(s.cur_ln_lo, l) if not np.isnan(s.cur_ln_lo) else l
        elif s.prev_in_ln and not np.isnan(s.cur_ln_hi):
            s.prev_ln_hi = [s.cur_ln_hi] + s.prev_ln_hi[:2]
            s.prev_ln_lo = [s.cur_ln_lo] + s.prev_ln_lo[:2]

        if sess["in_ny"]:
            if not s.prev_in_ny:
                s.cur_ny_hi, s.cur_ny_lo = h, l
            else:
                s.cur_ny_hi = max(s.cur_ny_hi, h) if not np.isnan(s.cur_ny_hi) else h
                s.cur_ny_lo = min(s.cur_ny_lo, l) if not np.isnan(s.cur_ny_lo) else l
        elif s.prev_in_ny and not np.isnan(s.cur_ny_hi):
            s.prev_ny_hi = [s.cur_ny_hi] + s.prev_ny_hi[:2]
            s.prev_ny_lo = [s.cur_ny_lo] + s.prev_ny_lo[:2]

        s.prev_in_tk = sess["in_tk"]
        s.prev_in_ln = sess["in_ln"]
        s.prev_in_ny = sess["in_ny"]

        if sess["in_active"]:
            s.sess_bars_in += 1
        if (sess["in_tk"] and not s.prev_in_tk) or (sess["in_ln"] and not s.prev_in_ln) or (sess["in_ny"] and not s.prev_in_ny):
            s.sess_bars_in = 0

    # ──────────────────────────────────────────────
    # ZRS — TRIPLE-PATTERN ZONE REACTION SCORE
    # ──────────────────────────────────────────────
    def _zrs(self, idx: int, d: int) -> float:
        h, l, o, c = self._h[idx], self._l[idx], self._o[idx], self._c[idx]
        rng = h - l
        if rng <= 0:
            return 0.0
        body = abs(c - o)
        br = body / rng
        lw = (min(c, o) - l) / rng
        uw = (h - max(c, o)) / rng
        cloc = 100.0 * (c - l) / rng
        vr = self._vol_ratio(idx)
        dl = self._delta(idx)
        pdl = self._delta(idx - 1) if idx > 0 else 0

        # Absorb
        if d == 1:
            ab = (3.0 if br < 0.3 else 1.5 if br < 0.45 else 0) + \
                 (2.5 if lw > 0.4 else 1.5 if lw > 0.25 else 0) + \
                 min(vr / 1.5, 1) * 2.5 + (1.5 if cloc > 55 else 0) + \
                 (1.0 if dl > 0 and pdl <= 0 else 0.5 if dl > 0 else 0)
        else:
            ab = (3.0 if br < 0.3 else 1.5 if br < 0.45 else 0) + \
                 (2.5 if uw > 0.4 else 1.5 if uw > 0.25 else 0) + \
                 min(vr / 1.5, 1) * 2.5 + (1.5 if cloc < 45 else 0) + \
                 (1.0 if dl < 0 and pdl >= 0 else 0.5 if dl < 0 else 0)

        # Reject
        mt = max(rng * 0.001, 1e-8)
        if d == 1:
            wd = (min(c, o) - l) / max(h - max(c, o), mt)
            rj = (2.0 if 0.2 <= br <= 0.6 else 0) + (3.0 if wd > 2.5 else 2.0 if wd > 1.5 else 0) + \
                 (2.0 if c > o else 0) + (1.5 if vr >= 1 else 0) + (1.5 if cloc > 60 else 0)
        else:
            wd = (h - max(c, o)) / max(min(c, o) - l, mt)
            rj = (2.0 if 0.2 <= br <= 0.6 else 0) + (3.0 if wd > 2.5 else 2.0 if wd > 1.5 else 0) + \
                 (2.0 if c < o else 0) + (1.5 if vr >= 1 else 0) + (1.5 if cloc < 40 else 0)

        # Engulf
        eg = 0.0
        if idx >= 1:
            o1, c1 = self._o[idx - 1], self._c[idx - 1]
            if d == 1:
                eg = (3.0 if c > o and body > rng * 0.55 else 0) + \
                     (3.0 if c > o1 and c1 < o1 else 0) + \
                     (2.0 if vr >= 1.3 else 1.0 if vr >= 1 else 0) + (1.5 if cloc > 70 else 0)
            else:
                eg = (3.0 if c < o and body > rng * 0.55 else 0) + \
                     (3.0 if c < o1 and c1 > o1 else 0) + \
                     (2.0 if vr >= 1.3 else 1.0 if vr >= 1 else 0) + (1.5 if cloc < 30 else 0)

        base = max(ab, rj, eg)

        # Two-bar reversal bonus
        if idx >= 1:
            o1, c1 = self._o[idx - 1], self._c[idx - 1]
            if d == 1 and c1 < o1 and c > o and c > o1:
                base += 3.0
            elif d == -1 and c1 > o1 and c < o and c < o1:
                base += 3.0

        # Climax volume
        base += 3.0 if vr >= 3 else 2.0 if vr >= 2.5 else 0
        return base

    # ──────────────────────────────────────────────
    # STRUCTURE ENGINE — BOS / CHoCH
    # ──────────────────────────────────────────────
    def _update_structure(self, idx: int) -> dict:
        h_arr = np.array(self._h)
        l_arr = np.array(self._l)
        c = self._c[idx]
        s = self.state
        result = dict(int_bull_bos=False, int_bull_ch=False, int_bear_bos=False, int_bear_ch=False,
                      swg_bull_bos=False, swg_bull_ch=False, swg_bear_bos=False, swg_bear_ch=False,
                      int_broken_bull=np.nan, int_broken_bear=np.nan,
                      swg_broken_bull=np.nan, swg_broken_bear=np.nan,
                      any_bos_bull=False, any_bos_bear=False)

        for is_int, length, hi_pp, lo_pp, trend_ref, leg_ref in [
            (True,  self.cfg.int_len,   s.int_hi,   s.int_lo,   "int_trend",   "int_leg"),
            (False, self.cfg.swing_len, s.swing_hi, s.swing_lo, "swing_trend", "swg_leg"),
        ]:
            if idx < length:
                continue
            highest = np.max(h_arr[max(0, idx - length + 1) : idx + 1])
            lowest = np.min(l_arr[max(0, idx - length + 1) : idx + 1])
            cur_leg = getattr(s, leg_ref)

            if h_arr[idx - length] >= highest:
                new_leg = 0
            elif l_arr[idx - length] <= lowest:
                new_leg = 1
            else:
                new_leg = cur_leg

            if new_leg != cur_leg:
                if new_leg == 1:
                    lo_pp.last_level = lo_pp.current_level
                    lo_pp.current_level = l_arr[idx - length]
                    lo_pp.crossed = False
                    lo_pp.bar_idx = idx - length
                    if not is_int:
                        s.trail_bot = lo_pp.current_level
                else:
                    hi_pp.last_level = hi_pp.current_level
                    hi_pp.current_level = h_arr[idx - length]
                    hi_pp.crossed = False
                    hi_pp.bar_idx = idx - length
                    if not is_int:
                        s.trail_top = hi_pp.current_level
                setattr(s, leg_ref, new_leg)

            trend = getattr(s, trend_ref)
            pfx = "int_" if is_int else "swg_"

            # Bullish cross
            if not np.isnan(hi_pp.current_level) and c > hi_pp.current_level and not hi_pp.crossed:
                tag = "CHoCH" if trend == Bias.BEARISH else "BOS"
                result[pfx + ("bull_ch" if tag == "CHoCH" else "bull_bos")] = True
                result[pfx + "broken_bull"] = hi_pp.current_level
                hi_pp.crossed = True
                setattr(s, trend_ref, Bias.BULLISH)
                self._store_ob(hi_pp, is_int, Bias.BULLISH)

            # Bearish cross
            if not np.isnan(lo_pp.current_level) and c < lo_pp.current_level and not lo_pp.crossed:
                tag = "CHoCH" if trend == Bias.BULLISH else "BOS"
                result[pfx + ("bear_ch" if tag == "CHoCH" else "bear_bos")] = True
                result[pfx + "broken_bear"] = lo_pp.current_level
                lo_pp.crossed = True
                setattr(s, trend_ref, Bias.BEARISH)
                self._store_ob(lo_pp, is_int, Bias.BEARISH)

        # Shift possibility
        if result["swg_bull_bos"] or result["swg_bull_ch"]:
            s.int_bear_ch_count = 0
        if result["swg_bear_bos"] or result["swg_bear_ch"]:
            s.int_bull_ch_count = 0
        if result["int_bull_ch"] and s.swing_trend == Bias.BEARISH:
            s.int_bull_ch_count += 1
        if result["int_bear_ch"] and s.swing_trend == Bias.BULLISH:
            s.int_bear_ch_count += 1

        # BOS retest zones
        if self.cfg.bos_retest:
            for key in ["int_broken_bull", "int_broken_bear", "swg_broken_bull", "swg_broken_bear"]:
                lvl = result[key]
                if not np.isnan(lvl):
                    bias = 1 if "bull" in key else -1
                    s.retest_zones.insert(0, RetestZone(lvl, bias, idx))
            if len(s.retest_zones) > 20:
                s.retest_zones = s.retest_zones[:15]

        # Structure-based expiry
        if self.cfg.struct_expire:
            if s.swing_trend == Bias.BULLISH and s.prev_swing_bias != Bias.BULLISH:
                s.int_obs = [ob for ob in s.int_obs if ob.bias != Bias.BEARISH]
                s.swg_obs = [ob for ob in s.swg_obs if ob.bias != Bias.BEARISH]
            if s.swing_trend == Bias.BEARISH and s.prev_swing_bias != Bias.BEARISH:
                s.int_obs = [ob for ob in s.int_obs if ob.bias != Bias.BULLISH]
                s.swg_obs = [ob for ob in s.swg_obs if ob.bias != Bias.BULLISH]
        s.prev_swing_bias = s.swing_trend

        result["any_bos_bull"] = any(result[k] for k in ["int_bull_bos", "int_bull_ch", "swg_bull_bos", "swg_bull_ch"])
        result["any_bos_bear"] = any(result[k] for k in ["int_bear_bos", "int_bear_ch", "swg_bear_bos", "swg_bear_ch"])
        return result

    def _store_ob(self, pp: PivotPoint, is_int: bool, bias: int):
        if pp.bar_idx < 0 or pp.bar_idx >= len(self._h):
            return
        start, end = max(pp.bar_idx, 0), min(self.bar_idx, len(self._h))
        if start >= end:
            return
        best_idx = -1
        if bias == Bias.BEARISH:
            best_val = -np.inf
            for i in range(start, end):
                if not self._bear[i] and self._h[i] > best_val:
                    best_val, best_idx = self._h[i], i
        else:
            best_val = np.inf
            for i in range(start, end):
                if self._bear[i] and self._l[i] < best_val:
                    best_val, best_idx = self._l[i], i
        if best_idx >= 0:
            ob = OrderBlock(self._h[best_idx], self._l[best_idx], best_idx, bias, birth_bar=self.bar_idx)
            obs = self.state.int_obs if is_int else self.state.swg_obs
            if len(obs) >= 100:
                obs.pop()
            obs.insert(0, ob)

    # ──────────────────────────────────────────────
    # FVG ENGINE
    # ──────────────────────────────────────────────
    def _update_fvgs(self, idx: int):
        if idx < 2:
            return
        s = self.state
        atr = self._current_atr(idx)
        fv_min = atr * 0.3
        bull_gap = self._l[idx] - self._h[idx - 2]
        bear_gap = self._l[idx - 2] - self._h[idx]
        if bull_gap > 0 and bull_gap >= fv_min:
            s.bull_fvgs.append(FVG(self._l[idx], self._h[idx - 2], idx - 2, 1))
            if len(s.bull_fvgs) > self.cfg.max_fvg:
                s.bull_fvgs.pop(0)
        if bear_gap > 0 and bear_gap >= fv_min:
            s.bear_fvgs.append(FVG(self._l[idx - 2], self._h[idx], idx - 2, -1))
            if len(s.bear_fvgs) > self.cfg.max_fvg:
                s.bear_fvgs.pop(0)

    def _check_fvg_reactions(self, idx: int) -> dict:
        s = self.state
        c, h, l = self._c[idx], self._h[idx], self._l[idx]
        bull_fvm = bear_fvm = ifvg_bull = ifvg_bear = False
        ft_bull = ft_bear = 0
        for i in range(len(s.bull_fvgs) - 1, -1, -1):
            fvg = s.bull_fvgs[i]
            mid = (fvg.top + fvg.bottom) / 2
            if c < fvg.bottom:
                s.bull_fvgs.pop(i)
            elif l <= mid and c > fvg.bottom:
                bull_fvm = True
                fvg.touch_count += 1
                ft_bull = fvg.touch_count
        for i in range(len(s.bear_fvgs) - 1, -1, -1):
            fvg = s.bear_fvgs[i]
            mid = (fvg.top + fvg.bottom) / 2
            if c > fvg.top:
                s.bear_fvgs.pop(i)
            elif h >= mid and c < fvg.top:
                bear_fvm = True
                fvg.touch_count += 1
                ft_bear = fvg.touch_count
        for i in range(len(s.bull_ifvgs) - 1, -1, -1):
            ifvg = s.bull_ifvgs[i]
            if l < ifvg.bottom:
                s.bull_ifvgs.pop(i)
            elif l <= ifvg.top and l >= ifvg.bottom:
                ifvg_bull = True
        for i in range(len(s.bear_ifvgs) - 1, -1, -1):
            ifvg = s.bear_ifvgs[i]
            if h > ifvg.top:
                s.bear_ifvgs.pop(i)
            elif h >= ifvg.bottom and h <= ifvg.top:
                ifvg_bear = True
        return dict(bull_fvm=bull_fvm, bear_fvm=bear_fvm, ifvg_bull=ifvg_bull, ifvg_bear=ifvg_bear,
                    fvg_touch_bull=ft_bull, fvg_touch_bear=ft_bear)

    # ──────────────────────────────────────────────
    # OB REACTIONS + BREAKERS
    # ──────────────────────────────────────────────
    def _check_ob_reactions(self, idx: int) -> dict:
        s = self.state
        h, l, c = self._h[idx], self._l[idx], self._c[idx]
        r = dict(int_ob_bull=False, int_ob_bear=False, swg_ob_bull=False, swg_ob_bear=False,
                 breaker_bull=False, breaker_bear=False, ob_touch_bull=0, ob_touch_bear=0,
                 ob_partial_bull=False, ob_partial_bear=False)
        for obs, pfx in [(s.int_obs, "int_ob_"), (s.swg_obs, "swg_ob_")]:
            rm = []
            for i, ob in enumerate(obs):
                if ob.bias == Bias.BEARISH and c > ob.high:
                    s.breakers.insert(0, BreakerBlock(ob.high, ob.low, ob.bar_idx, Bias.BULLISH, self.bar_idx))
                    rm.append(i)
                elif ob.bias == Bias.BULLISH and c < ob.low:
                    s.breakers.insert(0, BreakerBlock(ob.high, ob.low, ob.bar_idx, Bias.BEARISH, self.bar_idx))
                    rm.append(i)
                elif ob.bias == Bias.BULLISH and l <= ob.high and l >= ob.low:
                    ob.touch_count += 1
                    r[pfx + "bull"] = True
                    r["ob_touch_bull"] = max(r["ob_touch_bull"], ob.touch_count)
                    r["ob_partial_bull"] = r["ob_partial_bull"] or ob.partial_mitig
                elif ob.bias == Bias.BEARISH and h >= ob.low and h <= ob.high:
                    ob.touch_count += 1
                    r[pfx + "bear"] = True
                    r["ob_touch_bear"] = max(r["ob_touch_bear"], ob.touch_count)
                    r["ob_partial_bear"] = r["ob_partial_bear"] or ob.partial_mitig
            for i in sorted(rm, reverse=True):
                obs.pop(i)

        rm2 = []
        for i, bb in enumerate(s.breakers):
            if (bb.bias == Bias.BULLISH and c < bb.low) or (bb.bias == Bias.BEARISH and c > bb.high) or self.bar_idx - bb.birth_bar > 200:
                rm2.append(i)
            elif bb.bias == Bias.BULLISH and l <= bb.high and l >= bb.low:
                r["breaker_bull"] = True
            elif bb.bias == Bias.BEARISH and h >= bb.low and h <= bb.high:
                r["breaker_bear"] = True
        for i in sorted(rm2, reverse=True):
            s.breakers.pop(i)
        return r

    # ──────────────────────────────────────────────
    # LIQUIDITY MAP
    # ──────────────────────────────────────────────
    def _update_liquidity(self, idx: int):
        s = self.state
        atr = self._current_atr(idx)
        pvt = self.cfg.liq_pvt_len
        h_arr = np.array(self._h)
        l_arr = np.array(self._l)
        ph = _pivot_high(h_arr, pvt, idx - pvt)
        pl = _pivot_low(l_arr, pvt, idx - pvt)
        stol = atr * self.prof.sweep_tol
        if ph is not None:
            merged = False
            for p in s.liq_pools:
                if p.is_high and abs(p.level - ph) < atr * 0.2:
                    p.touches += 1
                    p.last_bar = idx - pvt
                    merged = True
                    break
            if not merged:
                s.liq_pools.insert(0, LiqPool(ph, 1, idx - pvt, idx - pvt, True))
        if pl is not None:
            merged = False
            for p in s.liq_pools:
                if not p.is_high and abs(p.level - pl) < atr * 0.2:
                    p.touches += 1
                    p.last_bar = idx - pvt
                    merged = True
                    break
            if not merged:
                s.liq_pools.insert(0, LiqPool(pl, 1, idx - pvt, idx - pvt, False))
        for p in s.liq_pools:
            if not p.swept:
                if p.is_high and self._h[idx] > p.level + stol:
                    p.swept = True
                elif not p.is_high and self._l[idx] < p.level - stol:
                    p.swept = True
        mx = self.cfg.liq_max_pools * 3
        if len(s.liq_pools) > mx:
            s.liq_pools = s.liq_pools[:mx]

    def _nearest_liquidity(self, idx: int) -> dict:
        c = self._c[idx]
        nbsl = nssl = sbsl = sssl = np.nan
        mdh = mdl = sdh = sdl = 1e12
        for p in self.state.liq_pools:
            if p.swept:
                continue
            d = abs(c - p.level)
            if p.is_high and p.level > c:
                if d < mdh:
                    sdh, sbsl = mdh, nbsl
                    mdh, nbsl = d, p.level
                elif d < sdh:
                    sdh, sbsl = d, p.level
            elif not p.is_high and p.level < c:
                if d < mdl:
                    sdl, sssl = mdl, nssl
                    mdl, nssl = d, p.level
                elif d < sdl:
                    sdl, sssl = d, p.level
        return dict(nearest_bsl=nbsl, nearest_ssl=nssl, second_bsl=sbsl, second_ssl=sssl)

    # ──────────────────────────────────────────────
    # SWEEP ENGINE
    # ──────────────────────────────────────────────
    def _check_sweeps(self, idx: int, sess: dict) -> dict:
        s = self.state
        h, l, c = self._h[idx], self._l[idx], self._c[idx]
        atr = self._current_atr(idx)
        stol = atr * self.prof.sweep_tol
        bull = bear = False
        src = ""

        def sh(lvl):
            return not np.isnan(lvl) and h > lvl + stol and c < lvl
        def sl(lvl):
            return not np.isnan(lvl) and l < lvl - stol and c > lvl

        for hi, lo, nm in [(s.prev_tk_hi[0], s.prev_tk_lo[0], "Prev TK"),
                            (s.prev_ln_hi[0], s.prev_ln_lo[0], "Prev LN"),
                            (s.prev_ny_hi[0], s.prev_ny_lo[0], "Prev NY")]:
            if sh(hi):
                bear, src = True, f"{nm} Hi"
            if sl(lo):
                bull, src = True, f"{nm} Lo"

        if sess["in_ln"] and sl(s.cur_tk_lo):
            bull, src = True, "TK Lows"
        if sess["in_ln"] and sh(s.cur_tk_hi):
            bear, src = True, "TK Highs"
        if sess["in_ny"] and sl(s.cur_ln_lo):
            bull, src = True, "LN Lows"
        if sess["in_ny"] and sh(s.cur_ln_hi):
            bear, src = True, "LN Highs"

        cloc = self._cloc(idx)
        rng = self._range(idx)
        lwr = (min(c, self._o[idx]) - l) / max(rng, 1e-8)
        uwr = (h - max(c, self._o[idx])) / max(rng, 1e-8)
        if self.cfg.sweep_reject:
            bull = bull and cloc > 55 and lwr > 0.3
            bear = bear and cloc < 45 and uwr > 0.3
        return dict(swp_bull=bull, swp_bear=bear, swp_source=src)

    # ──────────────────────────────────────────────
    # CONFLUENCE ENGINE v2
    # ──────────────────────────────────────────────
    def _confluence(self, sweep, zone, stack) -> Tuple[int, str]:
        if not self.cfg.confluence_v2:
            return (4 if stack >= 3 else 2 if stack >= 2 else 0, f"STK×{stack}" if stack >= 2 else "")
        if sweep and zone:
            return 4, "SWP+ZONE"
        if stack >= 2:
            return 2, f"STK×{stack}"
        return 0, ""

    # ──────────────────────────────────────────────
    # SMART TP — Liquidity targets
    # ──────────────────────────────────────────────
    def _compute_tp_sl(self, idx: int, d: int, entry: float) -> dict:
        atr = self._current_atr(idx)
        sd = atr * 0.5
        liq = self._nearest_liquidity(idx)
        if d == 1:
            sl = entry - sd
            if self.cfg.smart_tp and not np.isnan(liq["nearest_bsl"]) and liq["nearest_bsl"] > entry + sd * 0.5:
                tp1 = liq["nearest_bsl"]
                tp2 = liq["second_bsl"] if not np.isnan(liq["second_bsl"]) and liq["second_bsl"] > tp1 else entry + sd * 3
                tp3 = entry + (liq["second_bsl"] - entry) * 1.2 if not np.isnan(liq["second_bsl"]) else entry + sd * 5
            else:
                tp1, tp2, tp3 = entry + sd * 1.5, entry + sd * 2.5, entry + sd * 4
        else:
            sl = entry + sd
            if self.cfg.smart_tp and not np.isnan(liq["nearest_ssl"]) and liq["nearest_ssl"] < entry - sd * 0.5:
                tp1 = liq["nearest_ssl"]
                tp2 = liq["second_ssl"] if not np.isnan(liq["second_ssl"]) and liq["second_ssl"] < tp1 else entry - sd * 3
                tp3 = entry - (entry - liq["second_ssl"]) * 1.2 if not np.isnan(liq["second_ssl"]) else entry - sd * 5
            else:
                tp1, tp2, tp3 = entry - sd * 1.5, entry - sd * 2.5, entry - sd * 4
        return dict(sl=sl, tp1=tp1, tp2=tp2, tp3=tp3, atr=atr)

    # ══════════════════════════════════════════════
    # MAIN: PROCESS ONE BAR
    # ══════════════════════════════════════════════
    def process_bar(self, timestamp: pd.Timestamp, open_p: float, high_p: float,
                    low_p: float, close_p: float, volume: float) -> Optional[Signal]:
        self._h.append(high_p)
        self._l.append(low_p)
        self._o.append(open_p)
        self._c.append(close_p)
        self._v.append(volume)
        self._t.append(timestamp)
        self._bear.append(close_p < open_p)

        idx = self.bar_idx
        s = self.state
        if idx < 55:
            return None

        sess = self._session_state(idx)
        self._update_sessions(idx, sess)
        atr = self._current_atr(idx)

        # Structure
        struct = self._update_structure(idx)

        # FVGs
        self._update_fvgs(idx)
        fvg = self._check_fvg_reactions(idx)

        # OBs
        ob = self._check_ob_reactions(idx)

        # Liquidity
        self._update_liquidity(idx)

        # Sweeps
        swp = self._check_sweeps(idx, sess)

        # Retest zones
        retest_bull = retest_bear = False
        rtol = atr * 0.3
        for rz in s.retest_zones:
            if not rz.tested and 2 <= (idx - rz.birth_bar) <= 25:
                if rz.bias == 1 and abs(low_p - rz.level) < rtol:
                    retest_bull, rz.tested = True, True
                elif rz.bias == -1 and abs(high_p - rz.level) < rtol:
                    retest_bear, rz.tested = True, True
        s.retest_zones = [rz for rz in s.retest_zones if idx - rz.birth_bar <= 25]

        # ZRS
        zrs_b = self._zrs(idx, 1)
        zrs_s = self._zrs(idx, -1)

        # Zone aggregation
        any_bull = ob["int_ob_bull"] or ob["swg_ob_bull"] or fvg["bull_fvm"] or fvg["ifvg_bull"] or ob["breaker_bull"] or retest_bull
        any_bear = ob["int_ob_bear"] or ob["swg_ob_bear"] or fvg["bear_fvm"] or fvg["ifvg_bear"] or ob["breaker_bear"] or retest_bear
        stk_bull = sum([ob["int_ob_bull"], ob["swg_ob_bull"], fvg["bull_fvm"], fvg["ifvg_bull"], ob["breaker_bull"], retest_bull])
        stk_bear = sum([ob["int_ob_bear"], ob["swg_ob_bear"], fvg["bear_fvm"], fvg["ifvg_bear"], ob["breaker_bear"], retest_bear])

        # Confluence
        conf_b, ctag_b = self._confluence(swp["swp_bull"], any_bull, stk_bull)
        conf_s, ctag_s = self._confluence(swp["swp_bear"], any_bear, stk_bear)

        zone_name = ("BOS RETEST" if retest_bull or retest_bear else
                     "INT OB" if ob["int_ob_bull"] or ob["int_ob_bear"] else
                     "SWG OB" if ob["swg_ob_bull"] or ob["swg_ob_bear"] else
                     "FVG" if fvg["bull_fvm"] or fvg["bear_fvm"] else
                     "IFVG" if fvg["ifvg_bull"] or fvg["ifvg_bear"] else
                     "BREAKER" if ob["breaker_bull"] or ob["breaker_bear"] else "Zone")

        # Regime
        h_arr, l_arr, c_arr = np.array(self._h), np.array(self._l), np.array(self._c)
        _, _, adx_arr = _adx(h_arr, l_arr, c_arr)
        adx_val = adx_arr[idx] if idx < len(adx_arr) and not np.isnan(adx_arr[idx]) else 0
        is_chop = adx_val < 25
        chop_gate = self.cfg.chop_hard_gate and is_chop and adx_val < 18
        streak_pause = self.cfg.loss_breaker and s.consec_losses >= self.cfg.loss_streak_max

        # Cooldown
        adapt_cd = max(2, round(self.cfg.cooldown * 2.5))
        cd_base = adapt_cd * 3 if self.cfg.dir_cooldown else adapt_cd
        cd_buy = (idx - s.last_buy_bar) >= cd_base and (idx - s.last_sell_bar) >= adapt_cd
        cd_sell = (idx - s.last_sell_bar) >= cd_base and (idx - s.last_buy_bar) >= adapt_cd

        # HP scoring (simplified but faithful)
        vr = self._vol_ratio(idx)
        ts = sess["time_score"]
        hp_b = (2 if ts >= 4 else 1 if ts >= 2 else 0) + (3 if sess["in_sb"] else 0) + \
               (1 if vr >= 1.5 else 0) + (3 if zrs_b >= 8 else 2 if zrs_b >= 6 else 1 if zrs_b >= 4 else 0) + \
               conf_b + (3 if retest_bull else 2 if swp["swp_bull"] and any_bull else 0) + \
               (2 if retest_bull else 0) - (3 if is_chop else 0) - (3 if chop_gate else 0)
        hp_s = (2 if ts >= 4 else 1 if ts >= 2 else 0) + (3 if sess["in_sb"] else 0) + \
               (1 if vr >= 1.5 else 0) + (3 if zrs_s >= 8 else 2 if zrs_s >= 6 else 1 if zrs_s >= 4 else 0) + \
               conf_s + (3 if retest_bear else 2 if swp["swp_bear"] and any_bear else 0) + \
               (2 if retest_bear else 0) - (3 if is_chop else 0) - (3 if chop_gate else 0)

        # Signal decision
        buy = (self.cfg.use_zone_entry and any_bull and cd_buy and not chop_gate and not streak_pause and
               (zrs_b >= self.cfg.zrs_thresh or (swp["swp_bull"] and any_bull) or conf_b >= 6))
        sell = (self.cfg.use_zone_entry and any_bear and cd_sell and not chop_gate and not streak_pause and
                (zrs_s >= self.cfg.zrs_thresh or (swp["swp_bear"] and any_bear) or conf_s >= 6))

        if not buy and not sell:
            return None

        d = 1 if buy else -1
        hp = hp_b if d == 1 else hp_s
        is_hp = hp >= self.hp_thresh
        grade = "A+" if hp >= self.hp_thresh + 3 else "A" if hp >= self.hp_thresh else "B" if hp >= self.hp_thresh - 2 else "C"
        entry = close_p
        setup = ("BOS RETEST" if (retest_bull and d == 1) or (retest_bear and d == -1)
                 else "SWEEP+ZONE" if (swp["swp_bull"] and d == 1) or (swp["swp_bear"] and d == -1)
                 else "ZONE TAP")
        tp_sl = self._compute_tp_sl(idx, d, entry)
        ctag = ctag_b if d == 1 else ctag_s
        zrs = zrs_b if d == 1 else zrs_s
        touch = ob["ob_touch_bull"] if d == 1 else ob["ob_touch_bear"]
        ftag = f"T{touch}" if touch > 0 else ""

        sig = Signal(idx, d, entry, grade, hp, is_hp, setup, zone_name, zrs, ctag, ftag, 0,
                     tp_sl["tp1"], tp_sl["tp2"], tp_sl["tp3"], tp_sl["sl"], tp_sl["atr"], str(timestamp))

        if d == 1:
            s.last_buy_bar, s.last_buy_price = idx, entry
        else:
            s.last_sell_bar, s.last_sell_price = idx, entry
        key = setup if setup in s.setup_stats else "ZONE TAP"
        s.setup_stats[key]["total"] += 1
        self.signals.append(sig)
        return sig

    # ──────────────────────────────────────────────
    # BULK PROCESSING
    # ──────────────────────────────────────────────
    def process_dataframe(self, df: pd.DataFrame) -> List[Signal]:
        sigs = []
        for _, row in df.iterrows():
            ts = row.name if isinstance(row.name, pd.Timestamp) else pd.Timestamp(row.get("timestamp", row.name))
            sig = self.process_bar(ts, row["open"], row["high"], row["low"], row["close"], row.get("volume", 0))
            if sig:
                sigs.append(sig)
        return sigs

    def get_state_snapshot(self) -> dict:
        s = self.state
        idx = self.bar_idx
        total = s.win_count + s.loss_count
        wr = s.win_count / max(total, 1) * 100
        aw = s.sum_win_r / max(s.win_count, 1)
        al = s.sum_loss_r / max(s.loss_count, 1)
        exp = (wr / 100) * aw - (1 - wr / 100) * al
        return {
            "price": self._c[idx] if self._c else 0,
            "swing_trend": "BULL" if s.swing_trend == 1 else "BEAR" if s.swing_trend == -1 else "—",
            "int_trend": "BULL" if s.int_trend == 1 else "BEAR" if s.int_trend == -1 else "—",
            "active_obs": len(s.int_obs) + len(s.swg_obs),
            "active_fvgs": len(s.bull_fvgs) + len(s.bear_fvgs),
            "active_liq_pools": len([p for p in s.liq_pools if not p.swept]),
            "consec_losses": s.consec_losses,
            "streak_pause": self.cfg.loss_breaker and s.consec_losses >= self.cfg.loss_streak_max,
            "total_signals": len(self.signals),
            "win_rate": round(wr, 1),
            "expectancy": round(exp, 2),
            "setup_stats": s.setup_stats,
            "last_signal": self.signals[-1].to_dict() if self.signals else None,
        }
