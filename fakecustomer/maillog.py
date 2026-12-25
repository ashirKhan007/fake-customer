"""Reads a Postfix log and keeps only the lines that belong to this check."""
import os
import re

from .evidence import LogEvent

QUEUE_FROM = re.compile(r"postfix[\w/-]*/qmgr\[\d+\]: (\w+): from=<([^>]*)>")
DELIVERY = re.compile(r"postfix[\w/-]*/\w+\[\d+\]: (\w+): to=<([^>]*)>.*?relay=([^,]*),.*?status=(\w+) \((.*)\)\s*$")
LOGIN_FAILED = re.compile(r"postfix[\w/-]*/smtpd\[\d+\]: warning: (.*SASL \S+ authentication failed.*)")
REFUSED = re.compile(r"NOQUEUE: reject: (.*from=<([^>]*)> to=<([^>]*)>.*)")


def size(path):
    return os.path.getsize(path)


def read_since(path, start):
    if os.path.getsize(path) < start:  # the log was rotated during the check
        start = 0
    with open(path, "rb") as f:
        f.seek(start)
        return f.read().decode(errors="replace").splitlines()


def events(lines, owner, visitor, sending_domain):
    """Other customers' mail is in the same log, so match on sender and recipient."""
    owner, visitor, home = owner.lower(), visitor.lower(), "@" + sending_domain.lower()
    senders, found = {}, []
    for line in lines:
        if m := QUEUE_FROM.search(line):
            senders[m[1]] = m[2].lower()
    for line in lines:
        if m := DELIVERY.search(line):
            sender, to = senders.get(m[1], ""), m[2].lower()
            # an empty sender is a bounce notice, not the form's message
            if sender and (sender.endswith(home) or sender == visitor or to == owner):
                found.append(LogEvent("delivery", sender, to, m[4], m[3].split("[")[0], m[5]))
        elif m := LOGIN_FAILED.search(line):
            user = re.search(r"sasl_username=(\S+)", m[1])
            if not user or "@" not in user[1] or user[1].lower().endswith(home):
                found.append(LogEvent("login_failed", text=m[1]))
        elif (m := REFUSED.search(line)) and (m[2].lower().endswith(home) or m[3].lower() == owner):
            found.append(LogEvent("refused", m[2].lower(), m[3].lower(), text=m[1]))
    return found
