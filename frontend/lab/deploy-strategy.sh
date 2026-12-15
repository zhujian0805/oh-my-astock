#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ${1:-} != --bundle-only ]]; then
  command -v helm >/dev/null
fi
VITE_LAB=true VITE_API_TIMEOUT=30000 npm run build
lab=(kubectl --context k3s-lab -n astock-preview)
# The lab gateway manages HTTPS, the namespace and the ClusterIP Service.
"${lab[@]}" get svc strategy >/dev/null
if [[ ${1:-} != --bundle-only ]]; then
  rendered=$(helm template strategy ../deploy/helm/oh-my-astock -n astock-preview \
    -f "${STRATEGY_VALUES:-../../k8s-lab/apps/oh-my-astock/values.yaml}")
  if [[ $rendered == *'secretName: strategy-login'* ]]; then
    "${lab[@]}" get secret strategy-login -o name >/dev/null
  fi
fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
if [[ -n ${LAB_CA_FILE:-} ]]; then
  cp "$LAB_CA_FILE" "$work/ca.pem"
else
  security find-certificate -c 'Activision Blizzard King Root CA' -p /Library/Keychains/System.keychain > "$work/ca.pem"
fi
python3 -m zipfile -c "$work/site.zip" dist/index.html dist/assets lab/login.html
"${lab[@]}" create configmap astock-bundle --from-file="$work/site.zip" --dry-run=client -o json |
  "${lab[@]}" apply --server-side -f -
"${lab[@]}" create configmap astock-dashboard --from-file=lab/dashboard.py --from-file=lab/market.py --from-file="$work/ca.pem" --dry-run=client -o json |
  "${lab[@]}" apply --server-side -f -
if [[ ${1:-} == --bundle-only ]]; then
  echo 'Update bundleRevision in the deployment repository to roll out the bundle.'
  exit 0
fi
printf '%s\n' "$rendered" | "${lab[@]}" apply -f -
"${lab[@]}" rollout restart deployment/strategy
"${lab[@]}" rollout status deployment/strategy --timeout=120s
"${lab[@]}" get httproute strategy
