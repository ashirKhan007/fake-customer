"""Reports a finding to a Prometheus Pushgateway, so that it can be graphed and alerted on."""
import time
import urllib.parse
import urllib.request

from .causes import CAUSES

HELP = {
    "last_run_timestamp_seconds": "When the last check finished.",
    "tested": "1 when the check could be done, 0 when something kept the checker from testing.",
    "delivered": "1 when the form's message reached the inbox. Missing when the check could not be done.",
    "delivery_seconds": "How long the message took to the inbox.",
    "problem": "1 for as long as the last check found a problem; the labels say what and where.",
}


def render(finding, evidence, now=None):
    """The text Prometheus reads. The site itself is a label added by the Pushgateway."""
    lines = []

    def gauge(name, value, **labels):
        text = ",".join(f'{k}="{escape(v)}"' for k, v in labels.items())
        full = f"fake_customer_{name}"
        lines.extend([f"# HELP {full} {HELP[name]}", f"# TYPE {full} gauge", f"{full}{{{text}}} {value}" if text else f"{full} {value}"])

    delivered = finding.cause == "ok"
    gauge("last_run_timestamp_seconds", int(now or time.time()))
    gauge("tested", int(finding.tested))
    if finding.tested:
        gauge("delivered", int(delivered))
    if delivered:
        gauge("delivery_seconds", round(evidence.owner_mail.seconds, 1))
    else:
        if finding.cause in CAUSES:
            where, what, fix = *CAUSES[finding.cause][:2], finding.fix
        else:
            possible = ", ".join(finding.causes).replace("_", " ")
            where, what = "unclear", f"The message did not arrive. Possible causes: {possible}."
            fix = "To get one answer, give the checker the web host's mail log or the fake customer its own mailbox."
        gauge("problem", 1, cause=finding.cause, where=where, what=what, fix=fix)
    return "\n".join(lines) + "\n"


def escape(value):
    return value.replace("\\", r"\\").replace('"', r"\"").replace("\n", " ")


def push(url, site, text):
    """PUT replaces everything this site reported before, so a solved problem disappears."""
    address = f"{url.rstrip('/')}/metrics/job/fake-customer/site/{urllib.parse.quote(site, safe='')}"
    request = urllib.request.Request(address, text.encode(), {"Content-Type": "text/plain; version=0.0.4"}, method="PUT")
    with urllib.request.urlopen(request, timeout=20):
        pass
