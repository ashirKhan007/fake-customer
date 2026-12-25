from fakecustomer.diagnose import diagnose
from fakecustomer.evidence import Evidence, LogEvent, Mail

GOOD_DNS = {"mx": [{"host": "mx.mail.test", "resolves": True}], "spf": "v=spf1 ip4:192.0.2.1 -all"}


def sent(**changes):
    """A form that was sent and said thank you."""
    base = {"owner": "owner@shop.test", "visitor": "sara@customer.test", "sending_domain": "shop.test", "page_status": 200,
            "form_found": True, "submitted": True, "submit_status": 200, "page_says": "success", **GOOD_DNS}
    return Evidence(**{**base, **changes})


def mail(**changes):
    return Mail(**{"folder": "INBOX", "spam": False, "seconds": 3, "sender": "web@shop.test",
                   "auth": {"spf": "pass", "dkim": "pass", "dmarc": "pass"}, **changes})


def log(**changes):
    return [LogEvent(**{"kind": "delivery", "sender": "web@shop.test", "to": "owner@shop.test", "status": "bounced",
                        "relay": "mx.mail.test", "text": "", **changes})]


def test_arrived_is_ok_even_when_dns_was_not_checked():
    assert diagnose(sent(owner_mail=mail(), mx=[], spf="")).cause == "ok"


def test_arrived_with_the_visitor_as_sender_warns():
    finding = diagnose(sent(owner_mail=mail(sender="sara@customer.test")))
    assert finding.cause == "ok" and "strict domains" in finding.warnings[0]


def test_arrived_but_page_showed_an_error_is_ok_with_a_warning():
    finding = diagnose(sent(owner_mail=mail(), page_says="error"))
    assert finding.cause == "ok" and finding.warnings


def test_spam_with_failed_spf_names_the_missing_address():
    finding = diagnose(sent(owner_mail=mail(folder="Junk", spam=True, auth={"spf": "fail", "dkim": "none", "dmarc": "fail"},
                                            sending_ip="192.0.2.99")))
    assert finding.cause == "sender_not_authenticated"
    assert '"v=spf1 ip4:192.0.2.99 ip4:192.0.2.1 -all"' in finding.fix


def test_spam_with_proven_sender_is_about_content():
    assert diagnose(sent(owner_mail=mail(folder="Junk", spam=True))).cause == "spam_content"


def test_our_own_dns_trouble_is_not_blamed_on_the_site():
    finding = diagnose(sent(mx=[], spf="", dns_error="Timeout"))
    assert "mx_broken" not in finding.causes
    assert not any("no SPF" in x for x in finding.because)


def test_unreadable_mailbox_is_not_a_lost_mail():
    finding = diagnose(sent(mailbox_error="login failed"))
    assert finding.cause == "mailbox_unreadable" and not finding.tested


def test_page_fault_is_named_even_when_the_mailbox_is_unreadable():
    assert diagnose(sent(page_status=500, mailbox_error="login failed")).cause == "page_down"


def test_checker_without_network_does_not_blame_the_site():
    finding = diagnose(sent(page_status=None, page_error="net::ERR_NAME_NOT_RESOLVED", mailbox_error="timeout", mailbox_unreachable=True))
    assert finding.cause == "checker_offline" and not finding.tested


def test_site_that_is_down_is_still_named_when_the_mailbox_answers():
    assert diagnose(sent(page_status=None, page_error="net::ERR_CONNECTION_REFUSED")).cause == "page_down"


def test_no_evidence_beyond_a_missing_mail_gives_a_list_not_a_guess():
    finding = diagnose(sent())
    assert finding.cause == "unclear" and "never_sent" in finding.causes and "wrong_recipient" in finding.causes


def test_control_mail_missing_points_at_the_mailbox():
    assert set(diagnose(sent(control_arrived=False)).causes) == {"mailbox_rejected", "receiver_lost"}


def test_autoreply_clears_the_sending_side():
    assert diagnose(sent(autoreply=mail(), autoreply_expected=True)).causes == ["wrong_recipient", "kept_locally"]


def test_missing_spf_moves_to_the_front_but_is_not_called_proven():
    finding = diagnose(sent(spf="", autoreply_expected=True))
    assert finding.causes[0] == "sender_not_authenticated" and len(finding.causes) > 1


def test_log_unknown_mailbox():
    assert diagnose(sent(log=log(text="said: 550 5.1.1 User unknown"))).cause == "mailbox_rejected"


def test_log_accepted_by_provider_but_absent():
    assert diagnose(sent(log=log(status="sent", text="250 2.0.0 Ok: queued"))).cause == "receiver_lost"


def test_log_timeout():
    text = "connect to mx.mail.test[192.0.2.5]:25: Connection timed out"
    assert diagnose(sent(log=log(status="deferred", text=text))).cause == "outgoing_blocked"


def test_log_refused_by_own_mail_server():
    assert diagnose(sent(log=log(kind="refused", text="554 5.7.1 Sender address rejected"))).cause == "server_refused"


def test_empty_log_means_never_sent():
    assert diagnose(sent(log=[])).cause == "never_sent"


def test_evidence_survives_json():
    e = sent(owner_mail=mail(), log=log())
    assert Evidence.from_dict(e.to_dict()) == e


def test_never_advises_a_second_spf_record():
    spam = mail(folder="Junk", spam=True, auth={"spf": "fail"}, sending_ip="192.0.2.99")
    for changes in ({}, {"spf": "", "dns_error": "Timeout"}):
        assert "Add this TXT" not in diagnose(sent(owner_mail=spam, **changes)).fix
    refused = log(text="550 5.7.26 unauthenticated")
    assert "Add this TXT" not in diagnose(sent(log=refused)).fix
