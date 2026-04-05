"""
Η ETA — Sentiment Analyst
============================
AI Investment Firm — λ Forensics

Cattura il lato irrazionale dei mercati: news flow, Fear & Greed,
social sentiment, narrative shifts. Produce un sentiment report
che Alpha usa per calibrare i pick e Delta per il rischio.

Data sources:
  - Alternative.me (Crypto Fear & Greed Index — free, no key)
  - yfinance (VIX, put/call proxies, market breadth)
  - Finnhub (social sentiment, company news — free key)
  - NewsAPI / Marketaux (financial news — free key, opzionale)

Output:
  - data/sentiment/sentiment.json — report completo
"""

import json
import os
import requests
from datetime import datetime, timedelta
from pathlib import Path

# ──────────────────────────────────────────────
# CONFIGURAZIONE
# ──────────────────────────────────────────────

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SENTIMENT_DIR = DATA_DIR / "sentiment"
MACRO_DIR = DATA_DIR / "macro"
SENTIMENT_DIR.mkdir(parents=True, exist_ok=True)

# Ticker pool per sentiment check
WATCH_TICKERS = [
    "NVDA", "AAPL", "MSFT", "GOOGL", "AMZN", "META", "TSLA", "AMD",
    "AVGO", "NFLX", "JPM", "XOM",
]

WATCH_CRYPTO = ["bitcoin", "ethereum", "solana"]


# ──────────────────────────────────────────────
# 1. CRYPTO FEAR & GREED INDEX
#    Source: alternative.me — free, no API key
# ──────────────────────────────────────────────

def fetch_crypto_fear_greed() -> dict:
    """
    Scarica il Crypto Fear & Greed Index da alternative.me.
    Ritorna valore attuale + storico 7 giorni.
    """
    try:
        resp = requests.get(
            "https://api.alternative.me/fng/?limit=7&format=json",
            timeout=10
        )
        resp.raise_for_status()
        data = resp.json().get("data", [])

        if not data:
            return {"error": "No data returned"}

        current = data[0]
        value = int(current["value"])

        # Classificazione
        if value <= 20:
            label = "Extreme Fear"
        elif value <= 40:
            label = "Fear"
        elif value <= 60:
            label = "Neutral"
        elif value <= 80:
            label = "Greed"
        else:
            label = "Extreme Greed"

        # Trend: confronto con 7 giorni fa
        if len(data) >= 7:
            week_ago = int(data[-1]["value"])
            trend = value - week_ago
            trend_label = "improving" if trend > 5 else ("deteriorating" if trend < -5 else "stable")
        else:
            week_ago = None
            trend = 0
            trend_label = "unknown"

        return {
            "value": value,
            "label": label,
            "timestamp": current.get("timestamp"),
            "week_ago_value": week_ago,
            "trend": trend,
            "trend_label": trend_label,
            "history_7d": [{"value": int(d["value"]), "date": d.get("timestamp")} for d in data],
        }

    except Exception as e:
        return {"error": str(e)}


# ──────────────────────────────────────────────
# 2. STOCK MARKET FEAR PROXY
#    Calcolato da VIX + market data via yfinance
# ──────────────────────────────────────────────

