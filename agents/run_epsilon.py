#!/usr/bin/env python3
"""
λ Forensics — AI Investment Firm
Run Epsilon — Market Simulator

Usage:
  python run_epsilon.py
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from agents.epsilon_simulator import run
except ImportError:
    from epsilon_simulator import run

if __name__ == "__main__":
    print()
    print("  λ Forensics — AI Investment Firm")
    print("  ─────────────────────────────────")
    print("  Agent: Ε Epsilon — Market Simulator")
    print()
    result = run()
    print(f"\n  Pass rate: {result.get('pass_rate', 0):.0f}% ({result.get('tests_passed', 0)}/{result.get('tests_total', 0)} tests)")
    print(f"  📄 Results: data/internal/backtest.json")
    print()
