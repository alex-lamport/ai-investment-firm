#!/usr/bin/env python3
"""
λ Forensics — AI Investment Firm
═══════════════════════════════════
MASTER PIPELINE — Runs all agents in sequence

  Ζ Zeta  → Macro Sentinel (FRED + yfinance)
  Α Alpha → Stock Picker + Crypto Screener
  Β Beta  → Analyst (fundamentals + optional Claude AI)
  Δ Delta → Risk Manager (approve/reduce/block + execute)

Usage:
  python run_pipeline.py --fred-key KEY                    # full pipeline, local analysis
  python run_pipeline.py --fred-key KEY --claude-key KEY   # full pipeline, AI-powered memos
  python run_pipeline.py --dry-run                         # no trade execution

Environment variables (alternative to flags):
  FRED_API_KEY=xxx
  ANTHROPIC_API_KEY=xxx
"""

import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="λ Forensics — AI Investment Firm | Full Pipeline"
    )
    parser.add_argument("--fred-key", type=str, default=None)
    parser.add_argument("--claude-key", type=str, default=None)
    parser.add_argument("--dry-run", action="store_true",
                        help="Don't execute trades")
    parser.add_argument("--exclude", nargs="*", default=[],
                        help="Symbols to exclude from Alpha picks")

    args = parser.parse_args()

    fred_key = args.fred_key or os.environ.get("FRED_API_KEY")
    claude_key = args.claude_key or os.environ.get("ANTHROPIC_API_KEY")

    print()
    print("  ╔═══════════════════════════════════════════╗")
    print("  ║   λ Forensics — AI Investment Firm        ║")
    print("  ║   Full Pipeline Execution                 ║")
    print("  ╚═══════════════════════════════════════════╝")
    print()
    print(f"  FRED API:    {'✅ configured' if fred_key else '❌ not set'}")
    print(f"  Claude API:  {'✅ AI-powered memos' if claude_key else '⚠️  local analysis'}")
    print(f"  Execution:   {'DRY RUN' if args.dry_run else 'LIVE'}")
    print()
    print("  ─────────────────────────────────────────────")

    start = time.time()

    # ══════════════════════════════════════════
    # PHASE 1: Ζ ZETA — Macro Sentinel
    # ══════════════════════════════════════════
    print()
    print("  ┌─ PHASE 1: Ζ Zeta — Macro Sentinel ──────")
    print("  │")

    from agents.zeta_macro import run as run_zeta
    zeta_result = run_zeta(fred_api_key=fred_key, verbose=False)

    regime = zeta_result.get("regime", "NEUTRAL")
    confidence = zeta_result.get("regime_confidence", "?")
    alerts = zeta_result.get("alerts", [])

    print(f"  │ Regime: {regime} (confidence: {confidence}%)")
    if alerts:
        for a in alerts:
            print(f"  │ ⚠️  {a}")
    print(f"  └─ ✅ Briefing saved")
    print()

    # ══════════════════════════════════════════
    # PHASE 2: Η ETA — Sentiment Analyst
    # ══════════════════════════════════════════
    print("  ┌─ PHASE 2: Η Eta — Sentiment Analyst ────")
    print("  │")

    finnhub_key = os.environ.get("FINNHUB_API_KEY")
    from agents.eta_sentiment import run as run_eta
    eta_result = run_eta(finnhub_key=finnhub_key, verbose=False)

    sentiment_score = eta_result.get("overall_score", "?")
    sentiment_label = eta_result.get("overall_label", "?")
    contrarian = eta_result.get("contrarian_signal")

    cfg = eta_result.get("crypto_fear_greed", {})
    crypto_fg_val = cfg.get("value", "?") if "error" not in cfg else "N/A"

    print(f"  │ Overall Sentiment: {sentiment_score}/100 ({sentiment_label})")
    print(f"  │ Crypto F&G: {crypto_fg_val}/100")
    print(f"  │ Stock F&G: {eta_result.get('stock_fear_greed', {}).get('composite_score', '?')}/100")
    if contrarian:
        print(f"  │ ⚡ {contrarian}")
    print(f"  └─ ✅ Sentiment report saved")
    print()

    # ══════════════════════════════════════════
    # PHASE 3: Γ GAMMA — Strategist
    # ══════════════════════════════════════════
    print("  ┌─ PHASE 3: Γ Gamma — Strategist ─────────")
    print("  │")

    from agents.gamma_strategist import run as run_gamma
    gamma_result = run_gamma(claude_api_key=claude_key, verbose=False)

    g_strategy = gamma_result.get("strategy", {})
    stance = g_strategy.get("stance", "N/A")
    risk_app = g_strategy.get("risk_appetite", "N/A")
    crypto_stance = g_strategy.get("crypto_stance", "N/A")[:60]
    ai_mode = "Claude AI" if gamma_result.get("claude_powered") else "local rules"

    print(f"  │ Stance: {stance}")
    print(f"  │ Risk Appetite: {risk_app}")
    print(f"  │ Crypto: {crypto_stance}")
    print(f"  │ Mode: {ai_mode}")
    for action in g_strategy.get("actions", [])[:3]:
        print(f"  │   → {action[:70]}")
    print(f"  └─ ✅ Strategy saved")
    print()

    # ══════════════════════════════════════════
    # PHASE 4: Α ALPHA — Stock Picker
    # ══════════════════════════════════════════
    print("  ┌─ PHASE 4: Α Alpha — Stock Picker ───────")
    print("  │")

    from agents.alpha_picker import run as run_alpha
    alpha_result = run_alpha(existing_positions=args.exclude, verbose=False)

    picks = alpha_result.get("picks", [])
    total = alpha_result.get("total_scanned", 0)

    print(f"  │ Scanned: {total} assets")
    print(f"  │ Picks: {len(picks)}")
    for p in picks:
        icon = "📈" if p["type"] == "stock" else "🪙"
        print(f"  │   {icon} {p['symbol']} — score {p['score']:.1f} — {p['reasons'][0] if p['reasons'] else 'N/A'}")
    print(f"  └─ ✅ Picks saved")
    print()

    if not picks:
        print("  ⚠️  No picks generated — pipeline stops here.")
        print(f"  Total time: {time.time() - start:.1f}s")
        return

    # ══════════════════════════════════════════
    # PHASE 5: Β BETA — Analyst
    # ══════════════════════════════════════════
    print("  ┌─ PHASE 5: Β Beta — Analyst ─────────────")
    print("  │")

    from agents.beta_analyst import run as run_beta
    beta_result = run_beta(claude_api_key=claude_key, verbose=False)

    analyses = beta_result.get("analyses", [])
    summary = beta_result.get("summary", {})

    for a in analyses:
        memo = a["memo"]
        sym = a["pick"]["symbol"]
        score = memo.get("conviction_score", "?")
        rec = memo.get("recommendation", "?")
        rec_icon = "✅" if rec in ("BUY", "STRONG BUY") else ("⚠️" if rec == "HOLD" else "❌")
        print(f"  │   {rec_icon} {sym}: {rec} (conviction {score}/10)")
    
    mode = "Claude AI" if beta_result.get("claude_powered") else "local rules"
    print(f"  │ Mode: {mode}")
    print(f"  └─ ✅ Analyses saved")
    print()

    # ══════════════════════════════════════════
    # PHASE 6: Θ THETA — Portfolio Allocator
    # ══════════════════════════════════════════
    print("  ┌─ PHASE 6: Θ Theta — Allocator ──────────")
    print("  │")

    from agents.theta_allocator import run as run_theta
    theta_result = run_theta(verbose=False)

    t_plan = theta_result.get("plan", {})
    t_allocs = t_plan.get("allocations", [])
    t_sized = [a for a in t_allocs if a.get("amount", 0) > 0]
    t_skipped = [a for a in t_allocs if a.get("skip_reason")]
    t_corr = t_plan.get("correlations", {}).get("high_pairs", [])
    t_rebal = t_plan.get("rebalance_suggestions", [])

    for a in t_sized:
        print(f"  │   {a['symbol']}: {a['allocation_pct']}% = ${a['amount']:,.0f} (Kelly {a['kelly_raw_pct']:.1f}%)")
    for a in t_skipped:
        print(f"  │   {a['symbol']}: SKIPPED — {a['skip_reason']}")
    if t_corr:
        for c in t_corr:
            print(f"  │   ⚠️  Correlation: {c['pair'][0]} ↔ {c['pair'][1]} = {c['correlation']}")
    if t_rebal:
        print(f"  │ Rebalancing: {len(t_rebal)} sector(s) off-target")
    print(f"  └─ ✅ Allocation plan saved")
    print()

    # ══════════════════════════════════════════
    # PHASE 7: Ε EPSILON — Market Simulator
    # ══════════════════════════════════════════
    print("  ┌─ PHASE 7: Ε Epsilon — Simulator ────────")
    print("  │")

    from agents.epsilon_simulator import run as run_epsilon
    epsilon_result = run_epsilon(verbose=False)

    e_pass_rate = epsilon_result.get("pass_rate", 0)
    e_passed = epsilon_result.get("tests_passed", 0)
    e_total = epsilon_result.get("tests_total", 0)
    e_overall = epsilon_result.get("overall_passed", False)

    e_icon = "✅" if e_overall else "⚠️"
    print(f"  │ {e_icon} Pass rate: {e_pass_rate:.0f}% ({e_passed}/{e_total} tests)")

    mc = epsilon_result.get("monte_carlo", {})
    if mc and "error" not in mc:
        print(f"  │ Monte Carlo: median {mc.get('median_return', '?'):+.1f}%, P(loss) {mc.get('probability_of_loss', '?')}%")

    for h in epsilon_result.get("historical_backtests", []):
        if "error" not in h:
            h_icon = "✅" if h.get("passed") else "❌"
            print(f"  │   {h_icon} {h['label']}: {h['portfolio_avg_return']:+.1f}%")

    print(f"  └─ ✅ Backtest results saved")
    print()

    # ══════════════════════════════════════════
    # PHASE 8: Δ DELTA — Risk Manager
    # ══════════════════════════════════════════
    print("  ┌─ PHASE 8: Δ Delta — Risk Manager ───────")
    print("  │")

    from agents.delta_risk import run as run_delta
    delta_result = run_delta(execute=not args.dry_run, verbose=False)

    decisions = delta_result.get("decisions", [])
    d_summary = delta_result.get("summary", {})

    for d in decisions:
        if d["decision"] == "APPROVED":
            print(f"  │   ✅ {d['symbol']}: APPROVED — {d['allocation_pct']}% (${d['amount']:,.0f})")
        elif d["decision"] == "REDUCED":
            print(f"  │   ⚠️  {d['symbol']}: REDUCED — {d['allocation_pct']}% (${d['amount']:,.0f})")
            for w in d["warnings"]:
                print(f"  │      └─ {w}")
        else:
            print(f"  │   ❌ {d['symbol']}: BLOCKED")
            for obj in d["objections"][:2]:
                print(f"  │      └─ {obj}")

    deployed = d_summary.get("total_deployed", 0)
    exec_mode = "DRY RUN" if args.dry_run else "EXECUTED"
    print(f"  │")
    print(f"  │ {exec_mode}: ${deployed:,.0f} deployed")
    print(f"  └─ ✅ Decisions saved")
    print()

    # ══════════════════════════════════════════
    # PHASE 9: Ι IOTA — Auditor
    # ══════════════════════════════════════════
    print("  ┌─ PHASE 9: Ι Iota — Auditor ─────────────")
    print("  │")

    from agents.iota_auditor import run as run_iota
    iota_result = run_iota(verbose=False)

    minutes = iota_result.get("meeting_minutes")
    perf_report = iota_result.get("performance_report", {})

    if minutes:
        vs = minutes.get("vote_summary", {})
        print(f"  │ Minutes: {minutes['meeting_id']}")
        print(f"  │   Approved: {vs.get('approved', 0)} | Reduced: {vs.get('reduced', 0)} | Blocked: {vs.get('blocked', 0)}")
    print(f"  │ Report: {perf_report.get('report_id', 'N/A')}")

    agent_scores = iota_result.get("agent_scores", {})
    alpha_acc = agent_scores.get("alpha", {}).get("accuracy", 0)
    delta_br = agent_scores.get("delta", {}).get("block_rate", 0)
    print(f"  │ Agent Scores: Alpha {alpha_acc:.0f}% approval | Delta {delta_br:.0f}% block rate")
    print(f"  └─ ✅ Audit complete")
    print()

    # ══════════════════════════════════════════
    # PHASE 10: Ω OMEGA — CEO
    # ══════════════════════════════════════════
    print("  ┌─ PHASE 10: Ω Omega — CEO ───────────────")
    print("  │")

    from agents.omega_ceo import run as run_omega
    omega_result = run_omega(claude_api_key=claude_key, verbose=False)

    o_review = omega_result.get("review", {})
    o_compliance = omega_result.get("compliance", {})
    o_risk = o_review.get("risk_level", "?")
    o_fortress = o_review.get("fortress_status", "?")
    o_strategy = o_review.get("strategy_approval", "?")
    o_msg = o_review.get("founder_message", "")
    o_contrarian = o_review.get("contrarian_alert")
    o_mode = "Claude AI" if omega_result.get("claude_powered") else "local rules"

    risk_icon = "🟢" if o_risk == "GREEN" else ("🟡" if o_risk == "YELLOW" else "🔴")
    print(f"  │ {risk_icon} Risk: {o_risk} | Fortress: {o_fortress}")
    print(f"  │ Strategy: {o_strategy}")
    if o_contrarian:
        print(f"  │ ⚡ {o_contrarian[:70]}")
    print(f"  │ Mode: {o_mode}")
    print(f"  │")
    print(f"  │ 💬 \"{o_msg}\"")
    print(f"  └─ ✅ CEO review complete")

    # ══════════════════════════════════════════
    # SUMMARY
    # ══════════════════════════════════════════
    elapsed = time.time() - start

    print()
    print("  ╔═══════════════════════════════════════════╗")
    print("  ║   PIPELINE COMPLETE                       ║")
    print("  ╠═══════════════════════════════════════════╣")
    print(f"  ║   Regime:     {regime:<28s} ║")
    print(f"  ║   Sentiment:  {str(sentiment_score) + '/100 (' + sentiment_label + ')':<28s} ║")
    print(f"  ║   Scanned:    {total:<28d} ║")
    print(f"  ║   Picked:     {len(picks):<28d} ║")
    print(f"  ║   Approved:   {d_summary.get('approved', 0):<28d} ║")
    print(f"  ║   Reduced:    {d_summary.get('reduced', 0):<28d} ║")
    print(f"  ║   Blocked:    {d_summary.get('blocked', 0):<28d} ║")
    print(f"  ║   Deployed:   ${deployed:<27,.0f} ║")
    print(f"  ║   Time:       {elapsed:<27.1f}s ║")
    print("  ╚═══════════════════════════════════════════╝")
    print()
    print("  Files:")
    print("    data/macro/briefing.json        ← Zeta")
    print("    data/sentiment/sentiment.json   ← Eta")
    print("    data/internal/strategy.json     ← Gamma")
    print("    data/internal/picks.json        ← Alpha")
    print("    data/internal/analyses.json     ← Beta")
    print("    data/internal/allocation.json   ← Theta")
    print("    data/internal/backtest.json    ← Epsilon")
    print("    data/internal/decisions.json    ← Delta")
    print("    data/internal/portfolio.json    ← Portfolio")
    print("    data/internal/meetings/         ← Iota (minutes)")
    print("    data/internal/reports/          ← Iota (reports)")
    print("    data/internal/audit.jsonl       ← Iota (audit log)")
    print("    data/internal/ceo_review.json   ← Omega")
    print("    philosophy.md                   ← Founder's brain")
    print()


if __name__ == "__main__":
    main()
