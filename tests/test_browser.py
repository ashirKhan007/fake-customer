"""Real browser against small local pages, for the traps the lab's shops do not have."""
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

import pytest

from fakecustomer import browser
from fakecustomer.evidence import Evidence

PAGES = {
    "/honeypot": """<form action="/x"><input name="q"><button>Search</button></form>
        <form method="post" action="/send"><input name="name"><input name="mail" type="email">
        <input name="website" style="display:none"><textarea name="msg"></textarea><button>Send</button></form>""",
    "/strict": """<form method="post" action="/send"><input name="code" pattern="[0-9]{4}" required>
        <textarea name="msg"></textarea><button>Send</button></form>""",
    "/tracker": """<form><textarea name="msg"></textarea><button type="button">Send</button></form>
        <script>document.querySelector('button').onclick = () => fetch('/track', {method: 'POST', body: 'click'})</script>""",
    "/json": """<div id=r></div><form><input type="email" name="e"><textarea name="m"></textarea><button>Send</button></form>
        <script>document.forms[0].onsubmit = async (e) => { e.preventDefault();
        await fetch('/send', {method: 'POST', body: JSON.stringify({m: e.target.m.value})}); r.textContent = 'Sorry, not sent'; }</script>""",
    "/nothing": "<p>No form here</p>",
}


@pytest.fixture
def server():
    posts = []

    class Handler(BaseHTTPRequestHandler):
        def reply(self, text):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(text.encode())

        def do_GET(self):
            self.reply(PAGES.get(self.path, ""))

        def do_POST(self):
            posts.append((self.path, self.rfile.read(int(self.headers["Content-Length"])).decode()))
            self.reply("Thank you")

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}", posts
    httpd.shutdown()


def visit(url, **settings):
    e = Evidence("owner@shop.test", "sara@customer.test", "shop.test")
    browser.run({"url": url, **settings}, e.visitor, "fcabc123", e)
    return e


def test_picks_the_contact_form_and_leaves_the_robot_trap_empty(server):
    base, posts = server
    e = visit(base + "/honeypot")
    fields = parse_qs(posts[0][1], keep_blank_values=True)
    assert e.submitted and e.submit_status == 200 and e.page_says == "success"
    assert fields["website"] == [""] and "fcabc123" in fields["msg"][0]


def test_field_it_cannot_guess_is_reported_not_blamed_on_the_site(server):
    e = visit(server[0] + "/strict")
    assert not e.submitted and e.invalid_fields == ["code"]


def test_field_from_the_settings(server):
    assert visit(server[0] + "/strict", fields={"code": "1234"}).submitted


def test_a_tracker_request_does_not_count_as_sending(server):
    assert not visit(server[0] + "/tracker").submitted


def test_json_form_with_an_error_message(server):
    e = visit(server[0] + "/json")
    assert e.submitted and e.page_says == "error"


def test_no_form(server):
    assert not visit(server[0] + "/nothing").form_found
