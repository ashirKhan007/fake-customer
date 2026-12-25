# Fake customer

**The contact form says "Thank you". Did the email reach anyone?**

Uptime monitoring only knows that the page opens. When the form's email gets lost, everything stays green and the
owner never hears from those customers. This tool acts as a customer: it opens the page in a real browser, sends the
form, looks for the message in the owner's inbox and spam folder, and if it is not there, says why.

```
PROBLEM (sending): The mail does not prove that it comes from your domain.
Why we say so:
  - found in the folder Junk after 0 s
  - provider's own check: SPF fail, DKIM none, DMARC fail
What to do:
  Change the SPF record of wrongspf.test to: "v=spf1 ip4:198.51.100.25 ip4:192.0.2.7 -all"
```

That is real output from the lab in this repository.

## How often is it right?

The lab has 18 small shops, 17 of them broken in a different way, with real mail servers and real SPF, DKIM and DMARC
checks. Each shop was checked with three kinds of form (normal, JavaScript, inside an iframe): 54 checks. Every result was
judged three times, with less evidence each time:

| What the checker may read | Exact cause | Right cause in a short list | Causes on that list | Wrong |
|---|---|---|---|---|
| The owner's inbox only | 30 of 54 | 24 | 7 | 0 |
| + the fake customer's own mailbox | 33 of 54 | 21 | 2 to 4 | 0 |
| + the web host's mail log | 54 of 54 | 0 | - | 0 |

**Read this table with care.** The faults and the rules were written together, so it shows that the rules work on the
faults we know, not how the tool does on websites it has never seen. It has not been run on a real business's site yet.
The first full version also got one shop wrong and gave harmful SPF advice for another; both were fixed, and the
drills now check the advice as well as the cause.

Some causes look the same from outside. A form that never sends and a mail server with a wrong password both leave an empty
inbox. In that case the tool lists the possibilities and says what access would settle it. It does not guess.

## What it can name

| Where | Cause |
|---|---|
| Website | page down, no form, dead button, server error, mail never sent, wrong recipient |
| Sending | mail login refused, sender refused, outgoing mail blocked, visitor's address used as sender, SPF/DKIM/DMARC failing, mail kept on the web server |
| Receiving | broken MX record, full or missing mailbox, spam folder, accepted but not in the mailbox |
| Not tested | captcha, a field it cannot fill in, unreadable mailbox, the checker's own network |

The list follows a public count of [150 solved contact form cases](https://dev.to/tusharbhendarkar/website-contact-form-not-sending-email-what-broke-in-150-real-cases-305).
Those cases are not a random sample, and their author sells form repairs, so we use them for which faults exist, not for how common each one is.

## Try it

Needs Docker, Python 3 and OpenSSL. Nothing leaves your computer: the lab has its own DNS and only uses reserved names and addresses.

```bash
docker build -t fake-customer .
./lab/up.sh        # start the shops and mail servers
./lab/drill.sh     # all 54 checks, takes a few minutes

# one shop, with the normal command
docker run --rm --init --network fake-customer-lab_lab --dns 198.51.100.53 \
  -e LAB_PASSWORD=lab-only -v "$PWD/lab:/lab:ro" fake-customer /lab/demo.yml
```

## Check your own site

Only check a site that is yours, or whose owner has agreed. Copy `settings.example.yml` to `settings.yml`, fill it in, then:

```bash
docker run --rm --init -e OWNER_PASSWORD -v "$PWD/settings.yml:/settings.yml:ro" fake-customer /settings.yml
```

The exit code is 0 when the mail arrived, 1 when it did not and 2 when the check could not be done, so any scheduler or CI can run it.
`--json` prints all the evidence.

## Run it every day on Kubernetes

![Grafana dashboard: one shop's mail arrives, two are lost, one could not be tested, each with the cause and what to do](docs/dashboard.png)

The Helm chart in `deploy/chart` makes one CronJob per site. Each run sends its finding to a Prometheus Pushgateway, and three alerts watch it:

| Alert | Meaning |
|---|---|
| ContactFormMailLost | The form's mail does not reach the inbox. The alert carries the cause and the fix. |
| ContactFormNotTested | The check could not be done, for example because of a captcha. |
| ContactFormCheckStopped | The checker itself has been silent for 26 hours. Silence is never read as "all good". |

```bash
kubectl create secret generic shop-mailboxes --from-literal=OWNER_PASSWORD=...
helm install fake-customer deploy/chart -f my-values.yaml     # see deploy/chart/values.yaml
```

Send these alerts somewhere other than the mailbox being checked, or you will not hear that it is broken.

CI proves the whole loop in a fresh cluster: four shops are checked, the right alerts fire, the SPF record is changed to what the alert
advises, the shop is checked again, and its alert goes away. To repeat it after `./lab/up.sh`: `./lab/k8s/up.sh && ./lab/k8s/test.sh`
(needs kind, kubectl, Helm and jq).

## Why it is built this way

- **Evidence first, conclusion second.** One part collects what happened, another turns it into a cause. The rules can be
  tested in a fraction of a second without a browser or a mail server.
- **No AI inside the tool.** The causes are a known list and the evidence is exact, so plain rules are free to run,
  repeatable, and can show their reasons. AI helped to write the code, where a person can review it.
- **Extra questions only when needed.** DNS is read only when mail is missing or in spam, and the plain test mail is only
  sent when the form's mail is missing.
- **A person makes the change.** The tool suggests the DNS record or setting. It never changes a site, DNS or a mailbox.
- **It suspects itself first.** If it reaches neither the site nor the mailbox, it reports its own network, not a broken site.
  The first cluster test showed why: it had no route to the shops and blamed all four of them.
- **It costs little.** One short job a day per site: seconds when the mail arrives, a few minutes when it is missing. Nothing keeps running in between.
- **It stops where it should.** It does not try to get past a captcha, and it never marks mail as read.

## Limits

- The log reader understands Postfix. If the site sends through a service such as SendGrid, its mail is not in that log, so leave `mail_log` out.
- With two faults at once it names the first one it can prove. Fix that one and run it again.
- Each check puts one clearly marked test message in the owner's inbox.
- The mailbox in the lab copies some of Gmail's published rules. Real providers decide with more signals than that.

## Similar tools

Checking forms is not a new idea. [CheckView](https://wordpress.org/plugins/checkview/), [FormStatus](https://wordpress.org/plugins/formstatus/) and
[SubmitCanary](https://wordpress.org/plugins/submitcanary-companion/) test WordPress forms and their emails, and
[Does My Email Work](https://wordpress.org/plugins/does-my-email-work/) grades a WordPress site's email setup. This project joins the two halves: from the button to
the inbox on any kind of site, with the cause at the end and a lab that measures it.

## Built with

Playwright, dnspython, Postfix, Dovecot, Rspamd, OpenDKIM and CoreDNS, using the [docker-mailserver](https://github.com/docker-mailserver/docker-mailserver)
and [boky/postfix](https://github.com/bokysan/docker-postfix) images. AI-assisted development.
