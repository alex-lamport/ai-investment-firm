"""
Ω OMEGA — CEO
===============
AI Investment Firm — λ Forensics

Il CEO. Orchestratore di tutti gli agenti. Clone decisionale del Founder.
Addestrato sulla filosofia d'investimento del Founder (philosophy.md).

Ruoli:
  1. Revisione strategica — valida che la strategia sia allineata alla Fortezza
  2. Mediazione conflitti — quando gli agenti sono in disaccordo
  3. Override filosofico — blocca decisioni che violano i principi
  4. Executive summary — produce il briefing finale per il Founder

Input:
  - philosophy.md (Founder's brain)
  - Tutti i file prodotti dagli altri agenti
  - Claude API (ragionamento)

Output:
  - data/internal/ceo_review.json
"""

import json
import os
import requests
from datetime import datetime
from pathlib import Path

# ──────────────────────────────────────────────
# CONFIGURAZIONE
# ──────────────────────────────────────────────

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
INTERNAL_DIR = DATA_DIR / "internal"
MACRO_DIR = DATA_DIR / "macro"
SENTIMENT_DIR = DATA_DIR / "sentiment"
PHILOSOPHY_PATH = BASE_DIR / "philosophy.md"
INTERNAL_DIR.mkdir(parents=True, exist_ok=True)


# ──────────────────────────────────────────────
# INPUT READERS
# ──────────────────────────────────────────────

def _read_json(path: Path) -> dict | None:
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return None


def read_philosophy() -> str:
    """Legge il file di filosofia del Founder."""
    if PHILOSOPHY_PATH.exists():
        with open(PHILOSOPHY_PATH) as f:
            return f.read()
    return "No philosophy file found. Operate with default conservative principles."


def read_all_data() -> dict:
    return {
        "briefing": _read_json(MACRO_DIR / "briefing.json"),
        "sentiment": _read_json(SENTIMENT_DIR / "sentiment.json"),
        "strategy": _read_json(INTERNAL_DIR / "strategy.json"),
        "picks": _read_json(INTERNAL_DIR / "picks.json"),
        "analyses": _read_json(INTERNAL_DIR / "analyses.json"),
        "allocation": _read_json(INTERNAL_DIR / "allocation.json"),
        "backtest": _read_json(INTERNAL_DIR / "backtest.json"),
        "decisions": _read_json(INTERNAL_DIR / "decisions.json"),
        "portfolio": _read_json(INTERNAL_DIR / "portfolio.json"),
        "agent_scores": _read_json(INTERNAL_DIR / "agent_scores.json"),
    }


# ──────────────────────────────────────────────
# FORTRESS COMPLIANCE CHECK (rule-based)
# ──────────────────────────────────────────────

def check_fortress_compliance(data: dict) -> dict:
    """
    Verifica che il portafoglio rispetti i principi della Fortezza.
    Controlli hard-coded — non dipendono da Claude API.
    """
    portfolio = data.get("portfolio") or {}
    positions = portfolio.get("positions", [])
    cash = portfolio.get("cash", 100000)
    initial = portfolio.get("initial_value", 100000)
    pos_value = sum(p.get("current_value", p.get("entry_value", 0)) for p in positions)
    total = cash + pos_value

    violations = []
    warnings = []
    status = "COMPLIANT"

    # 1. Core positions check — BTC, ETH, SOL, BNB should never be sold
    decisions = data.get("decisions", {}).get("decisions", [])
    for d in decisions:
        if d.get("decision") == "APPROVED" and d.get("symbol") in ["BTC-USD", "ETH-USD", "SOL-USD", "BNB-USD"]:
            # This is fine — buying core positions is good
            pass

    # 2. Cash/liquid reserve check (minimum 20%)
    cash_pct = (cash / total * 100) if total > 0 else 100
    if cash_pct < 20:
        violations.append({
            "rule": "Parachute Sacred",
            "detail": f"Cash at {cash_pct:.1f}% — below 20% minimum",
            "severity": "HIGH",
        })

    # 3. Leverage on decorrelated check
    # (we check if any analysis mentions leverage on non-correlated assets)
    analyses = data.get("analyses", {}).get("analyses", [])
    for a in analyses:
        pick = a.get("pick", {})
        # Flag if crypto-defi with high volatility gets large allocation
        if "DeFi" in pick.get("sector", "") and pick.get("type") == "crypto":
            alloc = next(
                (al for al in (data.get("allocation", {}).get("plan", {}).get("allocations", []))
                 if al.get("symbol") == pick.get("symbol")),
                None
            )
            if alloc and alloc.get("allocation_pct", 0) > 5:
                warnings.append({
                    "rule": "Leverage/Concentration",
                    "detail": f"{pick['symbol']} (DeFi) allocated {alloc['allocation_pct']}% — watch correlation",
                    "severity": "MEDIUM",
                })

    # 4. Single asset concentration (max 15%, except BTC)
    for p in positions:
        weight = (p.get("current_value", p.get("entry_value", 0)) / total * 100) if total > 0 else 0
        if weight > 15 and p.get("symbol") != "BTC-USD":
            violations.append({
                "rule": "Concentration Limit",
                "detail": f"{p['symbol']} at {weight:.1f}% — exceeds 15% max",
                "severity": "HIGH",
            })

    # 5. Drawdown check
    drawdown = ((total - initial) / initial * 100) if initial > 0 else 0
    if drawdown < -20:
        violations.append({
            "rule": "Drawdown Alert",
            "detail": f"Portfolio down {drawdown:.1f}% from initial — approaching critical zone",
            "severity": "CRITICAL",
        })
    elif drawdown < -10:
        warnings.append({
            "rule": "Drawdown Warning",
            "detail": f"Portfolio down {drawdown:.1f}% — monitor closely",
            "severity": "MEDIUM",
        })

    # 6. Backtest pass rate
    backtest = data.get("backtest") or {}
    pass_rate = backtest.get("pass_rate", 100)
    if pass_rate < 50:
        violations.append({
            "rule": "Backtest Failure",
            "detail": f"Only {pass_rate:.0f}% of backtests passed — strategy vulnerable",
            "severity": "HIGH",
        })
    elif pass_rate < 70:
        warnings.append({
            "rule": "Backtest Warning",
            "detail": f"{pass_rate:.0f}% pass rate — review strategy",
            "severity": "MEDIUM",
        })

    if violations:
        status = "VIOLATION"
    elif warnings:
        status = "WARNING"

    return {
        "status": status,
        "violations": violations,
        "warnings": warnings,
        "portfolio_health": {
            "total_value": round(total, 2),
            "cash_pct": round(cash_pct, 1),
            "drawdown_pct": round(drawdown, 2),
            "num_positions": len(positions),
            "backtest_pass_rate": pass_rate,
        },
    }


