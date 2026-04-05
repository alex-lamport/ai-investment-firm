"""
Ζ ZETA — Macro Sentinel
========================
AI Investment Firm — λ Forensics

Il primo agente del sistema. Monitora il contesto macroeconomico
e classifica il regime di mercato (RISK-ON / RISK-OFF / NEUTRAL).

Produce il Morning Briefing che tutti gli altri agenti consumano.

Data sources:
  - FRED API (macro indicators: GDP, CPI, rates, unemployment...)
  - yfinance (real-time: VIX, DXY, S&P500, Treasury yields, BTC, ETH)

Output:
  - JSON briefing salvato in data/macro/briefing.json
  - Regime classification con confidence score
  - Alert flags per condizioni anomale
"""

import json
import os
import ssl
import certifi
from datetime import datetime, timedelta
from pathlib import Path

# Fix SSL certificates on macOS Python
os.environ['SSL_CERT_FILE'] = certifi.where()
os.environ['REQUESTS_CA_BUNDLE'] = certifi.where()
ssl._create_default_https_context = lambda: ssl.create_default_context(cafile=certifi.where())

# ──────────────────────────────────────────────
# CONFIGURAZIONE
# ──────────────────────────────────────────────

# Percorso base del progetto
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
MACRO_DIR = DATA_DIR / "macro"
MACRO_DIR.mkdir(parents=True, exist_ok=True)

# FRED series IDs — le serie macro essenziali
FRED_SERIES = {
    "fed_funds":        "FEDFUNDS",       # Federal Funds Rate
    "cpi":              "CPIAUCSL",       # Consumer Price Index
    "unemployment":     "UNRATE",         # Unemployment Rate
    "gdp_growth":       "A191RL1Q225SBEA",# Real GDP Growth Rate (quarterly, annualized)
    "yield_10y":        "DGS10",          # 10-Year Treasury Yield
    "yield_2y":         "DGS2",           # 2-Year Treasury Yield
    "breakeven_10y":    "T10YIE",         # 10-Year Breakeven Inflation
    "hy_spread":        "BAMLH0A0HYM2",   # High Yield Option-Adjusted Spread
    "consumer_sent":    "UMCSENT",        # Consumer Sentiment (Michigan)
    "m2":               "M2SL",           # M2 Money Supply
}

# yfinance tickers per dati real-time
YF_TICKERS = {
    "vix":    "^VIX",
    "sp500":  "^GSPC",
    "nasdaq": "^IXIC",
    "dxy":    "DX-Y.NYB",
    "tnx":    "^TNX",       # 10Y Treasury Yield (real-time)
    "btc":    "BTC-USD",
    "eth":    "ETH-USD",
    "sol":    "SOL-USD",
    "gold":   "GC=F",
}

# Soglie per classificazione regime
REGIME_THRESHOLDS = {
    "vix_high":         25.0,   # VIX sopra = paura
    "vix_low":          15.0,   # VIX sotto = calma
    "hy_spread_high":   5.0,    # High yield spread sopra = stress creditizio
    "hy_spread_low":    3.5,    # Sotto = condizioni normali
    "yield_curve_inv":  0.0,    # 10Y - 2Y < 0 = inversione (recessione signal)
    "unemployment_high": 5.0,   # Sopra = economia debole
    "cpi_high":         4.0,    # Inflazione sopra = hawkish
    "cpi_target":       2.0,    # Target Fed
}


# ──────────────────────────────────────────────
# FRED DATA FETCHER
# ──────────────────────────────────────────────

