"""From evidence to cause. Plain rules, no network and no guessing.

When the evidence fits one cause the answer is that cause. When it fits several,
the answer lists all of them and says which extra access would settle it.
"""
from dataclasses import dataclass, field

from .causes import CAUSES
from .evidence import Evidence


@dataclass
class Finding:
    causes: list  # one entry: certain. More: it is one of these.
    because: list = field(default_factory=list)
    fix: str = ""
    warnings: list = field(default_factory=list)

    @property
    def cause(self):
        return self.causes[0] if len(self.causes) == 1 else "unclear"

    @property
    def tested(self):
        return CAUSES[self.causes[0]][0] != "not tested"


def domain(address):
    return address.rpartition("@")[2].lower()


def diagnose(e: Evidence) -> Finding:
    finding = website(e) or arrived(e) or missing(e)
    if len(finding.causes) == 1 and not finding.fix:
        finding.fix = CAUSES[finding.cause][2]
    return finding


def website(e):
    if e.page_error and e.mailbox_unreachable:  # two unrelated places at once: look at ourselves first
        return Finding(["checker_offline"], [e.page_error, e.mailbox_error])
    if e.page_error or e.page_status is None or e.page_status >= 400:
        return Finding(["page_down"], [e.page_error or f"the page answered with HTTP {e.page_status}"])
    if not e.form_found:
        return Finding(["form_missing"])
    if e.captcha:
        return Finding(["captcha"])
    if not e.submitted:
        if e.invalid_fields:
            return Finding(["form_not_filled"], [f"the browser rejects: {', '.join(e.invalid_fields)}"])
        return Finding(["form_not_submitting"], [f"script error: {x}" for x in e.script_errors])
    if e.submit_status is None or e.submit_status >= 400:
        what = f"HTTP {e.submit_status}" if e.submit_status else "no answer"
        return Finding(["form_error"], [f"answer to the sent form: {what}"])
    if e.mailbox_error:
        return Finding(["mailbox_unreadable"], [e.mailbox_error])
    if e.page_says == "error" and not e.owner_mail:
        return Finding(["form_error"], ["the page showed an error message after sending"])
    return None


def arrived(e):
    mail = e.owner_mail
    if not mail:
        return None
    forged = domain(mail.sender) == domain(e.visitor)
    failed = [k.upper() for k in ("spf", "dkim", "dmarc") if mail.auth.get(k) not in (None, "pass", "none")]
    proven = "pass" in (mail.auth.get("spf"), mail.auth.get("dkim")) and mail.auth.get("dmarc") in (None, "pass", "none")
    if mail.spam:
        because = [f"found in the folder {mail.folder} after {mail.seconds:.0f} s"]
        if forged:
            return Finding(["from_is_visitor"], [*because, f"sender: {mail.sender}"])
        if mail.auth and not proven:
            return Finding(["sender_not_authenticated"], [*because, results(mail.auth)], fix=dns_fix(e, mail.sending_ip))
        return Finding(["spam_content"], [*because, results(mail.auth)])
    finding = Finding(["ok"], [f"in {mail.folder} after {mail.seconds:.0f} s"])
    if e.page_says == "error":
        finding.warnings.append("The mail arrived, but the page showed the visitor an error.")
    if forged:
        finding.warnings.append("The form sends as the visitor. Mail from visitors on strict domains will be refused.")
    elif failed:
        finding.warnings.append(f"Delivered, but failing {', '.join(failed)}: other providers may refuse it.")
    return finding


def results(auth):
    return "provider's own check: " + ", ".join(f"{k.upper()} {v}" for k, v in auth.items()) if auth else "no SPF/DKIM result given"


def dns_fix(e, ip=""):
    """Never says "add" unless we looked and there is no SPF record: two of them break SPF."""
    home = e.sending_domain
    if e.dns_error:
        return f"Check the SPF and DKIM records of {home}; they could not be read during this check."
    if not e.spf:
        return f'Add this TXT record to {home}: "v=spf1 ip4:{ip or "<address of your mail server>"} -all"'
    if ip and ip not in e.spf:
        first, *rest = e.spf.split()
        return f'Change the SPF record of {home} to: "{" ".join([first, "ip4:" + ip, *rest])}"'
    return f"Check that the SPF record of {home} covers your mail server, and that its DKIM record is the key that server signs with."