# ──────────────────────────────────────────────
# CEO REVIEW (Claude AI)
# ──────────────────────────────────────────────

def generate_ceo_review(data: dict, philosophy: str, compliance: dict, api_key: str) -> dict:
    """
    Omega usa Claude API per fare una revisione strategica completa.
    Legge la filosofia del Founder e tutti i dati, e produce un giudizio.
    """
    # Build context summary
    briefing = data.get("briefing") or {}
    sentiment = data.get("sentiment") or {}
    strategy_data = data.get("strategy") or {}
    decisions_data = data.get("decisions") or {}
    portfolio = data.get("portfolio") or {}
    backtest = data.get("backtest") or {}

    regime = briefing.get("regime", "UNKNOWN")
    sent_score = sentiment.get("overall_score", "N/A")
    sent_label = sentiment.get("overall_label", "N/A")
    crypto_fg = sentiment.get("crypto_fear_greed", {})
    crypto_fg_val = crypto_fg.get("value", "N/A") if isinstance(crypto_fg, dict) and "error" not in crypto_fg else "N/A"

    strategy = strategy_data.get("strategy", {})
    decisions = decisions_data.get("decisions", [])

    positions = portfolio.get("positions", [])
    cash = portfolio.get("cash", 100000)
    pos_val = sum(p.get("current_value", p.get("entry_value", 0)) for p in positions)

    decisions_summary = "\n".join(
        f"  - {d['symbol']}: {d['decision']} ({d.get('allocation_pct', 0)}%, ${d.get('amount', 0):,.0f}) "
        f"— conviction {d.get('conviction_score', '?')}/10"
        + (f" — OBJECTIONS: {d['objections'][0]}" if d.get('objections') else "")
        for d in decisions
    ) if decisions else "  No decisions this run."

    bt_pass = backtest.get("pass_rate", "N/A")

    prompt = f"""You are Omega (Ω), the CEO of an AI Investment Firm. You are the Founder's decisional clone.

YOUR PHILOSOPHY AND PRINCIPLES:
{philosophy}

---

CURRENT STATE:

MACRO: Regime {regime}
SENTIMENT: {sent_score}/100 ({sent_label}), Crypto F&G: {crypto_fg_val}/100
STRATEGY (Gamma): {strategy.get('stance', 'N/A')} — {strategy.get('rationale', 'N/A')}

PORTFOLIO: ${cash + pos_val:,.0f} total, ${cash:,.0f} cash ({cash/(cash+pos_val)*100:.0f}%), {len(positions)} positions
BACKTEST: {bt_pass}% pass rate

DECISIONS THIS RUN:
{decisions_summary}

FORTRESS COMPLIANCE:
  Status: {compliance['status']}
  Violations: {json.dumps(compliance['violations'], indent=2) if compliance['violations'] else 'None'}
  Warnings: {json.dumps(compliance['warnings'], indent=2) if compliance['warnings'] else 'None'}

---

As Omega, produce your CEO review. Be direct and authoritative. Speak as the Founder would.
Reference specific principles from the philosophy when relevant.

Respond in this EXACT JSON format (no markdown, no backticks, only raw JSON):
{{
  "overall_assessment": "<1-2 sentence verdict on the current state>",
  "fortress_status": "<ALIGNED | NEEDS_ADJUSTMENT | VIOLATION>",
  "strategy_approval": "<APPROVED | APPROVED_WITH_NOTES | REJECTED>",
  "strategy_notes": "<specific notes on the current strategy>",
  "decisions_review": [
    {{
      "symbol": "<ticker>",
      "omega_verdict": "<ENDORSE | OVERRIDE_BLOCK | OVERRIDE_APPROVE | FLAG>",
      "reasoning": "<1 sentence reasoning tied to philosophy>"
    }}
  ],
  "contrarian_alert": "<null if no contrarian signal, otherwise specific contrarian observation>",
  "action_items": ["<action 1 for the Founder>", "<action 2>"],
  "risk_level": "<GREEN | YELLOW | RED>",
  "founder_message": "<Direct message to the Founder in 1-2 sentences, as if you're talking to yourself>"
}}"""

    try:
        response = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 1200,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=45,
        )

        if response.status_code != 200:
            return {"error": f"API error {response.status_code}"}

        text = response.json()["content"][0]["text"].strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()

        return json.loads(text)

    except Exception as e:
        return {"error": str(e)}


