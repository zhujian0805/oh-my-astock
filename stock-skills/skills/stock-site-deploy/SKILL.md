---
name: stock-site-deploy
description: Update, test, build and deploy the A-share value-screen website at stock.jz.sh.cn, optionally committing and pushing the requested changes. Use when asked to update or deploy the stock website, refresh its live data, or ship a stock-site change.
---

# Stock website workflow

The website is a static Cloudflare Pages project named `stock` serving `https://stock.jz.sh.cn/`. Its source is `skills/a-share-value-screen/page.tpl.html`; `skills/a-share-value-screen/build_page.py` fetches East Money quotes and builds `index.html`. The displayed quotes are a snapshot. Stock links point to Baidu 股市通.

The `/potential-stocks/` subpage compares the entire Shanghai, Shenzhen and Beijing A-share market with 大有能源. To refresh its saved snapshot after the close, run `python skills/a-share-value-screen/potential_stocks.py skills/a-share-value-screen` before building. A normal homepage build includes the saved subpage without refetching its data. Deploy the complete site directory, never just the subpage.

The `/value-growth/` subpage is a dated fundamental-research snapshot. Its ranking tables, scoring methodology, reporting periods and sources are in `skills/a-share-value-screen/value-growth/index.html`; a homepage build includes this saved page as well.

## Safety and scope

- Ask for approval before writes. Do not commit, push or deploy unless the user has authorized the respective operation.
- Inspect `git status -sb`, remotes and the current branch; preserve unrelated staged, unstaged and untracked work. Stage only explicitly intended files. Never reset or discard someone else's work.
- Respect the repository's commit identity instructions. Never add a co-author footer. Check remote synchronization before pushing and do not force-push.
- Only modify site behavior requested by the user. If the task is a data refresh, do not create an unnecessary code commit.

## Test, build and deploy

1. Make the approved changes and run `node --test tests/test_value_page.js` and `git diff --check`, plus other relevant tests.
2. Create a fresh output directory under `/tmp/opencode` (or an appropriate temporary location) with `mktemp -d`; do not overwrite existing output. Run `python skills/a-share-value-screen/build_page.py OUT_DIR`. The live quote fetch can take several minutes; allow at least 10 minutes. The builder uses the system CA bundle for TLS and emits a Beijing-time snapshot timestamp. Stop on failure or incomplete output.
3. If committing and pushing are authorized, inspect the staged diff, commit only intended files, and push the current branch to the intended remote. If the remote has changed, do not overwrite it; resolve safely or ask the user.
4. If deployment is authorized, use `npx --no-install wrangler pages deploy OUT_DIR --project-name stock --branch main` after a successful build. If the environment disables Node TLS verification, unset `NODE_TLS_REJECT_UNAUTHORIZED` and set `NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt` instead; never disable certificate verification. Check the Cloudflare account and project if uncertain. Unrelated dirty files do not belong in the site build or commit.
5. Fetch `https://stock.jz.sh.cn/` and verify the updated page and snapshot; if direct access fails, report that verification limitation rather than claiming success. Report the deployed URL, test results and commit/push status.
