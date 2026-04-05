"""
Θ THETA — Portfolio Allocator
===============================
AI Investment Firm — λ Forensics

Decide quanto allocare su ogni posizione. Trasforma la strategia di Gamma
e i pick di Alpha in numeri concreti: position sizing, diversificazione,
correlazione, ribilanciamento.

Logica:
  - Legge la strategia di Gamma (target allocation per settore)
  - Legge il portafoglio corrente
  - Calcola correlazioni tra posizioni (via yfinance)
  - Applica fractional Kelly criterion per sizing
  - Produce un piano di allocazione che Delta poi approva/blocca

Input:
  - data/internal/strategy.json     (Gamma)
  - data/internal/portfolio.json    (current state)
  - data/internal/picks.json        (Alpha — nuovi candidati)
  - data/internal/analyses.json     (Beta — conviction scores)
  - data/macro/briefing.json        (Zeta — regime)

Output:
  - data/internal/allocation.json   (piano di allocazione)
"""

import json
import os
import numpy as np
from datetime import datetime
from pathlib import Path

# ──────────────────────────────────────────────
# CONFIGURAZIONE
# ──────────────────────────────────────────────

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
INTERNAL_DIR = DATA_DIR / "internal"
MACRO_DIR = DATA_DIR / "macro"
INTERNAL_DIR.mkdir(parents=True, exist_ok=True)

# Kelly fraction — usiamo 1/4 Kelly (conservativo)
KELLY_FRACTION = 0.25

# Limiti hard
MAX_SINGLE_POSITION = 8.0    # % massimo per singola posizione
MIN_POSITION_SIZE = 500       # $ minimo per aprire una posizione
MAX_CORRELATION = 0.85        # sopra = troppo correlati, penalizza


# ──────────────────────────────────────────────
# INPUT READERS
# ──────────────────────────────────────────────

def _read_json(path: Path) -> dict | None:
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return None


def read_inputs() -> dict:
    return {
        "strategy": _read_json(INTERNAL_DIR / "strategy.json"),
        "portfolio": _read_json(INTERNAL_DIR / "portfolio.json"),
        "picks": _read_json(INTERNAL_DIR / "picks.json"),
        "analyses": _read_json(INTERNAL_DIR / "analyses.json"),
        "briefing": _read_json(MACRO_DIR / "briefing.json"),
    }


# ──────────────────────────────────────────────
# CORRELATION CALCULATOR
# ──────────────────────────────────────────────

def calculate_correlations(symbols: list, period: str = "3mo") -> dict:
    """
    Calcola la matrice di correlazione tra una lista di asset.
    Ritorna: matrice, e lista di coppie altamente correlate.
    """
    import yfinance as yf

    if len(symbols) < 2:
        return {"matrix": {}, "high_correlation_pairs": [], "available": False}

    try:
        # Scarica dati storici
        data = yf.download(symbols, period=period, progress=False)

        if data.empty:
            return {"matrix": {}, "high_correlation_pairs": [], "available": False}

        # Usa Close prices
        if 'Close' in data.columns:
            closes = data['Close']
        else:
            closes = data

        # Rendimenti giornalieri
        returns = closes.pct_change().dropna()

        if returns.empty or len(returns) < 10:
            return {"matrix": {}, "high_correlation_pairs": [], "available": False}

        # Matrice di correlazione
        corr_matrix = returns.corr()

        # Converti a dict
        matrix_dict = {}
        for sym in corr_matrix.columns:
            matrix_dict[sym] = {
                s: round(float(corr_matrix.loc[sym, s]), 3)
                for s in corr_matrix.columns
            }

        # Trova coppie altamente correlate
        high_pairs = []
        seen = set()
        for i, s1 in enumerate(corr_matrix.columns):
            for j, s2 in enumerate(corr_matrix.columns):
                if i >= j:
                    continue
                corr_val = float(corr_matrix.loc[s1, s2])
                pair_key = tuple(sorted([s1, s2]))
                if abs(corr_val) > MAX_CORRELATION and pair_key not in seen:
                    high_pairs.append({
                        "pair": [s1, s2],
                        "correlation": round(corr_val, 3),
                        "warning": f"{s1} and {s2} highly correlated ({corr_val:.2f})"
                    })
                    seen.add(pair_key)

        return {
            "matrix": matrix_dict,
            "high_correlation_pairs": high_pairs,
            "available": True,
            "symbols_analyzed": len(corr_matrix.columns),
        }

    except Exception as e:
        return {"matrix": {}, "high_correlation_pairs": [], "available": False, "error": str(e)}


