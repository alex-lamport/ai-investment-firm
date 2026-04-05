"""
Ε EPSILON — Market Simulator
===============================
AI Investment Firm — λ Forensics

Backtesta la strategia corrente e i pick proposti contro periodi
storici reali e scenari di stress sintetici. Valida le decisioni
prima che Delta le approvi.

Modalità:
  1. Historical Replay — testa su crash 2008, COVID 2020, crypto winter 2022
  2. Monte Carlo — genera scenari random basati su volatilità reale
  3. Stress Test — shock personalizzati (-10%, -20%, -30% drawdown)

Input:
  - data/internal/portfolio.json
  - data/internal/picks.json + analyses.json
  - data/internal/allocation.json (Theta)
  - yfinance (dati storici per backtest)

Output:
  - data/internal/backtest.json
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
INTERNAL_DIR.mkdir(parents=True, exist_ok=True)

# Periodi storici per backtest
HISTORICAL_PERIODS = {
    "2008_financial_crisis": {
        "label": "2008 Financial Crisis",
        "start": "2008-09-01",
        "end": "2009-03-31",
        "description": "Lehman collapse, credit freeze, -57% S&P 500 peak-to-trough",
    },
    "2020_covid_crash": {
        "label": "COVID-19 Crash",
        "start": "2020-02-19",
        "end": "2020-04-30",
        "description": "Pandemic selloff, -34% in 23 trading days, fastest bear market",
    },
    "2020_recovery": {
        "label": "2020 Recovery Rally",
        "start": "2020-03-23",
        "end": "2020-12-31",
        "description": "V-shaped recovery from COVID lows, +70% S&P 500",
    },
    "2022_bear_market": {
        "label": "2022 Bear Market",
        "start": "2022-01-03",
        "end": "2022-10-12",
        "description": "Rate hikes, inflation, -27% S&P 500, crypto winter",
    },
    "2022_crypto_winter": {
        "label": "2022 Crypto Winter",
        "start": "2022-04-01",
        "end": "2022-12-31",
        "description": "LUNA/UST collapse, FTX fraud, BTC -65% from ATH",
    },
    "2023_ai_rally": {
        "label": "2023 AI Rally",
        "start": "2023-01-01",
        "end": "2023-12-31",
        "description": "ChatGPT-driven tech rally, NVDA +239%, Magnificent 7 dominance",
    },
}

# Stress scenarios
STRESS_SCENARIOS = [
    {"name": "Mild Correction", "shock_pct": -10, "duration_days": 15},
    {"name": "Sharp Selloff", "shock_pct": -20, "duration_days": 10},
    {"name": "Crash", "shock_pct": -30, "duration_days": 5},
    {"name": "Crypto Flash Crash", "shock_pct": -40, "crypto_only": True, "duration_days": 3},
]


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
        "portfolio": _read_json(INTERNAL_DIR / "portfolio.json"),
        "picks": _read_json(INTERNAL_DIR / "picks.json"),
        "analyses": _read_json(INTERNAL_DIR / "analyses.json"),
        "allocation": _read_json(INTERNAL_DIR / "allocation.json"),
    }


# ──────────────────────────────────────────────
# 1. HISTORICAL REPLAY
# ──────────────────────────────────────────────

def run_historical_backtest(symbols: list, period_key: str) -> dict | None:
    """
    Testa come un set di asset avrebbe performato in un periodo storico.
    Ritorna: rendimento di ogni asset, drawdown max, recovery time.
    """
    import yfinance as yf

    period = HISTORICAL_PERIODS.get(period_key)
    if not period:
        return None

    try:
        data = yf.download(
            symbols, start=period["start"], end=period["end"],
            progress=False, auto_adjust=True
        )

        if data.empty:
            return {"period": period_key, "error": "No data available for this period"}

        if 'Close' in data.columns:
            closes = data['Close']
        else:
            closes = data

        # Se un singolo simbolo, converti a DataFrame
        if isinstance(closes, type(None)) or closes.empty:
            return {"period": period_key, "error": "Empty data"}

        results = {}
        for sym in symbols:
            try:
                if sym in closes.columns:
                    series = closes[sym].dropna()
                elif len(symbols) == 1:
                    series = closes.dropna()
                else:
                    continue

                if len(series) < 2:
                    continue

                start_price = float(series.iloc[0])
                end_price = float(series.iloc[-1])
                total_return = ((end_price - start_price) / start_price) * 100

                # Max drawdown
                cummax = series.cummax()
                drawdown = ((series - cummax) / cummax) * 100
                max_dd = float(drawdown.min())

                # Volatility in period
                returns = series.pct_change().dropna()
                vol = float(returns.std() * np.sqrt(252) * 100)

                # Best and worst day
                best_day = float(returns.max() * 100)
                worst_day = float(returns.min() * 100)

                results[sym] = {
                    "total_return_pct": round(total_return, 2),
                    "max_drawdown_pct": round(max_dd, 2),
                    "volatility_ann": round(vol, 1),
                    "best_day_pct": round(best_day, 2),
                    "worst_day_pct": round(worst_day, 2),
                    "start_price": round(start_price, 2),
                    "end_price": round(end_price, 2),
                    "trading_days": len(series),
                }
            except:
                continue

        # Portfolio-level (equal weight)
        if results:
            avg_return = np.mean([r["total_return_pct"] for r in results.values()])
            avg_dd = np.mean([r["max_drawdown_pct"] for r in results.values()])
            worst_asset = min(results.items(), key=lambda x: x[1]["total_return_pct"])
            best_asset = max(results.items(), key=lambda x: x[1]["total_return_pct"])
        else:
            avg_return = 0
            avg_dd = 0
            worst_asset = ("N/A", {"total_return_pct": 0})
            best_asset = ("N/A", {"total_return_pct": 0})

        # Benchmark (S&P 500) return for the same period
        benchmark_return = None
        try:
            bench_data = yf.download("^GSPC", start=period["start"], end=period["end"], progress=False, auto_adjust=True)
            if not bench_data.empty:
                bench_closes = bench_data['Close'] if 'Close' in bench_data.columns else bench_data
                if hasattr(bench_closes, 'iloc') and len(bench_closes) >= 2:
                    b_start = float(bench_closes.iloc[0]) if hasattr(bench_closes.iloc[0], '__float__') else float(bench_closes.iloc[0].iloc[0])
                    b_end = float(bench_closes.iloc[-1]) if hasattr(bench_closes.iloc[-1], '__float__') else float(bench_closes.iloc[-1].iloc[0])
                    benchmark_return = round(((b_end - b_start) / b_start) * 100, 2)
        except:
            pass

        return {
            "period": period_key,
            "label": period["label"],
            "description": period["description"],
            "date_range": f"{period['start']} → {period['end']}",
            "assets_tested": len(results),
            "results": results,
            "portfolio_avg_return": round(avg_return, 2),
            "portfolio_avg_drawdown": round(avg_dd, 2),
            "benchmark_return": benchmark_return,
            "best_asset": {"symbol": best_asset[0], "return": best_asset[1]["total_return_pct"]},
            "worst_asset": {"symbol": worst_asset[0], "return": worst_asset[1]["total_return_pct"]},
            "passed": avg_return > -30,  # pass se il drawdown medio è < 30%
        }

    except Exception as e:
        return {"period": period_key, "error": str(e)}


# ──────────────────────────────────────────────
# 2. MONTE CARLO SIMULATION
# ──────────────────────────────────────────────

def run_monte_carlo(symbols: list, num_simulations: int = 500, days: int = 60) -> dict:
    """
    Monte Carlo: genera scenari random basati su volatilità e rendimenti storici reali.
    Simula 'days' giorni di trading per 'num_simulations' volte.
    """
    import yfinance as yf

    try:
        data = yf.download(symbols, period="1y", progress=False, auto_adjust=True)

        if data.empty:
            return {"error": "No data for Monte Carlo"}

        if 'Close' in data.columns:
            closes = data['Close']
        else:
            closes = data

        returns = closes.pct_change().dropna()

        if returns.empty or len(returns) < 20:
            return {"error": "Insufficient data for Monte Carlo"}

        # Portfolio returns (equal weight)
        if len(symbols) > 1 and hasattr(returns, 'columns'):
            port_returns = returns.mean(axis=1)
        else:
            port_returns = returns

        mu = float(port_returns.mean())
        sigma = float(port_returns.std())

        # Simulate
        np.random.seed(42)
        simulations = []
        final_values = []

        for _ in range(num_simulations):
            daily_returns = np.random.normal(mu, sigma, days)
            # Clamp extreme returns to prevent overflow
            daily_returns = np.clip(daily_returns, -0.20, 0.20)
            cumulative = np.cumprod(1 + daily_returns)
            final_value = float(cumulative[-1])
            final_values.append(final_value)
            simulations.append({
                "final_multiplier": round(final_value, 4),
                "total_return_pct": round((final_value - 1) * 100, 2),
                "max_drawdown_pct": round(float((np.minimum.accumulate(cumulative) / np.maximum.accumulate(cumulative) - 1).min() * 100), 2),
            })

        final_values = np.array(final_values)
        # Filter out any infinite/nan values
        final_values = final_values[np.isfinite(final_values)]
        if len(final_values) == 0:
            return {"error": "All simulations produced invalid values"}

        percentiles = {
            "p5": round(float(np.percentile(final_values, 5) - 1) * 100, 2),
            "p25": round(float(np.percentile(final_values, 25) - 1) * 100, 2),
            "p50": round(float(np.percentile(final_values, 50) - 1) * 100, 2),
            "p75": round(float(np.percentile(final_values, 75) - 1) * 100, 2),
            "p95": round(float(np.percentile(final_values, 95) - 1) * 100, 2),
        }

        prob_loss = round(float(np.mean(final_values < 1.0) * 100), 1)
        prob_gain_10 = round(float(np.mean(final_values > 1.10) * 100), 1)

        mean_return = round(float(np.mean(final_values) - 1) * 100, 2)

        return {
            "num_simulations": num_simulations,
            "horizon_days": days,
            "daily_mu": round(mu * 100, 4),
            "daily_sigma": round(sigma * 100, 4),
            "percentiles": percentiles,
            "probability_of_loss": prob_loss,
            "probability_of_10pct_gain": prob_gain_10,
            "median_return": percentiles["p50"],
            "mean_return": mean_return,
            "percentile_5th": percentiles["p5"],
            "percentile_95th": percentiles["p95"],
            "worst_case_5pct": percentiles["p5"],
            "best_case_95pct": percentiles["p95"],
            "passed": prob_loss < 60,
        }

    except Exception as e:
        return {"error": str(e)}


# ──────────────────────────────────────────────
# 3. STRESS TEST
# ──────────────────────────────────────────────

def run_stress_tests(portfolio: dict) -> list:
    """
    Simula shock di mercato sul portafoglio corrente.
    Calcola l'impatto su ogni posizione e sul totale.
    """
    positions = portfolio.get("positions", [])
    cash = portfolio.get("cash", 100000)
    pos_value = sum(p.get("current_value", p.get("entry_value", 0)) for p in positions)
    total = cash + pos_value

    results = []

    for scenario in STRESS_SCENARIOS:
        shock = scenario["shock_pct"] / 100
        crypto_only = scenario.get("crypto_only", False)

        impact_positions = []
        total_loss = 0

        for p in positions:
            value = p.get("current_value", p.get("entry_value", 0))
            is_crypto = "crypto" in p.get("sector", "").lower() or "crypto" in p.get("type", "").lower()

            if crypto_only and not is_crypto:
                # Non-crypto non impattato
                impact_positions.append({
                    "symbol": p.get("symbol"),
                    "loss_pct": 0,
                    "loss_amount": 0,
                    "value_after": round(value, 2),
                })
                continue

            # Beta-adjusted shock (crypto più volatile)
            beta = 1.5 if is_crypto else 1.0
            actual_shock = shock * beta
            loss = value * actual_shock
            total_loss += loss

            impact_positions.append({
                "symbol": p.get("symbol"),
                "loss_pct": round(actual_shock * 100, 1),
                "loss_amount": round(loss, 2),
                "value_after": round(value + loss, 2),
            })

        portfolio_after = total + total_loss
        drawdown = ((portfolio_after - total) / total) * 100

        # Check stop-losses
        stops_triggered = []
        for ip in impact_positions:
            if ip["loss_pct"] < -8:  # default stop-loss
                stops_triggered.append(ip["symbol"])

        results.append({
            "scenario": scenario["name"],
            "shock_pct": scenario["shock_pct"],
            "crypto_only": crypto_only,
            "portfolio_before": round(total, 2),
            "portfolio_after": round(portfolio_after, 2),
            "total_loss": round(total_loss, 2),
            "drawdown_pct": round(drawdown, 2),
            "positions_impacted": impact_positions,
            "stops_triggered": stops_triggered,
            "survived": drawdown > -20,  # sopravvive se drawdown < 20%
        })

    return results


# ──────────────────────────────────────────────
# HUMAN-READABLE OUTPUT
# ──────────────────────────────────────────────

def format_backtest_text(result: dict) -> str:
    lines = []
    lines.append(f"{'='*60}")
    lines.append(f"  Ε EPSILON — BACKTEST RESULTS")
    lines.append(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"{'='*60}")
    lines.append("")

    # Historical
    historical = result.get("historical_backtests", [])
    if historical:
        lines.append(f"  HISTORICAL REPLAY:")
        for h in historical:
            if "error" in h:
                lines.append(f"    ❌ {h.get('label', h.get('period', '?'))}: {h['error']}")
                continue
            icon = "✅" if h.get("passed") else "❌"
            lines.append(f"    {icon} {h['label']}")
            lines.append(f"       Period: {h['date_range']}")
            lines.append(f"       Avg Return: {h['portfolio_avg_return']:+.1f}% | "
                         f"Avg Drawdown: {h['portfolio_avg_drawdown']:.1f}%")
            lines.append(f"       Best: {h['best_asset']['symbol']} ({h['best_asset']['return']:+.1f}%) | "
                         f"Worst: {h['worst_asset']['symbol']} ({h['worst_asset']['return']:+.1f}%)")
        lines.append("")

    # Monte Carlo
    mc = result.get("monte_carlo", {})
    if mc and "error" not in mc:
        icon = "✅" if mc.get("passed") else "❌"
        lines.append(f"  {icon} MONTE CARLO ({mc.get('num_simulations', mc.get('simulations', '?'))} simulations, {mc['horizon_days']} days):")
        p = mc["percentiles"]
        lines.append(f"       5th pctl:  {p['p5']:+.1f}%  (worst case)")
        lines.append(f"       25th pctl: {p['p25']:+.1f}%")
        lines.append(f"       Median:    {p['p50']:+.1f}%")
        lines.append(f"       75th pctl: {p['p75']:+.1f}%")
        lines.append(f"       95th pctl: {p['p95']:+.1f}%  (best case)")
        lines.append(f"       P(loss):   {mc['probability_of_loss']}%")
        lines.append(f"       P(+10%):   {mc['probability_of_10pct_gain']}%")
        lines.append("")

    # Stress tests
    stress = result.get("stress_tests", [])
    if stress:
        lines.append(f"  STRESS TESTS:")
        for s in stress:
            icon = "✅" if s["survived"] else "❌"
            lines.append(f"    {icon} {s['scenario']} ({s['shock_pct']}%)")
            lines.append(f"       Portfolio: ${s['portfolio_before']:,.0f} → ${s['portfolio_after']:,.0f} "
                         f"({s['drawdown_pct']:+.1f}%)")
            if s["stops_triggered"]:
                lines.append(f"       Stop-losses triggered: {', '.join(s['stops_triggered'])}")
        lines.append("")

    # Overall verdict
    all_passed = result.get("overall_passed", False)
    pass_rate = result.get("pass_rate", 0)
    icon = "✅" if all_passed else "⚠️"
    lines.append(f"  {icon} OVERALL: {pass_rate:.0f}% of tests passed")
    if not all_passed:
        lines.append(f"     Strategy has vulnerabilities — Delta should tighten limits")

    lines.append(f"\n{'='*60}")
    return "\n".join(lines)


# ──────────────────────────────────────────────
# MAIN — RUN EPSILON
# ──────────────────────────────────────────────

def run(periods: list = None, save: bool = True, verbose: bool = True) -> dict:
    """
    Esegue Epsilon: backtest storici, Monte Carlo, stress test.
    """
    print("[Ε EPSILON] Initializing Market Simulator...")

    inputs = read_inputs()
    portfolio = inputs.get("portfolio") or {}
    picks_data = inputs.get("picks") or {}

    # Collect symbols
    positions = portfolio.get("positions", [])
    pos_symbols = [p.get("symbol") for p in positions if p.get("symbol")]
    pick_symbols = [p.get("symbol") for p in picks_data.get("picks", []) if p.get("symbol")]
    all_symbols = list(set(pos_symbols + pick_symbols))

    # Per backtest storici, usa solo stock (crypto non esisteva nel 2008)
    stock_symbols = [s for s in all_symbols if not s.endswith("-USD")]
    crypto_symbols = [s for s in all_symbols if s.endswith("-USD")]

    if not all_symbols:
        # Usa benchmark se non ci sono posizioni
        all_symbols = ["SPY", "QQQ"]
        stock_symbols = all_symbols
        crypto_symbols = []
        print("[Ε EPSILON] No positions/picks — using benchmark (SPY, QQQ)")

    print(f"[Ε EPSILON] Symbols: {len(stock_symbols)} stocks, {len(crypto_symbols)} crypto")

    # ── 1. Historical Backtests ──
    if periods is None:
        periods = ["2020_covid_crash", "2022_bear_market", "2023_ai_rally"]
        if crypto_symbols:
            periods.append("2022_crypto_winter")

    historical = []
    for period_key in periods:
        period_info = HISTORICAL_PERIODS.get(period_key, {})
        label = period_info.get("label", period_key)

        # Scegli i simboli appropriati
        if "crypto" in period_key.lower():
            test_symbols = crypto_symbols if crypto_symbols else ["BTC-USD", "ETH-USD"]
        else:
            test_symbols = stock_symbols if stock_symbols else ["SPY"]

        print(f"[Ε EPSILON] Backtesting: {label} ({len(test_symbols)} assets)...")
        result = run_historical_backtest(test_symbols, period_key)
        if result:
            historical.append(result)

    # ── 2. Monte Carlo ──
    print(f"[Ε EPSILON] Running Monte Carlo (500 simulations, 60 days)...")
    mc_symbols = all_symbols[:10]  # max 10 per performance
    monte_carlo = run_monte_carlo(mc_symbols)

    # ── 3. Stress Tests ──
    print(f"[Ε EPSILON] Running stress tests...")
    stress_tests = run_stress_tests(portfolio)

    # ── Overall verdict ──
    tests_total = 0
    tests_passed = 0

    for h in historical:
        if "error" not in h:
            tests_total += 1
            if h.get("passed"):
                tests_passed += 1

    if "error" not in monte_carlo:
        tests_total += 1
        if monte_carlo.get("passed"):
            tests_passed += 1

    for s in stress_tests:
        tests_total += 1
        if s.get("survived"):
            tests_passed += 1

    pass_rate = (tests_passed / tests_total * 100) if tests_total > 0 else 0
    overall_passed = pass_rate >= 70

    result = {
        "agent": "Ε Epsilon",
        "role": "Market Simulator",
        "timestamp": datetime.now().isoformat(),
        "symbols_tested": all_symbols,
        "historical_backtests": historical,
        "monte_carlo": monte_carlo,
        "stress_tests": stress_tests,
        "overall_passed": overall_passed,
        "pass_rate": round(pass_rate, 1),
        "tests_total": tests_total,
        "tests_passed": tests_passed,
    }

    # Save
    if save:
        output_path = INTERNAL_DIR / "backtest.json"
        with open(output_path, "w") as f:
            json.dump(result, f, indent=2, default=str)
        print(f"[Ε EPSILON] Results saved to {output_path}")

    # Print
    if verbose:
        print()
        print(format_backtest_text(result))

    return result


# ──────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────

if __name__ == "__main__":
    result = run()
