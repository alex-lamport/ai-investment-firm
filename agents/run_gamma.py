#!/usr/bin/env python3
"""
λ Forensics — AI Investment Firm
Run Gamma — Strategist

Usage:
  python run_gamma.py                        # local rules
  ANTHROPIC_API_KEY=xxx python run_gamma.py   # Claude AI strategy
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from agents.gamma_strategist import run
except ImportError:
    from gamma_strategist import run

if __name__ == "__main__":
    print()
    print("  λ Forensics — AI Investment Firm")
    print("  ─────────────────────────────────")
    print("  Agent: Γ Gamma — Strategist")
    print()
    result = run()
    print(f"\n  📄 Strategy: data/internal/strategy.json")
    print()
