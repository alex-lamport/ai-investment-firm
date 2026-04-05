#!/usr/bin/env python3
"""
λ Forensics — AI Investment Firm
Run Script

Usage:
  python run_zeta.py                          # senza FRED (solo yfinance)
  python run_zeta.py --fred-key YOUR_KEY      # con FRED completo
  FRED_API_KEY=xxx python run_zeta.py         # via env var

Per ottenere la FRED API key gratuita:
  https://fred.stlouisfed.org/docs/api/api_key.html
"""

import sys
import os

# Aggiungi la directory del progetto al path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from zeta_macro import run

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Ζ Zeta — Macro Sentinel | λ Forensics AI Investment Firm"
    )
    parser.add_argument("--fred-key", type=str, default=None)
    args = parser.parse_args()
    
    fred_key = args.fred_key or os.environ.get("FRED_API_KEY")
    
    print()
    print("  λ Forensics — AI Investment Firm")
    print("  ─────────────────────────────────")
    print("  Agent: Ζ Zeta — Macro Sentinel")
    print()
    
    briefing = run(fred_api_key=fred_key)
    
    print()
    if briefing["alerts"]:
        print(f"  ⚠️  {len(briefing['alerts'])} alert(s) detected.")
    print(f"  Briefing ready. All agents can consume data/macro/briefing.json")
    print()
