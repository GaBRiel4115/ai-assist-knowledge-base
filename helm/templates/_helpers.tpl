{{- define "app.labels" -}}
app: {{ .Values.app }}
owner: {{ .Values.owner | quote }}
environment: {{ .Values.environment }}
cost-center: {{ .Values.costCenter | quote }}
{{- end -}}

{{- define "app.image" -}}
{{- $tag := required "image.tag é obrigatório (SHA do commit)" .Values.image.tag -}}
{{- if eq $tag "latest" -}}
{{- fail "A tag latest é proibida (ARC-004)" -}}
{{- end -}}
{{ .Values.image.repository }}:{{ $tag }}
{{- end -}}
