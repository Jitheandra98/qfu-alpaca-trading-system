"""
QUANTUM FLOW ULTIMATE — DATABASE
SQLite-based trade log and signal history.
"""
import sqlite3
import json
import os
from datetime import datetime
from typing import List, Dict, Optional


class Database:
    def __init__(self, db_path: str = "data/qfu_trades.db"):
        os.makedirs(os.path.dirname(db_path) if os.path.dirname(db_path) else "data", exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                symbol TEXT NOT NULL,
                direction INTEGER NOT NULL,
                entry_price REAL NOT NULL,
                grade TEXT,
                hp INTEGER,
                is_hp INTEGER,
                setup_name TEXT,
                zone_name TEXT,
                zrs REAL,
                confluence_tag TEXT,
                tp1 REAL, tp2 REAL, tp3 REAL, sl REAL,
                atr REAL,
                outcome TEXT DEFAULT 'pending',
                exit_price REAL,
                exit_time TEXT,
                pnl_r REAL,
                created_at TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                signal_id INTEGER REFERENCES signals(id),
                symbol TEXT NOT NULL,
                direction INTEGER NOT NULL,
                entry_price REAL NOT NULL,
                exit_price REAL,
                quantity REAL,
                pnl REAL,
                status TEXT DEFAULT 'open',
                broker_order_id TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                closed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS ml_training_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT DEFAULT (datetime('now')),
                samples INTEGER,
                cv_accuracy REAL,
                top_features TEXT,
                status TEXT
            );

            CREATE TABLE IF NOT EXISTS daily_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT UNIQUE NOT NULL,
                total_signals INTEGER DEFAULT 0,
                hp_signals INTEGER DEFAULT 0,
                wins INTEGER DEFAULT 0,
                losses INTEGER DEFAULT 0,
                total_pnl_r REAL DEFAULT 0,
                best_trade_r REAL DEFAULT 0,
                worst_trade_r REAL DEFAULT 0
            );
        """)
        self.conn.commit()

    def log_signal(self, symbol: str, signal_dict: dict) -> int:
        cur = self.conn.execute("""
            INSERT INTO signals (timestamp, symbol, direction, entry_price, grade, hp, is_hp,
                setup_name, zone_name, zrs, confluence_tag, tp1, tp2, tp3, sl, atr)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            signal_dict.get("timestamp", datetime.now().isoformat()),
            symbol,
            signal_dict["direction"],
            signal_dict["entry_price"],
            signal_dict.get("grade", ""),
            signal_dict.get("hp", 0),
            1 if signal_dict.get("is_hp") else 0,
            signal_dict.get("setup_name", ""),
            signal_dict.get("zone_name", ""),
            signal_dict.get("zrs", 0),
            signal_dict.get("confluence_tag", ""),
            signal_dict.get("tp1", 0),
            signal_dict.get("tp2", 0),
            signal_dict.get("tp3", 0),
            signal_dict.get("sl", 0),
            signal_dict.get("atr", 0),
        ))
        self.conn.commit()
        return cur.lastrowid

    def update_signal_outcome(self, signal_id: int, outcome: str, exit_price: float, pnl_r: float):
        self.conn.execute("""
            UPDATE signals SET outcome=?, exit_price=?, exit_time=datetime('now'), pnl_r=?
            WHERE id=?
        """, (outcome, exit_price, pnl_r, signal_id))
        self.conn.commit()

    def get_signals(self, limit: int = 100, hp_only: bool = False) -> List[dict]:
        q = "SELECT * FROM signals"
        if hp_only:
            q += " WHERE is_hp=1"
        q += " ORDER BY id DESC LIMIT ?"
        rows = self.conn.execute(q, (limit,)).fetchall()
        return [dict(r) for r in rows]

    def get_performance(self, days: int = 30) -> dict:
        rows = self.conn.execute("""
            SELECT outcome, COUNT(*) as cnt, SUM(pnl_r) as total_r,
                   AVG(CASE WHEN pnl_r > 0 THEN pnl_r END) as avg_win,
                   AVG(CASE WHEN pnl_r < 0 THEN pnl_r END) as avg_loss
            FROM signals
            WHERE outcome != 'pending'
              AND created_at >= datetime('now', ?)
            GROUP BY outcome
        """, (f"-{days} days",)).fetchall()
        result = {"wins": 0, "losses": 0, "total_r": 0, "avg_win": 0, "avg_loss": 0}
        for r in rows:
            d = dict(r)
            if d["outcome"] == "win":
                result["wins"] = d["cnt"]
                result["avg_win"] = d["avg_win"] or 0
            elif d["outcome"] == "loss":
                result["losses"] = d["cnt"]
                result["avg_loss"] = d["avg_loss"] or 0
            result["total_r"] += d["total_r"] or 0
        total = result["wins"] + result["losses"]
        result["win_rate"] = round(result["wins"] / max(total, 1) * 100, 1)
        result["total_trades"] = total
        return result

    def log_ml_training(self, result: dict):
        self.conn.execute("""
            INSERT INTO ml_training_log (samples, cv_accuracy, top_features, status)
            VALUES (?, ?, ?, ?)
        """, (result.get("samples", 0), result.get("cv_accuracy", 0),
              json.dumps(result.get("top_features", [])), result.get("status", "")))
        self.conn.commit()

    def close(self):
        self.conn.close()
