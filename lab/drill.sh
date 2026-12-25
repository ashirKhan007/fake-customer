#!/usr/bin/env bash
# Runs the drills in a container inside the lab's network. Needs lab/up.sh and the image "fake-customer".
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p results && chmod 777 results
docker run --rm --init --ipc=host --network fake-customer-lab_lab --dns 198.51.100.53 \
  -v "$PWD:/lab" -v "$PWD/../fakecustomer:/src/fakecustomer:ro" -e PYTHONPATH=/src -e PYTHONDONTWRITEBYTECODE=1 \
  --entrypoint python3 fake-customer /lab/drills.py "$@"
