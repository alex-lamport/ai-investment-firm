"""
Ι IOTA — Auditor
==================
AI Investment Firm — λ Forensics

La memoria istituzionale della firm. Registra ogni decisione,
genera verbali delle riunioni (Investment Committee), produce
report di performance, e traccia lo storico di ogni agente.

Non ha bisogno di API esterne — lavora solo sui dati interni.

Input:
  - data/macro/briefing.json        (Zeta)
  - data/sentiment/sentiment.json   (Eta)
  - data/internal/picks.json        (Alpha)
  - data/internal/analyses.json     (Beta)
  - data/internal/decisions.json    (Delta)
  - data/internal/portfolio.json    (Portfolio state)

Output:
  - data/internal/reports/          (report HTML/JSON)
  - data/internal/meetings/         (verbali riunioni)
  - data/internal/audit.jsonl       (append-only audit log)
  - data/internal/agent_scores.json (performance tracking)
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
SENTIMENT_DIR = DATA_DIR / "sentiment"
REPORTS_DIR = INTERNAL_DIR / "reports"
MEETINGS_DIR = INTERNAL_DIR / "meetings"

for d in [REPORTS_DIR, MEETINGS_DIR]:
    d.mkdir(parents=True, exist_ok=True)


# ──────────────────────────────────────────────
# INPUT READERS
# ──────────────────────────────────────────────

def _read_json(path: Path) -> dict | None:
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return None


def read_all_data() -> dict:
    """Legge tutti i dati prodotti dagli altri agenti."""
    return {
        "briefing": _read_json(MACRO_DIR / "briefing.json"),
        "sentiment": _read_json(SENTIMENT_DIR / "sentiment.json"),
        "picks": _read_json(INTERNAL_DIR / "picks.json"),
        "analyses": _read_json(INTERNAL_DIR / "analyses.json"),
        "decisions": _read_json(INTERNAL_DIR / "decisions.json"),
        "portfolio": _read_json(INTERNAL_DIR / "portfolio.json"),
    }


# ──────────────────────────────────────────────
# 1. AUDIT LOG (append-only)
# ──────────────────────────────────────────────

def append_audit_log(data: dict):
    """
    Aggiunge un entry all'audit log (JSONL — una riga per evento).
    Il log è append-only: non si cancella mai.
    """
    log_path = INTERNAL_DIR / "audit.jsonl"
    now = datetime.now()

    entry = {
        "timestamp": now.isoformat(),
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S"),
        "type": "pipeline_run",
    }

    # Regime
    briefing = data.get("briefing")
    if briefing:
        entry["regime"] = briefing.get("regime")
        entry["regime_confidence"] = briefing.get("regime_confidence")

    # Sentiment
    sentiment = data.get("sentiment")
    if sentiment:
        entry["sentiment_score"] = sentiment.get("overall_score")
        entry["sentiment_label"] = sentiment.get("overall_label")

    # Picks
    picks_data = data.get("picks")
    if picks_data:
        picks = picks_data.get("picks", [])
        entry["picks_count"] = len(picks)
        entry["picks"] = [p["symbol"] for p in picks]

    # Decisions
    decisions_data = data.get("decisions")
    if decisions_data:
        decisions = decisions_data.get("decisions", [])
        entry["decisions"] = []
        for d in decisions:
            entry["decisions"].append({
                "symbol": d["symbol"],
                "decision": d["decision"],
                "allocation": d.get("allocation_pct", 0),
                "amount": d.get("amount", 0),
                "conviction": d.get("conviction_score"),
                "objections": d.get("objections", []),
            })
        entry["total_approved"] = sum(1 for d in decisions if d["decision"] in ("APPROVED", "REDUCED"))
        entry["total_blocked"] = sum(1 for d in decisions if d["decision"] == "BLOCKED")
        entry["total_deployed"] = sum(d.get("amount", 0) for d in decisions if d["decision"] != "BLOCKED")

    # Portfolio
    portfolio = data.get("portfolio")
    if portfolio:
        positions = portfolio.get("positions", [])
        cash = portfolio.get("cash", 0)
        pos_value = sum(p.get("current_value", p.get("entry_value", 0)) for p in positions)
        entry["portfolio_value"] = round(cash + pos_value, 2)
        entry["cash"] = round(cash, 2)
        entry["num_positions"] = len(positions)

    with open(log_path, "a") as f:
        f.write(json.dumps(entry, default=str) + "\n")

    return entry


# ──────────────────────────────────────────────
# 2. INVESTMENT COMMITTEE MINUTES
# ──────────────────────────────────────────────

def generate_meeting_minutes(data: dict) -> dict | None:
    """
    Genera il verbale dell'Investment Committee.
    Un meeting = un pipeline run dove ci sono stati dei pick da valutare.
    """
    decisions_data = data.get("decisions")
    if not decisions_data:
        return None

    decisions = decisions_data.get("decisions", [])
    if not decisions:
        return None

    now = datetime.now()
    meeting_id = f"IC-{now.strftime('%Y%m%d-%H%M%S')}"

    # Partecipanti
    participants = ["Ω Omega (Chair)", "Ζ Zeta", "Η Eta", "Α Alpha", "Β Beta", "Δ Delta"]

    # Briefing context
    briefing = data.get("briefing", {})
    sentiment = data.get("sentiment", {})
    regime = briefing.get("regime", "UNKNOWN") if briefing else "UNKNOWN"
    sent_score = sentiment.get("overall_score", "N/A") if sentiment else "N/A"

    # Build minutes
    agenda_items = []
    for i, dec in enumerate(decisions, 1):
        pick_data = dec
        analysis = None

        # Cerca l'analisi corrispondente
        analyses_data = data.get("analyses")
        if analyses_data:
            for a in analyses_data.get("analyses", []):
                if a["pick"]["symbol"] == dec["symbol"]:
                    analysis = a
                    break

        memo = analysis.get("memo", {}) if analysis else {}

        item = {
            "item_number": i,
            "symbol": dec["symbol"],
            "name": dec.get("name", dec["symbol"]),
            "type": dec.get("type", "unknown"),
            "sector": dec.get("sector", "Unknown"),
            "price": dec.get("price"),

            # Alpha's proposal
            "alpha_score": analysis["pick"].get("score") if analysis else None,
            "alpha_reasons": analysis["pick"].get("reasons", []) if analysis else [],

            # Beta's analysis
            "beta_conviction": memo.get("conviction_score"),
            "beta_recommendation": memo.get("recommendation"),
            "beta_summary": memo.get("summary"),
            "beta_bull_case": memo.get("bull_case"),
            "beta_bear_case": memo.get("bear_case"),
            "beta_risk_factors": memo.get("risk_factors", []),

            # Delta's decision
            "delta_decision": dec["decision"],
            "delta_allocation": dec.get("allocation_pct", 0),
            "delta_amount": dec.get("amount", 0),
            "delta_stop_loss": dec.get("stop_loss_pct"),
            "delta_objections": dec.get("objections", []),
            "delta_warnings": dec.get("warnings", []),
        }
        agenda_items.append(item)

    # Vote summary
    approved = [d for d in decisions if d["decision"] == "APPROVED"]
    reduced = [d for d in decisions if d["decision"] == "REDUCED"]
    blocked = [d for d in decisions if d["decision"] == "BLOCKED"]

    minutes = {
        "meeting_id": meeting_id,
        "type": "Investment Committee",
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S"),
        "timestamp": now.isoformat(),
        "participants": participants,

        "context": {
            "regime": regime,
            "regime_confidence": briefing.get("regime_confidence") if briefing else None,
            "sentiment": sent_score,
            "vix": briefing.get("market_snapshot", {}).get("vix", {}).get("price") if briefing else None,
        },

        "proposals_reviewed": len(decisions),
        "agenda_items": agenda_items,

        "vote_summary": {
            "approved": len(approved),
            "reduced": len(reduced),
            "blocked": len(blocked),
            "total_deployed": sum(d.get("amount", 0) for d in approved + reduced),
        },

        "conclusion": _generate_conclusion(approved, reduced, blocked, regime),
    }

    # Salva
    filename = f"{meeting_id}.json"
    with open(MEETINGS_DIR / filename, "w") as f:
        json.dump(minutes, f, indent=2, default=str)

    return minutes


def _generate_conclusion(approved, reduced, blocked, regime):
    """Genera la conclusione del meeting."""
    parts = []

    if approved:
        symbols = ", ".join(d["symbol"] for d in approved)
        total = sum(d.get("amount", 0) for d in approved)
        parts.append(f"Approved {len(approved)} position(s): {symbols} (${total:,.0f} total)")

    if reduced:
        symbols = ", ".join(d["symbol"] for d in reduced)
        parts.append(f"Approved with reduction {len(reduced)} position(s): {symbols}")

    if blocked:
        symbols = ", ".join(d["symbol"] for d in blocked)
        reasons = [d.get("objections", ["N/A"])[0] for d in blocked]
        parts.append(f"Blocked {len(blocked)} proposal(s): {symbols}")
        for s, r in zip([d["symbol"] for d in blocked], reasons):
            parts.append(f"  - {s}: {r}")

    parts.append(f"Meeting conducted under {regime} regime conditions.")

    return " | ".join(parts) if len(parts) <= 3 else "\n".join(parts)


# ──────────────────────────────────────────────
# 3. AGENT PERFORMANCE TRACKING
# ──────────────────────────────────────────────

def update_agent_scores(data: dict) -> dict:
    """
    Traccia le performance di ogni agente nel tempo.
    Legge lo storico esistente e aggiunge i dati del run corrente.
    """
    scores_path = INTERNAL_DIR / "agent_scores.json"

    if scores_path.exists():
        with open(scores_path) as f:
            scores = json.load(f)
    else:
        scores = {
            "alpha": {"total_picks": 0, "approved": 0, "blocked": 0, "accuracy": 0},
            "beta": {"total_analyses": 0, "avg_conviction": 0, "buy_count": 0, "hold_count": 0, "avoid_count": 0},
            "delta": {"total_evaluated": 0, "approved": 0, "blocked": 0, "reduced": 0, "block_rate": 0},
            "zeta": {"runs": 0, "risk_on_count": 0, "risk_off_count": 0, "neutral_count": 0},
            "eta": {"runs": 0, "avg_sentiment": 0, "contrarian_signals": 0},
            "history": [],
        }

    now = datetime.now().isoformat()

    # Zeta
    briefing = data.get("briefing")
    if briefing:
        scores["zeta"]["runs"] += 1
        regime = briefing.get("regime", "NEUTRAL")
        if regime == "RISK-ON":
            scores["zeta"]["risk_on_count"] += 1
        elif regime == "RISK-OFF":
            scores["zeta"]["risk_off_count"] += 1
        else:
            scores["zeta"]["neutral_count"] += 1

    # Eta
    sentiment = data.get("sentiment")
    if sentiment:
        scores["eta"]["runs"] += 1
        s = sentiment.get("overall_score", 50)
        prev_avg = scores["eta"]["avg_sentiment"]
        runs = scores["eta"]["runs"]
        scores["eta"]["avg_sentiment"] = round(((prev_avg * (runs - 1)) + s) / runs, 1)
        if sentiment.get("contrarian_signal"):
            scores["eta"]["contrarian_signals"] += 1

    # Alpha
    picks_data = data.get("picks")
    decisions_data = data.get("decisions")
    if picks_data and decisions_data:
        picks = picks_data.get("picks", [])
        decisions = decisions_data.get("decisions", [])
        scores["alpha"]["total_picks"] += len(picks)
        for d in decisions:
            if d["decision"] in ("APPROVED", "REDUCED"):
                scores["alpha"]["approved"] += 1
            else:
                scores["alpha"]["blocked"] += 1
        total = scores["alpha"]["total_picks"]
        if total > 0:
            scores["alpha"]["accuracy"] = round(scores["alpha"]["approved"] / total * 100, 1)

    # Beta
    analyses_data = data.get("analyses")
    if analyses_data:
        analyses = analyses_data.get("analyses", [])
        scores["beta"]["total_analyses"] += len(analyses)
        for a in analyses:
            memo = a.get("memo", {})
            rec = memo.get("recommendation", "HOLD")
            if rec in ("BUY", "STRONG BUY"):
                scores["beta"]["buy_count"] += 1
            elif rec == "HOLD":
                scores["beta"]["hold_count"] += 1
            else:
                scores["beta"]["avoid_count"] += 1

        convictions = [a["memo"].get("conviction_score", 5) for a in analyses if "memo" in a]
        if convictions:
            all_convictions = scores["beta"].get("_all_convictions", [])
            all_convictions.extend(convictions)
            scores["beta"]["avg_conviction"] = round(sum(all_convictions) / len(all_convictions), 1)
            scores["beta"]["_all_convictions"] = all_convictions[-50:]  # keep last 50

    # Delta
    if decisions_data:
        decisions = decisions_data.get("decisions", [])
        scores["delta"]["total_evaluated"] += len(decisions)
        for d in decisions:
            if d["decision"] == "APPROVED":
                scores["delta"]["approved"] += 1
            elif d["decision"] == "REDUCED":
                scores["delta"]["reduced"] += 1
            else:
                scores["delta"]["blocked"] += 1
        total = scores["delta"]["total_evaluated"]
        if total > 0:
            scores["delta"]["block_rate"] = round(scores["delta"]["blocked"] / total * 100, 1)

    # History snapshot
    portfolio = data.get("portfolio")
    if portfolio:
        positions = portfolio.get("positions", [])
        cash = portfolio.get("cash", 0)
        pos_val = sum(p.get("current_value", p.get("entry_value", 0)) for p in positions)
        scores["history"].append({
            "timestamp": now,
            "portfolio_value": round(cash + pos_val, 2),
            "num_positions": len(positions),
            "cash": round(cash, 2),
        })
        scores["history"] = scores["history"][-100:]  # keep last 100

    # Salva
    with open(scores_path, "w") as f:
        json.dump(scores, f, indent=2, default=str)

    return scores


# ──────────────────────────────────────────────
# 4. PERFORMANCE REPORT
# ──────────────────────────────────────────────

def generate_performance_report(data: dict, scores: dict) -> dict:
    """Genera un report di performance del portafoglio e degli agenti."""
    now = datetime.now()
    report_id = f"PERF-{now.strftime('%Y%m%d-%H%M%S')}"

    portfolio = data.get("portfolio", {})
    positions = portfolio.get("positions", [])
    cash = portfolio.get("cash", 100000)
    initial = portfolio.get("initial_value", 100000)
    pos_value = sum(p.get("current_value", p.get("entry_value", 0)) for p in positions)
    total_value = cash + pos_value
    total_return = ((total_value - initial) / initial) * 100

    report = {
        "report_id": report_id,
        "type": "Performance Report",
        "date": now.strftime("%Y-%m-%d"),
        "timestamp": now.isoformat(),

        "portfolio": {
            "total_value": round(total_value, 2),
            "initial_value": initial,
            "total_return_pct": round(total_return, 2),
            "cash": round(cash, 2),
            "cash_pct": round(cash / total_value * 100, 1) if total_value > 0 else 100,
            "num_positions": len(positions),
            "positions": [{
                "symbol": p.get("symbol"),
                "entry_value": p.get("entry_value"),
                "current_value": p.get("current_value", p.get("entry_value")),
                "pnl": round(p.get("current_value", p.get("entry_value", 0)) - p.get("entry_value", 0), 2),
                "pnl_pct": round(((p.get("current_value", p.get("entry_value", 0)) / p.get("entry_value", 1)) - 1) * 100, 2),
            } for p in positions],
        },

        "agent_performance": {
            "alpha": {
                "total_picks": scores.get("alpha", {}).get("total_picks", 0),
                "approval_rate": scores.get("alpha", {}).get("accuracy", 0),
            },
            "beta": {
                "total_analyses": scores.get("beta", {}).get("total_analyses", 0),
                "avg_conviction": scores.get("beta", {}).get("avg_conviction", 0),
                "buy_rate": round(
                    scores["beta"]["buy_count"] / max(scores["beta"]["total_analyses"], 1) * 100, 1
                ) if "beta" in scores else 0,
            },
            "delta": {
                "total_evaluated": scores.get("delta", {}).get("total_evaluated", 0),
                "block_rate": scores.get("delta", {}).get("block_rate", 0),
            },
            "zeta": {
                "runs": scores.get("zeta", {}).get("runs", 0),
            },
            "eta": {
                "runs": scores.get("eta", {}).get("runs", 0),
                "avg_sentiment": scores.get("eta", {}).get("avg_sentiment", 0),
            },
        },
    }

    # Salva
    filename = f"{report_id}.json"
    with open(REPORTS_DIR / filename, "w") as f:
        json.dump(report, f, indent=2, default=str)

    return report


# ──────────────────────────────────────────────
# HUMAN-READABLE OUTPUT
# ──────────────────────────────────────────────

def format_audit_text(minutes: dict | None, report: dict, audit_entry: dict) -> str:
    """Formatta l'output di Iota."""
    lines = []
    lines.append(f"{'='*60}")
    lines.append(f"  Ι IOTA — AUDIT REPORT")
    lines.append(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"{'='*60}")
    lines.append("")

    # Audit log
    lines.append(f"  AUDIT LOG ENTRY:")
    lines.append(f"    Pipeline run recorded")
    lines.append(f"    Regime: {audit_entry.get('regime', 'N/A')}")
    lines.append(f"    Sentiment: {audit_entry.get('sentiment_score', 'N/A')}/100")
    lines.append(f"    Picks: {audit_entry.get('picks_count', 0)}")
    lines.append(f"    Approved: {audit_entry.get('total_approved', 0)}")
    lines.append(f"    Blocked: {audit_entry.get('total_blocked', 0)}")
    lines.append(f"    Deployed: ${audit_entry.get('total_deployed', 0):,.0f}")
    lines.append(f"    Portfolio: ${audit_entry.get('portfolio_value', 0):,.0f}")
    lines.append("")

    # Meeting minutes
    if minutes:
        lines.append(f"  MEETING MINUTES: {minutes['meeting_id']}")
        lines.append(f"    Type: {minutes['type']}")
        lines.append(f"    Participants: {', '.join(minutes['participants'])}")
        lines.append(f"    Proposals: {minutes['proposals_reviewed']}")
        lines.append(f"    Approved: {minutes['vote_summary']['approved']}")
        lines.append(f"    Reduced: {minutes['vote_summary']['reduced']}")
        lines.append(f"    Blocked: {minutes['vote_summary']['blocked']}")
        lines.append(f"    Deployed: ${minutes['vote_summary']['total_deployed']:,.0f}")
        lines.append("")
        for item in minutes.get("agenda_items", []):
            dec = item["delta_decision"]
            icon = "✅" if dec == "APPROVED" else ("⚠️" if dec == "REDUCED" else "❌")
            lines.append(f"    {icon} Item #{item['item_number']}: {item['symbol']} — {dec}")
            if item.get("beta_summary"):
                lines.append(f"       Beta: {item['beta_summary'][:100]}")
            if item.get("delta_objections"):
                lines.append(f"       Delta: {item['delta_objections'][0]}")
        lines.append("")

    # Performance
    p = report.get("portfolio", {})
    lines.append(f"  PORTFOLIO PERFORMANCE:")
    lines.append(f"    Total Value: ${p.get('total_value', 0):,.0f}")
    lines.append(f"    Total Return: {p.get('total_return_pct', 0):+.2f}%")
    lines.append(f"    Positions: {p.get('num_positions', 0)}")
    lines.append(f"    Cash: {p.get('cash_pct', 100):.0f}%")
    lines.append("")

    # Agent scores
    ap = report.get("agent_performance", {})
    lines.append(f"  AGENT SCORECARDS:")
    lines.append(f"    Alpha: {ap.get('alpha', {}).get('total_picks', 0)} picks, "
                 f"{ap.get('alpha', {}).get('approval_rate', 0):.0f}% approval rate")
    lines.append(f"    Beta:  {ap.get('beta', {}).get('total_analyses', 0)} analyses, "
                 f"avg conviction {ap.get('beta', {}).get('avg_conviction', 0):.1f}/10")
    lines.append(f"    Delta: {ap.get('delta', {}).get('total_evaluated', 0)} evaluated, "
                 f"{ap.get('delta', {}).get('block_rate', 0):.0f}% block rate")
    lines.append(f"    Zeta:  {ap.get('zeta', {}).get('runs', 0)} runs")
    lines.append(f"    Eta:   {ap.get('eta', {}).get('runs', 0)} runs, "
                 f"avg sentiment {ap.get('eta', {}).get('avg_sentiment', 0):.0f}/100")

    lines.append(f"\n{'='*60}")
    return "\n".join(lines)