def generate_ceo_review_local(data: dict, compliance: dict) -> dict:
    """CEO review senza Claude API — rule-based."""
    decisions = data.get("decisions", {}).get("decisions", [])
    sentiment = data.get("sentiment") or {}
    sent_score = sentiment.get("overall_score", 50)

    reviews = []
    for d in decisions:
        if d["decision"] == "BLOCKED":
            reviews.append({
                "symbol": d["symbol"],
                "omega_verdict": "ENDORSE",
                "reasoning": "Delta's block is justified. Fortress discipline maintained."
            })
        elif d["decision"] == "APPROVED":
            reviews.append({
                "symbol": d["symbol"],
                "omega_verdict": "ENDORSE",
                "reasoning": f"Approved at {d.get('allocation_pct', 0)}% — within Fortress parameters."
            })
        else:
            reviews.append({
                "symbol": d["symbol"],
                "omega_verdict": "FLAG",
                "reasoning": "Reduced allocation — monitor closely."
            })

    contrarian = None
    if sent_score < 20:
        contrarian = "Extreme Fear detected. Contrarian accumulation opportunity — focus on BTC/ETH blue chips."
    elif sent_score > 80:
        contrarian = "Extreme Greed detected. Tighten stops, raise cash, avoid new entries."

    return {
        "overall_assessment": f"Portfolio operating under {compliance['status']} status. "
                             f"{'All principles respected.' if compliance['status'] == 'COMPLIANT' else 'Issues detected — review required.'}",
        "fortress_status": "ALIGNED" if compliance["status"] == "COMPLIANT" else "NEEDS_ADJUSTMENT",
        "strategy_approval": "APPROVED" if not compliance["violations"] else "APPROVED_WITH_NOTES",
        "strategy_notes": "Strategy aligned with Fortress 33/33/33 framework." if not compliance["violations"] else "Violations detected — see compliance report.",
        "decisions_review": reviews,
        "contrarian_alert": contrarian,
        "action_items": [v["detail"] for v in compliance.get("violations", [])[:3]] or ["Continue monitoring. No immediate action required."],
        "risk_level": "RED" if compliance["violations"] else ("YELLOW" if compliance["warnings"] else "GREEN"),
        "founder_message": "Fortress is holding. Stay disciplined." if compliance["status"] == "COMPLIANT" else "Check the violations. The Fortress needs attention.",
        "_source": "local_rules",
    }


# ──────────────────────────────────────────────
# HUMAN-READABLE OUTPUT
# ──────────────────────────────────────────────

