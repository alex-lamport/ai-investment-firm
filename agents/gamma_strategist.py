"""
Γ GAMMA — Strategist
======================
AI Investment Firm — λ Forensics

Sintetizza tutti gli input (Zeta macro, Eta sentiment, portfolio state)
in una strategia d'investimento coerente. Definisce: sector allocation,
growth vs value stance, crypto weight, risk appetite, e priorità.

Usa Claude API per ragionamento strategico — prende tutti i dati
degli altri agenti e produce una strategia che guida Alpha, Theta e Delta.

Input:
  - data/macro/briefing.json        (Zeta — regime, macro indicators)
  - data/sentiment/sentiment.json   (Eta — sentiment, F&G, contrarian)
  - data/internal/portfolio.json    (current positions, cash)
  - data/internal/agent_scores.json (agent performance history)

Output:
  - data/internal/strategy.json     (strategy document)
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
INTERNAL_DIR.mkdir(parents=True, exist_ok=True)

# Sector universe
SECTORS = {
    "Tech":       {"etf": "XLK", "risk": "high",   "cycle": "growth"},
    "Finance":    {"etf": "XLF", "risk": "medium",  "cycle": "value"},
    "Healthcare": {"etf": "XLV", "risk": "low",     "cycle": "defensive"},
    "Consumer":   {"etf": "XLY", "risk": "medium",  "cycle": "cyclical"},
    "Energy":     {"etf": "XLE", "risk": "high",    "cycle": "value"},
    "Media":      {"etf": "XLC", "risk": "medium",  "cycle": "growth"},
    "Auto":       {"etf": "CARZ","risk": "high",    "cycle": "cyclical"},
    "Crypto-L1":  {"etf": None,  "risk": "very_high","cycle": "speculative"},
    "Crypto-DeFi":{"etf": None,  "risk": "very_high","cycle": "speculative"},
    "Crypto-Infra":{"etf": None, "risk": "very_high","cycle": "speculative"},
}


# ──────────────────────────────────────────────
# INPUT READERS
# ──────────────────────────────────────────────

def _read_json(path: Path) -> dict | None:
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return None


def read_all_inputs() -> dict:
    return {
        "briefing": _read_json(MACRO_DIR / "briefing.json"),
        "sentiment": _read_json(SENTIMENT_DIR / "sentiment.json"),
        "portfolio": _read_json(INTERNAL_DIR / "portfolio.json"),
        "agent_scores": _read_json(INTERNAL_DIR / "agent_scores.json"),
        "decisions": _read_json(INTERNAL_DIR / "decisions.json"),
    }


# ──────────────────────────────────────────────
# STRATEGY ENGINE (rule-based)
# ──────────────────────────────────────────────

def build_strategy_local(inputs: dict) -> dict:
    """
    Costruisce una strategia basata su regole deterministiche.
    Usa regime + sentiment per determinare stance e allocazioni.
    """
    briefing = inputs.get("briefing") or {}
    sentiment = inputs.get("sentiment") or {}
    portfolio = inputs.get("portfolio") or {}

    regime = briefing.get("regime", "NEUTRAL")
    sent_score = sentiment.get("overall_score", 50)
    sent_label = sentiment.get("overall_label", "Neutral")
    contrarian = sentiment.get("contrarian_signal")

    crypto_fg = sentiment.get("crypto_fear_greed", {})
    crypto_fg_val = crypto_fg.get("value", 50) if isinstance(crypto_fg, dict) and "error" not in crypto_fg else 50

    # ── Stance ──
    if regime == "RISK-ON" and sent_score > 50:
        stance = "AGGRESSIVE GROWTH"
        risk_appetite = "high"
    elif regime == "RISK-OFF" or sent_score < 30:
        stance = "DEFENSIVE"
        risk_appetite = "low"
    elif sent_score > 70:
        stance = "CAUTIOUS — GREED ELEVATED"
        risk_appetite = "medium"
    elif sent_score < 35:
        stance = "CONTRARIAN ACCUMULATION"
        risk_appetite = "medium"
    else:
        stance = "BALANCED"
        risk_appetite = "medium"

    # ── Sector allocation ──
    sector_weights = {}
    if risk_appetite == "high":
        sector_weights = {"Tech": 30, "Finance": 10, "Healthcare": 10, "Consumer": 10, "Energy": 5, "Crypto": 15, "Cash": 20}
    elif risk_appetite == "low":
        sector_weights = {"Tech": 10, "Finance": 10, "Healthcare": 20, "Consumer": 15, "Energy": 5, "Crypto": 5, "Cash": 35}
    else:
        sector_weights = {"Tech": 20, "Finance": 10, "Healthcare": 15, "Consumer": 10, "Energy": 5, "Crypto": 10, "Cash": 30}

    # ── Crypto sub-strategy ──
    if crypto_fg_val <= 20:
        crypto_stance = "ACCUMULATE — extreme fear, contrarian opportunity"
        crypto_focus = ["BTC-USD", "ETH-USD", "SOL-USD"]  # blue chips only
    elif crypto_fg_val <= 40:
        crypto_stance = "SELECTIVE — fear present, quality picks only"
        crypto_focus = ["BTC-USD", "ETH-USD", "SOL-USD", "AAVE-USD", "LINK-USD"]
    elif crypto_fg_val >= 75:
        crypto_stance = "REDUCE EXPOSURE — greed elevated, take profits"
        crypto_focus = []
    else:
        crypto_stance = "MAINTAIN — neutral conditions"
        crypto_focus = ["BTC-USD", "ETH-USD", "SOL-USD"]

    # ── Factor tilt ──
    if regime == "RISK-ON":
        factor_tilt = "Growth + Momentum"
    elif regime == "RISK-OFF":
        factor_tilt = "Quality + Value"
    else:
        factor_tilt = "Balanced (Quality bias)"

    # ── Portfolio actions ──
    positions = portfolio.get("positions", [])
    cash = portfolio.get("cash", 100000)
    total = cash + sum(p.get("current_value", p.get("entry_value", 0)) for p in positions)
    cash_pct = (cash / total * 100) if total > 0 else 100

    actions = []
    target_cash = sector_weights.get("Cash", 25)

    if cash_pct > target_cash + 10:
        actions.append(f"DEPLOY CASH — current {cash_pct:.0f}% exceeds target {target_cash}%. Look for entries.")
    elif cash_pct < target_cash - 5:
        actions.append(f"RAISE CASH — current {cash_pct:.0f}% below target {target_cash}%. Trim positions.")

    if sent_score < 25:
        actions.append("CONTRARIAN: Extreme fear detected. Consider adding to quality positions.")
    elif sent_score > 80:
        actions.append("CONTRARIAN: Extreme greed detected. Consider taking profits on winners.")

    # Check sector concentration
    sector_exposure = {}
    for p in positions:
        s = p.get("sector", "Unknown")
        v = p.get("current_value", p.get("entry_value", 0))
        sector_exposure[s] = sector_exposure.get(s, 0) + (v / total * 100 if total > 0 else 0)

    for sector, weight in sector_exposure.items():
        target = sector_weights.get(sector, 10)
        if weight > target + 5:
            actions.append(f"OVERWEIGHT {sector} ({weight:.0f}% vs target {target}%) — consider trimming")

    if not actions:
        actions.append("Portfolio aligned with strategy. No immediate action required.")

    strategy = {
        "stance": stance,
        "risk_appetite": risk_appetite,
        "factor_tilt": factor_tilt,
        "sector_allocation": sector_weights,
        "crypto_stance": crypto_stance,
        "crypto_focus": crypto_focus,
        "target_cash_pct": target_cash,
        "actions": actions,
        "rationale": (
            f"Regime {regime} with sentiment at {sent_score}/100 ({sent_label}). "
            f"Crypto F&G at {crypto_fg_val}/100. "
            f"Strategy set to {stance} with {factor_tilt} factor tilt."
        ),
    }

    return strategy


# ──────────────────────────────────────────────
# STRATEGY ENGINE (Claude AI)
# ──────────────────────────────────────────────

def build_strategy_claude(inputs: dict, api_key: str) -> dict:
    """
    Usa Claude API per generare una strategia più sofisticata
    che ragiona su tutti i dati disponibili.
    """
    briefing = inputs.get("briefing") or {}
    sentiment = inputs.get("sentiment") or {}
    portfolio = inputs.get("portfolio") or {}
    scores = inputs.get("agent_scores") or {}

    # Build context
    regime = briefing.get("regime", "NEUTRAL")
    vix = briefing.get("market_snapshot", {}).get("vix", {}).get("price", "N/A") if briefing else "N/A"
    sp500 = briefing.get("market_snapshot", {}).get("sp500", {}).get("price", "N/A") if briefing else "N/A"
    btc = briefing.get("crypto_snapshot", {}).get("btc", {}).get("price", "N/A") if briefing else "N/A"

    sent_score = sentiment.get("overall_score", 50)
    sent_label = sentiment.get("overall_label", "Neutral")
    crypto_fg = sentiment.get("crypto_fear_greed", {})
    crypto_fg_val = crypto_fg.get("value", "N/A") if isinstance(crypto_fg, dict) and "error" not in crypto_fg else "N/A"
    contrarian = sentiment.get("contrarian_signal", "None")

    positions = portfolio.get("positions", [])
    cash = portfolio.get("cash", 100000)
    pos_value = sum(p.get("current_value", p.get("entry_value", 0)) for p in positions)
    total = cash + pos_value

    pos_summary = "\n".join(
        f"  - {p.get('symbol')}: ${p.get('current_value', p.get('entry_value', 0)):,.0f} ({p.get('sector')})"
        for p in positions
    ) if positions else "  No open positions"

    prompt = f"""You are Gamma, the Strategist of an AI Investment Firm. You synthesize all available data into a coherent investment strategy.