def fetch_fred_data(api_key: str) -> dict:
    """
    Scarica gli ultimi valori dalle serie FRED.
    Ritorna un dict con i valori più recenti per ogni indicatore.
    """
    from fredapi import Fred
    fred = Fred(api_key=api_key)
    
    results = {}
    for name, series_id in FRED_SERIES.items():
        try:
            data = fred.get_series(series_id)
            # Prendi l'ultimo valore non-NaN
            latest = data.dropna().iloc[-1]
            latest_date = data.dropna().index[-1]
            results[name] = {
                "value": round(float(latest), 4),
                "date": latest_date.strftime("%Y-%m-%d"),
                "series_id": series_id
            }
        except Exception as e:
            results[name] = {
                "value": None,
                "date": None,
                "error": str(e),
                "series_id": series_id
            }
    
    return results


# ──────────────────────────────────────────────
# YFINANCE DATA FETCHER
# ──────────────────────────────────────────────

def fetch_yf_data() -> dict:
    """
    Scarica prezzi real-time e dati di mercato da yfinance.
    Ritorna un dict con prezzo corrente, change %, e dati aggiuntivi.
    """
    import yfinance as yf
    
    results = {}
    for name, ticker in YF_TICKERS.items():
        try:
            t = yf.Ticker(ticker)
            hist = t.history(period="5d")
            
            if hist.empty:
                results[name] = {"price": None, "error": "No data"}
                continue
            
            current = float(hist['Close'].iloc[-1])
            prev = float(hist['Close'].iloc[-2]) if len(hist) > 1 else current
            change_pct = ((current - prev) / prev) * 100
            
            # 52-week range per contesto
            hist_1y = t.history(period="1y")
            high_52w = float(hist_1y['High'].max()) if not hist_1y.empty else None
            low_52w = float(hist_1y['Low'].min()) if not hist_1y.empty else None
            
            results[name] = {
                "price": round(current, 2),
                "change_pct": round(change_pct, 2),
                "high_52w": round(high_52w, 2) if high_52w else None,
                "low_52w": round(low_52w, 2) if low_52w else None,
            }
        except Exception as e:
            results[name] = {"price": None, "error": str(e)}
    
    return results


# ──────────────────────────────────────────────
# REGIME CLASSIFICATION
# ──────────────────────────────────────────────