# ──────────────────────────────────────────────
# VOLATILITY CALCULATOR
# ──────────────────────────────────────────────

def calculate_volatility(symbol: str, period: str = "3mo") -> float | None:
    """Calcola la volatilità annualizzata di un asset."""
    import yfinance as yf

    try:
        t = yf.Ticker(symbol)
        hist = t.history(period=period)
        if hist.empty or len(hist) < 20:
            return None
        returns = hist['Close'].pct_change().dropna()
        vol = float(returns.std() * np.sqrt(252) * 100)  # annualizzata %
        return round(vol, 1)
    except:
        return None


# ──────────────────────────────────────────────
# KELLY CRITERION
# ──────────────────────────────────────────────

def kelly_size(conviction: int, win_rate: float = 0.55, avg_win: float = 0.08, avg_loss: float = 0.06) -> float:
    """
    Calcola il fractional Kelly criterion per position sizing.

    conviction (1-10) modifica il win_rate:
      - conviction 10 → win_rate + 10%
      - conviction 5  → win_rate base
      - conviction 1  → win_rate - 20%

    Ritorna: % del portafoglio da allocare (fractional Kelly).
    """
    # Aggiusta win rate per conviction
    conviction_adj = (conviction - 5) * 0.02  # ±2% per punto di conviction
    adj_win_rate = max(0.3, min(0.8, win_rate + conviction_adj))

    # Kelly formula: f = (bp - q) / b
    # b = avg_win / avg_loss (odds)
    # p = probability of winning
    # q = 1 - p
    b = avg_win / avg_loss if avg_loss > 0 else 1.0
    p = adj_win_rate
    q = 1 - p

    kelly_full = (b * p - q) / b
    kelly_full = max(0, kelly_full)  # mai negativo

    # Fractional Kelly (conservativo)
    size = kelly_full * KELLY_FRACTION * 100  # in %

    # Cap
    size = min(size, MAX_SINGLE_POSITION)

    return round(size, 2)


# ──────────────────────────────────────────────
# ALLOCATION PLANNER
# ──────────────────────────────────────────────

