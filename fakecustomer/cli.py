"""Command line: fake-customer settings.yml [--json] [--screenshot page.png] [--push http://pushgateway:9091]

Exit code 0: the message reached the inbox. 1: it did not. 2: the check could not be done.
With --push the finding goes to Prometheus, and 0 only means that it was reported.
"""
import argparse
import json
import sys
from urllib.parse import urlparse

from . import metrics
from .causes import CAUSES
from .check import collect
from .config import load
from .diagnose import diagnose


def report(finding, evidence):
    lines = []
    if len(finding.causes) == 1:
        where, what, _ = CAUSES[finding.cause]
        head = "OK" if finding.cause == "ok" else "NOT TESTED" if not finding.tested else f"PROBLEM ({where})"
        lines.append(f"{head}: {what}")
    else:
        lines.append(f"PROBLEM: the message did not arrive. It is one of these {len(finding.causes)}:")
        lines += [f"  - {CAUSES[c][1]}" for c in finding.causes]
    if finding.because:
        lines += ["Why we say so:", *(f"  - {x}" for x in finding.because)]
    if finding.fix:
        lines += ["What to do:", f"  {finding.fix}"]
    if len(finding.causes) > 1 and evidence.log is None:
        lines += ["To get one answer:", "  Give the checker the web host's mail log (mail_log in the settings)."]
    lines += [f"Warning: {w}" for w in finding.warnings]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(prog="fake-customer", description=__doc__.splitlines()[0])
    parser.add_argument("settings")
    parser.add_argument("--json", action="store_true", help="print the finding and all evidence as JSON")
    parser.add_argument("--screenshot", metavar="FILE", help="save the page after sending")
    parser.add_argument("--push", metavar="URL", help="report the finding to this Prometheus Pushgateway")
    args = parser.parse_args()
    config = load(args.settings)
    evidence = collect(config, args.screenshot)
    finding = diagnose(evidence)
    if args.json:
        print(json.dumps({"cause": finding.cause, "causes": finding.causes, "because": finding.because, "fix": finding.fix,
                          "warnings": finding.warnings, "evidence": evidence.to_dict()}, indent=2))
    else:
        print(report(finding, evidence))
    if args.push:
        metrics.push(args.push, config.get("name") or urlparse(config["site"]["url"]).hostname, metrics.render(finding, evidence))
        return
    sys.exit(0 if finding.cause == "ok" else 1 if finding.tested else 2)


if __name__ == "__main__":
    main()
