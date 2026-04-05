"""
Δ DELTA — Risk Manager
========================
AI Investment Firm — λ Forensics

Il guardiano finale. Riceve le analisi di Beta, valuta il rischio
a livello di portafoglio, e approva, riduce, o blocca ogni proposta.

Ha potere di veto assoluto. Quando blocca, genera il motivo specifico
che viene rimandato ad Alpha e Beta (Rejection Cascade).

Logica:
  - Legge le analisi di Beta (data/internal/analyses.json)
  - Legge il briefing di Zeta per i limiti di rischio
  - Legge il portafoglio corrente (data/internal/portfolio.json)
  - Valuta: concentrazione settoriale, drawdown, correlazione, sizing
  - Produce: decisioni (APPROVED / REDUCED / BLOCKED) con motivazione

Output:
  - data/internal/decisions.json — decisioni finali
"""

import json
import os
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

# Limiti di rischio di default (Zeta può override)
DEFAULT_RISK_LIMITS = {
    "max_allocation_per_trade": 3.0,      # % massimo per singolo trade
    "max_sector_concentration": 20.0,     # % massimo in un settore
    "max_crypto_weight": 15.0,            # % massimo totale crypto
    "max_single_stock_weight": 8.0,       # % massimo in un singolo titolo
    "max_positions": 15,                  # numero massimo posizioni aperte
    "min_cash_reserve": 10.0,             # % minimo cash da mantenere
    "stop_loss_pct": -8.0,                # stop loss standard
    "max_portfolio_drawdown": -15.0,      # drawdown massimo portafoglio
    "min_conviction_score": 5,            # score minimo Beta per approvare
    "min_recommendation": "HOLD",         # BUY o STRONG BUY per approvare
}

# Raccomandazioni ordinate per forza
REC_RANK = {
    "STRONG BUY": 4,
    "BUY": 3,
    "HOLD": 2,
    "AVOID": 1,
}


# ──────────────────────────────────────────────
# INPUT READERS
# ──────────────────────────────────────────────

def read_beta_analyses() -> list:
    """Legge le analisi di Beta."""
    path = INTERNAL_DIR / "analyses.json"
    if path.exists():
        with open(path) as f:
            data = json.load(f)
            return data.get("analyses", [])
    return []


def read_zeta_briefing() -> dict | None:
    """Legge il briefing di Zeta per i limiti di rischio."""
    path = MACRO_DIR / "briefing.json"
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return None


def read_portfolio() -> dict:
    """
    Legge il portafoglio corrente. Se non esiste, crea quello iniziale.
    Il portafoglio è lo stato condiviso che tutti gli agenti leggono.
    """
    path = INTERNAL_DIR / "portfolio.json"
    if path.exists():
        with open(path) as f:
            return json.load(f)

    # Portafoglio iniziale
    portfolio = {
        "cash": 100000.0,
        "initial_value": 100000.0,
        "positions": [],
        "closed_trades": [],
        "created_at": datetime.now().isoformat(),
        "last_updated": datetime.now().isoformat(),
    }
    with open(path, "w") as f:
        json.dump(portfolio, f, indent=2)
    return portfolio


def save_portfolio(portfolio: dict):
    """Salva il portafoglio aggiornato."""
    portfolio["last_updated"] = datetime.now().isoformat()
    path = INTERNAL_DIR / "portfolio.json"
    with open(path, "w") as f:
        json.dump(portfolio, f, indent=2, default=str)


# ──────────────────────────────────────────────
# RISK LIMITS (da Zeta)
# ──────────────────────────────────────────────

def get_risk_limits(briefing: dict | None) -> dict:
    """
    Costruisce i limiti di rischio combinando i default
    con le direttive di Zeta (che possono stringere o allargare).
    """
    limits = DEFAULT_RISK_LIMITS.copy()

    if briefing and "agent_directives" in briefing:
        delta_dirs = briefing["agent_directives"].get("delta", {})
        gamma_dirs = briefing["agent_directives"].get("gamma", {})

        if "max_allocation_per_trade" in delta_dirs:
            limits["max_allocation_per_trade"] = delta_dirs["max_allocation_per_trade"]
        if "max_sector_concentration" in delta_dirs:
            limits["max_sector_concentration"] = delta_dirs["max_sector_concentration"]
        if "stop_loss_pct" in delta_dirs:
            limits["stop_loss_pct"] = delta_dirs["stop_loss_pct"]
        if "crypto_weight_max" in gamma_dirs:
            limits["max_crypto_weight"] = gamma_dirs["crypto_weight_max"]

        # Cash reserve da Theta
        theta_dirs = briefing["agent_directives"].get("theta", {})
        if "cash_reserve_min" in theta_dirs:
            limits["min_cash_reserve"] = theta_dirs["cash_reserve_min"]

    return limits


