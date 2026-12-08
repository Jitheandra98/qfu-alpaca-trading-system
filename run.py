#!/usr/bin/env python3
"""
QUANTUM FLOW ULTIMATE v16.1 — LAUNCHER
One command: python run.py
"""
import subprocess
import sys
import os


def install_deps():
    print("\n  Installing dependencies (one-time, takes ~60 seconds)...\n")
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", "-r", "requirements.txt", "-q"],
        cwd=os.path.dirname(os.path.abspath(__file__))
    )


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    try:
        import fastapi
        import alpaca
        import sklearn
    except ImportError:
        install_deps()

    print("""
    ╔══════════════════════════════════════════════════════════╗
    ║                                                          ║
    ║     ◈ QUANTUM FLOW ULTIMATE v16.1                        ║
    ║     AI-Powered Institutional Trading System              ║
    ║     Alpaca Paper Trading — Real Market Data              ║
    ║                                                          ║
    ║     Dashboard:  http://localhost:8000                    ║
    ║     API Docs:   http://localhost:8000/docs               ║
    ║     WebSocket:  ws://localhost:8000/ws                   ║
    ║                                                          ║
    ║     Default: BTC/USD (Crypto) on 5m                      ║
    ║     Free 24/7 real-time crypto data — no subscription    ║
    ║                                                          ║
    ║     Change symbol in the Config tab:                     ║
    ║       Crypto:  BTC/USD, ETH/USD, SOL/USD                 ║
    ║       Stocks:  SPY, AAPL, TSLA (15-min delayed)          ║
    ║                                                          ║
    ╚══════════════════════════════════════════════════════════╝
    """)

    import uvicorn
    uvicorn.run(
        "server:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
