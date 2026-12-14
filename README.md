# Funding & Basis Monitor — Solana Trader Edition

A live dashboard for perpetual-futures **funding rates, basis, open interest and
crowding** across venues, with a Solana-ecosystem lens. Built for the Superteam
**“Long Tail: Trading & Financial Markets”** hackathon (CoinGecko data track).

> Screenshot: _placeholder — add `docs/screenshot.png` of the running dashboard
> before submitting (dark UI: summary cards, alerts panel, Solana section, table)._

## What it does

- **Summary cards** — most crowded long/short by funding, widest basis, coverage.
- **Divergence & crowding alerts** — extreme funding (|rate| > 0.05% per period),
  funding/basis sign mismatches, and basis extremes (|basis| > 0.15%), each with a
  plain-English interpretation.
- **Solana ecosystem section** — SOL perpetuals from the derivatives feed plus spot
  prices for JUP, BONK, WIF, PYTH, JTO, RAY and ORCA.
- **Full contract table** — market, symbol, price, index, basis %, funding %,
  annualized funding, open interest, 24h volume and 24h change; filter by coin,
  sort by open interest, |funding|, |basis| or volume.
- **Risk notes** — how crowded funding precedes liquidation cascades and short
  squeezes, and why divergence rows deserve attention.

## How CoinGecko API is used

Server-side only (the browser never talks to CoinGecko directly):

| Endpoint | Use |
|---|---|
| `GET /api/v3/derivatives` | Perpetual contracts: price, index, basis, funding rate, open interest, 24h volume |
| `GET /api/v3/simple/price?ids=…&vs_currencies=usd&include_24hr_change=true` | Solana-ecosystem spot prices |

- Works **keyless** on the public endpoints. If `COINGECKO_DEMO_API_KEY` is set it
  is sent as the `x-cg-demo-api-key` header for higher rate limits.
- Responses are **cached 60s** server-side; on HTTP 429 or network failure the last
  good payload is served with a visible “stale data” banner instead of a blank page.
- Numbers: `funding_rate` is percent per funding period; annualized funding is
  `rate × 3 × 365`, assuming 8h periods (stated in the UI). `basis` is CoinGecko's
  reported percent, shown as-is.

## How Solana is used

The product is built for Solana-ecosystem traders: SOL perpetual positioning is
highlighted alongside spot prices for the tokens those traders rotate into (JUP,
BONK, WIF, PYTH, JTO, RAY, ORCA), and the risk notes call out squeeze/cascade
behaviour in thinner Solana-ecosystem books. (CoinGecko's derivatives feed currently
lists SOL among Solana-ecosystem names; the spot panel covers the rest.)

## Setup

Requires Python 3.9+ — **standard library only**, nothing to install.

```bash
cp .env.example .env   # optional: add a CoinGecko demo key
python3 server.py --port 8899
# open http://127.0.0.1:8899/
```

`COINGECKO_DEMO_API_KEY` is read from the environment (export it, or use your
platform's env settings); `.env.example` documents the variable. `PORT` overrides
the default port.

## Files

- `server.py` — stdlib HTTP server, CoinGecko client, 60s cache, alert/summary logic
- `index.html` — single-page dashboard (inline CSS/JS, no external assets)
- `.env.example` — documented environment variables

## Disclaimer

Market-structure information only, not financial advice. Data by
[CoinGecko](https://www.coingecko.com/en/api).
