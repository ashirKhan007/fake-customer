#!/usr/bin/env bash
# Starts a kind cluster that can reach the lab. Needs lab/up.sh and the image "fake-customer" first.
set -euo pipefail
kind create cluster --name fake-customer --wait 120s
kind load docker-image fake-customer:latest --name fake-customer
docker network connect fake-customer-lab_lab fake-customer-control-plane
