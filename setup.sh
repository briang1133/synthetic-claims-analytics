#!/usr/bin/env bash
set -euo pipefail

#
# setup.sh — One-command environment setup
# Usage: ./setup.sh
#

echo "================================================"
echo "Clearinghouse Data Generator — Environment Setup"
echo "================================================"
echo ""

# Check uv
echo "Checking uv..."
if ! command -v uv &> /dev/null; then
    echo "ERROR: uv not found. Install it from https://docs.astral.sh/uv/ and try again."
    exit 1
fi
echo "  ✓ $(uv --version)"

# Create virtual environment and install dependencies.
# uv installs the Python version pinned in pyproject.toml if needed.
echo "Installing dependencies..."
uv sync --quiet
echo "  ✓ Dependencies installed in .venv"

# Verify imports
echo "Verifying imports..."
uv run python -c "import sys, pandas, numpy; print(f'  ✓ Python {sys.version.split()[0]}, pandas {pandas.__version__}, numpy {numpy.__version__}')"

echo ""
echo "================================================"
echo "Setup complete!"
echo "================================================"
echo ""
echo "To activate the environment:"
echo "  source .venv/bin/activate"
echo ""
echo "Quick start:"
echo "  uv run python clearinghouse_data_generator.py --scale 0.05 --start-date 2024-01-01 --end-date 2024-03-31 --output-dir ./output"
echo ""
echo "Or use Make shortcuts:"
echo "  make test     # Tiny dataset for testing"
echo "  make small    # Small dataset (3 months)"
echo "  make medium   # Medium dataset (1 year)"
echo "  make full     # Full 2-year dataset"
echo "  make help     # See all commands"
echo ""
