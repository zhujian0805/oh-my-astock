# Strategy preview

Choose `auth.mode: sso` with `gatewayUser` and `logoutURL` behind the authenticated lab Gateway, `static` for the local `strategy-login` password, or explicitly `none` for a public read-only preview on a separate host. Clear `gatewayUser` for the two standalone modes. With no mode set the chart retains the previous defaults: SSO when `gatewayUser` is provided and a local password otherwise. Only static mode mounts `strategy-login`. Refresh the dashboard ConfigMap from this revision before deploying a new mode.

For Gateway SSO, first enforce authentication on all paths and overwrite `Remote-User` with the verified username at Traefik. Use a cluster enforcing NetworkPolicy. Update the dashboard ConfigMap before setting `gatewayUser` and `logoutURL`. Install the gateway-only policy before rolling out nginx. For rollback restore local authentication before removing the gateway filter. Empty `gatewayUser` retains local login.

The environment owns the namespace, Service, login Secret and routes. Run `frontend/lab/deploy-strategy.sh --bundle-only` to build and upload `astock-bundle` and `astock-dashboard`, then change `bundleRevision` in GitOps values to restart the pods. Use a unique revision for each bundle. The ConfigMaps are mutable; restore the previous bundle when rolling back.

For manual deployments only, omit `--bundle-only` and set `STRATEGY_VALUES` to the absolute Helm values path. Requires Helm 3.
