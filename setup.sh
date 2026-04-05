#!/bin/bash
# ═══════════════════════════════════════════════
# λ AI Investment Firm — Quick Setup
# ═══════════════════════════════════════════════

set -e

echo ""
echo "  ╔═══════════════════════════════════════════╗"
echo "  ║   λ AI Investment Firm — Setup            ║"
echo "  ╚═══════════════════════════════════════════╝"
echo ""

# 1. Check Python
if ! command -v python3 &> /dev/null; then
    echo "  ❌ Python 3 is required. Install it first."
    exit 1
fi
echo "  ✅ Python 3 found: $(python3 --version)"

# 2. Install dependencies
echo "  📦 Installing dependencies..."
pip3 install -r requirements.txt --quiet
echo "  ✅ Dependencies installed"

# 3. Create data directories
mkdir -p data/macro data/sentiment data/internal/meetings data/internal/reports
echo "  ✅ Data directories created"

# 4. Setup .env if not exists
if [ ! -f .env ]; then
    cp .env.example .env
    echo ""
    echo "  ⚠️  Created .env from template."
    echo "  📝 Edit .env and add your API keys:"
    echo "     - ANTHROPIC_API_KEY (required)"
    echo "     - FRED_API_KEY (recommended)"
    echo "     - FINNHUB_API_KEY (optional)"
    echo ""
    echo "  Then run:  source .env && python3 server.py"
else
    echo "  ✅ .env already exists"
fi

# 5. Setup philosophy if not exists
if [ ! -f philosophy.md ]; then
    cp philosophy-template.md philosophy.md
    echo ""
    echo "  📝 Created philosophy.md from template."
    echo "  ✏️  Edit philosophy.md with YOUR investment philosophy."
    echo "     This is what makes Omega (the CEO) think like you."
else
    echo "  ✅ philosophy.md already exists"
fi

echo ""
echo "  ─────────────────────────────────────────────"
echo "  Ready! Next steps:"
echo ""
echo "  1. Edit .env with your API keys"
echo "  2. Edit philosophy.md with your philosophy"
echo "  3. Run:  source .env && python3 server.py"
echo "  4. Open: http://localhost:8080"
echo "  5. Click LIVE and then RUN PIPELINE"
echo ""
echo "  Or run the pipeline directly:"
echo "  source .env && python3 agents/run_pipeline.py"
echo ""