# ──────────────────────────────────────────────
# PORTFOLIO ANALYSIS
# ──────────────────────────────────────────────

def analyze_portfolio(portfolio: dict) -> dict:
    """
    Analizza lo stato corrente del portafoglio.
    Calcola: valore totale, esposizione settoriale, concentrazione,
    drawdown, numero posizioni, cash %.
    """
    positions = portfolio.get("positions", [])
    cash = portfolio.get("cash", 100000.0)
    initial = portfolio.get("initial_value", 100000.0)

    # Valore posizioni
    pos_value = sum(p.get("current_value", p.get("entry_value", 0)) for p in positions)
    total_value = cash + pos_value

    # Drawdown
    drawdown_pct = ((total_value - initial) / initial) * 100 if initial > 0 else 0

    # Esposizione settoriale
    sector_exposure = {}
    crypto_total = 0.0
    for p in positions:
        sector = p.get("sector", "Unknown")
        value = p.get("current_value", p.get("entry_value", 0))
        weight = (value / total_value * 100) if total_value > 0 else 0
        sector_exposure[sector] = sector_exposure.get(sector, 0) + weight

        if "crypto" in sector.lower():
            crypto_total += weight

    # Concentrazione singoli titoli
    position_weights = {}
    for p in positions:
        sym = p.get("symbol", "?")
        value = p.get("current_value", p.get("entry_value", 0))
        weight = (value / total_value * 100) if total_value > 0 else 0
        position_weights[sym] = weight

    # Cash %
    cash_pct = (cash / total_value * 100) if total_value > 0 else 100

    return {
        "total_value": round(total_value, 2),
        "cash": round(cash, 2),
        "cash_pct": round(cash_pct, 1),
        "positions_value": round(pos_value, 2),
        "num_positions": len(positions),
        "drawdown_pct": round(drawdown_pct, 2),
        "sector_exposure": {k: round(v, 1) for k, v in sector_exposure.items()},
        "crypto_weight": round(crypto_total, 1),
        "position_weights": {k: round(v, 1) for k, v in position_weights.items()},
    }


# ──────────────────────────────────────────────
# RISK EVALUATION
# ──────────────────────────────────────────────

