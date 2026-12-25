from fakecustomer.diagnose import Finding
from fakecustomer.evidence import Evidence, Mail
from fakecustomer.metrics import render


def lines(finding, mail=None):
    e = Evidence("o@shop.test", "s@customer.test", "shop.test", owner_mail=mail)
    return [x for x in render(finding, e, now=1000).splitlines() if not x.startswith("#")]


def test_delivered():
    assert lines(Finding(["ok"]), Mail("INBOX", False, 2.34, "w@shop.test")) == [
        "fake_customer_last_run_timestamp_seconds 1000", "fake_customer_tested 1",
        "fake_customer_delivered 1", "fake_customer_delivery_seconds 2.3"]


def test_problem_carries_cause_and_fix_with_quotes_escaped():
    found = lines(Finding(["sender_not_authenticated"], fix='Set "v=spf1 -all"'))
    assert "fake_customer_delivered 0" in found
    assert 'cause="sender_not_authenticated",where="sending"' in found[-1] and r'fix="Set \"v=spf1 -all\""' in found[-1]


def test_not_tested_is_not_reported_as_lost_mail():
    found = lines(Finding(["captcha"]))
    assert "fake_customer_tested 0" in found and not any("delivered" in x for x in found)


def test_unclear_lists_the_possible_causes():
    assert "never sent, smtp login" in lines(Finding(["never_sent", "smtp_login"]))[-1]