MACRO CONTEXT (from Zeta):
  Regime: {regime}
  VIX: {vix}
  S&P 500: {sp500}
  BTC: ${btc}

SENTIMENT (from Eta):
  Overall: {sent_score}/100 ({sent_label})
  Crypto Fear & Greed: {crypto_fg_val}/100
  Contrarian Signal: {contrarian}

PORTFOLIO:
  Total Value: ${total:,.0f}
  Cash: ${cash:,.0f} ({cash/total*100:.0f}%)
  Positions:
{pos_summary}

AGENT HISTORY:
  Alpha approval rate: {scores.get('alpha', {}).get('accuracy', 'N/A')}%
  Beta avg conviction: {scores.get('beta', {}).get('avg_conviction', 'N/A')}/10
  Delta block rate: {scores.get('delta', {}).get('block_rate', 'N/A')}%

---

Produce a strategy document. Be specific and actionable. Consider the macro regime, sentiment extremes, portfolio composition, and agent track record.

Respond in this EXACT JSON format (no markdown, no backticks, only raw JSON):
{{
  "stance": "<one-line stance: e.g. DEFENSIVE, AGGRESSIVE GROWTH, CONTRARIAN ACCUMULATION, BALANCED>",
  "risk_appetite": "<low | medium | high>",
  "factor_tilt": "<which factors to favor: Growth, Value, Quality, Momentum, or combination>",
  "sector_allocation": {{
    "Tech": <target % integer>,
    "Finance": <target % integer>,
    "Healthcare": <target % integer>,
    "Consumer": <target % integer>,
    "Energy": <target % integer>,
    "Crypto": <target % integer>,
    "Cash": <target % integer>
  }},
  "crypto_stance": "<specific stance on crypto with reasoning>",
  "crypto_focus": ["<top 3-5 crypto tickers to focus on, or empty if reducing>"],
  "target_cash_pct": <target cash percentage integer>,
  "actions": ["<action 1>", "<action 2>", "<action 3>"],
  "rationale": "<2-3 sentence strategic rationale>"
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
                "max_tokens": 1000,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=30,
        )

        if response.status_code != 200:
            return None

        data = response.json()
        text = data["content"][0]["text"].strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()

        return json.loads(text)

    except Exception as e:
        print(f"[Γ GAMMA] Claude API error: {e}")
        return None


# ──────────────────────────────────────────────
# DIRECTIVES GENERATOR
# ──────────────────────────────────────────────

def generate_directives(strategy: dict) -> dict:
    """
    Traduce la strategia in direttive concrete per Alpha, Theta, Delta.
    """
    risk = strategy.get("risk_appetite", "medium")
    stance = strategy.get("stance", "BALANCED")
    sector_alloc = strategy.get("sector_allocation", {})
    crypto_focus = strategy.get("crypto_focus", [])
    target_cash = strategy.get("target_cash_pct", 25)

    directives = {
        "alpha": {
            "preferred_sectors": [s for s, w in sector_alloc.items() if w >= 15 and s != "Cash"],
            "avoid_sectors": [s for s, w in sector_alloc.items() if w <= 5 and s != "Cash"],
            "crypto_focus": crypto_focus,
            "factor_preference": strategy.get("factor_tilt", "Balanced"),
            "aggressiveness": risk,
        },
        "theta": {
            "target_allocation": sector_alloc,
            "target_cash_pct": target_cash,
            "rebalance_needed": True,
            "max_single_position": 5.0 if risk == "high" else (3.0 if risk == "low" else 4.0),
        },
        "delta": {
            "risk_level": risk.upper(),
            "max_allocation_per_trade": 3.0 if risk == "high" else (1.5 if risk == "low" else 2.5),
            "crypto_weight_cap": sector_alloc.get("Crypto", 10),
            "min_conviction_override": 4 if risk == "high" else (6 if risk == "low" else 5),
        },
    }

    return directives


# ──────────────────────────────────────────────
# HUMAN-READABLE OUTPUT
# ──────────────────────────────────────────────

def format_strategy_text(strategy: dict, directives: dict) -> str:
    lines = []
    lines.append(f"{'='*60}")
    lines.append(f"  Γ GAMMA — STRATEGY DOCUMENT")
    lines.append(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"{'='*60}")
    lines.append("")
    lines.append(f"  STANCE: {strategy.get('stance', 'N/A')}")
    lines.append(f"  RISK APPETITE: {strategy.get('risk_appetite', 'N/A')}")
    lines.append(f"  FACTOR TILT: {strategy.get('factor_tilt', 'N/A')}")
    lines.append("")
    lines.append(f"  SECTOR ALLOCATION:")
    for sector, weight in strategy.get("sector_allocation", {}).items():
        bar = "█" * (weight // 2) + "░" * (25 - weight // 2)
        lines.append(f"    {sector:<12s} {weight:>3d}% {bar}")
    lines.append("")
    lines.append(f"  CRYPTO STANCE: {strategy.get('crypto_stance', 'N/A')}")
    focus = strategy.get("crypto_focus", [])
    if focus:
        lines.append(f"  CRYPTO FOCUS: {', '.join(focus)}")
    lines.append("")
    lines.append(f"  ACTIONS:")
    for a in strategy.get("actions", []):
        lines.append(f"    → {a}")
    lines.append("")
    lines.append(f"  RATIONALE:")
    lines.append(f"    {strategy.get('rationale', 'N/A')}")
    lines.append("")
    lines.append(f"  DIRECTIVES:")
    for agent, dirs in directives.items():
        lines.append(f"    → {agent.upper()}: {json.dumps(dirs)}")
    lines.append(f"\n{'='*60}")
    return "\n".join(lines)


# ──────────────────────────────────────────────
# MAIN — RUN GAMMA
# ──────────────────────────────────────────────

def run(claude_api_key: str = None, save: bool = True, verbose: bool = True) -> dict:
    """
    Esegue Gamma: sintetizza tutti i dati in una strategia.
    """
    print("[Γ GAMMA] Initializing Strategist...")

    # 1. Leggi tutti gli input
    inputs = read_all_inputs()
    available = [k for k, v in inputs.items() if v is not None]
    print(f"[Γ GAMMA] Data loaded: {', '.join(available)}")

    regime = inputs.get("briefing", {}).get("regime", "NEUTRAL") if inputs.get("briefing") else "NEUTRAL"
    sent = inputs.get("sentiment", {}).get("overall_score", 50) if inputs.get("sentiment") else 50
    print(f"[Γ GAMMA] Context: regime={regime}, sentiment={sent}/100")

    # 2. Build strategy
    claude_key = claude_api_key or os.environ.get("ANTHROPIC_API_KEY")
    strategy = None

    if claude_key:
        print("[Γ GAMMA] Building strategy with Claude AI...")
        strategy = build_strategy_claude(inputs, claude_key)
        if strategy:
            print(f"[Γ GAMMA] Claude strategy: {strategy.get('stance', 'N/A')}")

    if not strategy:
        if claude_key:
            print("[Γ GAMMA] Claude failed — falling back to local rules")
        else:
            print("[Γ GAMMA] Building strategy with local rules...")
        strategy = build_strategy_local(inputs)
        strategy["_source"] = "local_rules"
        print(f"[Γ GAMMA] Local strategy: {strategy.get('stance', 'N/A')}")

    # 3. Generate directives
    directives = generate_directives(strategy)

    # 4. Build output
    result = {
        "agent": "Γ Gamma",
        "role": "Strategist",
        "timestamp": datetime.now().isoformat(),
        "regime": regime,
        "sentiment_score": sent,
        "strategy": strategy,
        "directives": directives,
        "claude_powered": claude_key is not None and "_source" not in strategy,
    }

    # 5. Save
    if save:
        output_path = INTERNAL_DIR / "strategy.json"
        with open(output_path, "w") as f:
            json.dump(result, f, indent=2, default=str)
        print(f"[Γ GAMMA] Strategy saved to {output_path}")

    # 6. Print
    if verbose:
        print()
        print(format_strategy_text(strategy, directives))

    return result


# ──────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Γ Gamma — Strategist")
    parser.add_argument("--claude-key", type=str, default=None)
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--quiet", action="store_true")

    args = parser.parse_args()
    result = run(claude_api_key=args.claude_key, save=not args.no_save, verbose=not args.quiet)
