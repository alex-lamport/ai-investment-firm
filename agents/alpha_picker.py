"""
Α ALPHA — Stock Picker + Crypto Screener
==========================================
AI Investment Firm — λ Forensics

Scansiona un pool di titoli (stocks + crypto) e seleziona candidati
per l'analisi. Legge il briefing di Zeta per calibrare l'aggressività.

Data sources:
  - yfinance (stocks: prezzo, volume, momentum, fondamentali base)
  - yfinance (crypto: via ticker-USD)
  - Zeta briefing (regime, directives)

Output:
  - JSON con i pick candidati salvato in data/internal/picks.json
  - Ogni pick ha: ticker, tipo, segnali, score, motivo

Dipendenze:
  - Zeta deve aver già prodotto data/macro/briefing.json
"""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

# ──────────────────────────────────────────────
# CONFIGURAZIONE
# ──────────────────────────────────────────────

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
INTERNAL_DIR = DATA_DIR / "internal"
MACRO_DIR = DATA_DIR / "macro"
INTERNAL_DIR.mkdir(parents=True, exist_ok=True)

# Pool titoli
STOCK_POOL = [
    {"symbol": "NVDA",  "sector": "Tech",       "name": "NVIDIA"},
    {"symbol": "AAPL",  "sector": "Tech",       "name": "Apple"},
    {"symbol": "MSFT",  "sector": "Tech",       "name": "Microsoft"},
    {"symbol": "GOOGL", "sector": "Tech",       "name": "Alphabet"},
    {"symbol": "AMZN",  "sector": "Consumer",   "name": "Amazon"},
    {"symbol": "META",  "sector": "Tech",       "name": "Meta"},
    {"symbol": "TSLA",  "sector": "Auto",       "name": "Tesla"},
    {"symbol": "AMD",   "sector": "Tech",       "name": "AMD"},
    {"symbol": "AVGO",  "sector": "Tech",       "name": "Broadcom"},
    {"symbol": "CRM",   "sector": "Tech",       "name": "Salesforce"},
    {"symbol": "NFLX",  "sector": "Media",      "name": "Netflix"},
    {"symbol": "JPM",   "sector": "Finance",    "name": "JPMorgan"},
    {"symbol": "V",     "sector": "Finance",    "name": "Visa"},
    {"symbol": "UNH",   "sector": "Healthcare", "name": "UnitedHealth"},
    {"symbol": "LLY",   "sector": "Healthcare", "name": "Eli Lilly"},
    {"symbol": "MA",    "sector": "Finance",    "name": "Mastercard"},
    {"symbol": "PG",    "sector": "Consumer",   "name": "Procter & Gamble"},
    {"symbol": "JNJ",   "sector": "Healthcare", "name": "Johnson & Johnson"},
    {"symbol": "XOM",   "sector": "Energy",     "name": "ExxonMobil"},
    {"symbol": "COST",  "sector": "Consumer",   "name": "Costco"},
]

CRYPTO_POOL = [
    {"symbol": "BTC-USD",  "sector": "Crypto-L1",    "name": "Bitcoin"},
    {"symbol": "ETH-USD",  "sector": "Crypto-L1",    "name": "Ethereum"},
    {"symbol": "SOL-USD",  "sector": "Crypto-L1",    "name": "Solana"},
    {"symbol": "BNB-USD",  "sector": "Crypto-L1",    "name": "BNB"},
    {"symbol": "XRP-USD",  "sector": "Crypto-L1",    "name": "XRP"},
    {"symbol": "ADA-USD",  "sector": "Crypto-L1",    "name": "Cardano"},
    {"symbol": "AVAX-USD", "sector": "Crypto-L1",    "name": "Avalanche"},
    {"symbol": "LINK-USD", "sector": "Crypto-Infra", "name": "Chainlink"},
    {"symbol": "UNI-USD",  "sector": "Crypto-DeFi",  "name": "Uniswap"},
    {"symbol": "AAVE-USD", "sector": "Crypto-DeFi",  "name": "Aave"},
    {"symbol": "MKR-USD",  "sector": "Crypto-DeFi",  "name": "Maker"},
    {"symbol": "LDO-USD",  "sector": "Crypto-DeFi",  "name": "Lido"},
    {"symbol": "JUP-USD",  "sector": "Crypto-DeFi",  "name": "Jupiter"},
]

