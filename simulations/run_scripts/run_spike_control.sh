#!/usr/bin/env bash
# Runs O-EU-Spike-AggNet-Offline: the EU load spike with the optimizer off (no SLAG needed).
set -euo pipefail
cd "$(dirname "$0")/.."   # run from simulations/

CFG=O-EU-Spike-AggNet-Offline
INI=../src/configs/experiments/final/omnetpp.ini

echo "=== running $CFG (optimizer off) ==="
../ECSNeTpp -u Cmdenv \
    -n .:../../ecsnetpp:../../inet-3.6.5/src:../src \
    -f "$INI" -c "$CFG"

echo "=== parsing results ==="
python3 parse_results.py --ini "$INI"

echo
echo "Done. Report: src/configs/experiments/final/results/reports/<timestamp>_${CFG}.md"
