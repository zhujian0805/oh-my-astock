# Strategy preview

The environment owns the namespace, Service, login Secret and routes. Run `frontend/lab/deploy-strategy.sh --bundle-only` to build and upload `astock-bundle` and `astock-dashboard`, then change `bundleRevision` in GitOps values to restart the pods. Use a unique revision for each bundle. The ConfigMaps are mutable; restore the previous bundle when rolling back.

For manual deployments only, omit `--bundle-only` and set `STRATEGY_VALUES` to the absolute Helm values path. Requires Helm 3.
