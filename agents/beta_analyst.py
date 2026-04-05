"""
Β BETA — Analyst
==================
AI Investment Firm — λ Forensics

Prende i pick di Alpha e li analizza in profondità.
Per stocks: fondamentali (P/E, revenue, margini, debito, cash flow).
Per crypto: market cap, volume profile, 52W performance, settore.

Usa Claude API per sintetizzare i dati in un Investment Memo strutturato
con bull case, bear case, target, e conviction score.

Data sources:
  - Alpha picks (data/internal/picks.json)
  - Zeta briefing (data/macro/briefing.json)
  - yfinance (fondamentali stocks, dati crypto)
  - Claude API (ragionamento e sintesi)

Output:
  - JSON con le analisi salvato in data/internal/analyses.json
  - Ogni analisi ha: investment memo, score, bull/bear case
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
INTERNAL_DIR.mkdir(parents=True, exist_ok=True)


# ──────────────────────────────────────────────
# INPUT READERS
# ──────────────────────────────────────────────

def read_alpha_picks() -> list:
    """Legge i pick di Alpha."""
    picks_path = INTERNAL_DIR / "picks.json"
    if picks_path.exists():
        with open(picks_path) as f:
            data = json.load(f)
            return data.get("picks", [])
    return []


def read_zeta_briefing() -> dict | None:
    """Legge il briefing macro di Zeta."""
    path = MACRO_DIR / "briefing.json"
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return None


# ──────────────────────────────────────────────
# FUNDAMENTAL DATA FETCHER
# ──────────────────────────────────────────────

def fetch_stock_fundamentals(symbol: str) -> dict | None:
    """
    Scarica i fondamentali di uno stock da yfinance.
    P/E, revenue, margini, debito, cash flow, dividendo, market cap.
    """
    import yfinance as yf

    try:
        t = yf.Ticker(symbol)
        info = t.info or {}

        # Income statement
        income = t.financials
        has_income = income is not None and not income.empty

        # Balance sheet
        balance = t.balance_sheet
        has_balance = balance is not None and not balance.empty

        # Cash flow
        cashflow = t.cashflow
        has_cashflow = cashflow is not None and not cashflow.empty

        fundamentals = {
            # Valuation
            "market_cap": info.get("marketCap"),
            "pe_trailing": info.get("trailingPE"),
            "pe_forward": info.get("forwardPE"),
            "peg_ratio": info.get("pegRatio"),
            "ps_ratio": info.get("priceToSalesTrailing12Months"),
            "pb_ratio": info.get("priceToBook"),
            "ev_ebitda": info.get("enterpriseToEbitda"),

            # Growth
            "revenue_growth": info.get("revenueGrowth"),
            "earnings_growth": info.get("earningsGrowth"),
            "revenue_ttm": info.get("totalRevenue"),
            "earnings_ttm": info.get("netIncomeToCommon"),

            # Margins
            "gross_margin": info.get("grossMargins"),
            "operating_margin": info.get("operatingMargins"),
            "profit_margin": info.get("profitMargins"),

            # Balance sheet
            "total_debt": info.get("totalDebt"),
            "total_cash": info.get("totalCash"),
            "debt_to_equity": info.get("debtToEquity"),
            "current_ratio": info.get("currentRatio"),

            # Cash flow
            "free_cash_flow": info.get("freeCashflow"),
            "operating_cash_flow": info.get("operatingCashflow"),

            # Dividend
            "dividend_yield": info.get("dividendYield"),

            # Other
            "sector": info.get("sector", "Unknown"),
            "industry": info.get("industry", "Unknown"),
            "employees": info.get("fullTimeEmployees"),
            "beta": info.get("beta"),
            "target_mean_price": info.get("targetMeanPrice"),
            "recommendation": info.get("recommendationKey"),
            "analyst_count": info.get("numberOfAnalystOpinions"),
        }

        # Pulisci None e NaN
        clean = {}
        for k, v in fundamentals.items():
            if v is not None and v == v:  # v == v filtra NaN
                if isinstance(v, float):
                    clean[k] = round(v, 4)
                else:
                    clean[k] = v
            else:
                clean[k] = None

        return clean

    except Exception as e:
        return {"error": str(e)}


def fetch_crypto_data(symbol: str) -> dict | None:
    """
    Scarica dati crypto da yfinance.
    Per crypto non ci sono fondamentali tradizionali — usiamo
    market cap, volume, performance a vari timeframe.
    """
    import yfinance as yf

    try:
        t = yf.Ticker(symbol)
        info = t.info or {}
        hist = t.history(period="1y")

        if hist.empty:
            return None

        close = hist['Close']
        current = float(close.iloc[-1])

        # Performance a vari timeframe
        def pct_change(days):
            if len(close) >= days:
                old = float(close.iloc[-days])
                return round(((current - old) / old) * 100, 2)
            return None

        # Volatilità (deviazione standard dei rendimenti giornalieri, annualizzata)
        returns = close.pct_change().dropna()
        volatility_30d = float(returns.tail(30).std() * (365 ** 0.5) * 100) if len(returns) >= 30 else None

        data = {
            "market_cap": info.get("marketCap"),
            "volume_24h": info.get("volume24Hr") or info.get("volume"),
            "circulating_supply": info.get("circulatingSupply"),

            "perf_7d": pct_change(7),
            "perf_30d": pct_change(30),
            "perf_90d": pct_change(90),
            "perf_1y": pct_change(365),

            "high_52w": round(float(hist['High'].max()), 2),
            "low_52w": round(float(hist['Low'].min()), 2),
            "from_ath_pct": round(((current - float(hist['High'].max())) / float(hist['High'].max())) * 100, 2),

            "volatility_30d_ann": round(volatility_30d, 1) if volatility_30d else None,

            "sector": "Cryptocurrency",
        }

        return data

    except Exception as e:
        return {"error": str(e)}


# ──────────────────────────────────────────────
# CLAUDE API — INVESTMENT MEMO GENERATOR
# ──────────────────────────────────────────────

def generate_memo_with_claude(
    pick: dict,
    fundamentals: dict,
    macro_context: str,
    api_key: str,
) -> dict:
    """
    Usa Claude API per generare un Investment Memo strutturato.
    Ritorna: bull_case, bear_case, conviction_score, target, summary.
    """
    asset_type = pick.get("type", "stock")

    if asset_type == "stock":
        data_section = _format_stock_data(pick, fundamentals)
    else:
        data_section = _format_crypto_data(pick, fundamentals)

    prompt = f"""You are Beta, the Analyst agent of an AI Investment Firm. You produce Investment Memos.

