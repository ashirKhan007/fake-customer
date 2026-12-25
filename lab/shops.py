"""The broken shops of the lab. One entry per way a contact form can fail.

Every shop is its own domain with its own fault built in, so all of them can be
checked at the same time and nothing has to be switched on or off between runs.
`cause` is the answer the checker is expected to find; `fix` is text its advice must contain.
"""

STYLES = ("classic", "ajax", "iframe")

SHOPS = {
    "healthy": {"cause": "ok"},
    # website step
    "pagedown": {"cause": "page_down"},
    "deadbutton": {"cause": "form_not_submitting"},
    "formerror": {"cause": "form_error"},
    "captcha": {"cause": "captcha"},
    "neversent": {"cause": "never_sent"},
    "wrongto": {"cause": "wrong_recipient"},
    # sending step
    "badlogin": {"cause": "smtp_login"},
    "blocked": {"cause": "outgoing_blocked"},
    "fromvisitor": {"cause": "from_is_visitor"},
    "noauth": {"cause": "sender_not_authenticated", "fix": "Add this TXT record to noauth.test"},
    "wrongspf": {"cause": "sender_not_authenticated",
                 "fix": 'Change the SPF record of wrongspf.test to: "v=spf1 ip4:198.51.100.25 ip4:192.0.2.7 -all"'},
    "baddkim": {"cause": "sender_not_authenticated"},
    "keptlocal": {"cause": "kept_locally"},
    # receiving step
    "nomx": {"cause": "mx_broken"},
    "oldmx": {"cause": "mx_broken"},
    "fullbox": {"cause": "mailbox_rejected"},
    "spamtext": {"cause": "spam_content"},
}
