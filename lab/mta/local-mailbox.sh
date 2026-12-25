#!/bin/sh
# keptlocal.test: this server believes the domain's mailboxes live here, so it
# files the owner's mail on its own disk and never sends it to the real provider.
useradd -M owner 2>/dev/null || adduser -D -H owner 2>/dev/null || true
postconf -e 'mail_spool_directory=/var/mail/' 'local_recipient_maps='
mkdir -p /var/mail && chmod 1777 /var/mail
