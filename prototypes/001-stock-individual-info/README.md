# Individual stock and market quotes prototype

The prototype is preserved as the original Git tree at `52608d0f09c3f2504f125d7cb17ec58a4fc10468` (13 commits after `7d5278fc2e9f36c848385bca7dcc2caf65720e44`). Its history is merged into `main`, but the prototype does not replace the active frontend, API or deployment. No remote feature branch is needed to recover it.

From a full clone, open it in an independent checkout outside the repository:

```sh
git worktree add --detach ../astock-prototype 52608d0f09c3f2504f125d7cb17ec58a4fc10468
```

Start with `specs/001-stock-individual-info/`, `frontend/src/pages/IndividualStockPage.tsx`, `frontend/src/pages/MarketQuotesPage.tsx`, and `backend/src/services/market_quotes_service.py` in that checkout. The prototype includes five-level bid/ask data, multi-stock selection and automatic refresh. It expects different ports and `/api/v1` endpoints and contains duplicate backend scaffolding. Port selected features separately rather than copying the old application over the live one.

To inspect only the prototype changes:

```sh
git diff --stat 7d5278fc2e9f36c848385bca7dcc2caf65720e44 52608d0f09c3f2504f125d7cb17ec58a4fc10468
```

If you edit the prototype, create a branch in its checkout before committing. Remove the checkout when clean with `git worktree remove ../astock-prototype` from the main clone.
