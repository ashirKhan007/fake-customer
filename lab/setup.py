"""Writes DNS zones, DKIM keys and mail accounts for the lab into lab/generated/.

Everything lives in 198.51.100.0/24 and *.test, both reserved for examples, so the
lab can never send mail to a real person.
"""
import re
import shutil
import subprocess
from pathlib import Path

from shops import SHOPS

HERE = Path(__file__).parent
OUT = HERE / "generated"
SITE, MTA, MX, NS = "198.51.100.10", "198.51.100.25", "198.51.100.30", "198.51.100.53"
PASSWORD = "lab-only"
SOA = "@ 1 IN SOA ns.lab.test. admin.lab.test. 1 60 60 60 1\n@ 1 IN NS ns.lab.test.\n"


def zone(name, body):
    (OUT / "zones" / f"db.{name}").write_text(f"$ORIGIN {name}.\n$TTL 1\n{SOA}{body}")


def dkim_key(domain):
    keys = OUT / "dkim"
    private = keys / f"{domain}.private"
    subprocess.run(["openssl", "genrsa", "-out", private, "2048"], check=True, capture_output=True)
    pem = subprocess.run(["openssl", "rsa", "-in", private, "-pubout"], check=True, capture_output=True, text=True).stdout
    private.chmod(0o644)
    public = "".join(re.sub("-----.*?-----", "", pem).split())
    chunks = " ".join(f'"{public[i:i + 200]}"' for i in range(0, len(public), 200))
    (keys / f"{domain}.txt").write_text(f'mail._domainkey.{domain}. IN TXT ( "v=DKIM1; k=rsa; p=" {chunks} )\n')
    return chunks


def shop_zone(shop):
    domain = f"{shop}.test"
    chunks = dkim_key(domain) if shop not in ("noauth", "wrongspf") else None
    body = f"@ IN A {SITE}\nwww IN A {SITE}\n"
    if shop == "oldmx":
        body += "@ IN MX 10 mail.closed-hosting.test.\n"
    elif shop != "nomx":
        body += "@ IN MX 10 mx.mailhost.test.\n"
    if shop == "wrongspf":  # still names the previous mail server
        body += '@ IN TXT "v=spf1 ip4:192.0.2.7 -all"\n_dmarc IN TXT "v=DMARC1; p=quarantine"\n'
    elif shop == "baddkim":  # the key in DNS is not the one that signs
        other = dkim_key("unused-key.test")
        body += f'mail._domainkey IN TXT ( "v=DKIM1; k=rsa; p=" {other} )\n_dmarc IN TXT "v=DMARC1; p=reject"\n'
    elif shop != "noauth":
        body += f'@ IN TXT "v=spf1 ip4:{MTA} -all"\n_dmarc IN TXT "v=DMARC1; p=quarantine"\n'
        body += f'mail._domainkey IN TXT ( "v=DKIM1; k=rsa; p=" {chunks} )\n'
    zone(domain, body)


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    for name in ("zones", "dkim", "mailbox", "log"):
        (OUT / name).mkdir(parents=True)

    for shop in SHOPS:
        shop_zone(shop)
    zone("lab.test", f"ns IN A {NS}\n")
    zone("closed-hosting.test", "")  # the old host's name no longer resolves
    zone("webhost.test", f"mta IN A {MTA}\n@ IN TXT \"v=spf1 ip4:{MTA} -all\"\nmta IN TXT \"v=spf1 ip4:{MTA} -all\"\n")
    zone("mailhost.test", f"mx IN A {MX}\n")
    zone("old-agency.test", "@ IN MX 10 mx.mailhost.test.\n")
    zone("customer.test", f'@ IN MX 10 mx.mailhost.test.\n@ IN TXT "v=spf1 ip4:{MX} -all"\n_dmarc IN TXT "v=DMARC1; p=reject"\n')
    zone("100.51.198.in-addr.arpa", "25 IN PTR mta.webhost.test.\n30 IN PTR mx.mailhost.test.\n")
    (OUT / "Corefile").write_text(
        "test 100.51.198.in-addr.arpa {\n  auto {\n    directory /lab/zones\n    reload 5s\n  }\n}\n"
        ". {\n  template ANY ANY {\n    rcode NXDOMAIN\n  }\n}\n"
    )

    hashed = subprocess.run(["openssl", "passwd", "-6", PASSWORD], check=True, capture_output=True, text=True).stdout.strip()
    people = [f"owner@{s}.test" for s in SHOPS] + ["visitor@customer.test", "info@old-agency.test"]
    box = OUT / "mailbox"
    (box / "postfix-accounts.cf").write_text("".join(f"{p}|{{SHA512-CRYPT}}{hashed}\n" for p in people))
    (box / "dovecot-quotas.cf").write_text("owner@fullbox.test:10k\n")
    shutil.copytree(HERE / "mailbox" / "rspamd", box / "rspamd")

    (OUT / "mta-logins").write_text(",".join(f"web@{s}.test:{PASSWORD}" for s in SHOPS))


if __name__ == "__main__":
    main()
