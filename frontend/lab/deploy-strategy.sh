#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
npm run build
lab=(kubectl --context k3s-lab -n astock-preview)
kubectl --context k3s-lab create namespace astock-preview --dry-run=client -o yaml | "${lab[@]}" apply -f -
files=(--from-file=dist/strategy.html)
for asset in dist/assets/[Ss]trategy-*; do
  files+=(--from-file="$asset")
done
"${lab[@]}" create configmap strategy-site "${files[@]}" --dry-run=client -o yaml | "${lab[@]}" apply -f -
"${lab[@]}" apply -f lab/strategy.yaml
"${lab[@]}" rollout restart deployment/strategy
"${lab[@]}" rollout status deployment/strategy --timeout=120s
"${lab[@]}" get svc strategy