def classify_regime(fred_data: dict, yf_data: dict) -> dict:
    """
    Classifica il regime di mercato basandosi su multipli indicatori.
    
    Ritorna:
      regime: RISK-ON / RISK-OFF / NEUTRAL
      confidence: 0-100
      signals: lista di segnali bull/bear con peso
      alerts: condizioni anomale che richiedono attenzione
    """
    signals = []
    alerts = []
    score = 0  # positivo = risk-on, negativo = risk-off
    
    # 1. VIX — Indicatore primario di paura
    vix = yf_data.get("vix", {}).get("price")
    if vix is not None:
        if vix < REGIME_THRESHOLDS["vix_low"]:
            signals.append({"indicator": "VIX", "value": vix, "signal": "BULLISH", "weight": 2, "note": "Low volatility, market calm"})
            score += 2
        elif vix > REGIME_THRESHOLDS["vix_high"]:
            signals.append({"indicator": "VIX", "value": vix, "signal": "BEARISH", "weight": 2, "note": "High volatility, market fear"})
            score -= 2
            if vix > 35:
                alerts.append(f"VIX SPIKE at {vix} — extreme fear territory")
        else:
            signals.append({"indicator": "VIX", "value": vix, "signal": "NEUTRAL", "weight": 0, "note": "Normal range"})
    
    # 2. Yield Curve — Spread 10Y - 2Y
    y10 = fred_data.get("yield_10y", {}).get("value")
    y2 = fred_data.get("yield_2y", {}).get("value")
    if y10 is not None and y2 is not None:
        spread = y10 - y2
        if spread < REGIME_THRESHOLDS["yield_curve_inv"]:
            signals.append({"indicator": "Yield Curve", "value": round(spread, 3), "signal": "BEARISH", "weight": 2, "note": "Inverted — recession signal"})
            score -= 2
            alerts.append(f"YIELD CURVE INVERTED at {round(spread, 3)}% — historical recession predictor")
        elif spread > 0.5:
            signals.append({"indicator": "Yield Curve", "value": round(spread, 3), "signal": "BULLISH", "weight": 1, "note": "Normal steepening"})
            score += 1
        else:
            signals.append({"indicator": "Yield Curve", "value": round(spread, 3), "signal": "NEUTRAL", "weight": 0, "note": "Flat"})
    
    # 3. High Yield Spread — Stress creditizio
    hy = fred_data.get("hy_spread", {}).get("value")
    if hy is not None:
        if hy > REGIME_THRESHOLDS["hy_spread_high"]:
            signals.append({"indicator": "HY Spread", "value": hy, "signal": "BEARISH", "weight": 2, "note": "Credit stress elevated"})
            score -= 2
            alerts.append(f"HIGH YIELD SPREAD at {hy}% — credit market stress")
        elif hy < REGIME_THRESHOLDS["hy_spread_low"]:
            signals.append({"indicator": "HY Spread", "value": hy, "signal": "BULLISH", "weight": 1, "note": "Credit conditions tight"})
            score += 1
        else:
            signals.append({"indicator": "HY Spread", "value": hy, "signal": "NEUTRAL", "weight": 0, "note": "Normal range"})
    
    # 4. Fed Funds Rate — Politica monetaria
    ff = fred_data.get("fed_funds", {}).get("value")
    if ff is not None:
        if ff > 5.0:
            signals.append({"indicator": "Fed Funds", "value": ff, "signal": "BEARISH", "weight": 1, "note": "Restrictive policy"})
            score -= 1
        elif ff < 2.0:
            signals.append({"indicator": "Fed Funds", "value": ff, "signal": "BULLISH", "weight": 1, "note": "Accommodative policy"})
            score += 1
        else:
            signals.append({"indicator": "Fed Funds", "value": ff, "signal": "NEUTRAL", "weight": 0, "note": f"Rate at {ff}%"})
    
    # 5. CPI — Inflazione
    cpi_val = fred_data.get("cpi", {}).get("value")
    if cpi_val is not None:
        # CPI è un indice, non un tasso — qui usiamo breakeven inflation come proxy
        bei = fred_data.get("breakeven_10y", {}).get("value")
        if bei is not None:
            if bei > REGIME_THRESHOLDS["cpi_high"]:
                signals.append({"indicator": "Breakeven Inflation", "value": bei, "signal": "BEARISH", "weight": 1, "note": "Inflation expectations elevated"})
                score -= 1
            elif bei < REGIME_THRESHOLDS["cpi_target"]:
                signals.append({"indicator": "Breakeven Inflation", "value": bei, "signal": "BULLISH", "weight": 1, "note": "Inflation expectations anchored"})
                score += 1
            else:
                signals.append({"indicator": "Breakeven Inflation", "value": bei, "signal": "NEUTRAL", "weight": 0, "note": "Near target"})
    
    # 6. Unemployment
    unemp = fred_data.get("unemployment", {}).get("value")
    if unemp is not None:
        if unemp > REGIME_THRESHOLDS["unemployment_high"]:
            signals.append({"indicator": "Unemployment", "value": unemp, "signal": "BEARISH", "weight": 1, "note": "Labor market weakening"})
            score -= 1
        elif unemp < 4.0:
            signals.append({"indicator": "Unemployment", "value": unemp, "signal": "BULLISH", "weight": 1, "note": "Strong labor market"})
            score += 1
        else:
            signals.append({"indicator": "Unemployment", "value": unemp, "signal": "NEUTRAL", "weight": 0, "note": "Normal range"})
    
    # 7. S&P 500 momentum
    sp = yf_data.get("sp500", {})
    if sp.get("price") and sp.get("change_pct") is not None:
        change = sp["change_pct"]
        if change > 1.0:
            signals.append({"indicator": "S&P 500", "value": sp["price"], "signal": "BULLISH", "weight": 1, "note": f"Up {change:.1f}% today"})
            score += 1
        elif change < -1.0:
            signals.append({"indicator": "S&P 500", "value": sp["price"], "signal": "BEARISH", "weight": 1, "note": f"Down {change:.1f}% today"})
            score -= 1
    
    # 8. BTC come barometro risk appetite
    btc = yf_data.get("btc", {})
    if btc.get("change_pct") is not None:
        btc_change = btc["change_pct"]
        if btc_change > 3.0:
            signals.append({"indicator": "BTC", "value": btc.get("price"), "signal": "BULLISH", "weight": 1, "note": f"Risk appetite strong (+{btc_change:.1f}%)"})
            score += 1
        elif btc_change < -3.0:
            signals.append({"indicator": "BTC", "value": btc.get("price"), "signal": "BEARISH", "weight": 1, "note": f"Risk-off in crypto ({btc_change:.1f}%)"})
            score -= 1
    
    # ── Calcolo regime finale ──
    max_possible = sum(abs(s["weight"]) for s in signals) or 1
    confidence = min(100, int(abs(score) / max_possible * 100))
    
    if score >= 3:
        regime = "RISK-ON"
    elif score <= -3:
        regime = "RISK-OFF"
    else:
        regime = "NEUTRAL"
    
    return {
        "regime": regime,
        "score": score,
        "confidence": confidence,
        "signals": signals,
        "alerts": alerts
    }


