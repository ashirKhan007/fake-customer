import email
import email.policy

from fakecustomer.mailbox import bounce_reason, describe, is_bounce


def parse(text):
    return email.message_from_string(text, policy=email.policy.default)


def test_reads_gmail_style_results():
    msg = parse("Authentication-Results: mx.google.com;\n dkim=pass header.i=@shop.test;\n spf=softfail (google.com: domain of "
                "transitioning web@shop.test does not designate 192.0.2.9 as permitted sender) smtp.mailfrom=web@shop.test;\n"
                " dmarc=pass (p=NONE) header.from=shop.test\nFrom: Shop <web@shop.test>\n\nhi")
    found = describe("INBOX", False, msg, 1)
    assert found.auth == {"spf": "softfail", "dkim": "pass", "dmarc": "pass"}
    assert (found.sender, found.sending_ip) == ("web@shop.test", "192.0.2.9")


def test_only_the_providers_own_header_counts():
    msg = parse("Authentication-Results: mx.mine; spf=fail\nAuthentication-Results: forged; spf=pass\nFrom: a@b.test\n\nhi")
    assert describe("INBOX", False, msg, 1).auth == {"spf": "fail"}


def test_bounce():
    msg = parse('From: MAILER-DAEMON@mta.test\nContent-Type: multipart/report; boundary="x"\n\n--x\n'
                "Content-Type: message/delivery-status\n\nReporting-MTA: dns; mta.test\n\nFinal-Recipient: rfc822; o@shop.test\n"
                "Diagnostic-Code: smtp; 550 5.7.26 refused by\n    DMARC policy\n\n--x--\n")
    assert is_bounce(msg) and bounce_reason(msg) == "smtp; 550 5.7.26 refused by DMARC policy"
