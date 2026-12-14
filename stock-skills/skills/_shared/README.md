# skills/_shared

Shared code used by several skills (not a skill itself — no `SKILL.md`).

- `lib/` — fetchers, cache, models, formatters (used by price, history, ticker, consecutive, dividend skills)
- `core/`, `strategy/` — evaluation engine and technical strategies (used by multi-strategy-evaluate)
- `config.yaml` — default evaluation config
- `requirements.txt` — Python dependencies (`pip install -r skills/_shared/requirements.txt`)

Each script adds this folder to `sys.path` at startup, so keep `skills/` intact when copying skills elsewhere.
