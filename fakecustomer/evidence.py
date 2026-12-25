"""What one check saw. Everything here is an observation; diagnose.py draws the conclusions."""
from dataclasses import asdict, dataclass, field


@dataclass
class Mail:
    folder: str
    spam: bool
    seconds: float
    sender: str
    auth: dict = field(default_factory=dict)  # {"spf": "pass", "dkim": "none", "dmarc": "fail"}
    sending_ip: str = ""


@dataclass
class LogEvent:
    kind: str  # "delivery", "login_failed" or "refused"
    sender: str = ""
    to: str = ""
    status: str = ""  # sent, bounced or deferred
    relay: str = ""
    text: str = ""


@dataclass
class Evidence:
    owner: str
    visitor: str
    sending_domain: str
    # the page and the form
    page_status: int | None = None
    page_error: str = ""
    form_found: bool = False
    captcha: bool = False
    invalid_fields: list = field(default_factory=list)
    submitted: bool = False  # the browser really sent our message to a server
    submit_status: int | None = None
    script_errors: list = field(default_factory=list)
    page_says: str = "unclear"  # success, error or unclear
    # the owner's mailbox
    mailbox_error: str = ""
    mailbox_unreachable: bool = False  # no connection at all, as opposed to a refused login
    owner_mail: Mail | None = None
    mailbox_full: bool | None = None  # None: the provider does not say
    control_arrived: bool | None = None  # None: no control mail was sent
    waited: float = 0
    # the fake customer's own mailbox (None: not checked)
    autoreply_expected: bool = False
    autoreply: Mail | None = None
    visitor_bounce: str | None = None
    # DNS of the owner's and the sender's domain
    dns_error: str = ""
    mx: list = field(default_factory=list)  # [{"host": ..., "resolves": bool}]
    spf: str = ""
    dmarc: str = ""
    # the web host's mail log (None: no log was given)
    log: list | None = None

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        data = dict(data)
        for key in ("owner_mail", "autoreply"):
            data[key] = Mail(**data[key]) if data[key] else None
        if data["log"] is not None:
            data["log"] = [LogEvent(**e) for e in data["log"]]
        return cls(**data)
