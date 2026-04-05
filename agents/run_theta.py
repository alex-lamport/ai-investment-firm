#!/usr/bin/env python3
"""
λ Forensics — AI Investment Firm
Run Theta — Portfolio Allocator

Usage:
  python run_theta.py

Prerequisiti: Gamma (strategy), Alpha (picks), Beta (analyses), portfolio.json
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from agents.theta_allocator import run
except ImportError:
    from theta_allocator import run

if __name__ == "__main__":
    print()
    print("  λ Forensics — AI Investment Firm")
    print("  ─────────────────────────────────")
    print("  Agent: Θ Theta — Portfolio Allocator")
    print()
    result = run()
    plan = result.get("plan", {})
    allocs = plan.get("allocations", [])
    sized = [a for a in allocs if a["amount"] > 0]
    print(f"\n  {len(sized)} allocation(s) sized → data/internal/allocation.json")
    print()