# Scoring weights
WEIGHTS = {
    "momentum_20d":    2.0,   # Trend ultimi 20 giorni
    "momentum_5d":     1.5,   # Trend ultimi 5 giorni (short-term)
    "volume_surge":    1.5,   # Volume sopra media
    "rsi_oversold":    2.0,   # RSI < 30 = opportunità
    "rsi_overbought": -1.0,   # RSI > 70 = rischio
    "near_52w_high":  -0.5,   # Vicino al massimo = meno margine
    "near_52w_low":    1.5,   # Vicino al minimo = possibile rimbalzo
    "positive_day":    0.5,   # Giornata positiva
}


# ──────────────────────────────────────────────
# ZETA BRIEFING READER
# ──────────────────────────────────────────────

def read_zeta_briefing() -> dict | None:
    """
    Legge il briefing di Zeta. Se non esiste, ritorna None
    e Alpha opera senza contesto macro (modalità standalone).
    """
    briefing_path = MACRO_DIR / "briefing.json"
    if briefing_path.exists():
        with open(briefing_path) as f:
            return json.load(f)
    return None


def get_regime_directives(briefing: dict | None) -> dict:
    """
    Estrae le direttive di Zeta per Alpha.
    Se non c'è briefing, usa default conservativi.
    """
    if briefing and "agent_directives" in briefing:
        return briefing["agent_directives"].get("alpha", {})
    
    # Default senza Zeta
    return {
        "stock_bias": "balanced",
        "crypto_bias": "selective",
        "max_proposals_per_day": 2,
    }


# ──────────────────────────────────────────────
# MARKET SCANNER
# ──────────────────────────────────────────────

def scan_asset(symbol: str, period: str = "3mo") -> dict | None:
    """
    Scansiona un singolo asset e calcola i segnali tecnici.
    Ritorna un dict con tutti i dati necessari per lo scoring.
    """
    import yfinance as yf
    
    try:
        ticker = yf.Ticker(symbol)
        hist = ticker.history(period=period)
        
        if hist.empty or len(hist) < 20:
            return None
        
        close = hist['Close']
        volume = hist['Volume']
        current = float(close.iloc[-1])
        
        # ── Momentum ──
        if len(close) >= 20:
            price_20d_ago = float(close.iloc[-20])
            momentum_20d = ((current - price_20d_ago) / price_20d_ago) * 100
        else:
            momentum_20d = 0.0
        
        price_5d_ago = float(close.iloc[-5]) if len(close) >= 5 else current
        momentum_5d = ((current - price_5d_ago) / price_5d_ago) * 100
        
        # ── Volume ──
        avg_volume_20d = float(volume.tail(20).mean())
        current_volume = float(volume.iloc[-1])
        volume_ratio = current_volume / avg_volume_20d if avg_volume_20d > 0 else 1.0
        
        # ── RSI (14 periodi) ──
        rsi = _calculate_rsi(close, 14)
        
        # ── 52-week range ──
        hist_1y = ticker.history(period="1y")
        if not hist_1y.empty:
            high_52w = float(hist_1y['High'].max())
            low_52w = float(hist_1y['Low'].min())
            range_position = (current - low_52w) / (high_52w - low_52w) if high_52w != low_52w else 0.5
        else:
            high_52w = current
            low_52w = current
            range_position = 0.5
        
        # ── SMA crossover ──
        sma_20 = float(close.tail(20).mean())
        sma_50 = float(close.tail(50).mean()) if len(close) >= 50 else sma_20
        above_sma20 = current > sma_20
        above_sma50 = current > sma_50
        golden_cross = sma_20 > sma_50  # SMA20 sopra SMA50
        
        # ── Daily change ──
        prev_close = float(close.iloc[-2]) if len(close) > 1 else current
        daily_change = ((current - prev_close) / prev_close) * 100
        
        return {
            "price": round(current, 2),
            "daily_change_pct": round(daily_change, 2),
            "momentum_20d": round(momentum_20d, 2),
            "momentum_5d": round(momentum_5d, 2),
            "volume_ratio": round(volume_ratio, 2),
            "rsi_14": round(rsi, 1) if rsi else None,
            "high_52w": round(high_52w, 2),
            "low_52w": round(low_52w, 2),
            "range_position": round(range_position, 3),
            "above_sma20": above_sma20,
            "above_sma50": above_sma50,
            "golden_cross": golden_cross,
            "sma_20": round(sma_20, 2),
            "sma_50": round(sma_50, 2),
        }
        
    except Exception as e:
        return None


def _calculate_rsi(prices, period=14) -> float | None:
    """Calcola RSI a 14 periodi."""
    if len(prices) < period + 1:
        return None
    
    deltas = prices.diff().dropna()
    gains = deltas.where(deltas > 0, 0.0)
    losses = (-deltas).where(deltas < 0, 0.0)
    
    avg_gain = float(gains.tail(period).mean())
    avg_loss = float(losses.tail(period).mean())
    
    if avg_loss == 0:
        return 100.0
    
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    return rsi