def calculate_stock_fear_greed() -> dict:
    """
    Calcola un proxy del CNN Fear & Greed Index usando dati yfinance.
    Componenti:
      1. VIX level (paura/calma)
      2. S&P 500 momentum vs SMA125
      3. Market breadth (% stocks sopra SMA)
      4. Safe haven demand (gold vs stocks)
      5. Junk bond proxy (HYG vs TLT)
    """
    import yfinance as yf

    components = {}
    score_total = 0
    weights_total = 0

    # 1. VIX (peso: 30%)
    try:
        vix = yf.Ticker("^VIX")
        vix_hist = vix.history(period="1mo")
        if not vix_hist.empty:
            vix_val = float(vix_hist['Close'].iloc[-1])
            # VIX score: 0 (extreme fear, VIX>40) to 100 (extreme greed, VIX<12)
            vix_score = max(0, min(100, (40 - vix_val) / 28 * 100))
            components["vix"] = {
                "value": round(vix_val, 2),
                "score": round(vix_score, 1),
                "signal": "Fear" if vix_score < 40 else ("Greed" if vix_score > 60 else "Neutral")
            }
            score_total += vix_score * 30
            weights_total += 30
    except:
        pass

    # 2. S&P 500 Momentum (peso: 25%)
    try:
        sp = yf.Ticker("^GSPC")
        sp_hist = sp.history(period="6mo")
        if not sp_hist.empty and len(sp_hist) >= 125:
            current = float(sp_hist['Close'].iloc[-1])
            sma125 = float(sp_hist['Close'].tail(125).mean())
            momentum_pct = ((current - sma125) / sma125) * 100
            # Score: above SMA = greed, below = fear
            mom_score = max(0, min(100, 50 + momentum_pct * 5))
            components["sp500_momentum"] = {
                "value": round(momentum_pct, 2),
                "sma125": round(sma125, 2),
                "current": round(current, 2),
                "score": round(mom_score, 1),
                "signal": "Above SMA125" if current > sma125 else "Below SMA125"
            }
            score_total += mom_score * 25
            weights_total += 25
    except:
        pass

    # 3. Safe Haven Demand — Gold vs S&P (peso: 20%)
    try:
        gold = yf.Ticker("GC=F")
        gold_hist = gold.history(period="1mo")
        sp_hist_1m = sp.history(period="1mo") if 'sp' in dir() else yf.Ticker("^GSPC").history(period="1mo")

        if not gold_hist.empty and not sp_hist_1m.empty and len(gold_hist) > 1 and len(sp_hist_1m) > 1:
            gold_ret = (float(gold_hist['Close'].iloc[-1]) / float(gold_hist['Close'].iloc[0]) - 1) * 100
            sp_ret = (float(sp_hist_1m['Close'].iloc[-1]) / float(sp_hist_1m['Close'].iloc[0]) - 1) * 100
            diff = sp_ret - gold_ret  # positivo = stocks outperform = greed
            haven_score = max(0, min(100, 50 + diff * 5))
            components["safe_haven"] = {
                "gold_return_1m": round(gold_ret, 2),
                "sp500_return_1m": round(sp_ret, 2),
                "score": round(haven_score, 1),
                "signal": "Risk-On" if diff > 2 else ("Risk-Off" if diff < -2 else "Neutral")
            }
            score_total += haven_score * 20
            weights_total += 20
    except:
        pass

    # 4. Junk Bond Demand — HYG vs TLT (peso: 15%)
    try:
        hyg = yf.Ticker("HYG")
        tlt = yf.Ticker("TLT")
        hyg_hist = hyg.history(period="1mo")
        tlt_hist = tlt.history(period="1mo")

        if not hyg_hist.empty and not tlt_hist.empty and len(hyg_hist) > 1 and len(tlt_hist) > 1:
            hyg_ret = (float(hyg_hist['Close'].iloc[-1]) / float(hyg_hist['Close'].iloc[0]) - 1) * 100
            tlt_ret = (float(tlt_hist['Close'].iloc[-1]) / float(tlt_hist['Close'].iloc[0]) - 1) * 100
            junk_spread = hyg_ret - tlt_ret  # positivo = junk outperform = greed
            junk_score = max(0, min(100, 50 + junk_spread * 8))
            components["junk_bond_demand"] = {
                "hyg_return_1m": round(hyg_ret, 2),
                "tlt_return_1m": round(tlt_ret, 2),
                "score": round(junk_score, 1),
                "signal": "Greed" if junk_score > 60 else ("Fear" if junk_score < 40 else "Neutral")
            }
            score_total += junk_score * 15
            weights_total += 15
    except:
        pass

    # 5. Market Breadth proxy — RSP vs SPY (peso: 10%)
    try:
        rsp = yf.Ticker("RSP")  # Equal weight S&P 500
        spy = yf.Ticker("SPY")
        rsp_hist = rsp.history(period="1mo")
        spy_hist = spy.history(period="1mo")

        if not rsp_hist.empty and not spy_hist.empty and len(rsp_hist) > 1:
            rsp_ret = (float(rsp_hist['Close'].iloc[-1]) / float(rsp_hist['Close'].iloc[0]) - 1) * 100
            spy_ret = (float(spy_hist['Close'].iloc[-1]) / float(spy_hist['Close'].iloc[0]) - 1) * 100
            breadth = rsp_ret - spy_ret  # positivo = broad participation = greed
            breadth_score = max(0, min(100, 50 + breadth * 10))
            components["market_breadth"] = {
                "rsp_return_1m": round(rsp_ret, 2),
                "spy_return_1m": round(spy_ret, 2),
                "score": round(breadth_score, 1),
                "signal": "Broad" if breadth > 1 else ("Narrow" if breadth < -1 else "Neutral")
            }
            score_total += breadth_score * 10
            weights_total += 10
    except:
        pass

    # Composite score
    composite = round(score_total / weights_total, 1) if weights_total > 0 else 50

    if composite <= 20:
        label = "Extreme Fear"
    elif composite <= 40:
        label = "Fear"
    elif composite <= 60:
        label = "Neutral"
    elif composite <= 80:
        label = "Greed"
    else:
        label = "Extreme Greed"

    return {
        "composite_score": composite,
        "label": label,
        "components": components,
        "weights_used": weights_total,
    }