def evaluate_trade(
    analysis: dict,
    portfolio_state: dict,
    limits: dict,
) -> dict:
    """
    Valuta se un trade deve essere approvato, ridotto, o bloccato.

    Controlla:
      1. Conviction score minimo
      2. Raccomandazione minima (BUY o STRONG BUY)
      3. Concentrazione settoriale
      4. Peso crypto totale
      5. Peso singolo titolo
      6. Numero massimo posizioni
      7. Cash reserve minima
      8. Drawdown portafoglio
      9. Sizing proposto vs limiti

    Ritorna:
      decision: APPROVED / REDUCED / BLOCKED
      allocation_pct: % allocazione finale (può essere ridotta)
      amount: importo in $
      stop_loss: stop loss %
      reasons: motivazioni
      objections: lista obiezioni (vuota se approvato)
    """
    pick = analysis["pick"]
    memo = analysis["memo"]
    symbol = pick["symbol"]
    sector = pick.get("sector", "Unknown")
    asset_type = pick.get("type", "stock")

    conviction = memo.get("conviction_score", 0)
    recommendation = memo.get("recommendation", "AVOID")
    rec_rank = REC_RANK.get(recommendation, 0)

    objections = []
    warnings = []
    suggested_alloc = limits["max_allocation_per_trade"]

    # ── CHECK 1: Conviction Score ──
    if conviction < limits["min_conviction_score"]:
        objections.append(
            f"Conviction score {conviction}/10 below minimum {limits['min_conviction_score']}"
        )

    # ── CHECK 2: Recommendation ──
    min_rec_rank = REC_RANK.get(limits["min_recommendation"], 2)
    if rec_rank < 3:  # Deve essere almeno BUY
        objections.append(
            f"Recommendation '{recommendation}' insufficient — BUY or STRONG BUY required"
        )

    # ── CHECK 3: Concentrazione settoriale ──
    current_sector = portfolio_state["sector_exposure"].get(sector, 0)
    if current_sector + suggested_alloc > limits["max_sector_concentration"]:
        remaining = max(0, limits["max_sector_concentration"] - current_sector)
        if remaining < 1.0:
            objections.append(
                f"{sector} concentration at {current_sector:.0f}% — "
                f"exceeds limit {limits['max_sector_concentration']:.0f}%"
            )
        else:
            suggested_alloc = min(suggested_alloc, remaining)
            warnings.append(
                f"{sector} exposure high ({current_sector:.0f}%) — "
                f"reducing allocation to {suggested_alloc:.1f}%"
            )

    # ── CHECK 4: Peso crypto totale ──
    if "crypto" in asset_type.lower():
        current_crypto = portfolio_state["crypto_weight"]
        if current_crypto + suggested_alloc > limits["max_crypto_weight"]:
            remaining = max(0, limits["max_crypto_weight"] - current_crypto)
            if remaining < 1.0:
                objections.append(
                    f"Crypto weight at {current_crypto:.0f}% — "
                    f"exceeds limit {limits['max_crypto_weight']:.0f}%"
                )
            else:
                suggested_alloc = min(suggested_alloc, remaining)
                warnings.append(
                    f"Crypto exposure high ({current_crypto:.0f}%) — "
                    f"capping at {suggested_alloc:.1f}%"
                )

    # ── CHECK 5: Peso singolo titolo ──
    current_weight = portfolio_state["position_weights"].get(symbol, 0)
    if current_weight > 0:
        objections.append(f"{symbol} already in portfolio at {current_weight:.1f}%")

    # ── CHECK 6: Numero posizioni ──
    if portfolio_state["num_positions"] >= limits["max_positions"]:
        objections.append(
            f"Portfolio at max positions ({limits['max_positions']})"
        )

    # ── CHECK 7: Cash reserve ──
    total_value = portfolio_state["total_value"]
    proposed_amount = total_value * suggested_alloc / 100
    cash_after = portfolio_state["cash"] - proposed_amount
    cash_after_pct = (cash_after / total_value * 100) if total_value > 0 else 0

    if cash_after_pct < limits["min_cash_reserve"]:
        max_spendable = portfolio_state["cash"] - (total_value * limits["min_cash_reserve"] / 100)
        if max_spendable <= 0:
            objections.append(
                f"Insufficient cash — {portfolio_state['cash_pct']:.0f}% cash, "
                f"minimum {limits['min_cash_reserve']:.0f}% required"
            )
        else:
            suggested_alloc = min(suggested_alloc, (max_spendable / total_value) * 100)
            warnings.append(
                f"Cash reserve constraint — reducing to {suggested_alloc:.1f}%"
            )

    # ── CHECK 8: Drawdown ──
    if portfolio_state["drawdown_pct"] < limits["max_portfolio_drawdown"]:
        objections.append(
            f"Portfolio drawdown at {portfolio_state['drawdown_pct']:.1f}% — "
            f"exceeds limit {limits['max_portfolio_drawdown']:.0f}%. "
            f"No new positions until recovery."
        )

    # ── DECISIONE FINALE ──
    final_amount = round(total_value * suggested_alloc / 100, 2)

    if objections:
        decision = "BLOCKED"
        final_alloc = 0.0
        final_amount = 0.0
        stop_loss = None
    elif warnings:
        decision = "REDUCED"
        final_alloc = round(suggested_alloc, 1)
        stop_loss = limits["stop_loss_pct"]
    else:
        decision = "APPROVED"
        final_alloc = round(suggested_alloc, 1)
        stop_loss = limits["stop_loss_pct"]

    return {
        "symbol": symbol,
        "name": pick.get("name", symbol),
        "sector": sector,
        "type": asset_type,
        "decision": decision,
        "allocation_pct": final_alloc,
        "amount": final_amount,
        "stop_loss_pct": stop_loss,
        "conviction_score": conviction,
        "recommendation": recommendation,
        "objections": objections,
        "warnings": warnings,
        "risk_checks_passed": len(objections) == 0,
        "price": pick.get("price"),
    }


# ──────────────────────────────────────────────
# PORTFOLIO UPDATER
# ──────────────────────────────────────────────

