"""The DNS records that decide where mail goes and whether it is believed."""
import dns.exception
import dns.resolver


def lookup(owner_domain, sending_domain):
    """Returns the evidence fields mx, spf, dmarc and dns_error."""
    resolver = dns.resolver.Resolver()
    resolver.lifetime = 8

    def query(name, kind):
        try:
            return list(resolver.resolve(name, kind))
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            return []

    def text(name, start):
        for record in query(name, "TXT"):
            value = b"".join(record.strings).decode(errors="replace")
            if value.lower().startswith(start):
                return value
        return ""

    try:
        hosts = [str(r.exchange).rstrip(".") for r in sorted(query(owner_domain, "MX"), key=lambda r: r.preference)]
        return {
            "mx": [{"host": h, "resolves": bool(h and (query(h, "A") or query(h, "AAAA")))} for h in hosts],
            "spf": text(sending_domain, "v=spf1"),
            "dmarc": text(f"_dmarc.{sending_domain}", "v=dmarc1"),
        }
    except dns.exception.DNSException as error:  # our own DNS trouble must not look like the site's
        return {"dns_error": f"{type(error).__name__}: {error}"}