# ──────────────────────────────────────────────
# 3. FINNHUB SOCIAL SENTIMENT (opzionale)
# ──────────────────────────────────────────────

def fetch_social_sentiment(api_key: str, symbols: list = None) -> dict:
    """
    Scarica il social sentiment da Finnhub per una lista di ticker.
    Richiede API key gratuita da finnhub.io.
    """
    if not api_key:
        return {"available": False, "note": "Set FINNHUB_API_KEY for social sentiment"}

    symbols = symbols or WATCH_TICKERS[:5]  # Limita per rate limit
    results = {}

    for symbol in symbols:
        try:
            resp = requests.get(
                f"https://finnhub.io/api/v1/stock/social-sentiment",
                params={"symbol": symbol, "from": "2024-01-01", "token": api_key},
                timeout=10
            )
            if resp.status_code == 200:
                data = resp.json()
                reddit = data.get("reddit", [])
                twitter = data.get("twitter", [])

                reddit_score = sum(r.get("score", 0) for r in reddit[-10:]) / max(len(reddit[-10:]), 1) if reddit else None
                twitter_score = sum(t.get("score", 0) for t in twitter[-10:]) / max(len(twitter[-10:]), 1) if twitter else None

                results[symbol] = {
                    "reddit_mentions": len(reddit),
                    "twitter_mentions": len(twitter),
                    "reddit_sentiment": round(reddit_score, 3) if reddit_score else None,
                    "twitter_sentiment": round(twitter_score, 3) if twitter_score else None,
                }
        except:
            continue

    return {"available": True, "data": results}


# ──────────────────────────────────────────────
# 4. FINNHUB MARKET NEWS (opzionale)
# ──────────────────────────────────────────────

def fetch_market_news(api_key: str) -> dict:
    """
    Scarica le ultime news di mercato da Finnhub.
    """
    if not api_key:
        return {"available": False, "headlines": []}

    try:
        resp = requests.get(
            "https://finnhub.io/api/v1/news",
            params={"category": "general", "token": api_key},
            timeout=10
        )
        if resp.status_code == 200:
            articles = resp.json()[:10]  # top 10
            headlines = []
            for a in articles:
                headlines.append({
                    "headline": a.get("headline", ""),
                    "source": a.get("source", ""),
                    "url": a.get("url", ""),
                    "datetime": a.get("datetime"),
                    "category": a.get("category", ""),
                })
            return {"available": True, "headlines": headlines, "count": len(headlines)}
    except:
        pass

    return {"available": False, "headlines": []}


# ──────────────────────────────────────────────
# 5. COMPOSITE SENTIMENT REPORT
# ──────────────────────────────────────────────