def execute_approved_trades(decisions: list, portfolio: dict) -> dict:
    """
    Esegue i trade approvati aggiornando il portafoglio.
    Solo APPROVED e REDUCED vengono eseguiti.
    """
    for dec in decisions:
        if dec["decision"] in ("APPROVED", "REDUCED") and dec["amount"] > 0:
            position = {
                "symbol": dec["symbol"],
                "name": dec["name"],
                "sector": dec["sector"],
                "type": dec["type"],
                "entry_value": dec["amount"],
                "current_value": dec["amount"],
                "allocation_pct": dec["allocation_pct"],
                "stop_loss_pct": dec["stop_loss_pct"],
                "entry_price": dec["price"],
                "entry_time": datetime.now().isoformat(),
                "conviction_score": dec["conviction_score"],
                "recommendation": dec["recommendation"],
                "pnl": 0.0,
                "pnl_pct": 0.0,
            }
            portfolio["positions"].append(position)
            portfolio["cash"] -= dec["amount"]

    return portfolio


# ──────────────────────────────────────────────
# HUMAN-READABLE OUTPUT
# ──────────────────────────────────────────────

def format_decision_text(dec: dict) -> str:
    """Formatta una decisione per output leggibile."""
    lines = []

    if dec["decision"] == "APPROVED":
        icon = "✅"
        color_word = "APPROVED"
    elif dec["decision"] == "REDUCED":
        icon = "⚠️"
        color_word = "REDUCED"
    else:
        icon = "❌"
        color_word = "BLOCKED"

    type_icon = "📈" if dec["type"] == "stock" else "🪙"

    lines.append(f"  ┌─ {icon} {color_word} {'─'*40}")
    lines.append(f"  │ {type_icon} {dec['symbol']} — {dec['name']} ({dec['sector']})")
    lines.append(f"  │ Beta Score: {dec['conviction_score']}/10 | Rec: {dec['recommendation']}")

    if dec["decision"] != "BLOCKED":
        lines.append(f"  │ Allocation: {dec['allocation_pct']}% = ${dec['amount']:,.0f}")
        lines.append(f"  │ Stop-Loss: {dec['stop_loss_pct']}%")
    else:
        lines.append(f"  │ Allocation: NONE (blocked)")

    if dec["objections"]:
        lines.append(f"  │")
        lines.append(f"  │ OBJECTIONS:")
        for obj in dec["objections"]:
            lines.append(f"  │   ✗ {obj}")

    if dec["warnings"]:
        lines.append(f"  │")
        lines.append(f"  │ ADJUSTMENTS:")
        for w in dec["warnings"]:
            lines.append(f"  │   ⚠ {w}")

    lines.append(f"  └{'─'*55}")
    return "\n".join(lines)


# ──────────────────────────────────────────────
# MAIN — RUN DELTA
# ──────────────────────────────────────────────

