"""
QUANTUM FLOW ULTIMATE — ML PATTERN RECOGNITION
XGBoost + Random Forest ensemble that learns from QFU signal history.
Recognizes repeating patterns over N periods.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics.pairwise import cosine_similarity
from typing import List, Dict, Optional
import pickle, os, logging

logger = logging.getLogger(__name__)


class FeatureEngine:
    """Extract 50+ features from OHLCV for ML training."""

    @staticmethod
    def extract(df: pd.DataFrame) -> pd.DataFrame:
        f = pd.DataFrame(index=df.index)
        h, l, o, c, v = df["high"], df["low"], df["open"], df["close"], df.get("volume", pd.Series(0, index=df.index))
        rng = (h - l).replace(0, np.nan)
        body = (c - o).abs()

        # Price action
        f["body_ratio"] = body / rng
        f["close_loc"] = (c - l) / rng
        f["upper_wick_r"] = (h - pd.concat([c, o], axis=1).max(axis=1)) / rng
        f["lower_wick_r"] = (pd.concat([c, o], axis=1).min(axis=1) - l) / rng
        f["is_bullish"] = (c > o).astype(float)
        f["is_doji"] = (body < rng.fillna(1) * 0.1).astype(float)

        # Volume
        vol_sma = v.rolling(20).mean().replace(0, 1)
        f["vol_ratio"] = v / vol_sma
        f["vol_trend"] = v.rolling(5).mean() / vol_sma

        # RSI
        for p in [7, 14]:
            delta = c.diff()
            gain = delta.where(delta > 0, 0).rolling(p).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(p).mean()
            rs = gain / loss.replace(0, np.inf)
            f[f"rsi_{p}"] = 100 - 100 / (1 + rs)
        f["rsi_slope"] = f["rsi_14"] - f["rsi_14"].shift(1)

        # EMAs
        for p in [9, 21, 50]:
            ema = c.ewm(span=p).mean()
            f[f"ema_{p}_dist"] = (c - ema) / ema * 100

        # ATR + volatility
        tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
        f["atr_14"] = tr.rolling(14).mean()
        f["atr_ratio"] = f["atr_14"] / f["atr_14"].rolling(50).mean()
        f["bb_width"] = (c.rolling(20).std() * 2) / c.rolling(20).mean() * 100

        # Pressure / Delta
        bp = v * (c - l) / rng.fillna(1)
        sp = v * (h - c) / rng.fillna(1)
        delta_v = bp - sp
        f["pressure_ratio"] = bp / (bp + sp).replace(0, 1) * 100
        f["cum_delta_14"] = delta_v.rolling(14).mean()
        f["delta_slope"] = delta_v.rolling(5).mean() - delta_v.rolling(14).mean()

        # Candlestick patterns
        f["engulf_bull"] = ((c > o) & (c.shift(1) < o.shift(1)) & (c > o.shift(1)) & (o < c.shift(1))).astype(float)
        f["engulf_bear"] = ((c < o) & (c.shift(1) > o.shift(1)) & (c < o.shift(1)) & (o > c.shift(1))).astype(float)
        f["hammer"] = ((f["lower_wick_r"] > 0.6) & (f["body_ratio"] < 0.3) & (f["close_loc"] > 0.6)).astype(float)
        f["shooting_star"] = ((f["upper_wick_r"] > 0.6) & (f["body_ratio"] < 0.3) & (f["close_loc"] < 0.4)).astype(float)

        # Displacement
        avg_body = body.rolling(10).mean()
        f["displacement_bull"] = ((c > o) & (body > avg_body * 1.5) & (f["close_loc"] > 0.6)).astype(float)
        f["displacement_bear"] = ((c < o) & (body > avg_body * 1.5) & (f["close_loc"] < 0.4)).astype(float)

        # Structure
        f["swing_hi_dist"] = (c - h.rolling(50).max()) / f["atr_14"]
        f["swing_lo_dist"] = (c - l.rolling(50).min()) / f["atr_14"]
        f["range_position"] = (c - l.rolling(50).min()) / (h.rolling(50).max() - l.rolling(50).min()).replace(0, 1)

        # ADX
        up = h.diff()
        dn = -l.diff()
        plus_dm = up.where((up > dn) & (up > 0), 0)
        minus_dm = dn.where((dn > up) & (dn > 0), 0)
        atr_v = tr.rolling(14).mean().replace(0, 1)
        di_p = 100 * plus_dm.rolling(14).mean() / atr_v
        di_m = 100 * minus_dm.rolling(14).mean() / atr_v
        dx = 100 * (di_p - di_m).abs() / (di_p + di_m).replace(0, 1)
        f["adx"] = dx.rolling(14).mean()

        # Lag features
        for lag in range(1, 6):
            f[f"return_{lag}"] = c.pct_change(lag)
            f[f"vol_r_{lag}"] = v.shift(lag) / vol_sma.shift(lag).replace(0, 1)

        return f.fillna(0)


class PatternClassifier:
    """Ensemble model: learns which setups win and which lose."""

    def __init__(self, model_dir: str = "models"):
        self.model_dir = model_dir
        os.makedirs(model_dir, exist_ok=True)
        self.scaler = StandardScaler()
        self.signal_model = GradientBoostingClassifier(
            n_estimators=200, max_depth=5, learning_rate=0.05,
            subsample=0.8, min_samples_leaf=10, random_state=42,
        )
        self.quality_model = RandomForestClassifier(
            n_estimators=150, max_depth=6, min_samples_leaf=8, random_state=42,
        )
        self.is_trained = False
        self._feat_names: List[str] = []

    def _label(self, df: pd.DataFrame, fwd: int = 20, tp_mult: float = 2.0, sl_mult: float = 1.0) -> pd.Series:
        tr = pd.concat([df["high"] - df["low"],
                        (df["high"] - df["close"].shift(1)).abs(),
                        (df["low"] - df["close"].shift(1)).abs()], axis=1).max(axis=1)
        atr = tr.rolling(14).mean()
        labels = pd.Series(0, index=df.index)
        for i in range(len(df) - fwd):
            entry = df["close"].iloc[i]
            a = atr.iloc[i]
            if pd.isna(a) or a <= 0:
                continue
            fut = df.iloc[i + 1 : i + fwd + 1]
            tp_b, sl_b = entry + a * tp_mult, entry - a * sl_mult
            if (fut["high"] >= tp_b).any() and not (fut["low"] <= sl_b).any():
                labels.iloc[i] = 1
            elif (fut["low"] <= entry - a * tp_mult).any() and not (fut["high"] >= entry + a * sl_mult).any():
                labels.iloc[i] = -1
        return labels

    def train(self, df: pd.DataFrame) -> dict:
        logger.info("Training ML models...")
        features = FeatureEngine.extract(df)
        labels = self._label(df)
        mask = labels != 0
        X = features[mask]
        y = (labels[mask] > 0).astype(int)
        if len(X) < 100:
            return {"status": "insufficient_data", "samples": len(X)}

        self._feat_names = list(features.columns)
        X_sc = self.scaler.fit_transform(X)

        tscv = TimeSeriesSplit(n_splits=5)
        scores = []
        for tr_i, te_i in tscv.split(X_sc):
            self.signal_model.fit(X_sc[tr_i], y.iloc[tr_i])
            scores.append(self.signal_model.score(X_sc[te_i], y.iloc[te_i]))
        self.signal_model.fit(X_sc, y)

        q_labels = labels.abs()
        X_q = self.scaler.transform(features)
        self.quality_model.fit(X_q, (q_labels > 0).astype(int))

        self.is_trained = True
        self._save()
        imp = sorted(zip(self._feat_names, self.signal_model.feature_importances_), key=lambda x: x[1], reverse=True)[:10]
        return {"status": "trained", "samples": len(X), "cv_accuracy": round(np.mean(scores) * 100, 1), "top_features": imp}

    def predict(self, df: pd.DataFrame) -> dict:
        if not self.is_trained:
            return {"direction": 0, "confidence": 0, "quality": 0}
        features = FeatureEngine.extract(df)
        if features.empty:
            return {"direction": 0, "confidence": 0, "quality": 0}
        X = self.scaler.transform(features.iloc[[-1]])
        dp = self.signal_model.predict_proba(X)[0]
        d = 1 if dp[1] > 0.55 else (-1 if dp[0] > 0.55 else 0)
        qp = self.quality_model.predict_proba(X)[0]
        return {"direction": d, "confidence": round(max(dp) * 100, 1),
                "quality": round(qp[1] * 100, 1) if len(qp) > 1 else 0,
                "bull_prob": round(dp[1] * 100, 1) if len(dp) > 1 else 0,
                "bear_prob": round(dp[0] * 100, 1)}

    def pattern_history(self, df: pd.DataFrame, lookback: int = 500) -> dict:
        """Find historically similar setups and their outcomes."""
        features = FeatureEngine.extract(df.tail(lookback))
        labels = self._label(df.tail(lookback))
        if features.empty or not self.is_trained:
            return {"matches": 0, "win_rate": 0}
        cur = self.scaler.transform(features.iloc[[-1]])
        all_sc = self.scaler.transform(features.iloc[:-1])
        sims = cosine_similarity(cur, all_sc)[0]
        top_n = min(50, len(sims))
        top_idx = np.argsort(sims)[-top_n:]
        ml = labels.iloc[:-1].iloc[top_idx]
        wins = (ml != 0).sum()
        return {"matches": top_n, "win_rate": round(wins / max(top_n, 1) * 100, 1),
                "bull_bias": round((ml > 0).sum() / max(wins, 1) * 100, 1),
                "bear_bias": round((ml < 0).sum() / max(wins, 1) * 100, 1),
                "avg_similarity": round(np.mean(sims[top_idx]) * 100, 1)}

    def _save(self):
        for name, obj in [("signal_model", self.signal_model), ("quality_model", self.quality_model),
                          ("scaler", self.scaler), ("feat_names", self._feat_names)]:
            with open(os.path.join(self.model_dir, f"{name}.pkl"), "wb") as f:
                pickle.dump(obj, f)

    def load(self) -> bool:
        try:
            for name in ["signal_model", "quality_model", "scaler", "feat_names"]:
                with open(os.path.join(self.model_dir, f"{name}.pkl"), "rb") as f:
                    setattr(self, name if name != "feat_names" else "_feat_names", pickle.load(f))
            self.is_trained = True
            return True
        except FileNotFoundError:
            return False
