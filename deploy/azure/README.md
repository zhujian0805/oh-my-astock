# Stock API regional deployment

Use the personal Azure subscription containing `rg-oh-my-astock`. The existing
East Asia app owns the `origin-key` secret. The Bicep deployment copies its
current value to the other two apps. Redeploy them when rotating the key.

1. Run **Publish stock API** on `main` (also runs on API changes). Use the
   digest printed by `docker push`. The GHCR package must allow anonymous
   pulls. Publishing alone does not change the running revisions.
2. For initial setup only, create the Consumption environments with
   `az containerapp env create -g rg-oh-my-astock -n cae-oh-my-astock-SUFFIX -l LOCATION --logs-destination none --enable-workload-profiles`
   for `sea` / `southeastasia` and `jpe` / `japaneast`.
3. From the repository root, deploy the same immutable image to each region:

   ```sh
   image=ghcr.io/zhujian0805/oh-my-astock-api@sha256:REPLACE_WITH_DIGEST
   az deployment group create -g rg-oh-my-astock -f deploy/azure/regions.bicep -p image="$image" --query properties.outputs.hosts.value
   az containerapp update -g rg-oh-my-astock -n oh-my-astock-api --image "$image" --query properties.latestRevisionName
   ```

4. Verify the latest revisions are ready. If environments were recreated,
   update the hostnames in `smoke.py` and `frontend/cloudflare/wrangler.toml`
   and the primary `ASTOCK_AZURE_ORIGIN` on Cloudflare. Run
   `python3 deploy/azure/smoke.py` with Azure CLI access to the primary secret.
   This wakes all three apps; avoid scheduling it as a recurring probe.
5. Run **Deploy stock Worker** on `main` for routing or frontend changes.
   Each Worker isolate starts at a random region and rotates authenticated GETs
   across Hong Kong, Singapore and Tokyo. An HTTP 429 pauses that provider in
   the affected region for Retry-After (default 60 seconds). Each API replica
   also tracks cooldowns by upstream host. State is in memory, not global.
   Network errors and 502/503/504 also allow fallback. Requests visit each
   region at most once within a shared 27-second response-header budget.
   If all origins are throttled, the client gets 429 with the earliest retry.
   The Worker retains the existing site authentication and origin secrets.

For rollback, redeploy the previous working GHCR digest. Each app scales from
zero to one replica. A cold request can take longer than a warm one.
