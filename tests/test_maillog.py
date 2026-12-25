from fakecustomer.maillog import events, read_since

LINES = """
INFO    postfix/qmgr[1]: AAA1: from=<web@shop.test>, size=700, nrcpt=1 (queue active)
INFO    postfix/qmgr[1]: BBB2: from=<web@neighbour.test>, size=700, nrcpt=1 (queue active)
INFO    postfix/qmgr[1]: CCC3: from=<>, size=700, nrcpt=1 (queue active)
INFO    postfix/smtp[2]: AAA1: to=<agency@old.test>, relay=mx.old.test[192.0.2.3]:25, delay=1, dsn=2.0.0, status=sent (250 Ok)
INFO    postfix/smtp[2]: BBB2: to=<boss@neighbour.test>, relay=none, delay=1, dsn=4.4.1, status=deferred (connect to x: timed out)
INFO    postfix/smtp[2]: CCC3: to=<web@shop.test>, relay=none, delay=1, dsn=5.1.1, status=bounced (unknown user)
WARNING postfix/smtpd[3]: warning: host[192.0.2.4]: SASL LOGIN authentication failed: x, sasl_username=web@neighbour.test
WARNING postfix/smtpd[3]: warning: host[192.0.2.4]: SASL LOGIN authentication failed: x, sasl_username=web@shop.test
""".splitlines()


def test_only_our_lines_are_kept():
    found = events(LINES, "owner@shop.test", "sara@customer.test", "shop.test")
    assert [(e.kind, e.to) for e in found] == [("delivery", "agency@old.test"), ("login_failed", "")]


def test_reads_only_what_was_added(tmp_path):
    path = tmp_path / "mail.log"
    path.write_text("old\n")
    start = path.stat().st_size
    path.write_text("old\nnew\n")
    assert read_since(path, start) == ["new"]


def test_rotated_log_is_read_from_the_top(tmp_path):
    path = tmp_path / "mail.log"
    path.write_text("new\n")
    assert read_since(path, 5000) == ["new"]
