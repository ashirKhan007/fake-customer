{{- define "fake-customer.labels" -}}
app.kubernetes.io/name: fake-customer
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}
