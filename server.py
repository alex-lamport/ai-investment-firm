#!/usr/bin/env python3
"""
λ Forensics — AI Investment Firm
═══════════════════════════════════
API Server — Bridge between Python agents and Live Dashboard

Endpoints:
  GET  /                        → serves index.html
  GET  /api/briefing             → data/macro/briefing.json
  GET  /api/picks                → data/internal/picks.json
  GET  /api/analyses             → data/internal/analyses.json
  GET  /api/decisions            → data/internal/decisions.json
  GET  /api/portfolio            → data/internal/portfolio.json
  GET  /api/status               → system status (running, last run, regime)
  POST /api/run-pipeline         → runs full pipeline in background
  POST /api/run-agent/<agent>    → runs single agent (zeta/alpha/beta/delta)
  POST /api/kill-switch          → halts system
  POST /api/override             → founder directive to CEO

Usage:
  python server.py
  open http://localhost:8080
"""

import json
import os
import sys
import subprocess
import threading
import time
from pathlib import Path
from datetime import datetime

from flask import Flask, jsonify, request, send_from_directory, abort
from flask_cors import CORS

# ═══════════════════════════════════════════
# CONFIG
# ═══════════════════════════════════════════
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
MACRO_DIR = DATA_DIR / "macro"
INTERNAL_DIR = DATA_DIR / "internal"
SENTIMENT_DIR = DATA_DIR / "sentiment"

app = Flask(__name__, static_folder=str(BASE_DIR), static_url_path="")
CORS(app)

# System state
system_state = {
    "status": "idle",           # idle, running, halted
    "last_run": None,
    "last_run_duration": None,
    "pipeline_running": False,
    "current_agent": None,
    "error": None
}

# ═══════════════════════════════════════════
# STATIC FILES
# ═══════════════════════════════════════════
@app.route("/")
def serve_dashboard():
    return send_from_directory(str(BASE_DIR), "index.html")


# ═══════════════════════════════════════════
# DATA ENDPOINTS
# ═══════════════════════════════════════════
import math

def _sanitize(obj):
    """Replace NaN/Infinity with None recursively (NaN is invalid JSON)."""
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    return obj


