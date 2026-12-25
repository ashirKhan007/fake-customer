{{- /* files/rules.yaml, plus one rule per site for "never reported at all". */ -}}
{{- define "fake-customer.rules" -}}
{{ .Files.Get "files/rules.yaml" | replace "STALE_HOURS" (toString .Values.alerts.staleHours) }}
{{- range $name, $_ := .Values.sites }}
      - alert: ContactFormCheckStopped
        expr: absent(fake_customer_last_run_timestamp_seconds{site="{{ $name }}"})
        for: {{ $.Values.alerts.staleHours }}h
        labels: {severity: warning}
        annotations:
          summary: "{{ $name }}: the check has never reported"
          description: "Look at its CronJob and the last Job's log, and at the Pushgateway."
{{- end }}
{{- end }}