def generate_sentiment_report(
    crypto_fg: dict,
    stock_fg: dict,
    social: dict,
    news: dict,
) -> dict:
    """
    Combina tutte le fonti in un report di sentiment unificato.
    Produce un composite sentiment score e direttive per gli altri agenti.
    """
    now = datetime.now()

    # Composite delle due F&G
    crypto_val = crypto_fg.get("value", 50) if "error" not in crypto_fg else 50
    stock_val = stock_fg.get("composite_score", 50)

    # Peso: 60% stock, 40% crypto (il portafoglio è misto)
    overall_score = round(stock_val * 0.6 + crypto_val * 0.4, 1)

    if overall_score <= 25:
        overall_label = "Extreme Fear"
        market_mood = "Panic selling likely. Contrarian opportunities may exist."
    elif overall_score <= 40:
        overall_label = "Fear"
        market_mood = "Investors cautious. Selective buying may be rewarded."
    elif overall_score <= 60:
        overall_label = "Neutral"
        market_mood = "No strong sentiment bias. Follow fundamentals."
    elif overall_score <= 75:
        overall_label = "Greed"
        market_mood = "Optimism elevated. Watch for overextension."
    else:
        overall_label = "Extreme Greed"
        market_mood = "Euphoria detected. Contrarian caution advised."

    # Contrarian signal
    contrarian = None
    if overall_score <= 20:
        contrarian = "STRONG BUY SIGNAL — Extreme fear often marks bottoms"
    elif overall_score >= 80:
        contrarian = "STRONG SELL SIGNAL — Extreme greed often marks tops"
    elif overall_score <= 30:
        contrarian = "MILD BUY SIGNAL — Fear creates opportunities"
    elif overall_score >= 70:
        contrarian = "MILD SELL SIGNAL — Greed increases risk"

    # Direttive per gli altri agenti
    directives = {
        "alpha": {
            "sentiment_bias": "contrarian_buy" if overall_score < 30 else (
                "contrarian_sell" if overall_score > 70 else "neutral"
            ),
            "prefer_oversold": overall_score < 40,
            "avoid_overbought": overall_score > 65,
        },
        "delta": {
            "sentiment_risk_level": "HIGH" if overall_score > 75 or overall_score < 25 else (
                "MODERATE" if overall_score > 65 or overall_score < 35 else "LOW"
            ),
            "tighten_stops": overall_score > 75,
            "widen_stops": overall_score < 25,
        },
        "gamma": {
            "sentiment_tilt": "defensive" if overall_score > 75 else (
                "aggressive" if overall_score < 30 else "balanced"
            ),
        },
    }

    report = {
        "agent": "Η Eta",
        "role": "Sentiment Analyst",
        "type": "Sentiment Report",
        "timestamp": now.isoformat(),
        "date": now.strftime("%Y-%m-%d"),

        # Overall
        "overall_score": overall_score,
        "overall_label": overall_label,
        "market_mood": market_mood,
        "contrarian_signal": contrarian,

        # Components
        "crypto_fear_greed": crypto_fg,
        "stock_fear_greed": stock_fg,
        "social_sentiment": social,
        "market_news": news,

        # Directives
        "agent_directives": directives,
    }

    return report


# ──────────────────────────────────────────────
# HUMAN-READABLE OUTPUT
# ──────────────────────────────────────────────

def format_report_text(report: dict) -> str:
    """Formatta il sentiment report per output leggibile."""
    lines = []
    lines.append(f"{'='*60}")
    lines.append(f"  Η ETA — SENTIMENT REPORT")
    lines.append(f"  {report['date']}")
    lines.append(f"{'='*60}")
    lines.append("")

    score = report["overall_score"]
    label = report["overall_label"]

    # Emoji bar
    if score <= 25:
        bar = "😱" + "█" * int(score / 5) + "░" * (20 - int(score / 5))
    elif score <= 40:
        bar = "😰" + "█" * int(score / 5) + "░" * (20 - int(score / 5))
    elif score <= 60:
        bar = "😐" + "█" * int(score / 5) + "░" * (20 - int(score / 5))
    elif score <= 75:
        bar = "😀" + "█" * int(score / 5) + "░" * (20 - int(score / 5))
    else:
        bar = "🤑" + "█" * int(score / 5) + "░" * (20 - int(score / 5))

    lines.append(f"  OVERALL SENTIMENT: {score}/100 — {label}")
    lines.append(f"  {bar}")
    lines.append(f"  {report['market_mood']}")
    lines.append("")

    if report.get("contrarian_signal"):
        lines.append(f"  ⚡ CONTRARIAN: {report['contrarian_signal']}")
        lines.append("")

    # Crypto F&G
    cfg = report.get("crypto_fear_greed", {})
    if "error" not in cfg:
        lines.append(f"  CRYPTO FEAR & GREED:")
        lines.append(f"    Current: {cfg.get('value', '?')}/100 ({cfg.get('label', '?')})")
        lines.append(f"    7D ago:  {cfg.get('week_ago_value', '?')}/100 (trend: {cfg.get('trend_label', '?')})")
    else:
        lines.append(f"  CRYPTO FEAR & GREED: unavailable ({cfg.get('error', '')})")
    lines.append("")

    # Stock F&G
    sfg = report.get("stock_fear_greed", {})
    lines.append(f"  STOCK FEAR & GREED (proxy): {sfg.get('composite_score', '?')}/100 ({sfg.get('label', '?')})")
    for name, comp in sfg.get("components", {}).items():
        lines.append(f"    {name.replace('_', ' ').title():>20s}: {comp.get('score', '?')}/100 — {comp.get('signal', '?')}")
    lines.append("")

    # News
    news = report.get("market_news", {})
    if news.get("available") and news.get("headlines"):
        lines.append(f"  TOP NEWS ({news.get('count', 0)} headlines):")
        for h in news["headlines"][:5]:
            lines.append(f"    • {h['headline'][:80]}")
            lines.append(f"      [{h['source']}]")
    lines.append("")

    # Directives
    lines.append(f"  AGENT DIRECTIVES:")
    for agent, dirs in report.get("agent_directives", {}).items():
        lines.append(f"    → {agent.upper()}: {json.dumps(dirs)}")

    lines.append(f"\n{'='*60}")
    return "\n".join(lines)