# ──────────────────────────────────────────────
# SCORING ENGINE
# ──────────────────────────────────────────────

def score_asset(scan: dict, asset_type: str, regime_bias: str) -> dict:
    """
    Assegna un punteggio a un asset scansionato.
    
    Il bias del regime (da Zeta) modifica i pesi:
      - growth/aggressive: premia momentum positivo, penalizza meno overbought
      - defensive/conservative: premia oversold, penalizza overbought di più
      - balanced/selective: pesi standard
    """
    score = 0.0
    reasons = []
    
    # Regime modifier
    if regime_bias in ("growth", "aggressive"):
        momentum_mult = 1.3
        caution_mult = 0.7
    elif regime_bias in ("defensive", "conservative"):
        momentum_mult = 0.7
        caution_mult = 1.5
    else:
        momentum_mult = 1.0
        caution_mult = 1.0
    
    # 1. Momentum 20D
    m20 = scan["momentum_20d"]
    if m20 > 5:
        pts = WEIGHTS["momentum_20d"] * momentum_mult
        score += pts
        reasons.append(f"Strong 20D momentum (+{m20:.1f}%)")
    elif m20 < -10:
        pts = WEIGHTS["near_52w_low"] * caution_mult
        score += pts
        reasons.append(f"Significant pullback ({m20:.1f}%) — mean reversion setup")
    
    # 2. Momentum 5D (short-term)
    m5 = scan["momentum_5d"]
    if m5 > 3:
        score += WEIGHTS["momentum_5d"] * momentum_mult
        reasons.append(f"Short-term surge (+{m5:.1f}% in 5D)")
    elif m5 < -5:
        score += 1.0  # Possibile rimbalzo
        reasons.append(f"Short-term dip ({m5:.1f}%) — bounce candidate")
    
    # 3. Volume surge
    vr = scan["volume_ratio"]
    if vr > 1.5:
        score += WEIGHTS["volume_surge"]
        reasons.append(f"Volume surge ({vr:.1f}x average)")
    
    # 4. RSI
    rsi = scan.get("rsi_14")
    if rsi is not None:
        if rsi < 30:
            score += WEIGHTS["rsi_oversold"] * caution_mult
            reasons.append(f"RSI oversold ({rsi:.0f}) — potential reversal")
        elif rsi > 70:
            score += WEIGHTS["rsi_overbought"] * caution_mult
            reasons.append(f"RSI overbought ({rsi:.0f}) — caution")
    
    # 5. 52W range position
    rp = scan["range_position"]
    if rp > 0.9:
        score += WEIGHTS["near_52w_high"]
        reasons.append("Near 52W high — limited upside")
    elif rp < 0.25:
        score += WEIGHTS["near_52w_low"]
        reasons.append("Near 52W low — deep value territory")
    
    # 6. SMA structure
    if scan["golden_cross"]:
        score += 1.0
        reasons.append("Golden cross (SMA20 > SMA50)")
    
    if scan["above_sma20"] and scan["above_sma50"]:
        score += 0.5
        reasons.append("Above both SMA20 and SMA50 — trend intact")
    elif not scan["above_sma20"] and not scan["above_sma50"]:
        score -= 0.5
        reasons.append("Below both SMAs — downtrend")
    
    # 7. Positive day bonus
    if scan["daily_change_pct"] > 1.0:
        score += WEIGHTS["positive_day"]
    
    return {
        "score": round(score, 2),
        "reasons": reasons,
    }


# ──────────────────────────────────────────────
# PICK GENERATOR
# ──────────────────────────────────────────────

