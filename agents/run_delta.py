#!/usr/bin/env python3
"""
λ Forensics — AI Investment Firm
Run Delta — Risk Manager

Usage:
  python run_delta.py                # valuta e esegue trade approvati
  python run_delta.py --dry-run      # valuta senza eseguire

Flusso completo:
  1. python run_zeta.py --fred-key KEY   → briefing macro
  2. python run_alpha.py                 → pick candidati
  3. python run_beta.py                  → analisi fondamentale
  4. python run_delta.py                 → risk gate + esecuzione
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from agents.delta_risk import run
except ImportError:
    from delta_risk import run

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Δ Delta — Risk Manager | λ Forensics AI Investment Firm"
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="Evaluate without executing trades")
    args = parser.parse_args()

    print()
    print("  λ Forensics — AI Investment Firm")
    print("  ─────────────────────────────────")
    print("  Agent: Δ Delta — Risk Manager")
    if args.dry_run:
        print("  Mode: DRY RUN (no execution)")
    else:
        print("  Mode: LIVE (trades will execute)")
    print()

    result = run(execute=not args.dry_run)

    s = result.get("summary", {})
    approved = s.get("approved", 0) + s.get("reduced", 0)
    blocked = s.get("blocked", 0)

    print()
    if approved:
        print(f"  ✅ {approved} trade(s) executed → portfolio updated")
        print(f"  💰 Total deployed: ${s.get('total_deployed', 0):,.0f}")
    if blocked:
        print(f"  ❌ {blocked} trade(s) blocked → Rejection Cascade active")
    print(f"  📄 Decisions: data/internal/decisions.json")
    print(f"  💼 Portfolio: data/internal/portfolio.json")
    print()
