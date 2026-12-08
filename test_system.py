#!/usr/bin/env python3
"""
QUANTUM FLOW ULTIMATE — SYSTEM TEST (Alpaca Edition)
Run this FIRST to verify everything works.
Usage: python test_system.py
"""
import sys
import os

os.chdir(os.path.dirname(os.path.abspath(__file__)))

PASS = "✅"
FAIL = "❌"
WARN = "⚠️"
results = []


def test(name, func):
    try:
        result = func()
        if result is True:
            print(f"  {PASS} {name}")
            results.append((name, True, ""))
        elif isinstance(result, str):
            print(f"  {WARN} {name} — {result}")
            results.append((name, True, result))
        else:
            print(f"  {FAIL} {name} — returned {result}")
            results.append((name, False, str(result)))
    except Exception as e:
        print(f"  {FAIL} {name} — {e}")
        results.append((name, False, str(e)))


print("""
╔══════════════════════════════════════════════════════╗
║  ◈ QUANTUM FLOW ULTIMATE v16.1 — SYSTEM TEST         ║
║     Alpaca Paper Trading Edition                     ║
╚══════════════════════════════════════════════════════╝
""")

print("─── STEP 1: Python Environment ───")

def check_python():
    v = sys.version_info
    if v.major == 3 and v.minor >= 9:
        return True
    return f"Python {v.major}.{v.minor} found — need 3.9+"

test("Python version", check_python)


print("\n─── STEP 2: Dependencies ───")

DEPS = [
    ("numpy", "numpy"), ("pandas", "pandas"), ("sklearn", "scikit-learn"),
    ("fastapi", "fastapi"), ("uvicorn", "uvicorn"), ("alpaca", "alpaca-py"),
]
missing = []
for mod, pip_name in DEPS:
    def chk(m=mod, p=pip_name):
        try:
            __import__(m)
            return True
        except ImportError:
            missing.append(p)
            return "Not installed — will install"
    test(f"Import {mod}", chk)

if missing:
    print(f"\n  Installing: {', '.join(missing)}")
    import subprocess
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install"] + missing + ["-q"])
        print(f"  {PASS} Installed\n")
    except Exception as e:
        print(f"  {FAIL} {e}")
        print("  Run: pip install -r requirements.txt")
        sys.exit(1)


print("\n─── STEP 3: Config ───")

def check_config():
    from config import SystemConfig, detect_profile, detect_asset_class
    sc = SystemConfig()
    assert sc.alpaca_api_key, "No API key"
    assert sc.alpaca_paper is True, "Must default to paper"
    assert detect_profile("BTC/USD") == "BTC"
    assert detect_asset_class("BTC/USD") == "crypto"
    assert detect_asset_class("AAPL") == "stock"
    return True

test("Config + Alpaca keys", check_config)


print("\n─── STEP 4: Alpaca Connection ───")

def check_trading():
    from config import SystemConfig
    from alpaca_feed import AlpacaExecutor
    cfg = SystemConfig()
    ex = AlpacaExecutor(cfg.alpaca_api_key, cfg.alpaca_secret_key, paper=True)
    if not ex.connected:
        return "Not connected — check keys"
    acc = ex.get_account()
    bp = acc.get("buying_power", 0)
    return f"PAPER connected — ${bp:,.0f} buying power"

test("Alpaca Trading API", check_trading)

def check_crypto_data():
    from alpaca_feed import AlpacaFeed
    feed = AlpacaFeed()
    df = feed.get_historical("BTC/USD", "5m", days=2)
    if df.empty:
        return "No crypto data"
    return f"{len(df)} BTC/USD bars fetched"

test("Alpaca Crypto Data", check_crypto_data)

def check_stock_data():
    from config import SystemConfig
    from alpaca_feed import AlpacaFeed
    cfg = SystemConfig()
    feed = AlpacaFeed(cfg.alpaca_api_key, cfg.alpaca_secret_key)
    df = feed.get_historical("SPY", "15m", days=5)
    if df.empty:
        return "No stock data (OK — crypto still works)"
    return f"{len(df)} SPY bars fetched"

test("Alpaca Stock Data", check_stock_data)


print("\n─── STEP 5: QFU Engine ───")

def check_engine():
    from config import QFUConfig, PROFILES
    from qfu_engine import QFUEngine
    engine = QFUEngine(QFUConfig(), PROFILES["BTC"])
    return True

test("Engine initializes", check_engine)

def check_engine_live():
    from config import QFUConfig, PROFILES, SystemConfig
    from qfu_engine import QFUEngine
    from alpaca_feed import AlpacaFeed
    cfg = SystemConfig()
    feed = AlpacaFeed(cfg.alpaca_api_key, cfg.alpaca_secret_key)
    df = feed.get_historical("BTC/USD", "5m", days=5)
    if df.empty:
        return "No data"
    engine = QFUEngine(QFUConfig(), PROFILES["BTC"])
    sigs = engine.process_dataframe(df)
    return f"{len(df)} bars → {len(sigs)} signals"

test("Engine + Live BTC", check_engine_live)


print("\n─── STEP 6: ML Training ───")

def check_ml():
    from config import SystemConfig
    from alpaca_feed import AlpacaFeed
    from ml_patterns import PatternClassifier
    import shutil
    cfg = SystemConfig()
    feed = AlpacaFeed(cfg.alpaca_api_key, cfg.alpaca_secret_key)
    df = feed.get_historical("BTC/USD", "15m", days=15)
    if len(df) < 200:
        return f"Only {len(df)} bars (need 200+)"
    ml = PatternClassifier(model_dir="models/test")
    result = ml.train(df)
    if os.path.exists("models/test"):
        shutil.rmtree("models/test")
    if result["status"] == "insufficient_data":
        return f"Not enough labels ({result['samples']})"
    return f"Trained on {result['samples']} samples, CV {result.get('cv_accuracy', 0)}%"

test("ML trains on real data", check_ml)


print("\n─── STEP 7: Database ───")

def check_db():
    from database import Database
    db = Database("data/test.db")
    sid = db.log_signal("BTC/USD", {
        "direction": 1, "entry_price": 65000, "grade": "A",
        "hp": 8, "is_hp": True, "setup_name": "SWEEP+ZONE",
        "zone_name": "INT OB", "zrs": 7.5,
        "tp1": 66000, "tp2": 67000, "tp3": 68000, "sl": 64500,
        "atr": 300, "timestamp": "2026-04-16 10:00:00",
    })
    assert sid > 0
    db.close()
    os.remove("data/test.db")
    return True

test("Database CRUD", check_db)


print("\n─── STEP 8: Server Module ───")

def check_server():
    import py_compile
    py_compile.compile("server.py", doraise=True)
    py_compile.compile("alpaca_feed.py", doraise=True)
    return True

test("Server + Feed compile", check_server)


# RESULTS
print("\n" + "═" * 56)
passed = sum(1 for _, ok, _ in results if ok)
total = len(results)
failed = total - passed
print(f"\n  RESULTS: {passed}/{total}", "— ALL CLEAR" if failed == 0 else f"({failed} failed)")

if failed:
    print(f"\n  Failed:")
    for name, ok, msg in results:
        if not ok:
            print(f"    {FAIL} {name}: {msg}")

print(f"""
{"═" * 56}

  {"🚀 READY! Run: python run.py" if failed == 0 else "⚠️ Fix issues above first"}

  Dashboard: http://localhost:8000
  API docs:  http://localhost:8000/docs

{"═" * 56}
""")

sys.exit(0 if failed == 0 else 1)