ASSET: {pick['symbol']} — {pick['name']} ({pick['sector']})
TYPE: {asset_type.upper()}

ALPHA'S PICK SIGNALS:
{json.dumps(pick.get('reasons', []), indent=2)}
Alpha Score: {pick.get('score', 'N/A')}

{data_section}

MACRO CONTEXT (from Zeta):
{macro_context}

---

Produce a structured Investment Memo. Be direct, analytical, and honest. If the data is weak, say so.

Respond in this EXACT JSON format (no markdown, no backticks, only raw JSON).
Include BOTH English and Italian versions for all text fields (Italian fields have _it suffix):
{{
  "conviction_score": <1-10 integer>,
  "recommendation": "<STRONG BUY | BUY | HOLD | AVOID>",
  "summary": "<2-3 sentence summary in English>",
  "summary_it": "<same summary in Italian>",
  "bull_case": "<2-3 sentences: best case in English>",
  "bull_case_it": "<same bull case in Italian>",
  "bear_case": "<2-3 sentences: worst case in English>",
  "bear_case_it": "<same bear case in Italian>",
  "key_metrics": "<3-4 most important metrics, one line each, in English>",
  "key_metrics_it": "<same key metrics in Italian>",
  "risk_factors": ["<risk 1 in English>", "<risk 2>", "<risk 3>"],
  "risk_factors_it": ["<risk 1 in Italian>", "<risk 2>", "<risk 3>"],
  "target_upside_pct": <estimated upside percentage as number, null if uncertain>,
  "time_horizon": "<short-term (1-3mo) | medium-term (3-12mo) | long-term (12mo+)>"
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
            return {"error": f"API error {response.status_code}: {response.text[:200]}"}

        data = response.json()
        text = data["content"][0]["text"].strip()

        # Pulisci eventuale markdown wrapping
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
            text = text.rsplit("```", 1)[0]
        text = text.strip()

        memo = json.loads(text)
        return memo

    except json.JSONDecodeError as e:
        return {"error": f"JSON parse error: {str(e)}", "raw_response": text[:500]}
    except requests.exceptions.Timeout:
        return {"error": "Claude API timeout (30s)"}
    except Exception as e:
        return {"error": f"Claude API error: {str(e)}"}


def _format_stock_data(pick: dict, fund: dict) -> str:
    """Formatta i fondamentali stock per il prompt Claude."""
    lines = ["FUNDAMENTAL DATA:"]

    mappings = [
        ("Market Cap", "market_cap", lambda v: f"${v/1e9:.1f}B" if v and v > 1e9 else f"${v/1e6:.0f}M" if v else "N/A"),
        ("P/E (trailing)", "pe_trailing", lambda v: f"{v:.1f}" if v else "N/A"),
        ("P/E (forward)", "pe_forward", lambda v: f"{v:.1f}" if v else "N/A"),
        ("PEG Ratio", "peg_ratio", lambda v: f"{v:.2f}" if v else "N/A"),
        ("Revenue Growth", "revenue_growth", lambda v: f"{v*100:.1f}%" if v else "N/A"),
        ("Earnings Growth", "earnings_growth", lambda v: f"{v*100:.1f}%" if v else "N/A"),
        ("Gross Margin", "gross_margin", lambda v: f"{v*100:.1f}%" if v else "N/A"),
        ("Operating Margin", "operating_margin", lambda v: f"{v*100:.1f}%" if v else "N/A"),
        ("Profit Margin", "profit_margin", lambda v: f"{v*100:.1f}%" if v else "N/A"),
        ("Debt/Equity", "debt_to_equity", lambda v: f"{v:.1f}" if v else "N/A"),
        ("Current Ratio", "current_ratio", lambda v: f"{v:.2f}" if v else "N/A"),
        ("Free Cash Flow", "free_cash_flow", lambda v: f"${v/1e9:.1f}B" if v and abs(v) > 1e9 else f"${v/1e6:.0f}M" if v else "N/A"),
        ("Dividend Yield", "dividend_yield", lambda v: f"{v*100:.2f}%" if v else "None"),
        ("Beta", "beta", lambda v: f"{v:.2f}" if v else "N/A"),
        ("Analyst Target", "target_mean_price", lambda v: f"${v:.2f}" if v else "N/A"),
        ("Analyst Consensus", "recommendation", lambda v: v if v else "N/A"),
    ]

    for label, key, fmt in mappings:
        val = fund.get(key)
        lines.append(f"  {label}: {fmt(val)}")

    # Alpha's technical data
    lines.append(f"\nTECHNICAL DATA (from Alpha):")
    lines.append(f"  Price: ${pick.get('price', 'N/A')}")
    lines.append(f"  Daily Change: {pick.get('daily_change_pct', 'N/A')}%")
    lines.append(f"  Momentum 20D: {pick.get('momentum_20d', 'N/A')}%")
    lines.append(f"  RSI(14): {pick.get('rsi_14', 'N/A')}")
    lines.append(f"  Volume Ratio: {pick.get('volume_ratio', 'N/A')}x avg")
    lines.append(f"  52W Range Position: {pick.get('range_position', 'N/A')}")

    return "\n".join(lines)


def _format_crypto_data(pick: dict, data: dict) -> str:
    """Formatta i dati crypto per il prompt Claude."""
    lines = ["CRYPTO DATA:"]

    mc = data.get("market_cap")
    lines.append(f"  Market Cap: ${mc/1e9:.1f}B" if mc and mc > 1e9 else f"  Market Cap: ${mc/1e6:.0f}M" if mc else "  Market Cap: N/A")
    lines.append(f"  7D Performance: {data.get('perf_7d', 'N/A')}%")
    lines.append(f"  30D Performance: {data.get('perf_30d', 'N/A')}%")
    lines.append(f"  90D Performance: {data.get('perf_90d', 'N/A')}%")
    lines.append(f"  1Y Performance: {data.get('perf_1y', 'N/A')}%")
    lines.append(f"  From ATH: {data.get('from_ath_pct', 'N/A')}%")
    lines.append(f"  30D Volatility (ann.): {data.get('volatility_30d_ann', 'N/A')}%")
    lines.append(f"  52W High: ${data.get('high_52w', 'N/A')}")
    lines.append(f"  52W Low: ${data.get('low_52w', 'N/A')}")

    lines.append(f"\nTECHNICAL DATA (from Alpha):")
    lines.append(f"  Price: ${pick.get('price', 'N/A')}")
    lines.append(f"  Momentum 20D: {pick.get('momentum_20d', 'N/A')}%")
    lines.append(f"  RSI(14): {pick.get('rsi_14', 'N/A')}")
    lines.append(f"  Volume Ratio: {pick.get('volume_ratio', 'N/A')}x avg")

    return "\n".join(lines)


# ──────────────────────────────────────────────
# FALLBACK — ANALISI SENZA CLAUDE API
# ──────────────────────────────────────────────

def generate_memo_local(pick: dict, fundamentals: dict) -> dict:
    """
    Genera un memo basico senza Claude API.
    Usa regole deterministiche sui fondamentali.
    Utile per testing o quando non hai crediti API.
    """
    score = 5  # Partenza neutra
    bull_points = []
    bear_points = []

    if pick["type"] == "stock":
        pe = fundamentals.get("pe_trailing")
        if pe is not None:
            if pe < 15:
                score += 1
                bull_points.append(f"Low P/E ({pe:.1f}) suggests undervaluation")
            elif pe > 40:
                score -= 1
                bear_points.append(f"High P/E ({pe:.1f}) implies stretched valuation")

        rg = fundamentals.get("revenue_growth")
        if rg is not None:
            if rg > 0.2:
                score += 1
                bull_points.append(f"Strong revenue growth ({rg*100:.0f}%)")
            elif rg < 0:
                score -= 1
                bear_points.append(f"Revenue declining ({rg*100:.0f}%)")

        pm = fundamentals.get("profit_margin")
        if pm is not None:
            if pm > 0.2:
                score += 1
                bull_points.append(f"Healthy profit margin ({pm*100:.0f}%)")
            elif pm < 0:
                score -= 1
                bear_points.append("Company is unprofitable")

        dte = fundamentals.get("debt_to_equity")
        if dte is not None:
            if dte > 200:
                score -= 1
                bear_points.append(f"High leverage (D/E: {dte:.0f})")

        fcf = fundamentals.get("free_cash_flow")
        if fcf is not None and fcf > 0:
            score += 1
            bull_points.append("Positive free cash flow")
    else:
        # Crypto
        perf_30d = fundamentals.get("perf_30d")
        if perf_30d is not None:
            if perf_30d > 20:
                score += 1
                bull_points.append(f"Strong 30D performance (+{perf_30d:.0f}%)")
            elif perf_30d < -20:
                bear_points.append(f"Weak 30D performance ({perf_30d:.0f}%)")

        vol = fundamentals.get("volatility_30d_ann")
        if vol is not None and vol > 100:
            bear_points.append(f"Extremely volatile ({vol:.0f}% annualized)")

        from_ath = fundamentals.get("from_ath_pct")
        if from_ath is not None and from_ath < -50:
            bull_points.append(f"Significant discount from ATH ({from_ath:.0f}%)")

    score = max(1, min(10, score))

    if score >= 7:
        rec = "BUY"
    elif score >= 5:
        rec = "HOLD"
    else:
        rec = "AVOID"

    return {
        "conviction_score": score,
        "recommendation": rec,
        "summary": f"Local analysis of {pick['symbol']}. Score {score}/10 based on available fundamentals.",
        "summary_it": f"Analisi locale di {pick['symbol']}. Punteggio {score}/10 basato sui fondamentali disponibili.",
        "bull_case": " ".join(bull_points) if bull_points else "No strong bullish signals identified.",
        "bull_case_it": " ".join(bull_points) if bull_points else "Nessun segnale rialzista forte identificato.",
        "bear_case": " ".join(bear_points) if bear_points else "No major red flags detected.",
        "bear_case_it": " ".join(bear_points) if bear_points else "Nessun segnale ribassista importante rilevato.",
        "key_metrics": "See fundamental data above.",
        "key_metrics_it": "Vedi i dati fondamentali sopra.",
        "risk_factors": bear_points[:3] if bear_points else ["Standard market risk"],
        "risk_factors_it": bear_points[:3] if bear_points else ["Rischio di mercato standard"],
        "target_upside_pct": None,
        "time_horizon": "medium-term (3-12mo)",
        "_source": "local_rules (no Claude API)",
    }


# ──────────────────────────────────────────────
# HUMAN-READABLE OUTPUT
# ──────────────────────────────────────────────

def format_analysis_text(analysis: dict) -> str:
    """Formatta un'analisi per output leggibile."""
    pick = analysis["pick"]
    memo = analysis["memo"]
    lines = []

    type_icon = "📈" if pick["type"] == "stock" else "🪙"
    score = memo.get("conviction_score", "?")
    rec = memo.get("recommendation", "?")

    # Colore rec
    rec_marker = "✅" if rec in ("BUY", "STRONG BUY") else ("⚠️" if rec == "HOLD" else "❌")

    lines.append(f"  ┌─ INVESTMENT MEMO {'─'*38}")
    lines.append(f"  │ {type_icon} {pick['symbol']} — {pick['name']} ({pick['sector']})")
    lines.append(f"  │ Price: ${pick.get('price', 'N/A'):,.2f}")
    lines.append(f"  │")
    lines.append(f"  │ {rec_marker} Recommendation: {rec}")
    lines.append(f"  │ Conviction Score: {score}/10")
    lines.append(f"  │ Time Horizon: {memo.get('time_horizon', 'N/A')}")

    upside = memo.get("target_upside_pct")
    if upside is not None:
        lines.append(f"  │ Target Upside: {'+' if upside > 0 else ''}{upside:.0f}%")

    lines.append(f"  │")
    lines.append(f"  │ SUMMARY:")
    lines.append(f"  │   {memo.get('summary', 'N/A')}")
    lines.append(f"  │")
    lines.append(f"  │ BULL CASE:")
    lines.append(f"  │   {memo.get('bull_case', 'N/A')}")
    lines.append(f"  │")
    lines.append(f"  │ BEAR CASE:")
    lines.append(f"  │   {memo.get('bear_case', 'N/A')}")
    lines.append(f"  │")
    lines.append(f"  │ RISK FACTORS:")
    for r in memo.get("risk_factors", []):
        lines.append(f"  │   ⚠ {r}")
    lines.append(f"  └{'─'*55}")

    return "\n".join(lines)


# ──────────────────────────────────────────────
# MAIN — RUN BETA
# ──────────────────────────────────────────────

def run(claude_api_key: str = None, save: bool = True, verbose: bool = True) -> dict:
    """
    Esegue Beta: legge i pick di Alpha, analizza ognuno, produce Investment Memos.

    Args:
        claude_api_key: Anthropic API key (opzionale — senza, usa analisi locale)
        save: salva le analisi in data/internal/analyses.json
        verbose: stampa output formattato
    """
    import yfinance as yf

    print("[Β BETA] Initializing Analyst...")

    # 1. Leggi pick di Alpha
    picks = read_alpha_picks()
    if not picks:
        print("[Β BETA] No picks found from Alpha. Run Alpha first.")
        return {"agent": "Β Beta", "analyses": [], "error": "No picks"}

    print(f"[Β BETA] Loaded {len(picks)} pick(s) from Alpha")

    # 2. Leggi briefing Zeta per contesto macro
    briefing = read_zeta_briefing()
    if briefing:
        regime = briefing.get("regime", "NEUTRAL")
        macro_context = (
            f"Regime: {regime} (confidence {briefing.get('regime_confidence', '?')}%). "
            f"VIX: {briefing.get('market_snapshot', {}).get('vix', {}).get('price', 'N/A')}. "
            f"S&P500: {briefing.get('market_snapshot', {}).get('sp500', {}).get('price', 'N/A')}. "
        )
        alerts = briefing.get("alerts", [])
        if alerts:
            macro_context += f"Alerts: {'; '.join(alerts)}. "
        print(f"[Β BETA] Macro context loaded — {regime}")
    else:
        regime = "NEUTRAL"
        macro_context = "No macro data available. Assume neutral conditions."
        print("[Β BETA] No Zeta briefing — using neutral context")

    use_claude = claude_api_key is not None
    if use_claude:
        print("[Β BETA] Claude API enabled — generating AI-powered memos")
    else:
        print("[Β BETA] No Claude API key — using local rule-based analysis")
        print("[Β BETA] Set ANTHROPIC_API_KEY env var for AI-powered memos")

    # 3. Analizza ogni pick
    analyses = []
    for i, pick in enumerate(picks, 1):
        symbol = pick["symbol"]
        asset_type = pick.get("type", "stock")
        print(f"[Β BETA] Analyzing {i}/{len(picks)}: {symbol} ({asset_type})...")

        # Fetch fondamentali
        if asset_type == "stock":
            fundamentals = fetch_stock_fundamentals(symbol)
        else:
            fundamentals = fetch_crypto_data(symbol)

        if fundamentals is None:
            fundamentals = {"error": "Failed to fetch data"}

        # Genera memo
        if use_claude and "error" not in fundamentals:
            memo = generate_memo_with_claude(pick, fundamentals, macro_context, claude_api_key)
        else:
            memo = generate_memo_local(pick, fundamentals)

        analysis = {
            "pick": pick,
            "fundamentals": fundamentals,
            "memo": memo,
            "timestamp": datetime.now().isoformat(),
        }
        analyses.append(analysis)

        if verbose:
            print()
            print(format_analysis_text(analysis))
            print()

    # 4. Prepara output
    result = {
        "agent": "Β Beta",
        "role": "Analyst",
        "timestamp": datetime.now().isoformat(),
        "regime": regime,
        "total_analyzed": len(analyses),
        "claude_powered": use_claude,
        "analyses": analyses,
        "summary": {
            "strong_buy": sum(1 for a in analyses if a["memo"].get("recommendation") == "STRONG BUY"),
            "buy": sum(1 for a in analyses if a["memo"].get("recommendation") == "BUY"),
            "hold": sum(1 for a in analyses if a["memo"].get("recommendation") == "HOLD"),
            "avoid": sum(1 for a in analyses if a["memo"].get("recommendation") == "AVOID"),
        },
    }

    # 5. Salva
    if save:
        output_path = INTERNAL_DIR / "analyses.json"
        with open(output_path, "w") as f:
            json.dump(result, f, indent=2, default=str)
        print(f"[Β BETA] Analyses saved to {output_path}")

    # 6. Stampa summary
    if verbose:
        s = result["summary"]
        print(f"\n{'='*60}")
        print(f"  Β BETA — ANALYSIS SUMMARY")
        print(f"{'='*60}")
        print(f"  Total analyzed: {result['total_analyzed']}")
        print(f"  STRONG BUY: {s['strong_buy']}")
        print(f"  BUY:        {s['buy']}")
        print(f"  HOLD:       {s['hold']}")
        print(f"  AVOID:      {s['avoid']}")
        print(f"  Claude AI:  {'Yes' if use_claude else 'No (local rules)'}")
        print(f"{'='*60}")
        print(f"  Analyses ready for Delta (Risk Manager)")
        print()

    return result


# ──────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Β Beta — Analyst")
    parser.add_argument("--claude-key", type=str, default=None,
                        help="Anthropic API key (or set ANTHROPIC_API_KEY env var)")
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--quiet", action="store_true")

    args = parser.parse_args()

    claude_key = args.claude_key or os.environ.get("ANTHROPIC_API_KEY")

    result = run(
        claude_api_key=claude_key,
        save=not args.no_save,
        verbose=not args.quiet
    )
