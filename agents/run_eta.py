#!/usr/bin/env python3
"""
λ Forensics — AI Investment Firm
Run Eta — Sentiment Analyst

Usage:
  python run_eta.py                                # core sentiment (F&G + VIX proxy)
  python run_eta.py --finnhub-key KEY              # + social sentiment + news
  FINNHUB_API_KEY=xxx python run_eta.py            # via env var

Finnhub API key gratis: https://finnhub.io/
Funziona anche senza — Crypto F&G e Stock proxy non richiedono key.
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from agents.eta_sentiment import run
except ImportError:
    from eta_sentiment import run

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Η Eta — Sentiment Analyst | λ Forensics AI Investment Firm"
    )
    parser.add_argument("--finnhub-key", type=str, default=None)
    args = parser.parse_args()

    print()
    print("  λ Forensics — AI Investment Firm")
    print("  ─────────────────────────────────")
    print("  Agent: Η Eta — Sentiment Analyst")
    print()

    result = run(finnhub_key=args.finnhub_key)

    score = result.get("overall_score", "?")
    label = result.get("overall_label", "?")
    contrarian = result.get("contrarian_signal")

    print()
    print(f"  Overall: {score}/100 — {label}")
    if contrarian:
        print(f"  ⚡ {contrarian}")
    print(f"  📄 Report: data/sentiment/sentiment.json")
    print()
