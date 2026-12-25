#!/usr/bin/env bash
# Tests the alert rules over days of simulated time, with Prometheus' own promtool. Needs helm and Docker.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
helm template fc deploy/chart -f lab/k8s/values.yaml -s templates/rules.yaml |
  python3 -c 'import sys, yaml; print(yaml.safe_load(sys.stdin)["data"]["fake-customer.yaml"])' > "$work/rules.yaml"
cat > "$work/test.yaml" <<'T'
rule_files: [rules.yaml]
evaluation_interval: 10m
tests:
  - interval: 10m
    input_series:
      # healthy reported once, at the start, and never again; neversent never reported
      - {series: 'fake_customer_last_run_timestamp_seconds{site="healthy"}', values: "0x300"}
      - {series: 'fake_customer_last_run_timestamp_seconds{site="wrongspf"}', values: "0+600x300"}
      - {series: 'fake_customer_last_run_timestamp_seconds{site="captcha"}', values: "0+600x300"}
    promql_expr_test:
      - expr: count by (site) (ALERTS{alertname="ContactFormCheckStopped", alertstate="firing"})
        eval_time: 25h
        exp_samples: []
      - expr: count by (site) (ALERTS{alertname="ContactFormCheckStopped", alertstate="firing"})
        eval_time: 27h
        exp_samples: [{labels: '{site="healthy"}', value: 1}, {labels: '{site="neversent"}', value: 1}]
T
chmod -R a+rX "$work"
docker run --rm -v "$work:/w:ro" --entrypoint promtool prom/prometheus:v3.17.0 test rules /w/test.yaml
