#!/usr/bin/env python3
"""
λ Forensics — AI Investment Firm
Run Beta — Analyst

Usage:
  python run_beta.py                                  # analisi locale (senza Claude API)
  python run_beta.py --claude-key YOUR_KEY             # con Claude API (memo AI-powered)
  ANTHROPIC_API_KEY=xxx python run_beta.py              # via env var

Prerequisiti:
  1. run_zeta.py  → genera data/macro/briefing.json
  2. run_alpha.py → genera data/internal/picks.json
  3. run_beta.py  → analizza i pick e produce data/internal/analyses.json
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from agents.beta_analyst import run
except ImportError:
    from beta_analyst import run

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Β Beta — Analyst | λ Forensics AI Investment Firm"
    )
    parser.add_argument("--claude-key", type=str, default=None)
    args = parser.parse_args()

    claude_key = args.claude_key or os.environ.get("ANTHROPIC_API_KEY")

    print()
    print("  λ Forensics — AI Investment Firm")
    print("  ─────────────────────────────────")
    print("  Agent: Β Beta — Analyst")
    if claude_key:
        print("  Mode: Claude AI-powered memos")
    else:
        print("  Mode: Local rule-based analysis")
        print("  Tip: set ANTHROPIC_API_KEY for AI-powered memos")
    print()

    result = run(claude_api_key=claude_key)

    analyses = result.get("analyses", [])
    buys = sum(1 for a in analyses if a["memo"].get("recommendation") in ("BUY", "STRONG BUY"))

    print()
    if buys:
        print(f"  ✅ {buys} BUY recommendation(s) → ready for Delta (Risk Manager)")
    else:
        print(f"  ⚠️  No BUY recommendations. Delta may have nothing to approve.")
    print()
