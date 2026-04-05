#!/usr/bin/env python3
"""
λ Forensics — AI Investment Firm
Run Iota — Auditor

Usage:
  python run_iota.py

Prerequisiti: tutti gli altri agenti devono aver già prodotto i loro file.
Iota legge tutto e genera: audit log, meeting minutes, performance report.
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from agents.iota_auditor import run
except ImportError:
    from iota_auditor import run

if __name__ == "__main__":
    print()
    print("  λ Forensics — AI Investment Firm")
    print("  ─────────────────────────────────")
    print("  Agent: Ι Iota — Auditor")
    print()

    result = run()

    minutes = result.get("meeting_minutes")
    report = result.get("performance_report", {})

    print()
    if minutes:
        print(f"  📋 Minutes: data/internal/meetings/{minutes['meeting_id']}.json")
    print(f"  📊 Report: data/internal/reports/{report.get('report_id', '?')}.json")
    print(f"  📝 Audit log: data/internal/audit.jsonl")
    print(f"  🏆 Agent scores: data/internal/agent_scores.json")
    print()