def build_allocation_plan(inputs: dict) -> dict:
    """
    Costruisce il piano di allocazione completo.
    Per ogni pick proposto: calcola sizing, verifica correlazioni,
    confronta con target settoriali di Gamma.
    """
    strategy_data = inputs.get("strategy") or {}
    portfolio = inputs.get("portfolio") or {}
    picks_data = inputs.get("picks") or {}
    analyses_data = inputs.get("analyses") or {}
    briefing = inputs.get("briefing") or {}

    strategy = strategy_data.get("strategy", {})
    target_alloc = strategy.get("sector_allocation", {})
    target_cash = strategy.get("target_cash_pct", 25)

    positions = portfolio.get("positions", [])
    cash = portfolio.get("cash", 100000)
    pos_value = sum(p.get("current_value", p.get("entry_value", 0)) for p in positions)
    total_value = cash + pos_value
    cash_pct = (cash / total_value * 100) if total_value > 0 else 100

    picks = picks_data.get("picks", [])
    analyses = analyses_data.get("analyses", [])

    # Map analyses by symbol
    analysis_map = {}
    for a in analyses:
        sym = a.get("pick", {}).get("symbol")
        if sym:
            analysis_map[sym] = a

    # Current sector exposure
    current_sectors = {}
    for p in positions:
        s = p.get("sector", "Unknown")
        v = p.get("current_value", p.get("entry_value", 0))
        current_sectors[s] = current_sectors.get(s, 0) + (v / total_value * 100 if total_value > 0 else 0)

    # ── Calculate correlations ──
    all_symbols = [p.get("symbol") for p in positions] + [p.get("symbol") for p in picks]
    all_symbols = [s for s in all_symbols if s]  # filter None

    print(f"[Θ THETA] Calculating correlations for {len(all_symbols)} symbols...")
    correlations = calculate_correlations(all_symbols)
    if correlations.get("available"):
        print(f"[Θ THETA] Correlation matrix: {correlations['symbols_analyzed']} symbols")
        if correlations["high_correlation_pairs"]:
            for hp in correlations["high_correlation_pairs"]:
                print(f"[Θ THETA] ⚠️  {hp['warning']}")
    else:
        print("[Θ THETA] Correlation calculation skipped (insufficient data)")

    # ── Build allocation for each pick ──
    allocations = []
    deployable_cash = cash - (total_value * target_cash / 100)
    deployable_cash = max(0, deployable_cash)

    for pick in picks:
        symbol = pick["symbol"]
        sector = pick.get("sector", "Unknown")
        asset_type = pick.get("type", "stock")

        # Get Beta's analysis
        analysis = analysis_map.get(symbol, {})
        memo = analysis.get("memo", {})
        conviction = memo.get("conviction_score", 5)
        recommendation = memo.get("recommendation", "HOLD")

        # ── Kelly sizing ──
        vol = calculate_volatility(symbol)
        avg_loss = (vol / 100 / np.sqrt(252) * 2) if vol else 0.06  # 2-sigma daily loss
        avg_win = avg_loss * 1.5  # assume 1.5:1 risk-reward

        kelly_pct = kelly_size(conviction, avg_win=avg_win, avg_loss=avg_loss)

        # ── Sector constraint ──
        sector_key = "Crypto" if "crypto" in sector.lower() else sector
        current_sector_pct = current_sectors.get(sector, 0) + current_sectors.get(sector_key, 0)
        target_sector_pct = target_alloc.get(sector_key, target_alloc.get(sector, 10))
        sector_room = max(0, target_sector_pct - current_sector_pct)

        # ── Correlation penalty ──
        corr_penalty = 1.0
        if correlations.get("available"):
            matrix = correlations.get("matrix", {})
            if symbol in matrix:
                for held in positions:
                    held_sym = held.get("symbol", "")
                    if held_sym in matrix.get(symbol, {}):
                        c = abs(matrix[symbol][held_sym])
                        if c > 0.7:
                            corr_penalty = min(corr_penalty, 1.0 - (c - 0.7) * 2)  # reduce up to 60%

        corr_penalty = max(0.4, corr_penalty)

        # ── Final sizing ──
        raw_size = kelly_pct * corr_penalty
        sector_capped = min(raw_size, sector_room) if sector_room > 0 else raw_size * 0.5
        final_pct = min(sector_capped, MAX_SINGLE_POSITION)
        final_pct = max(0, round(final_pct, 1))

        final_amount = round(total_value * final_pct / 100, 2)
        final_amount = min(final_amount, deployable_cash)

        if final_amount < MIN_POSITION_SIZE:
            final_pct = 0
            final_amount = 0
            skip_reason = f"Below minimum size (${MIN_POSITION_SIZE})"
        else:
            skip_reason = None

        allocation = {
            "symbol": symbol,
            "name": pick.get("name", symbol),
            "sector": sector,
            "type": asset_type,
            "price": pick.get("price"),

            # Sizing breakdown
            "conviction_score": conviction,
            "recommendation": recommendation,
            "kelly_raw_pct": kelly_pct,
            "volatility_ann": vol,
            "correlation_penalty": round(corr_penalty, 2),
            "sector_room_pct": round(sector_room, 1),

            # Final
            "allocation_pct": final_pct,
            "amount": final_amount,
            "skip_reason": skip_reason,

            # Context
            "current_sector_exposure": round(current_sector_pct, 1),
            "target_sector_exposure": target_sector_pct,
        }
        allocations.append(allocation)

        # Update deployable cash
        if final_amount > 0:
            deployable_cash -= final_amount

    # ── Rebalancing suggestions ──
    rebalance = []
    for sector, target in target_alloc.items():
        if sector == "Cash":
            continue
        current = current_sectors.get(sector, 0)
        diff = current - target
        if abs(diff) > 3:  # only flag if off by >3%
            direction = "OVERWEIGHT" if diff > 0 else "UNDERWEIGHT"
            rebalance.append({
                "sector": sector,
                "current_pct": round(current, 1),
                "target_pct": target,
                "diff_pct": round(diff, 1),
                "direction": direction,
                "action": f"{'Trim' if diff > 0 else 'Add'} ~{abs(diff):.0f}% to reach target",
            })

    # Cash rebalance
    cash_diff = cash_pct - target_cash
    if abs(cash_diff) > 5:
        rebalance.append({
            "sector": "Cash",
            "current_pct": round(cash_pct, 1),
            "target_pct": target_cash,
            "diff_pct": round(cash_diff, 1),
            "direction": "OVERWEIGHT" if cash_diff > 0 else "UNDERWEIGHT",
            "action": f"{'Deploy' if cash_diff > 0 else 'Raise'} ~${abs(cash_diff * total_value / 100):,.0f}",
        })

    plan = {
        "allocations": allocations,
        "correlations": {
            "high_pairs": correlations.get("high_correlation_pairs", []),
            "available": correlations.get("available", False),
        },
        "rebalance_suggestions": rebalance,
        "portfolio_summary": {
            "total_value": round(total_value, 2),
            "cash": round(cash, 2),
            "cash_pct": round(cash_pct, 1),
            "target_cash_pct": target_cash,
            "deployable_cash": round(max(0, cash - (total_value * target_cash / 100)), 2),
            "num_positions": len(positions),
        },
    }

    return plan