# ──────────────────────────────────────────────
# MAIN — RUN ETA
# ──────────────────────────────────────────────

def run(finnhub_key: str = None, save: bool = True, verbose: bool = True) -> dict:
    """
    Esegue Eta: raccoglie sentiment da tutte le fonti e produce il report.

    Args:
        finnhub_key: Finnhub API key (opzionale — per social sentiment e news)
        save: salva il report in data/sentiment/sentiment.json
        verbose: stampa output formattato
    """
    print("[Η ETA] Initializing Sentiment Analyst...")

    # 1. Crypto Fear & Greed
    print("[Η ETA] Fetching Crypto Fear & Greed Index...")
    crypto_fg = fetch_crypto_fear_greed()
    if "error" not in crypto_fg:
        print(f"[Η ETA] Crypto F&G: {crypto_fg['value']}/100 ({crypto_fg['label']})")
    else:
        print(f"[Η ETA] Crypto F&G: error — {crypto_fg.get('error', 'unknown')}")

    # 2. Stock Fear & Greed proxy
    print("[Η ETA] Calculating Stock Fear & Greed proxy (VIX, momentum, breadth)...")
    stock_fg = calculate_stock_fear_greed()
    print(f"[Η ETA] Stock F&G: {stock_fg['composite_score']}/100 ({stock_fg['label']})")

    # 3. Social sentiment (opzionale)
    finnhub_key = finnhub_key or os.environ.get("FINNHUB_API_KEY")
    print("[Η ETA] Fetching social sentiment...")
    social = fetch_social_sentiment(finnhub_key)
    if social.get("available"):
        print(f"[Η ETA] Social sentiment: {len(social.get('data', {}))} tickers analyzed")
    else:
        print("[Η ETA] Social sentiment: skipped (no Finnhub key)")

    # 4. Market news (opzionale)
    print("[Η ETA] Fetching market news...")
    news = fetch_market_news(finnhub_key)
    if news.get("available"):
        print(f"[Η ETA] News: {news.get('count', 0)} headlines loaded")
    else:
        print("[Η ETA] News: skipped (no Finnhub key)")

    # 5. Genera report
    report = generate_sentiment_report(crypto_fg, stock_fg, social, news)

    # 6. Salva
    if save:
        output_path = SENTIMENT_DIR / "sentiment.json"
        with open(output_path, "w") as f:
            json.dump(report, f, indent=2, default=str)
        print(f"[Η ETA] Sentiment report saved to {output_path}")

    # 7. Stampa
    if verbose:
        print()
        print(format_report_text(report))

    return report


# ──────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Η Eta — Sentiment Analyst")
    parser.add_argument("--finnhub-key", type=str, default=None,
                        help="Finnhub API key (or set FINNHUB_API_KEY env var)")
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--quiet", action="store_true")

    args = parser.parse_args()

    result = run(
        finnhub_key=args.finnhub_key,
        save=not args.no_save,
        verbose=not args.quiet
    )
