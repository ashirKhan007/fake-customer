"""Runs the checker against every broken shop and counts how often the cause was right.

Runs inside the lab's network: see lab/drill.sh. Each check is judged three times, with less
evidence each time, to show what every extra access is worth.
"""
import argparse
import copy
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from shops import SHOPS, STYLES

from fakecustomer.check import collect
from fakecustomer.diagnose import diagnose

IMAP = {"host": "mx.mailhost.test", "tls": False}
PASSWORD = "lab-only"
CONTROL = "visitor@customer.test"
LEVELS = {
    "inbox": "The owner's inbox only",
    "customer": "+ the fake customer's own mailbox",
    "log": "+ the web host's mail log",
}


def settings(shop, style):
    # All shops share one mail server and are checked at once, so each gets its own customer address.
    visitor = {"address": f"visitor+{shop}-{style}@customer.test", "password": PASSWORD, "imap": {**IMAP, "user": CONTROL}}
    return {
        "site": {"url": f"http://{shop}.test/contact/{style}", "sends_autoreply": True},
        "owner": {"address": f"owner@{shop}.test", "password": PASSWORD, "imap": IMAP},
        "customer": visitor,
        "control": {"from": CONTROL, "password": PASSWORD, "host": "mx.mailhost.test", "tls": False},
        "mail_log": "/lab/generated/log/mail.log",
        "wait_seconds": 25,
        "control_wait_seconds": 15,
    }


def with_less(evidence, level):
    e = copy.deepcopy(evidence)
    if level != "log":
        e.log = None
    if level == "inbox":
        e.autoreply, e.visitor_bounce, e.autoreply_expected = None, None, False
    return e


def run(case):
    shop, style = case
    started = time.monotonic()
    try:
        evidence = collect(settings(shop, style))
    except Exception as error:  # noqa: BLE001 - a crash is a wrong answer, not a skipped one
        return {"shop": shop, "style": style, "crash": f"{type(error).__name__}: {error}"}
    row = {"shop": shop, "style": style, "expected": SHOPS[shop]["cause"], "seconds": round(time.monotonic() - started, 1)}
    for level in LEVELS:
        finding = diagnose(with_less(evidence, level))
        row[level] = {"causes": finding.causes, "because": finding.because, "fix": finding.fix, "warnings": finding.warnings}
    row["evidence"] = evidence.to_dict()
    return row


def verdict(row, level):
    if "crash" in row:
        return "wrong"
    causes = row[level]["causes"]
    if row["expected"] not in causes:
        return "wrong"
    if len(causes) > 1:
        return "narrowed"
    # The right cause with harmful advice is still a wrong answer.
    return "exact" if SHOPS[row["shop"]].get("fix", "") in row[level]["fix"] else "wrong"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--shops", nargs="*", default=list(SHOPS))
    parser.add_argument("--styles", nargs="*", default=list(STYLES))
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    cases = [(shop, style) for style in args.styles for shop in args.shops]
    with ThreadPoolExecutor(args.workers) as pool:
        rows = list(pool.map(run, cases))

    out = Path("/lab/results")
    out.mkdir(exist_ok=True)
    (out / "drills.json").write_text(json.dumps(rows, indent=1))
    lines = ["| What the checker may read | Exact cause | Right cause in a short list | Causes on that list | Wrong |",
             "|---|---|---|---|---|"]
    for level, name in LEVELS.items():
        got = [verdict(r, level) for r in rows]
        sizes = [len(r[level]["causes"]) for r, v in zip(rows, got, strict=True) if v == "narrowed"]
        span = f"{min(sizes)} to {max(sizes)}" if sizes else "-"
        lines.append(f"| {name} | {got.count('exact')} of {len(rows)} | {got.count('narrowed')} | {span} | {got.count('wrong')} |")
    lines += ["", "| Shop | Built-in fault | Inbox only | + customer mailbox | + mail log |", "|---|---|---|---|---|"]
    for shop in args.shops:
        cells = [" / ".join(dict.fromkeys(verdict(r, level) for r in rows if r["shop"] == shop)) for level in LEVELS]
        lines.append(f"| {shop} | {SHOPS[shop]['cause']} | {' | '.join(cells)} |")
    (out / "drills.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    for r in rows:
        if "crash" in r:
            print(f"CRASH {r['shop']}/{r['style']}: {r['crash']}")
            continue
        for level in LEVELS:
            if verdict(r, level) == "wrong":
                print(f"WRONG {r['shop']}/{r['style']} [{level}] expected {r['expected']}, got {r[level]['causes']} {r[level]['because']} {r[level]['fix']}")
    # No level may name a wrong cause, and with the log every cause must be exact.
    bad = any(verdict(r, level) == "wrong" for r in rows for level in LEVELS)
    sys.exit(1 if bad or any(verdict(r, "log") != "exact" for r in rows) else 0)


if __name__ == "__main__":
    main()