# ──────────────────────────────────────────────
# MAIN — RUN IOTA
# ──────────────────────────────────────────────

def run(save: bool = True, verbose: bool = True) -> dict:
    """
    Esegue Iota: audit log, meeting minutes, performance report, agent scores.
    """
    print("[Ι IOTA] Initializing Auditor...")

    # 1. Leggi tutti i dati
    data = read_all_data()
    available = [k for k, v in data.items() if v is not None]
    print(f"[Ι IOTA] Data loaded: {', '.join(available)}")

    # 2. Audit log
    print("[Ι IOTA] Writing audit log entry...")
    audit_entry = append_audit_log(data)

    # 3. Meeting minutes
    print("[Ι IOTA] Generating Investment Committee minutes...")
    minutes = generate_meeting_minutes(data)
    if minutes:
        print(f"[Ι IOTA] Minutes: {minutes['meeting_id']} — {minutes['proposals_reviewed']} proposals")
    else:
        print("[Ι IOTA] No proposals to generate minutes for")

    # 4. Agent scores
    print("[Ι IOTA] Updating agent performance scores...")
    scores = update_agent_scores(data)

    # 5. Performance report
    print("[Ι IOTA] Generating performance report...")
    report = generate_performance_report(data, scores)
    print(f"[Ι IOTA] Report: {report['report_id']}")

    # 6. Output
    result = {
        "agent": "Ι Iota",
        "role": "Auditor",
        "timestamp": datetime.now().isoformat(),
        "audit_entry": audit_entry,
        "meeting_minutes": minutes,
        "performance_report": report,
        "agent_scores": scores,
    }

    if verbose:
        print()
        print(format_audit_text(minutes, report, audit_entry))

    return result


# ──────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────

if __name__ == "__main__":
    result = run()