def run(execute: bool = True, save: bool = True, verbose: bool = True) -> dict:
    """
    Esegue Delta: valuta ogni analisi di Beta e decide.

    Args:
        execute: se True, esegue i trade approvati e aggiorna il portafoglio
        save: salva decisioni e portafoglio
        verbose: stampa output formattato
    """
    print("[Δ DELTA] Initializing Risk Manager...")

    # 1. Leggi analisi di Beta
    analyses = read_beta_analyses()
    if not analyses:
        print("[Δ DELTA] No analyses found from Beta. Run Beta first.")
        return {"agent": "Δ Delta", "decisions": [], "error": "No analyses"}

    print(f"[Δ DELTA] Loaded {len(analyses)} analysis/analyses from Beta")

    # 2. Leggi briefing Zeta
    briefing = read_zeta_briefing()
    if briefing:
        regime = briefing.get("regime", "NEUTRAL")
        print(f"[Δ DELTA] Regime: {regime}")
    else:
        regime = "NEUTRAL"
        print("[Δ DELTA] No Zeta briefing — using default risk limits")

    limits = get_risk_limits(briefing)
    print(f"[Δ DELTA] Limits: max_alloc={limits['max_allocation_per_trade']}%, "
          f"max_sector={limits['max_sector_concentration']}%, "
          f"stop_loss={limits['stop_loss_pct']}%, "
          f"min_cash={limits['min_cash_reserve']}%")

    # 3. Leggi portafoglio
    portfolio = read_portfolio()
    portfolio_state = analyze_portfolio(portfolio)
    print(f"[Δ DELTA] Portfolio: ${portfolio_state['total_value']:,.0f} "
          f"({portfolio_state['num_positions']} positions, "
          f"{portfolio_state['cash_pct']:.0f}% cash)")

    # 4. Valuta ogni proposta
    decisions = []
    for i, analysis in enumerate(analyses, 1):
        symbol = analysis["pick"]["symbol"]
        print(f"[Δ DELTA] Evaluating {i}/{len(analyses)}: {symbol}...")

        decision = evaluate_trade(analysis, portfolio_state, limits)
        decisions.append(decision)

        if verbose:
            print()
            print(format_decision_text(decision))
            print()

        # Aggiorna portfolio_state per la prossima valutazione
        # (così il secondo trade vede l'impatto del primo)
        if decision["decision"] in ("APPROVED", "REDUCED"):
            sector = decision["sector"]
            alloc = decision["allocation_pct"]
            portfolio_state["sector_exposure"][sector] = (
                portfolio_state["sector_exposure"].get(sector, 0) + alloc
            )
            portfolio_state["num_positions"] += 1
            portfolio_state["cash_pct"] -= alloc
            portfolio_state["position_weights"][symbol] = alloc
            if "crypto" in decision["type"].lower():
                portfolio_state["crypto_weight"] += alloc

    # 5. Esegui trade approvati
    if execute:
        approved = [d for d in decisions if d["decision"] in ("APPROVED", "REDUCED")]
        if approved:
            portfolio = execute_approved_trades(decisions, portfolio)
            save_portfolio(portfolio)
            print(f"[Δ DELTA] Executed {len(approved)} trade(s). Portfolio updated.")
        else:
            print("[Δ DELTA] No trades to execute.")

    # 6. Prepara output
    result = {
        "agent": "Δ Delta",
        "role": "Risk Manager",
        "timestamp": datetime.now().isoformat(),
        "regime": regime,
        "risk_limits": limits,
        "portfolio_before": {
            "total_value": portfolio_state["total_value"],
            "cash_pct": portfolio_state["cash_pct"],
            "num_positions": portfolio_state["num_positions"],
        },
        "decisions": decisions,
        "summary": {
            "total_evaluated": len(decisions),
            "approved": sum(1 for d in decisions if d["decision"] == "APPROVED"),
            "reduced": sum(1 for d in decisions if d["decision"] == "REDUCED"),
            "blocked": sum(1 for d in decisions if d["decision"] == "BLOCKED"),
            "total_deployed": sum(d["amount"] for d in decisions if d["decision"] != "BLOCKED"),
        },
    }

    # 7. Salva decisioni
    if save:
        output_path = INTERNAL_DIR / "decisions.json"
        with open(output_path, "w") as f:
            json.dump(result, f, indent=2, default=str)
        print(f"[Δ DELTA] Decisions saved to {output_path}")

    # 8. Stampa summary
    if verbose:
        s = result["summary"]
        print(f"\n{'='*60}")
        print(f"  Δ DELTA — RISK ASSESSMENT SUMMARY")
        print(f"{'='*60}")
        print(f"  Regime: {regime}")
        print(f"  Evaluated: {s['total_evaluated']}")
        print(f"  ✅ Approved: {s['approved']}")
        print(f"  ⚠️  Reduced:  {s['reduced']}")
        print(f"  ❌ Blocked:  {s['blocked']}")
        print(f"  💰 Deployed: ${s['total_deployed']:,.0f}")
        print(f"{'='*60}")

        # Rejection Cascade info
        blocked = [d for d in decisions if d["decision"] == "BLOCKED"]
        if blocked:
            print()
            print(f"  REJECTION CASCADE — {len(blocked)} trade(s) blocked:")
            for b in blocked:
                print(f"    → {b['symbol']}: {b['objections'][0] if b['objections'] else 'N/A'}")
            print(f"  Alpha and Beta will be notified for revision.")

        print()

    return result


# ──────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Δ Delta — Risk Manager")
    parser.add_argument("--dry-run", action="store_true",
                        help="Evaluate but don't execute trades")
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--quiet", action="store_true")

    args = parser.parse_args()

    result = run(
        execute=not args.dry_run,
        save=not args.no_save,
        verbose=not args.quiet
    )
