#!/usr/bin/env bash
# Runs F-EU-CloudOnly: the EU network with all aggregation on the cloud.
set -euo pipefail
cd "$(dirname "$0")/.."   # run from simulations/

CFG=F-EU-CloudOnly
INI=../src/configs/experiments/final/omnetpp.ini

echo "=== running $CFG ==="
../ECSNeTpp -u Cmdenv \
    -n .:../../ecsnetpp:../../inet-3.6.5/src:../src \
    -f "$INI" -c "$CFG"

echo "=== parsing results ==="
python3 parse_results.py --ini "$INI"

echo
echo "Done. Report: src/configs/experiments/final/results/reports/<timestamp>_${CFG}.md"
