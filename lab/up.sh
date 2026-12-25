#!/usr/bin/env bash
# Builds the lab's settings, starts it and waits until mail can really be read.
set -euo pipefail
cd "$(dirname "$0")"
python3 setup.py
export SENDER_DOMAINS SENDER_LOGINS
SENDER_LOGINS=$(cat generated/mta-logins)
SENDER_DOMAINS=$(python3 -c 'from shops import SHOPS; print(*[s + ".test" for s in SHOPS], "customer.test")')
docker compose down -v --remove-orphans >/dev/null 2>&1 || true
docker compose up -d --quiet-pull
for _ in $(seq 45); do
  if docker compose exec -T mailbox doveadm auth test owner@healthy.test lab-only >/dev/null 2>&1 &&
     docker compose exec -T mailbox sh -c 'ss -ltn | grep -q :25 && ss -ltn | grep -q :11332' &&
     docker compose exec -T mta sh -c 'postfix status' >/dev/null 2>&1; then
    # Fill fullbox.test's 10 kB mailbox so the next message does not fit.
    { printf 'Subject: old mail\n\n'; head -c 9800 /dev/zero | tr '\0' x; echo; } |
      docker compose exec -T mailbox doveadm save -u owner@fullbox.test -m INBOX
    # The mail server's log, for the checks that are allowed to read it.
    nohup docker compose logs -f --no-log-prefix mta >generated/log/mail.log 2>/dev/null &
    echo "lab is ready"; exit 0
  fi
  sleep 2
done
docker compose ps; docker compose logs --tail 40; echo "lab did not start" >&2; exit 1
