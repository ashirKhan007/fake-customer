#!/usr/bin/env bash
# The whole loop in a cluster: check, alert, do what the alert says, check again, alert gone.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p ../results
k() { kubectl -n monitoring "$@"; }

echo "== install"
# Names ending in .test are answered by the lab's own DNS.
corefile=$(kubectl -n kube-system get configmap coredns -o jsonpath='{.data.Corefile}')
if [[ $corefile != test:53* ]]; then
  jq -n --arg c "test:53 {
    forward . 198.51.100.53
}
$corefile" '{data: {Corefile: $c}}' | kubectl -n kube-system patch configmap coredns --type merge --patch-file /dev/stdin
  kubectl -n kube-system rollout restart deployment coredns
  kubectl -n kube-system rollout status deployment coredns --timeout 120s
fi
kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -
k create secret generic lab-mailboxes --from-literal=LAB_PASSWORD=lab-only --dry-run=client -o yaml | kubectl apply -f -
helm upgrade --install fake-customer ../../deploy/chart -n monitoring -f values.yaml
kubectl apply -f monitoring.yaml
for d in pushgateway prometheus grafana; do k rollout status deployment "$d" --timeout 180s; done

check() {  # runs the CronJobs of the given shops now and waits for them
  local run; run=$(date +%s)
  for shop in "$@"; do k create job "$shop-$run" --from "cronjob/fake-customer-$shop"; done
  for shop in "$@"; do
    k wait --for=condition=complete "job/$shop-$run" --timeout 180s ||
      { k describe pods -l "job-name=$shop-$run" | tail -20; k logs "job/$shop-$run" || true; exit 1; }
  done
}

alerts() {  # "alert site cause" for every firing alert
  kubectl get --raw "/api/v1/namespaces/monitoring/services/prometheus:9090/proxy/api/v1/query?query=ALERTS%7Balertstate%3D%22firing%22%7D" |
    jq -r '.data.result[].metric | "\(.alertname) \(.site) \(.cause)"' | sort
}

expect() {  # waits until exactly these alerts are firing
  local wanted=$1 got=""
  for _ in $(seq 20); do
    got=$(alerts); [[ $got == "$wanted" ]] && { echo "firing, as expected:"; echo "$got"; return; }
    sleep 3
  done
  printf 'expected:\n%s\ngot:\n%s\n' "$wanted" "$got" >&2; exit 1
}

set_spf() {  # changes wrongspf.test's record in the lab's DNS and waits until it is served
  local zone=../generated/zones/db.wrongspf.test
  sed -i "s|^@ IN TXT \"v=spf1 .*|@ IN TXT $1|; s| admin.lab.test. [0-9]* | admin.lab.test. $(date +%s) |" "$zone"
  for _ in $(seq 15); do
    docker run --rm --network fake-customer-lab_lab --dns 198.51.100.53 --entrypoint python3 fake-customer -c \
      "from fakecustomer.dnscheck import lookup; print(lookup('wrongspf.test', 'wrongspf.test')['spf'])" |
      grep -qxF "${1//\"/}" && return
    sleep 2
  done
  echo "the new SPF record is not served" >&2; exit 1
}

echo "== first check of all shops"
broken='"v=spf1 ip4:192.0.2.7 -all"'
set_spf "$broken"
check healthy wrongspf neversent captcha
expect "ContactFormMailLost neversent unclear
ContactFormMailLost wrongspf sender_not_authenticated
ContactFormNotTested captcha captcha"

echo "== every dashboard query returns data"
jq -r '.panels[].targets[].expr' ../../deploy/chart/files/dashboard.json | while read -r query; do
  kubectl get --raw "/api/v1/namespaces/monitoring/services/prometheus:9090/proxy/api/v1/query?query=$(jq -rn --arg q "$query" '$q|@uri')" |
    jq -e '.data.result | length > 0' >/dev/null || { echo "no data for: $query" >&2; exit 1; }
done

echo "== a person does what the alert says"
fix=$(kubectl get --raw "/api/v1/namespaces/monitoring/services/prometheus:9090/proxy/api/v1/query?query=fake_customer_problem%7Bsite%3D%22wrongspf%22%7D" |
  jq -r '.data.result[0].metric.fix')
echo "$fix"
record=$(grep -o '"v=spf1 [^"]*"' <<<"$fix")
set_spf "$record"

echo "== check again"
check wrongspf
expect "ContactFormMailLost neversent unclear
ContactFormNotTested captcha captcha"
set_spf "$broken"   # leave the lab as it was, the drills expect this fault
echo "PASS: the advice from the alert repaired the shop, and its alert is gone"