def generate_picks(
    stock_scans: dict,
    crypto_scans: dict,
    regime_directives: dict,
    max_picks: int = None,
    existing_positions: list = None,
) -> list:
    """
    Genera i pick finali, ordinati per score.
    Filtra le posizioni già in portafoglio.
    """
    if existing_positions is None:
        existing_positions = []
    
    held_symbols = set(existing_positions)
    max_picks = max_picks or regime_directives.get("max_proposals_per_day", 2)
    stock_bias = regime_directives.get("stock_bias", "balanced")
    crypto_bias = regime_directives.get("crypto_bias", "selective")
    
    all_candidates = []
    
    # Score stocks
    for asset in STOCK_POOL:
        sym = asset["symbol"]
        if sym in held_symbols:
            continue
        scan = stock_scans.get(sym)
        if scan is None:
            continue
        
        scoring = score_asset(scan, "stock", stock_bias)
        all_candidates.append({
            "symbol": sym,
            "name": asset["name"],
            "sector": asset["sector"],
            "type": "stock",
            "price": scan["price"],
            "daily_change_pct": scan["daily_change_pct"],
            "momentum_20d": scan["momentum_20d"],
            "rsi_14": scan.get("rsi_14"),
            "volume_ratio": scan["volume_ratio"],
            "range_position": scan["range_position"],
            "score": scoring["score"],
            "reasons": scoring["reasons"],
        })
    
    # Score crypto
    for asset in CRYPTO_POOL:
        sym = asset["symbol"]
        if sym in held_symbols:
            continue
        scan = crypto_scans.get(sym)
        if scan is None:
            continue
        
        scoring = score_asset(scan, "crypto", crypto_bias)
        all_candidates.append({
            "symbol": sym,
            "name": asset["name"],
            "sector": asset["sector"],
            "type": "crypto",
            "price": scan["price"],
            "daily_change_pct": scan["daily_change_pct"],
            "momentum_20d": scan["momentum_20d"],
            "rsi_14": scan.get("rsi_14"),
            "volume_ratio": scan["volume_ratio"],
            "range_position": scan["range_position"],
            "score": scoring["score"],
            "reasons": scoring["reasons"],
        })
    
    # Ordina per score e prendi i top
    all_candidates.sort(key=lambda x: x["score"], reverse=True)
    
    # Filtra: score minimo 2.0 per essere proposto
    picks = [c for c in all_candidates if c["score"] >= 2.0]
    
    return picks[:max_picks]


# ──────────────────────────────────────────────
# HUMAN-READABLE OUTPUT
# ──────────────────────────────────────────────

def format_picks_text(picks: list, regime: str, all_count: int) -> str:
    """Formatta i pick per output leggibile."""
    lines = []
    lines.append(f"{'='*60}")
    lines.append(f"  Α ALPHA — STOCK & CRYPTO PICKS")
    lines.append(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"{'='*60}")
    lines.append("")
    lines.append(f"  Regime: {regime}")
    lines.append(f"  Scanned: {all_count} assets")
    lines.append(f"  Proposals: {len(picks)}")
    lines.append("")
    
    if not picks:
        lines.append("  No picks meet minimum score threshold (2.0)")
        lines.append("  Market conditions may not favor new entries.")
    
    for i, pick in enumerate(picks, 1):
        type_icon = "📈" if pick["type"] == "stock" else "🪙"
        lines.append(f"  ┌─ PICK #{i} {'─'*42}")
        lines.append(f"  │ {type_icon} {pick['symbol']} — {pick['name']}")
        lines.append(f"  │ Sector: {pick['sector']}")
        lines.append(f"  │ Price: ${pick['price']:,.2f}  (today: {'+' if pick['daily_change_pct'] > 0 else ''}{pick['daily_change_pct']:.1f}%)")
        lines.append(f"  │ Score: {pick['score']:.1f}/10")
        lines.append(f"  │ Momentum 20D: {'+' if pick['momentum_20d'] > 0 else ''}{pick['momentum_20d']:.1f}%")
        rsi_str = f"{pick['rsi_14']:.0f}" if pick.get('rsi_14') else "N/A"
        lines.append(f"  │ RSI(14): {rsi_str}  |  Volume: {pick['volume_ratio']:.1f}x avg")
        lines.append(f"  │ 52W Range Position: {pick['range_position']:.0%}")
        lines.append(f"  │")
        lines.append(f"  │ Signals:")
        for reason in pick["reasons"]:
            lines.append(f"  │   → {reason}")
        lines.append(f"  └{'─'*55}")
        lines.append("")
    
    # Leaderboard compatta
    lines.append("  FULL LEADERBOARD (top 10):")
    lines.append(f"  {'Rank':<5} {'Symbol':<10} {'Type':<7} {'Score':<7} {'Mom20D':<8} {'RSI':<6}")
    lines.append(f"  {'─'*50}")
    
    return "\n".join(lines)


def format_leaderboard(all_candidates: list) -> str:
    """Stampa la leaderboard completa."""
    lines = []
    for i, c in enumerate(all_candidates[:10], 1):
        rsi = f"{c['rsi_14']:.0f}" if c.get('rsi_14') else "N/A"
        mom = f"{'+' if c['momentum_20d'] > 0 else ''}{c['momentum_20d']:.1f}%"
        lines.append(f"  {i:<5} {c['symbol']:<10} {c['type']:<7} {c['score']:<7.1f} {mom:<8} {rsi:<6}")
    return "\n".join(lines)


# ──────────────────────────────────────────────
# MAIN — RUN ALPHA
# ──────────────────────────────────────────────