# ──────────────────────────────────────────────
# MORNING BRIEFING GENERATOR
# ──────────────────────────────────────────────

def generate_briefing(fred_data: dict, yf_data: dict, regime: dict) -> dict:
    """
    Genera il Morning Briefing completo — il documento che tutti gli agenti consumano.
    """
    now = datetime.now()
    
    briefing = {
        "agent": "Ζ Zeta",
        "role": "Macro Sentinel",
        "type": "Morning Briefing",
        "timestamp": now.isoformat(),
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S"),
        
        # Regime
        "regime": regime["regime"],
        "regime_confidence": regime["confidence"],
        "regime_score": regime["score"],
        
        # Market snapshot
        "market_snapshot": {
            "sp500": yf_data.get("sp500", {}),
            "nasdaq": yf_data.get("nasdaq", {}),
            "vix": yf_data.get("vix", {}),
            "dxy": yf_data.get("dxy", {}),
            "treasury_10y": yf_data.get("tnx", {}),
            "gold": yf_data.get("gold", {}),
        },
        
        # Crypto snapshot
        "crypto_snapshot": {
            "btc": yf_data.get("btc", {}),
            "eth": yf_data.get("eth", {}),
            "sol": yf_data.get("sol", {}),
        },
        
        # Macro indicators
        "macro_indicators": {
            "fed_funds_rate": fred_data.get("fed_funds", {}),
            "unemployment": fred_data.get("unemployment", {}),
            "gdp_growth": fred_data.get("gdp_growth", {}),
            "breakeven_inflation": fred_data.get("breakeven_10y", {}),
            "yield_10y": fred_data.get("yield_10y", {}),
            "yield_2y": fred_data.get("yield_2y", {}),
            "yield_curve_spread": _calc_spread(fred_data),
            "hy_spread": fred_data.get("hy_spread", {}),
            "consumer_sentiment": fred_data.get("consumer_sent", {}),
        },
        
        # Signals and alerts
        "signals": regime["signals"],
        "alerts": regime["alerts"],
        
        # Recommendations for other agents
        "agent_directives": _generate_directives(regime),
    }
    
    return briefing


def _calc_spread(fred_data: dict) -> dict:
    """Calcola lo yield curve spread 10Y - 2Y."""
    y10 = fred_data.get("yield_10y", {}).get("value")
    y2 = fred_data.get("yield_2y", {}).get("value")
    if y10 is not None and y2 is not None:
        return {"value": round(y10 - y2, 3), "unit": "%"}
    return {"value": None}


