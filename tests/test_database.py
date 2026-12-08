"""Trade-journal tests. They always run on SQLite; in CI they also run against a real PostgreSQL server
(set TEST_DATABASE_URL=postgresql+psycopg://...)."""
import os
import sys
from pathlib import Path

import pytest
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from database import Database  # noqa: E402

URLS = ["sqlite://"] + ([os.environ["TEST_DATABASE_URL"]] if os.environ.get("TEST_DATABASE_URL") else [])


@pytest.fixture(params=URLS, ids=lambda u: u.split(":")[0])
def db(request):
    d = Database(url=request.param)
    with d.engine.begin() as c:
        for t in ("trades", "signals", "ml_training_log", "daily_stats"):
            c.execute(text(f"DELETE FROM {t}"))
    yield d
    d.close()


SIG = {"direction": 1, "entry_price": 100.0, "grade": "A", "hp": 80, "is_hp": True, "sl": 95.0, "tp1": 110.0}


def test_log_and_read_signal(db):
    sid = db.log_signal("BTC/USD", SIG)
    rows = db.get_signals()
    assert rows[0]["id"] == sid and rows[0]["symbol"] == "BTC/USD" and rows[0]["outcome"] == "pending"
    assert rows[0]["is_hp"] == 1


def test_hp_filter_and_order(db):
    db.log_signal("BTC/USD", {**SIG, "is_hp": False})
    last = db.log_signal("ETH/USD", SIG)
    assert [r["id"] for r in db.get_signals(hp_only=True)] == [last]
    assert db.get_signals(limit=1)[0]["id"] == last


def test_performance_after_outcomes(db):
    a = db.log_signal("BTC/USD", SIG)
    b = db.log_signal("BTC/USD", SIG)
    c = db.log_signal("BTC/USD", SIG)
    db.update_signal_outcome(a, "win", 110, 2.0)
    db.update_signal_outcome(b, "win", 105, 1.0)
    db.update_signal_outcome(c, "loss", 95, -1.0)
    p = db.get_performance(days=30)
    assert p["wins"] == 2 and p["losses"] == 1 and p["total_trades"] == 3
    assert p["total_r"] == pytest.approx(2.0) and p["avg_win"] == pytest.approx(1.5) and p["win_rate"] == 66.7


def test_ml_training_log(db):
    db.log_ml_training({"samples": 500, "cv_accuracy": 0.61, "top_features": ["atr", "hp"], "status": "ok"})
    with db.engine.connect() as c:
        assert c.execute(text("SELECT samples FROM ml_training_log")).scalar_one() == 500


def test_database_url_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/x.db")
    d = Database()
    assert d.dialect == "sqlite" and str(tmp_path) in d.url
    d.close()