def run(existing_positions: list = None, save: bool = True, verbose: bool = True) -> dict:
    """
    Esegue Alpha: legge Zeta, scansiona il mercato, genera pick.
    
    Args:
        existing_positions: lista di symbol già in portafoglio (da escludere)
        save: salva i pick in data/internal/picks.json
        verbose: stampa output formattato
    
    Returns:
        Dict con picks e metadata
    """
    import yfinance as yf
    
    print("[Α ALPHA] Initializing Stock Picker & Crypto Screener...")
    
    # 1. Leggi briefing Zeta
    briefing = read_zeta_briefing()
    if briefing:
        regime = briefing.get("regime", "NEUTRAL")
        print(f"[Α ALPHA] Zeta briefing loaded — Regime: {regime}")
    else:
        regime = "NEUTRAL"
        print("[Α ALPHA] No Zeta briefing found — operating standalone (NEUTRAL)")
    
    directives = get_regime_directives(briefing)
    print(f"[Α ALPHA] Directives: bias={directives.get('stock_bias')}, "
          f"crypto={directives.get('crypto_bias')}, "
          f"max_picks={directives.get('max_proposals_per_day')}")
    
    # 2. Scansiona stocks
    print(f"[Α ALPHA] Scanning {len(STOCK_POOL)} stocks...")
    stock_scans = {}
    for asset in STOCK_POOL:
        scan = scan_asset(asset["symbol"])
        if scan:
            stock_scans[asset["symbol"]] = scan
    print(f"[Α ALPHA] Stocks scanned: {len(stock_scans)}/{len(STOCK_POOL)}")
    
    # 3. Scansiona crypto
    print(f"[Α ALPHA] Scanning {len(CRYPTO_POOL)} crypto assets...")
    crypto_scans = {}
    for asset in CRYPTO_POOL:
        scan = scan_asset(asset["symbol"])
        if scan:
            crypto_scans[asset["symbol"]] = scan
    print(f"[Α ALPHA] Crypto scanned: {len(crypto_scans)}/{len(CRYPTO_POOL)}")
    
    # 4. Score e genera pick
    total_scanned = len(stock_scans) + len(crypto_scans)
    picks = generate_picks(
        stock_scans, crypto_scans, directives,
        existing_positions=existing_positions or []
    )
    
    # 5. Genera anche la leaderboard completa per debug
    all_candidates = []
    stock_bias = directives.get("stock_bias", "balanced")
    crypto_bias = directives.get("crypto_bias", "selective")
    
    for asset in STOCK_POOL:
        scan = stock_scans.get(asset["symbol"])
        if scan:
            scoring = score_asset(scan, "stock", stock_bias)
            all_candidates.append({**asset, "type": "stock", "score": scoring["score"],
                                   "momentum_20d": scan["momentum_20d"],
                                   "rsi_14": scan.get("rsi_14")})
    
    for asset in CRYPTO_POOL:
        scan = crypto_scans.get(asset["symbol"])
        if scan:
            scoring = score_asset(scan, "crypto", crypto_bias)
            all_candidates.append({**asset, "type": "crypto", "score": scoring["score"],
                                   "momentum_20d": scan["momentum_20d"],
                                   "rsi_14": scan.get("rsi_14")})
    
    all_candidates.sort(key=lambda x: x["score"], reverse=True)
    
    # 6. Prepara output
    result = {
        "agent": "Α Alpha",
        "role": "Stock Picker + Crypto Screener",
        "timestamp": datetime.now().isoformat(),
        "regime": regime,
        "directives": directives,
        "total_scanned": total_scanned,
        "picks": picks,
        "leaderboard": all_candidates[:15],
    }
    
    # 7. Salva
    if save:
        output_path = INTERNAL_DIR / "picks.json"
        with open(output_path, "w") as f:
            json.dump(result, f, indent=2, default=str)
        print(f"[Α ALPHA] Picks saved to {output_path}")
    
    # 8. Stampa
    if verbose:
        print()
        print(format_picks_text(picks, regime, total_scanned))
        print(format_leaderboard(all_candidates))
        print()
        print(f"  {'='*50}")
        print(f"  {len(picks)} pick(s) ready for Beta analysis")
        print(f"  {'='*50}")
    
    return result


# ──────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Α Alpha — Stock Picker + Crypto Screener")
    parser.add_argument("--exclude", nargs="*", default=[],
                        help="Symbols already in portfolio (to exclude)")
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    
    args = parser.parse_args()
    
    result = run(
        existing_positions=args.exclude,
        save=not args.no_save,
        verbose=not args.quiet
    )
