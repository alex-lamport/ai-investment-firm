#!/usr/bin/env python3
"""
λ Forensics — AI Investment Firm
Run Alpha — Stock Picker + Crypto Screener

Usage:
  python run_alpha.py                          # scansiona tutto
  python run_alpha.py --exclude NVDA AAPL      # escludi posizioni esistenti

Nota: Lancia prima run_zeta.py per generare il briefing macro.
Alpha funziona anche senza Zeta (modalità standalone, regime NEUTRAL).
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from alpha_picker import run

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Α Alpha — Stock Picker + Crypto Screener | λ Forensics AI Investment Firm"
    )
    parser.add_argument("--exclude", nargs="*", default=[],
                        help="Symbols to exclude (already held)")
    args = parser.parse_args()
    
    print()
    print("  λ Forensics — AI Investment Firm")
    print("  ─────────────────────────────────")
    print("  Agent: Α Alpha — Stock Picker + Crypto Screener")
    print()
    
    result = run(existing_positions=args.exclude)
    
    print()
    picks = result.get("picks", [])
    if picks:
        print(f"  ✅ {len(picks)} pick(s) proposed → data/internal/picks.json")
        print(f"  Next step: run Beta to analyze these picks")
    else:
        print(f"  ⚠️  No picks meet threshold. Market may be unfavorable.")
    print()
