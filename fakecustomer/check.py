"""One complete check: visit, wait for the mail, collect everything that explains a missing one."""
import imaplib
import secrets
import smtplib
import time

from . import browser, dnscheck, maillog
from .diagnose import domain
from .evidence import Evidence
from .mailbox import Mailbox, bounce_reason, describe, is_bounce, send_control, wait_for


def collect(config, screenshot=None) -> Evidence:
    site, owner = config["site"], config["owner"]
    customer = config.get("customer", {})
    visitor = customer.get("address", "fake.customer@example.com")
    sending_domain = site.get("sending_domain", domain(owner["address"]))
    e = Evidence(owner["address"], visitor, sending_domain, autoreply_expected=bool(site.get("sends_autoreply")))
    token = "fc" + secrets.token_hex(6)
    log = config.get("mail_log")
    log_start = maillog.size(log) if log else 0

    boxes = {}
    try:
        try:
            boxes["owner"] = open_box(owner)
            if customer.get("imap"):
                boxes["customer"] = open_box(customer)
        except (imaplib.IMAP4.error, OSError) as error:
            e.mailbox_error = f"{type(error).__name__}: {error}"
            e.mailbox_unreachable = isinstance(error, OSError)
            return look_at_page_only(site, visitor, token, e, screenshot)

        browser.run(site, visitor, token, e, screenshot)
        if not e.submitted:
            return e
        follow_mail(boxes, token, config.get("wait_seconds", 180), e)
        if not e.owner_mail or e.owner_mail.spam:
            read_dns(e)  # also for spam: the advice must fit the records that exist
        if not e.owner_mail:
            explain(config, boxes, e)
        if log:
            e.log = maillog.events(maillog.read_since(log, log_start), e.owner, visitor, sending_domain)
        return e
    finally:
        for box in boxes.values():
            box.close()


def look_at_page_only(site, visitor, token, e, screenshot):
    browser.run(site, visitor, token, e, screenshot)
    return e


def open_box(settings):
    return Mailbox(settings["address"], settings["password"], **settings["imap"])


def follow_mail(boxes, token, seconds, e):
    started = time.monotonic()
    found = wait_for(boxes, token, seconds, started, stop=lambda r: r["owner"])
    e.waited = time.monotonic() - started
    if found["owner"]:
        e.owner_mail = describe(*found["owner"][0])
    for folder, spam, msg, elapsed in found.get("customer", []):
        if is_bounce(msg):
            e.visitor_bounce = bounce_reason(msg)
        else:
            e.autoreply = describe(folder, spam, msg, elapsed)


def read_dns(e):
    for key, value in dnscheck.lookup(domain(e.owner), e.sending_domain).items():
        setattr(e, key, value)


def explain(config, boxes, e):
    """Extra questions about the mailbox, asked only when the message is missing."""
    e.mailbox_full = boxes["owner"].full()
    control = config.get("control")
    if control and not e.mailbox_full:
        token = "ct" + secrets.token_hex(6)
        try:
            send_control(control, e.owner, token)
        except (smtplib.SMTPRecipientsRefused, smtplib.SMTPDataError):
            e.control_arrived = False
            return
        except (smtplib.SMTPException, OSError):
            return  # our own account has a problem; that says nothing about the site
        box = {"owner": boxes["owner"]}
        limit = config.get("control_wait_seconds", 60)
        e.control_arrived = bool(wait_for(box, token, limit, time.monotonic(), stop=lambda r: r["owner"])["owner"])
