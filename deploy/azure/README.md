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
    collector=ghcr.io/zhujian0805/oh-my-astock-api@sha256:REPLACE_WITH_COLLECTOR_DIGEST
    az deployment group create -g rg-oh-my-astock -f deploy/azure/rotation.bicep -p image="$image" collectorImage="$collector" --query properties.provisioningState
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

## Rotation data

`GET /api/market/rotation` reads `rotation/sw1.json` from the private Standard
LRS account `stohmyastockd4de` in East Asia. All APIs use `id-oh-my-astock`
(Storage Blob Data Reader). Only the job uses `id-stock-rotation-writer`
(Storage Blob Data Contributor). Both assignments are scoped to `rotation`.
The East Asia API needs `ROTATION_CLIENT_ID` and `ROTATION_BLOB_URL` matching
the reader settings in `regions.bicep`. Shared key and anonymous access are off.

Run `az containerapp job start -g rg-oh-my-astock -n stock-rotation-refresh`
for a manual refresh. The first run loads 500 trading days. Weekday runs at
08:15 and 18:15 Beijing time merge the latest 20 days, preserving older history.
Each trading date maps to `[dailyChangeRatio, netYuan]` pairs in `codes` order.
If providers disagree on dates, the job fails rather than replacing the last
complete snapshot. Check `az containerapp job execution list` for failures.

## Market data

The publish workflow pushes two digests: the default API/rotation image and
`collector-<sha>` with DuckDB. Supply the latter as `collectorImage` to create
or update `stock-market-refresh`. It runs weekdays at 18:30 Beijing time.
Seed it with `az containerapp job start -g rg-oh-my-astock -n stock-market-refresh`.
The collector and readers reuse the rotation identities and private container.
Files live under `rotation/market/`, separate from `sw1.json`.

`marketCodes` is a comma-separated watchlist of up to 50 six-digit Shanghai or
Shenzhen stocks (default `600000,600519,000001,300750`). Use stocks with at least
250 sessions in the past 730 days. Each run refreshes adjusted histories in full.
Only complete watchlists publish `archive/YYYY-MM-DD.parquet` and the latest
`GET /api/market/daily-summary` (20-session returns as ratios). Individual valid
snapshots can update even when another dataset fails. The archive grows by one
file per session. The catalog and exchange reports are independent of the list.

Quotes and history try Tencent, then East Money adjusted bars (with optional Sina
ticks for quotes), then dated snapshots. Snapshot replies include `source` and
`as_of`; quotes from storage have no live tick. Catalog reads prefer today's
snapshot. SSE/SZSE reports prefer the live website. `GET /api/market/bse-stocks`
uses East Money's catalog; `GET /api/market/announcements/600000` uses CNINFO's
public website search. Neither is a licensed exchange feed.

Run `bash frontend/lab/check-market-k8s.sh` for isolated cluster contracts.

## Full A-share archive

`stock-universe-refresh` runs at 20:00 Beijing time on weekdays with the same
collector image and Blob identity. Start or resume it manually with
`az containerapp job start -g rg-oh-my-astock -n stock-universe-refresh`.
Allow the current execution to finish before starting another. The job reads the
active SH/SZ/BJ listings, processes 100 stable code-suffix batches with four
provider workers, and checkpoints each changed batch. The first run requests
730 calendar days; later runs overlap the last stored bar by seven calendar
days. Missing overlap or changed adjusted prices trigger a fresh window for that
stock. Already-current stocks are skipped. A failed stock retains its old bars.

The existing private `rotation/market/universe/` prefix stores:

- `history/NN.parquet` — rolling adjusted history, one file per code suffix.
- `batches/NN.json.gz` — resumable checkpoints and API read cache.
- `sessions/YYYY-MM-DD.parquet` — one actual traded candle per current stock,
  on that session's adjustment basis, starting at initial ingestion.
- `summary.json` and `status.json` — latest published coverage and run progress.

`GET /api/market/universe-status` reports batches, current/stale/missing counts,
failure examples and backfill/rebuild/incremental/cache counts. If fewer than
98% of listings have the target session, the previous summary is retained.
`GET /api/market/universe-summary` includes per-stock dates, closing prices and
20-session returns (null without sufficient history), plus missing codes. Use
`?offset=0&limit=500` for paginated responses (maximum 1,000 rows per page),
or request gzip for the full summary. `pagination.total` counts available rows.
`GET /api/market/archive/920001` returns ascending `[date,open,close,high,low,volume_in_lots]`
rows. The four-stock watchlist summary is independent. Checkpoint reads and
summary/status reads are cached for up to a minute in each API replica.
