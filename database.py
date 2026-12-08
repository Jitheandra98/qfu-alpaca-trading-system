"""
QUANTUM FLOW ULTIMATE — DATABASE
Trade log and signal history on SQLAlchemy Core: PostgreSQL in production, SQLite for local runs and tests.

    DATABASE_URL=postgresql+psycopg://user:pass@host:5432/qfu   # PostgreSQL
    (unset)                                                     # sqlite:///data/qfu_trades.db

The public methods are the same as the original SQLite version, so server.py did not change.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from typing import List

from sqlalchemy import (Column, DateTime, Float, ForeignKey, Integer, MetaData, String, Table, Text, case,
                        create_engine, func, insert, select, update)

metadata = MetaData()

signals = Table(
    "signals", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("timestamp", String(40), nullable=False),
    Column("symbol", String(32), nullable=False, index=True),
    Column("direction", Integer, nullable=False),
    Column("entry_price", Float, nullable=False),
    Column("grade", String(8)),
    Column("hp", Integer),
    Column("is_hp", Integer, index=True),
    Column("setup_name", String(64)),
    Column("zone_name", String(64)),
    Column("zrs", Float),
    Column("confluence_tag", String(64)),
    Column("tp1", Float), Column("tp2", Float), Column("tp3", Float), Column("sl", Float),
    Column("atr", Float),
    Column("outcome", String(16), server_default="pending", index=True),
    Column("exit_price", Float),
    Column("exit_time", DateTime(timezone=True)),
    Column("pnl_r", Float),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), index=True),
)

trades = Table(
    "trades", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("signal_id", Integer, ForeignKey("signals.id")),
    Column("symbol", String(32), nullable=False),
    Column("direction", Integer, nullable=False),
    Column("entry_price", Float, nullable=False),
    Column("exit_price", Float),
    Column("quantity", Float),
    Column("pnl", Float),
    Column("status", String(16), server_default="open"),
    Column("broker_order_id", String(64)),
    Column("created_at", DateTime(timezone=True), server_default=func.now()),
    Column("closed_at", DateTime(timezone=True)),
)

ml_training_log = Table(
    "ml_training_log", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("timestamp", DateTime(timezone=True), server_default=func.now()),
    Column("samples", Integer),
    Column("cv_accuracy", Float),
    Column("top_features", Text),
    Column("status", String(32)),
)

daily_stats = Table(
    "daily_stats", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("date", String(10), unique=True, nullable=False),
    Column("total_signals", Integer, server_default="0"),
    Column("hp_signals", Integer, server_default="0"),
    Column("wins", Integer, server_default="0"),
    Column("losses", Integer, server_default="0"),
    Column("total_pnl_r", Float, server_default="0"),
    Column("best_trade_r", Float, server_default="0"),
    Column("worst_trade_r", Float, server_default="0"),
)


def default_url(db_path: str = "data/qfu_trades.db") -> str:
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    os.makedirs(os.path.dirname(db_path) or "data", exist_ok=True)
    return f"sqlite:///{db_path}"


class Database:
    def __init__(self, db_path: str = "data/qfu_trades.db", url: str = None):
        self.url = url or default_url(db_path)
        self.engine = create_engine(self.url, pool_pre_ping=True, future=True)
        metadata.create_all(self.engine)

    @property
    def dialect(self) -> str:
        return self.engine.dialect.name

    def log_signal(self, symbol: str, signal_dict: dict) -> int:
        row = {
            "timestamp": signal_dict.get("timestamp", datetime.now().isoformat()),
            "symbol": symbol,
            "direction": signal_dict["direction"],
            "entry_price": signal_dict["entry_price"],
            "grade": signal_dict.get("grade", ""),
            "hp": signal_dict.get("hp", 0),
            "is_hp": 1 if signal_dict.get("is_hp") else 0,
            "setup_name": signal_dict.get("setup_name", ""),
            "zone_name": signal_dict.get("zone_name", ""),
            "zrs": signal_dict.get("zrs", 0),
            "confluence_tag": signal_dict.get("confluence_tag", ""),
            "tp1": signal_dict.get("tp1", 0), "tp2": signal_dict.get("tp2", 0),
            "tp3": signal_dict.get("tp3", 0), "sl": signal_dict.get("sl", 0),
            "atr": signal_dict.get("atr", 0),
        }
        with self.engine.begin() as c:
            return c.execute(insert(signals).values(**row).returning(signals.c.id)).scalar_one()

    def update_signal_outcome(self, signal_id: int, outcome: str, exit_price: float, pnl_r: float):
        with self.engine.begin() as c:
            c.execute(update(signals).where(signals.c.id == signal_id).values(
                outcome=outcome, exit_price=exit_price, exit_time=datetime.now(timezone.utc), pnl_r=pnl_r))

    def get_signals(self, limit: int = 100, hp_only: bool = False) -> List[dict]:
        q = select(signals)
        if hp_only:
            q = q.where(signals.c.is_hp == 1)
        q = q.order_by(signals.c.id.desc()).limit(limit)
        with self.engine.connect() as c:
            return [dict(r._mapping) for r in c.execute(q)]

    def get_performance(self, days: int = 30) -> dict:
        since = datetime.now(timezone.utc) - timedelta(days=days)
        q = (select(signals.c.outcome, func.count().label("cnt"), func.sum(signals.c.pnl_r).label("total_r"),
                    func.avg(case((signals.c.pnl_r > 0, signals.c.pnl_r))).label("avg_win"),
                    func.avg(case((signals.c.pnl_r < 0, signals.c.pnl_r))).label("avg_loss"))
             .where(signals.c.outcome != "pending", signals.c.created_at >= since)
             .group_by(signals.c.outcome))
        result = {"wins": 0, "losses": 0, "total_r": 0, "avg_win": 0, "avg_loss": 0}
        with self.engine.connect() as c:
            for r in c.execute(q):
                d = dict(r._mapping)
                if d["outcome"] == "win":
                    result["wins"] = d["cnt"]
                    result["avg_win"] = float(d["avg_win"] or 0)
                elif d["outcome"] == "loss":
                    result["losses"] = d["cnt"]
                    result["avg_loss"] = float(d["avg_loss"] or 0)
                result["total_r"] += float(d["total_r"] or 0)
        total = result["wins"] + result["losses"]
        result["win_rate"] = round(result["wins"] / max(total, 1) * 100, 1)
        result["total_trades"] = total
        return result

    def log_ml_training(self, result: dict):
        with self.engine.begin() as c:
            c.execute(insert(ml_training_log).values(
                samples=result.get("samples", 0), cv_accuracy=result.get("cv_accuracy", 0),
                top_features=json.dumps(result.get("top_features", [])), status=result.get("status", "")))

    def close(self):
        self.engine.dispose()