def _generate_directives(regime: dict) -> dict:
    """
    Genera direttive per gli altri agenti basandosi sul regime.
    Questo è il cuore dell'event-driven architecture:
    Zeta parla a tutti contemporaneamente.
    """
    r = regime["regime"]
    
    directives = {
        "alpha": {
            "stock_bias": "growth" if r == "RISK-ON" else ("defensive" if r == "RISK-OFF" else "balanced"),
            "crypto_bias": "aggressive" if r == "RISK-ON" else ("conservative" if r == "RISK-OFF" else "selective"),
            "max_proposals_per_day": 3 if r == "RISK-ON" else (1 if r == "RISK-OFF" else 2),
        },
        "delta": {
            "max_allocation_per_trade": 3.0 if r == "RISK-ON" else (1.5 if r == "RISK-OFF" else 2.5),
            "max_sector_concentration": 20.0 if r == "RISK-ON" else (12.0 if r == "RISK-OFF" else 15.0),
            "stop_loss_pct": -8.0 if r == "RISK-ON" else (-5.0 if r == "RISK-OFF" else -6.0),
            "risk_level": "NORMAL" if r == "RISK-ON" else ("ELEVATED" if r == "RISK-OFF" else "MODERATE"),
        },
        "gamma": {
            "strategy_tilt": "growth" if r == "RISK-ON" else ("value/quality" if r == "RISK-OFF" else "balanced"),
            "crypto_weight_max": 15.0 if r == "RISK-ON" else (5.0 if r == "RISK-OFF" else 10.0),
        },
        "theta": {
            "rebalance_trigger_pct": 5.0 if r == "RISK-ON" else (3.0 if r == "RISK-OFF" else 4.0),
            "cash_reserve_min": 10.0 if r == "RISK-ON" else (25.0 if r == "RISK-OFF" else 15.0),
        },
    }
    
    return directives


# ──────────────────────────────────────────────
# HUMAN-READABLE OUTPUT
# ──────────────────────────────────────────────

def format_briefing_text(briefing: dict) -> str:
    """Genera un output leggibile per il feed live della dashboard."""
    lines = []
    lines.append(f"{'='*60}")
    lines.append(f"  Ζ ZETA — MORNING BRIEFING")
    lines.append(f"  {briefing['date']} | {briefing['time']}")
    lines.append(f"{'='*60}")
    lines.append("")
    
    # Regime
    regime = briefing["regime"]
    conf = briefing["regime_confidence"]
    emoji = "🟢" if regime == "RISK-ON" else ("🔴" if regime == "RISK-OFF" else "🟡")
    lines.append(f"  REGIME: {emoji} {regime} (confidence: {conf}%)")
    lines.append("")
    
    # Market snapshot
    ms = briefing["market_snapshot"]
    lines.append("  MARKET SNAPSHOT:")
    for name, data in ms.items():
        price = data.get("price", "N/A")
        change = data.get("change_pct")
        change_str = f" ({'+' if change and change > 0 else ''}{change:.1f}%)" if change else ""
        lines.append(f"    {name.upper():>12s}: {price}{change_str}")
    
    # Crypto
    cs = briefing["crypto_snapshot"]
    lines.append("")
    lines.append("  CRYPTO SNAPSHOT:")
    for name, data in cs.items():
        price = data.get("price", "N/A")
        change = data.get("change_pct")
        change_str = f" ({'+' if change and change > 0 else ''}{change:.1f}%)" if change else ""
        lines.append(f"    {name.upper():>12s}: ${price}{change_str}")
    
    # Macro
    mi = briefing["macro_indicators"]
    lines.append("")
    lines.append("  MACRO INDICATORS:")
    for name, data in mi.items():
        val = data.get("value", "N/A")
        date = data.get("date", "")
        date_str = f" [{date}]" if date else ""
        lines.append(f"    {name.replace('_', ' ').title():>25s}: {val}{date_str}")
    
    # Signals
    lines.append("")
    lines.append("  SIGNALS:")
    for s in briefing.get("signals", []):
        icon = "↑" if s["signal"] == "BULLISH" else ("↓" if s["signal"] == "BEARISH" else "→")
        lines.append(f"    {icon} {s['indicator']:>20s}: {s['signal']} — {s['note']}")
    
    # Alerts
    alerts = briefing.get("alerts", [])
    if alerts:
        lines.append("")
        lines.append("  ⚠️  ALERTS:")
        for a in alerts:
            lines.append(f"    ⚠️  {a}")
    
    # Directives
    lines.append("")
    lines.append("  AGENT DIRECTIVES:")
    for agent, dirs in briefing.get("agent_directives", {}).items():
        lines.append(f"    → {agent.upper()}: {json.dumps(dirs)}")
    
    lines.append("")
    lines.append(f"{'='*60}")
    
    return "\n".join(lines)