# ──────────────────────────────────────────────
# HUMAN-READABLE OUTPUT
# ──────────────────────────────────────────────

def format_allocation_text(plan: dict) -> str:
    lines = []
    lines.append(f"{'='*60}")
    lines.append(f"  Θ THETA — ALLOCATION PLAN")
    lines.append(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"{'='*60}")
    lines.append("")

    ps = plan["portfolio_summary"]
    lines.append(f"  PORTFOLIO: ${ps['total_value']:,.0f}")
    lines.append(f"  Cash: ${ps['cash']:,.0f} ({ps['cash_pct']:.0f}% | target {ps['target_cash_pct']}%)")
    lines.append(f"  Deployable: ${ps['deployable_cash']:,.0f}")
    lines.append("")

    # Allocations
    allocs = plan["allocations"]
    if allocs:
        lines.append(f"  POSITION SIZING:")
        for a in allocs:
            icon = "📈" if a["type"] == "stock" else "🪙"
            if a["skip_reason"]:
                lines.append(f"    {icon} {a['symbol']:<10} SKIPPED — {a['skip_reason']}")
            else:
                lines.append(f"    {icon} {a['symbol']:<10} {a['allocation_pct']}% = ${a['amount']:,.0f}")
                lines.append(f"       Kelly: {a['kelly_raw_pct']:.1f}% | Corr penalty: {a['correlation_penalty']:.2f} | "
                             f"Vol: {a['volatility_ann'] or 'N/A'}% | Conv: {a['conviction_score']}/10")
                lines.append(f"       Sector: {a['current_sector_exposure']:.0f}% → "
                             f"+{a['allocation_pct']:.0f}% (target: {a['target_sector_exposure']}%)")
    else:
        lines.append(f"  No allocations to make.")
    lines.append("")

    # Correlations
    corr = plan.get("correlations", {})
    if corr.get("high_pairs"):
        lines.append(f"  ⚠️  CORRELATION WARNINGS:")
        for hp in corr["high_pairs"]:
            lines.append(f"    {hp['pair'][0]} ↔ {hp['pair'][1]}: {hp['correlation']:.2f}")
        lines.append("")

    # Rebalance
    rebal = plan.get("rebalance_suggestions", [])
    if rebal:
        lines.append(f"  REBALANCING NEEDED:")
        for r in rebal:
            icon = "📈" if r["direction"] == "UNDERWEIGHT" else "📉"
            lines.append(f"    {icon} {r['sector']}: {r['current_pct']:.0f}% → {r['target_pct']}% ({r['action']})")
    else:
        lines.append(f"  Portfolio aligned. No rebalancing needed.")

    lines.append(f"\n{'='*60}")
    return "\n".join(lines)


# ──────────────────────────────────────────────
# MAIN — RUN THETA
# ──────────────────────────────────────────────

def run(save: bool = True, verbose: bool = True) -> dict:
    """
    Esegue Theta: calcola allocazioni, correlazioni, ribilanciamento.
    """
    print("[Θ THETA] Initializing Portfolio Allocator...")

    # 1. Leggi input
    inputs = read_inputs()
    available = [k for k, v in inputs.items() if v is not None]
    print(f"[Θ THETA] Data loaded: {', '.join(available)}")

    strategy = inputs.get("strategy", {}).get("strategy", {})
    if strategy:
        print(f"[Θ THETA] Gamma strategy: {strategy.get('stance', 'N/A')} | "
              f"risk: {strategy.get('risk_appetite', 'N/A')}")
    else:
        print("[Θ THETA] No strategy from Gamma — using defaults")

    # 2. Build allocation plan
    plan = build_allocation_plan(inputs)

    # 3. Build result
    result = {
        "agent": "Θ Theta",
        "role": "Portfolio Allocator",
        "timestamp": datetime.now().isoformat(),
        "plan": plan,
    }

    # 4. Save
    if save:
        output_path = INTERNAL_DIR / "allocation.json"
        with open(output_path, "w") as f:
            json.dump(result, f, indent=2, default=str)
        print(f"[Θ THETA] Allocation plan saved to {output_path}")

    # 5. Print
    if verbose:
        print()
        print(format_allocation_text(plan))

    return result


# ──────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────

if __name__ == "__main__":
    result = run()
