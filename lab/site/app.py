"""All the lab's shops in one small web server. The Host header picks the shop.

Each shop's contact form says "Thank you" whenever it can, exactly like the real
forms this project is about: errors from the mail server are swallowed.
"""
import json
import smtplib
import sys
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shops import SHOPS, STYLES

MTA = ("mta.webhost.test", 587)
# Standard test string that spam filters recognise (GTUBE, "add header" variant).
SPAM = "YJS*C4JDBQADN1.NSBN3*2IDNEN*GTUBE-STANDARD-ANTI-UBE-TEST-EMAIL*C.34X"

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>{title}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{{font:16px/1.5 system-ui,sans-serif;background:#f6f3ee;color:#26221d;margin:0}}
main{{max-width:30rem;margin:3rem auto;padding:2rem;background:#fff;border-radius:12px}}
label{{display:block;margin:1rem 0 .25rem}}input,select,textarea{{width:100%;box-sizing:border-box;padding:.6rem;font:inherit;border:1px solid #b9b0a3;border-radius:6px}}
.check{{display:flex;gap:.5rem;align-items:center}}.check input{{width:auto}}
button{{margin-top:1.25rem;padding:.7rem 1.4rem;font:inherit;background:#1f5c4a;color:#fff;border:0;border-radius:6px}}
iframe{{width:100%;height:44rem;border:0}}</style><main>{body}</main>{script}</html>"""

FORM = """<form action="/send" method="post" {attrs}>
<label for="n">Your name</label><input id="n" name="your-name" required>
<label for="e">Email</label><input id="e" name="your-email" type="email" required>
<label for="p">Phone</label><input id="p" name="phone" type="tel">
<label for="t">Topic</label><select id="t" name="topic" required><option value="">Choose one</option><option>Order</option><option>Question</option></select>
<label for="m">Message</label><textarea id="m" name="message" rows="5" required></textarea>
<label class="check"><input type="checkbox" name="terms" required> I agree to be contacted</label>
{extra}<button type="{button}">Send message</button><p role="status" id="status"></p></form>"""

AJAX = """<script>document.querySelector('form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const status = document.getElementById('status');
  const r = await fetch('/send', {method: 'POST', body: new URLSearchParams(new FormData(e.target)), headers: {Accept: 'application/json'}});
  status.textContent = r.ok ? 'Thank you, your message has been sent.' : 'Sorry, something went wrong.';
  if (r.ok) e.target.reset();
});</script>"""
DEAD_BUTTON = "<script>document.querySelector('button').addEventListener('click', () => sendContactForm());</script>"


def contact_page(shop, style):
    if style == "iframe":
        return PAGE.format(title=shop, body=f'<h1>{shop.title()} shop</h1><iframe src="/contact/embedded" title="Contact form"></iframe>', script="")
    dead = shop == "deadbutton"
    extra = '<div class="g-recaptcha" data-sitekey="lab"></div>' if shop == "captcha" else ""
    form = FORM.format(attrs="", extra=extra, button="button" if dead else "submit")
    script = DEAD_BUTTON if dead else AJAX if style == "ajax" else ""
    heading = "" if style == "embedded" else f"<h1>{shop.title()} shop</h1><p>Ask us anything.</p>"
    return PAGE.format(title=shop, body=heading + form, script=script)


def mail(sender, to, subject, text, reply_to=None):
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, to, subject
    msg["Date"], msg["Message-ID"] = formatdate(), make_msgid(domain="webhost.test")
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(text)
    return msg


def send_mail(shop, fields):
    domain = f"{shop}.test"
    visitor = fields["your-email"]
    owner = "info@old-agency.test" if shop == "wrongto" else f"owner@{domain}"
    text = f"Name: {fields['your-name']}\nEmail: {visitor}\nTopic: {fields['topic']}\n\n{fields['message']}\n"
    if shop == "spamtext":
        text += SPAM + "\n"
    sender = visitor if shop == "fromvisitor" else f"web@{domain}"
    with smtplib.SMTP(*MTA, timeout=10) as smtp:
        smtp.login(f"web@{domain}", "old-password" if shop == "badlogin" else "lab-only")
        smtp.send_message(mail(sender, owner, f"New message from {fields['your-name']}", text, visitor))
        smtp.send_message(mail(f"web@{domain}", visitor, "We got your message", f"Thank you. You wrote:\n\n{fields['message']}\n"))


class Site(BaseHTTPRequestHandler):
    def shop(self):
        name = self.headers.get("Host", "").split(":")[0].removeprefix("www.").removesuffix(".test")
        return name if name in SHOPS else None

    def reply(self, code, body, kind="text/html; charset=utf-8"):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        shop, parts = self.shop(), urlparse(self.path).path.strip("/").split("/")
        style = parts[1] if len(parts) > 1 else "classic"
        if not shop or parts[0] != "contact" or style not in (*STYLES, "embedded"):
            return self.reply(404, "not found")
        if shop == "pagedown":
            return self.reply(503, "Error establishing a database connection")
        self.reply(200, contact_page(shop, style))

    def do_POST(self):
        shop = self.shop()
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        fields = {k: v[0] for k, v in parse_qs(raw).items()}
        if not shop or self.path != "/send":
            return self.reply(404, "not found")
        ok = shop != "formerror"
        if ok and shop != "neversent":
            try:
                send_mail(shop, fields)
            except (smtplib.SMTPException, OSError):
                pass  # the fault this project is about: nobody is told
        if "json" in self.headers.get("Accept", ""):
            return self.reply(200 if ok else 500, json.dumps({"ok": ok}), "application/json")
        text = "<h1>Thank you</h1><p>Your message has been sent.</p>" if ok else "<h1>Internal Server Error</h1>"
        self.reply(200 if ok else 500, PAGE.format(title=shop, body=text, script=""))

    def log_message(self, fmt, *args):
        print(self.headers.get("Host") if hasattr(self, "headers") else "-", fmt % args)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 80), Site).serve_forever()
