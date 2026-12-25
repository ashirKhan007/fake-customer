"""Finds our message in a mailbox over IMAP, without marking anything as read."""
import email
import email.policy
import imaplib
import re
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

from .evidence import Mail

SPAM_NAMES = ("junk", "spam", "bulk")


class Mailbox:
    def __init__(self, address, password, host, port=None, tls=True, user=None):
        self.address = address
        if tls:
            self.imap = imaplib.IMAP4_SSL(host, port or 993, ssl_context=ssl.create_default_context(), timeout=20)
        else:
            self.imap = imaplib.IMAP4(host, port or 143, timeout=20)
        self.imap.login(user or address, password)
        self.folders = self._folders()

    def close(self):
        try:
            self.imap.logout()
        except (imaplib.IMAP4.error, OSError):
            pass

    def _folders(self):
        """(name, is spam) for the inbox and every spam folder."""
        found = [("INBOX", False)]
        for line in self.imap.list()[1]:
            m = re.match(r'\(([^)]*)\) (?:"[^"]*"|NIL) (.+)', line.decode(errors="replace")) if line else None
            if not m:
                continue
            flags, name = m[1].lower(), m[2].strip('"')
            if "\\junk" in flags or name.lower().rpartition("/")[2].rpartition(".")[2] in SPAM_NAMES:
                found.append((name, True))
        return found

    def find(self, token):
        """All messages containing the token, as (folder, is spam, message)."""
        found = []
        for folder, spam in self.folders:
            if self.imap.select(f'"{folder}"', readonly=True)[0] != "OK":
                continue
            for number in self.imap.search(None, "TEXT", token)[1][0].split():
                raw = self.imap.fetch(number, "(BODY.PEEK[])")[1][0][1]
                found.append((folder, spam, email.message_from_bytes(raw, policy=email.policy.default)))
        return found

    def full(self):
        """True or False from the provider's own quota report; None when it gives none."""
        try:
            lines = self.imap.getquotaroot("INBOX")[1][1]
        except (imaplib.IMAP4.error, IndexError):
            return None
        m = re.search(rb"STORAGE (\d+) (\d+)", b" ".join(x for x in lines if x))
        # A message that does not fit leaves a few kB free, so "nearly full" counts.
        return int(m[1]) >= int(m[2]) * 0.98 if m and int(m[2]) else None


def is_bounce(msg):
    return msg.get_content_type() == "multipart/report" or parseaddr(str(msg["From"]))[1].lower().startswith("mailer-daemon@")


def bounce_reason(msg):
    m = re.search(r"Diagnostic-Code:\s*(.+(?:\n[ \t].+)*)", msg.as_string())
    return " ".join(m[1].split()) if m else "undeliverable"


def describe(folder, spam, msg, seconds):
    """The sender and what the receiving provider itself wrote about SPF, DKIM and DMARC."""
    header = str((msg.get_all("Authentication-Results") or [""])[0])  # the top one is the provider's
    auth = {k: m[1].lower() for k in ("spf", "dkim", "dmarc") if (m := re.search(rf"\b{k}=(\w+)", header))}
    ip = re.search(r"designate (\S+) as permitted", header) or re.search(r"client-ip=([0-9a-fA-F.:]+)", str(msg))
    return Mail(folder, spam, seconds, parseaddr(str(msg["From"]))[1], auth, ip[1] if ip else "")


def wait_for(boxes, token, seconds, started, stop, every=2):
    """Polls until stop(results) or time is up. boxes: {name: Mailbox}. Returns {name: [found]}."""
    while True:
        elapsed = time.monotonic() - started
        results = {name: [(*hit, elapsed) for hit in box.find(token)] for name, box in boxes.items()}
        if stop(results) or elapsed >= seconds:
            return results
        time.sleep(every)


def send_control(settings, to, token):
    """A plain mail from another account: does the owner's mailbox accept anything at all?"""
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings["from"], to, f"Mailbox test {token}"
    msg["Date"], msg["Message-ID"] = formatdate(), make_msgid(domain=settings["from"].rpartition("@")[2])
    msg.set_content(f"Automatic test of this mailbox. Nothing to do. Reference {token}\n")
    with smtplib.SMTP(settings["host"], settings.get("port", 587), timeout=20) as smtp:
        if settings.get("tls", True):
            smtp.starttls(context=ssl.create_default_context())
        smtp.login(settings.get("user", settings["from"]), settings["password"])
        smtp.send_message(msg)