def read_json_file(filepath):
    """Read a JSON file, return dict or None. Sanitizes NaN values."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        return _sanitize(data)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


@app.route("/api/briefing")
def get_briefing():
    data = read_json_file(MACRO_DIR / "briefing.json")
    if data is None:
        return jsonify({"error": "No briefing data available"}), 404
    return jsonify(data)


@app.route("/api/picks")
def get_picks():
    data = read_json_file(INTERNAL_DIR / "picks.json")
    if data is None:
        return jsonify({"error": "No picks data available"}), 404
    return jsonify(data)


@app.route("/api/analyses")
def get_analyses():
    data = read_json_file(INTERNAL_DIR / "analyses.json")
    if data is None:
        return jsonify({"error": "No analyses data available"}), 404
    return jsonify(data)


@app.route("/api/decisions")
def get_decisions():
    data = read_json_file(INTERNAL_DIR / "decisions.json")
    if data is None:
        return jsonify({"error": "No decisions data available"}), 404
    return jsonify(data)


@app.route("/api/sentiment")
def get_sentiment():
    data = read_json_file(SENTIMENT_DIR / "sentiment.json")
    if data is None:
        return jsonify({"error": "No sentiment data available"}), 404
    return jsonify(data)


@app.route("/api/strategy")
def get_strategy():
    data = read_json_file(INTERNAL_DIR / "strategy.json")
    if data is None:
        return jsonify({"error": "No strategy data available"}), 404
    return jsonify(data)


@app.route("/api/allocation")
def get_allocation():
    data = read_json_file(INTERNAL_DIR / "allocation.json")
    if data is None:
        return jsonify({"error": "No allocation data available"}), 404
    return jsonify(data)


@app.route("/api/backtest")
def get_backtest():
    data = read_json_file(INTERNAL_DIR / "backtest.json")
    if data is None:
        return jsonify({"error": "No backtest data available"}), 404
    return jsonify(data)


@app.route("/api/portfolio")
def get_portfolio():
    data = read_json_file(INTERNAL_DIR / "portfolio.json")
    if data is None:
        return jsonify({"error": "No portfolio data available"}), 404
    return jsonify(data)


@app.route("/api/status")
def get_status():
    # Read regime from briefing if available
    briefing = read_json_file(MACRO_DIR / "briefing.json")
    regime = briefing.get("regime", "UNKNOWN") if briefing else "UNKNOWN"

    # Check file timestamps
    files_status = {}
    for name, path in [
        ("briefing", MACRO_DIR / "briefing.json"),
        ("picks", INTERNAL_DIR / "picks.json"),
        ("analyses", INTERNAL_DIR / "analyses.json"),
        ("decisions", INTERNAL_DIR / "decisions.json"),
        ("portfolio", INTERNAL_DIR / "portfolio.json"),
    ]:
        if path.exists():
            mtime = datetime.fromtimestamp(path.stat().st_mtime).isoformat()
            files_status[name] = {"exists": True, "last_modified": mtime}
        else:
            files_status[name] = {"exists": False}

    return jsonify({
        **system_state,
        "regime": regime,
        "files": files_status,
        "api_keys": {
            "fred": bool(os.environ.get("FRED_API_KEY")),
            "anthropic": bool(os.environ.get("ANTHROPIC_API_KEY"))
        }
    })


# ═══════════════════════════════════════════
# ALL DATA (single fetch for dashboard init)
# ═══════════════════════════════════════════
@app.route("/api/all-data")
def get_all_data():
    """Returns all agent data in a single response for efficient dashboard loading."""
    return jsonify({
        "briefing": read_json_file(MACRO_DIR / "briefing.json"),
        "sentiment": read_json_file(SENTIMENT_DIR / "sentiment.json"),
        "strategy": read_json_file(INTERNAL_DIR / "strategy.json"),
        "picks": read_json_file(INTERNAL_DIR / "picks.json"),
        "analyses": read_json_file(INTERNAL_DIR / "analyses.json"),
        "allocation": read_json_file(INTERNAL_DIR / "allocation.json"),
        "backtest": read_json_file(INTERNAL_DIR / "backtest.json"),
        "decisions": read_json_file(INTERNAL_DIR / "decisions.json"),
        "portfolio": read_json_file(INTERNAL_DIR / "portfolio.json"),
        "ceo_review": read_json_file(INTERNAL_DIR / "ceo_review.json"),
        "status": system_state
    })


# ═══════════════════════════════════════════
# PIPELINE EXECUTION
# ═══════════════════════════════════════════
def _build_pipeline_cmd(extra_args=None):
    """Build the pipeline command with API keys from env."""
    cmd = [sys.executable, str(BASE_DIR / "agents" / "run_pipeline.py")]

    fred_key = os.environ.get("FRED_API_KEY")
    claude_key = os.environ.get("ANTHROPIC_API_KEY")

    if fred_key:
        cmd += ["--fred-key", fred_key]
    if claude_key:
        cmd += ["--claude-key", claude_key]
    if extra_args:
        cmd += extra_args

    return cmd


def run_pipeline_thread():
    """Run the full pipeline in a background thread."""
    system_state["status"] = "running"
    system_state["pipeline_running"] = True
    system_state["error"] = None
    start = time.time()

    try:
        env = os.environ.copy()
        cmd = _build_pipeline_cmd()

        print(f"  [Pipeline] Starting: {' '.join(cmd[:3])}...")
        print(f"  [Pipeline] FRED_API_KEY: {'set' if os.environ.get('FRED_API_KEY') else 'NOT SET'}")
        print(f"  [Pipeline] ANTHROPIC_API_KEY: {'set' if os.environ.get('ANTHROPIC_API_KEY') else 'NOT SET'}")

        result = subprocess.run(
            cmd,
            capture_output=True, text=True, timeout=300,
            cwd=str(BASE_DIR), env=env
        )

        if result.returncode != 0:
            system_state["error"] = result.stderr[-500:] if result.stderr else "Pipeline failed"
            system_state["status"] = "error"
        else:
            system_state["status"] = "idle"
            system_state["last_run"] = datetime.now().isoformat()
            system_state["last_run_duration"] = round(time.time() - start, 1)

    except subprocess.TimeoutExpired:
        system_state["error"] = "Pipeline timed out after 300s"
        system_state["status"] = "error"
    except Exception as e:
        system_state["error"] = str(e)
        system_state["status"] = "error"
    finally:
        system_state["pipeline_running"] = False
        system_state["current_agent"] = None


def run_single_agent_thread(agent_name):
    """Run a single agent in a background thread."""
    system_state["status"] = "running"
    system_state["pipeline_running"] = True
    system_state["current_agent"] = agent_name
    system_state["error"] = None

    agent_scripts = {
        "zeta": "run_zeta.py",
        "eta": "run_eta.py",
        "gamma": "run_gamma.py",
        "alpha": "run_alpha.py",
        "beta": "run_beta.py",
        "theta": "run_theta.py",
        "epsilon": "run_epsilon.py",
        "delta": "run_delta.py",
    }

    script = agent_scripts.get(agent_name)
    if not script:
        system_state["error"] = f"Unknown agent: {agent_name}"
        system_state["status"] = "error"
        system_state["pipeline_running"] = False
        return

    try:
        env = os.environ.copy()
        cmd = [sys.executable, str(BASE_DIR / "agents" / script)]

        # Pass API keys to individual agents that need them
        fred_key = os.environ.get("FRED_API_KEY")
        claude_key = os.environ.get("ANTHROPIC_API_KEY")

        if agent_name == "zeta" and fred_key:
            cmd += ["--fred-key", fred_key]
        if agent_name == "beta" and claude_key:
            cmd += ["--claude-key", claude_key]

        print(f"  [Agent] Running {agent_name}: {' '.join(cmd[:3])}...")

        result = subprocess.run(
            cmd,
            capture_output=True, text=True, timeout=120,
            cwd=str(BASE_DIR), env=env
        )

        if result.returncode != 0:
            system_state["error"] = result.stderr[-500:] if result.stderr else f"{agent_name} failed"
            system_state["status"] = "error"
        else:
            system_state["status"] = "idle"
            system_state["last_run"] = datetime.now().isoformat()

    except Exception as e:
        system_state["error"] = str(e)
        system_state["status"] = "error"
    finally:
        system_state["pipeline_running"] = False
        system_state["current_agent"] = None


@app.route("/api/run-pipeline", methods=["POST"])
def run_pipeline():
    if system_state["pipeline_running"]:
        return jsonify({"error": "Pipeline already running"}), 409

    thread = threading.Thread(target=run_pipeline_thread, daemon=True)
    thread.start()
    return jsonify({"message": "Pipeline started", "status": "running"})


@app.route("/api/run-agent/<agent>", methods=["POST"])
def run_agent(agent):
    if system_state["pipeline_running"]:
        return jsonify({"error": "Pipeline already running"}), 409

    valid = ["zeta", "eta", "gamma", "alpha", "beta", "theta", "epsilon", "delta"]
    if agent not in valid:
        return jsonify({"error": f"Invalid agent. Use: {', '.join(valid)}"}), 400

    thread = threading.Thread(target=run_single_agent_thread, args=(agent,), daemon=True)
    thread.start()
    return jsonify({"message": f"Agent {agent} started", "status": "running"})


# ═══════════════════════════════════════════
# FOUNDER CONTROLS
# ═══════════════════════════════════════════
@app.route("/api/kill-switch", methods=["POST"])
def kill_switch():
    system_state["status"] = "halted"
    return jsonify({"message": "System halted", "status": "halted"})


@app.route("/api/override", methods=["POST"])
def founder_override():
    data = request.get_json() or {}
    message = data.get("message", "")
    if not message:
        return jsonify({"error": "No message provided"}), 400

    # Save to override log
    override_file = DATA_DIR / "internal" / "overrides.json"
    overrides = read_json_file(override_file) or []
    overrides.append({
        "timestamp": datetime.now().isoformat(),
        "message": message
    })

    with open(override_file, "w", encoding="utf-8") as f:
        json.dump(overrides, f, indent=2)

    return jsonify({"message": "Override recorded", "directive": message})


# ═══════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════
if __name__ == "__main__":
    print()
    print("  ╔═══════════════════════════════════════════╗")
    print("  ║   λ Forensics — API Server                ║")
    print("  ║   http://localhost:8080                    ║")
    print("  ╚═══════════════════════════════════════════╝")
    print()

    # Check for data files
    has_data = (MACRO_DIR / "briefing.json").exists()
    print(f"  Data available: {'✅ yes' if has_data else '⚠️  no (run pipeline first)'}")
    print(f"  FRED_API_KEY:   {'✅' if os.environ.get('FRED_API_KEY') else '❌ not set'}")
    print(f"  ANTHROPIC_KEY:  {'✅' if os.environ.get('ANTHROPIC_API_KEY') else '⚠️  not set'}")
    print()

    app.run(host="0.0.0.0", port=8080, debug=True)
