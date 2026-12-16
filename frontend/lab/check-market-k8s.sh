#!/usr/bin/env bash
# Run the production Python sources in a disposable job without Azure access.
set -euo pipefail
cd "$(dirname "$0")"
k=(kubectl --context k3s-lab -n astock-preview)
name="market-check-$(date +%s)-$$"
files=()
for file in azure_api.py market.py rotation.py refresh_market.py snapshots.py universe.py test_*.py; do
  files+=(--from-file="$file")
done
"${k[@]}" create configmap "$name" "${files[@]}"
trap '"${k[@]}" delete job,configmap "$name" --ignore-not-found --wait=false' EXIT
"${k[@]}" create -f - <<EOF
apiVersion: batch/v1
kind: Job
metadata: {name: $name}
spec:
  backoffLimit: 0
  activeDeadlineSeconds: 300
  ttlSecondsAfterFinished: 600
  template:
    spec:
      automountServiceAccountToken: false
      restartPolicy: Never
      nodeSelector: {kubernetes.io/hostname: lab-control}
      securityContext: {runAsNonRoot: true, runAsUser: 65534, runAsGroup: 65534}
      containers:
      - name: contracts
        image: public.ecr.aws/docker/library/python:3.13-slim-bookworm
        workingDir: /app
        resources: {limits: {memory: 1Gi, cpu: '1'}}
        env:
        - {name: PYTHONPATH, value: /tmp/packages}
        - {name: HOME, value: /tmp}
        command: [sh, -ec]
        args:
        - |
          cat /etc/ssl/certs/ca-certificates.crt /app/ca.pem > /tmp/ca.pem
          pip install --index-url https://pypi.tuna.tsinghua.edu.cn/simple --cert /tmp/ca.pem --disable-pip-version-check --no-cache-dir --target /tmp/packages --only-binary=:all: duckdb==1.5.2
          python -B -m unittest discover -v
        volumeMounts: [{name: code, mountPath: /app, readOnly: true}]
      volumes:
      - name: code
        projected:
          sources:
          - configMap: {name: $name}
          - configMap:
              name: astock-dashboard
              items: [{key: ca.pem, path: ca.pem}]
EOF
"${k[@]}" logs -f "job/$name" --pod-running-timeout=60s 2>&1 | uniq
"${k[@]}" wait "job/$name" --for=condition=complete --timeout=30s