# ──────────────────────────────────────────────
# MAIN — RUN ZETA
# ──────────────────────────────────────────────

def run(fred_api_key: str = None, save: bool = True, verbose: bool = True) -> dict:
    """
    Esegue Zeta: scarica dati, classifica regime, genera briefing.
    
    Args:
        fred_api_key: API key per FRED (gratis su fred.stlouisfed.org)
        save: se True, salva il briefing in data/macro/briefing.json
        verbose: se True, stampa il briefing formattato
    
    Returns:
        Il briefing completo come dict
    """
    print("[Ζ ZETA] Initializing Macro Sentinel...")
    
    # 1. Fetch FRED data
    fred_data = {}
    if fred_api_key:
        print("[Ζ ZETA] Fetching FRED macro data...")
        fred_data = fetch_fred_data(fred_api_key)
        print(f"[Ζ ZETA] FRED: {len([v for v in fred_data.values() if v.get('value')])} series loaded")
    else:
        print("[Ζ ZETA] WARNING: No FRED API key — skipping macro indicators")
        print("[Ζ ZETA] Get a free key at: https://fred.stlouisfed.org/docs/api/api_key.html")
    
    # 2. Fetch yfinance data
    print("[Ζ ZETA] Fetching real-time market data (yfinance)...")
    yf_data = fetch_yf_data()
    loaded = len([v for v in yf_data.values() if v.get("price")])
    print(f"[Ζ ZETA] yfinance: {loaded}/{len(YF_TICKERS)} tickers loaded")
    
    # 3. Classify regime
    print("[Ζ ZETA] Classifying market regime...")
    regime = classify_regime(fred_data, yf_data)
    print(f"[Ζ ZETA] Regime: {regime['regime']} (score: {regime['score']}, confidence: {regime['confidence']}%)")
    
    # 4. Generate briefing
    briefing = generate_briefing(fred_data, yf_data, regime)
    
    # 5. Save
    if save:
        output_path = MACRO_DIR / "briefing.json"
        with open(output_path, "w") as f:
            json.dump(briefing, f, indent=2, default=str)
        print(f"[Ζ ZETA] Briefing saved to {output_path}")
    
    # 6. Print
    if verbose:
        print()
        print(format_briefing_text(briefing))
    
    return briefing


# ──────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Ζ Zeta — Macro Sentinel")
    parser.add_argument("--fred-key", type=str, default=None,
                        help="FRED API key (or set FRED_API_KEY env var)")
    parser.add_argument("--no-save", action="store_true",
                        help="Don't save briefing to file")
    parser.add_argument("--quiet", action="store_true",
                        help="Suppress verbose output")
    
    args = parser.parse_args()
    
    # API key: argomento > env var > None
    fred_key = args.fred_key or os.environ.get("FRED_API_KEY")
    
    briefing = run(
        fred_api_key=fred_key,
        save=not args.no_save,
        verbose=not args.quiet
    )