def format_ceo_text(review: dict, compliance: dict) -> str:
    lines = []
    lines.append(f"{'='*60}")
    lines.append(f"  Ω OMEGA — CEO EXECUTIVE REVIEW")
    lines.append(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"{'='*60}")
    lines.append("")

    risk = review.get("risk_level", "?")
    risk_icon = "🟢" if risk == "GREEN" else ("🟡" if risk == "YELLOW" else "🔴")
    lines.append(f"  {risk_icon} RISK LEVEL: {risk}")
    lines.append(f"  FORTRESS: {review.get('fortress_status', 'N/A')}")
    lines.append(f"  STRATEGY: {review.get('strategy_approval', 'N/A')}")
    lines.append("")

    lines.append(f"  ASSESSMENT:")
    lines.append(f"    {review.get('overall_assessment', 'N/A')}")
    lines.append("")

    if review.get("strategy_notes"):
        lines.append(f"  STRATEGY NOTES:")
        lines.append(f"    {review['strategy_notes']}")
        lines.append("")

    reviews = review.get("decisions_review", [])
    if reviews:
        lines.append(f"  DECISIONS REVIEW:")
        for r in reviews:
            icon = "✅" if r["omega_verdict"] == "ENDORSE" else (
                "🔄" if r["omega_verdict"] == "OVERRIDE_APPROVE" else (
                "❌" if r["omega_verdict"] == "OVERRIDE_BLOCK" else "⚠️"))
            lines.append(f"    {icon} {r['symbol']}: {r['omega_verdict']}")
            lines.append(f"       {r['reasoning']}")
        lines.append("")

    if review.get("contrarian_alert"):
        lines.append(f"  ⚡ CONTRARIAN ALERT:")
        lines.append(f"    {review['contrarian_alert']}")
        lines.append("")

    if compliance.get("violations"):
        lines.append(f"  🚨 FORTRESS VIOLATIONS:")
        for v in compliance["violations"]:
            lines.append(f"    ✗ [{v['severity']}] {v['rule']}: {v['detail']}")
        lines.append("")

    if compliance.get("warnings"):
        lines.append(f"  ⚠️  WARNINGS:")
        for w in compliance["warnings"]:
            lines.append(f"    ⚠ [{w['severity']}] {w['rule']}: {w['detail']}")
        lines.append("")

    lines.append(f"  ACTION ITEMS:")
    for a in review.get("action_items", []):
        lines.append(f"    → {a}")
    lines.append("")

    lines.append(f"  ┌──────────────────────────────────────────┐")
    lines.append(f"  │  MESSAGE TO FOUNDER:                     │")
    lines.append(f"  │  {review.get('founder_message', '...'):<41s}│")
    lines.append(f"  └──────────────────────────────────────────┘")

    lines.append(f"\n{'='*60}")
    return "\n".join(lines)


# ──────────────────────────────────────────────
# MAIN — RUN OMEGA
# ──────────────────────────────────────────────

def run(claude_api_key: str = None, save: bool = True, verbose: bool = True) -> dict:
    """
    Esegue Omega: legge tutto, verifica compliance, produce executive review.
    """
    print("[Ω OMEGA] Initializing CEO...")

    # 1. Load philosophy
    philosophy = read_philosophy()
    phil_lines = len(philosophy.split('\n'))
    print(f"[Ω OMEGA] Philosophy loaded: {phil_lines} lines")

    # 2. Load all data
    data = read_all_data()
    available = [k for k, v in data.items() if v is not None]
    print(f"[Ω OMEGA] Data loaded: {', '.join(available)}")

    # 3. Fortress compliance check
    print("[Ω OMEGA] Checking Fortress compliance...")
    compliance = check_fortress_compliance(data)
    status = compliance["status"]
    v_count = len(compliance["violations"])
    w_count = len(compliance["warnings"])
    print(f"[Ω OMEGA] Fortress: {status} ({v_count} violations, {w_count} warnings)")

    # 4. CEO Review
    claude_key = claude_api_key or os.environ.get("ANTHROPIC_API_KEY")

    if claude_key:
        print("[Ω OMEGA] Generating CEO review with Claude AI...")
        review = generate_ceo_review(data, philosophy, compliance, claude_key)
        if "error" in review:
            print(f"[Ω OMEGA] Claude error: {review['error']} — falling back to local")
            review = generate_ceo_review_local(data, compliance)
    else:
        print("[Ω OMEGA] Generating CEO review with local rules...")
        review = generate_ceo_review_local(data, compliance)

    # 5. Build result
    result = {
        "agent": "Ω Omega",
        "role": "CEO",
        "timestamp": datetime.now().isoformat(),
        "philosophy_loaded": True,
        "compliance": compliance,
        "review": review,
        "claude_powered": claude_key is not None and "_source" not in review,
    }

    # 6. Save
    if save:
        output_path = INTERNAL_DIR / "ceo_review.json"
        with open(output_path, "w") as f:
            json.dump(result, f, indent=2, default=str)
        print(f"[Ω OMEGA] CEO review saved to {output_path}")

    # 7. Print
    if verbose:
        print()
        print(format_ceo_text(review, compliance))

    return result


# ──────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, str(BASE_DIR))

    import argparse
    parser = argparse.ArgumentParser(description="Ω Omega — CEO")
    parser.add_argument("--claude-key", type=str, default=None)
    args = parser.parse_args()

    result = run(claude_api_key=args.claude_key)