def missing(e):
    waited = f"no message after {e.waited:.0f} s"
    # Proof from the receiving side first: it stops mail whatever the website does.
    if e.mailbox_full:
        return Finding(["mailbox_rejected"], [waited, "the mailbox reports that it is full"])
    if not e.dns_error and not any(m["resolves"] for m in e.mx):
        named = ", ".join(m["host"] for m in e.mx)
        why = f"MX points to {named}, which does not exist" if named else f"{domain(e.owner)} has no MX record"
        return Finding(["mx_broken"], [waited, why])
    if e.visitor_bounce:
        return Finding(["from_is_visitor"],
                       [waited, "the refusal came back to the fake customer, so the form had used that address as sender",
                        e.visitor_bounce])
    if e.log is not None:
        return from_log(e, waited)
    if e.control_arrived is False:
        return Finding(["mailbox_rejected", "receiver_lost"],
                       [waited, "a plain test mail from another account did not arrive either"])

    because = [waited]
    if e.control_arrived:
        because.append("a plain test mail from another account did arrive, so the mailbox works")
    unproven = [] if e.spf and not e.dns_error else ["sender_not_authenticated"]
    if unproven and not e.dns_error:
        because.append(f"{e.sending_domain} has no SPF record")
    if e.autoreply:
        because.append("the fake customer got the automatic reply, so the website can send mail")
        return Finding(["wrong_recipient", "kept_locally"], because)
    if e.autoreply_expected:
        because.append("the automatic reply to the fake customer is missing too, so nothing leaves the website")
        # dict.fromkeys: with no SPF record, missing proof moves to the front of the list.
        return Finding(list(dict.fromkeys([*unproven, *SENDING_FAULTS])), because)
    return Finding(list(dict.fromkeys([*unproven, *SENDING_FAULTS, "wrong_recipient", "from_is_visitor", "kept_locally"])), because)


SENDING_FAULTS = ("never_sent", "smtp_login", "outgoing_blocked", "sender_not_authenticated")
AUTH_WORDS = ("5.7.26", "spf", "dkim", "dmarc", "unauthenticated")


def from_log(e, waited):
    """The web host's mail log names the step at which our message stopped."""
    ours = [x for x in e.log if x.kind == "delivery"]
    to_owner = [x for x in ours if x.to.lower() == e.owner.lower()]
    if to_owner:
        x = to_owner[-1]
        because = [waited, f"mail log: {x.status}, {x.text}"]
        text = x.text.lower()
        if x.status == "sent":
            local = x.relay in ("local", "virtual", "dovecot") or "maildir" in text
            return Finding(["kept_locally" if local else "receiver_lost"], because)
        if domain(x.sender) == domain(e.visitor) and domain(x.sender) != e.sending_domain:
            return Finding(["from_is_visitor"], because)
        if any(w in text for w in AUTH_WORDS):
            return Finding(["sender_not_authenticated"], because, fix=dns_fix(e))
        if "name service" in text or "host not found" in text:
            return Finding(["mx_broken"], because)
        if "connect to" in text or "timed out" in text or "unreachable" in text:
            return Finding(["outgoing_blocked"], because)
        return Finding(["mailbox_rejected"], because)
    for kind, cause in (("refused", "server_refused"), ("login_failed", "smtp_login")):
        hits = [x for x in e.log if x.kind == kind]
        if hits:
            return Finding([cause], [waited, f"mail log: {hits[-1].text}"])
    others = sorted({x.to for x in ours if x.to.lower() != e.visitor.lower()})
    if others:
        return Finding(["wrong_recipient"], [waited, f"the website sent it to {', '.join(others)} instead of {e.owner}"])
    return Finding(["never_sent"], [waited, "the mail log has no message from the website for this check"])
