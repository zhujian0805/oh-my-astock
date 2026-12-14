#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
npm run build
lab=(kubectl --context k3s-lab -n astock-preview)
kubectl --context k3s-lab create namespace astock-preview --dry-run=client -o yaml | "${lab[@]}" apply -f -
files=(--from-file=dist/strategy.html)
for asset in dist/assets/[Ss]trategy-* dist/assets/{index.es,purify.es}-*.js; do
  files+=(--from-file="$asset")
done
# Bundled libraries may contain control characters that an apply patch cannot encode as YAML text.
"${lab[@]}" create configmap strategy-report-site "${files[@]}" --dry-run=client -o json |
  python3 -c 'import base64, json, sys
doc = json.load(sys.stdin)
binary = doc.setdefault("binaryData", {})
for name, text in doc.pop("data", {}).items():
    binary[name] = base64.b64encode(text.encode()).decode()
json.dump(doc, sys.stdout)' |
  "${lab[@]}" apply --server-side -f -
"${lab[@]}" apply -f lab/strategy.yaml
"${lab[@]}" rollout restart deployment/strategy
"${lab[@]}" rollout status deployment/strategy --timeout=120s
"${lab[@]}" get svc strategy
