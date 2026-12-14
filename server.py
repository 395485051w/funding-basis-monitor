#!/usr/bin/env python3
"""Funding & Basis Monitor — CoinGecko derivatives dashboard.

Python standard library only. Serves index.html and a JSON API at /api/data
backed by CoinGecko's keyless public API (optional demo key via env).

    python3 server.py [--port 8899]

Environment:
    COINGECKO_DEMO_API_KEY   optional CoinGecko demo key (sent as
                             x-cg-demo-api-key); without it the keyless
                             public endpoints are used.
    PORT                     listen port (default 8899)
"""

import argparse
import json
import os
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
API_BASE = "https://api.coingecko.com/api/v3"
CACHE_TTL = 60  # seconds
SOLANA_SPOT_IDS = [
    "solana", "jupiter-exchange-solana", "bonk", "dogwifcoin",
    "pyth-network", "jito-governance-token", "raydium", "orca",
]
SOLANA_TICKERS = {"SOL", "JUP", "BONK", "WIF", "PYTH", "JTO", "RAY", "ORCA"}

_cache = {"ts": 0.0, "payload": None, "stale": False, "error": None}
_lock = threading.Lock()


def cg_get(path):
    """GET a CoinGecko endpoint, honouring the optional demo key."""
    req = urllib.request.Request(
        API_BASE + path,
        headers={"accept": "application/json", "user-agent": "funding-basis-monitor/1.0"},
    )
    key = os.environ.get("COINGECKO_DEMO_API_KEY", "").strip()
    if key:
        req.add_header("x-cg-demo-api-key", key)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def build_payload():
    derivs = cg_get("/derivatives")
    spot = {}
    try:
        spot = cg_get(
            "/simple/price?ids=" + ",".join(SOLANA_SPOT_IDS)
            + "&vs_currencies=usd&include_24hr_change=true"
        )
    except Exception:
        spot = {}

    contracts = []
    for d in derivs:
        if d.get("contract_type") != "perpetual":
            continue
        funding = num(d.get("funding_rate"))  # percent per funding period
        basis = num(d.get("basis"))           # percent, as reported by CoinGecko
        contracts.append({
            "market": d.get("market"),
            "symbol": d.get("symbol"),
            "coin": (d.get("index_id") or "").upper(),
            "coin_id": d.get("coin_id"),
            "price": num(d.get("price")),
            "index": num(d.get("index")),
            "basis_pct": basis,
            "funding_pct": funding,
            # Assumption: 8h funding periods, 3 per day -> rate * 3 * 365.
            "funding_annualized_pct": funding * 3 * 365 if funding is not None else None,
            "open_interest_usd": num(d.get("open_interest")),
            "volume_24h_usd": num(d.get("volume_24h")),
            "change_24h_pct": num(d.get("price_percentage_change_24h")),
            "solana_ecosystem": (d.get("index_id") or "").upper() in SOLANA_TICKERS,
        })
    contracts.sort(key=lambda c: -(c["open_interest_usd"] or 0))

    alerts = []
    for c in contracts:
        f, b = c["funding_pct"], c["basis_pct"]
        if f is None or b is None:
            continue
        if f > 0.05:
            alerts.append({**c, "kind": "extreme_long_funding",
                           "note": "Longs pay shorts heavily — crowded long positioning."})
        elif f < -0.05:
            alerts.append({**c, "kind": "extreme_short_funding",
                           "note": "Shorts pay longs heavily — crowded short positioning / squeeze risk."})
        if (f > 0) != (b > 0) and abs(f) > 0.005 and abs(b) > 0.02:
            alerts.append({**c, "kind": "funding_basis_divergence",
                           "note": "Funding and basis disagree in sign — positioning and spot premium tell different stories."})
        if abs(b) > 0.15:
            alerts.append({**c, "kind": "basis_extreme",
                           "note": "Perp trades far from index — dislocation or stale index; check before arbitraging."})
    alerts.sort(key=lambda a: -abs(a["funding_pct"] or 0))

    def pick(key, reverse=True):
        rows = [c for c in contracts if c[key] is not None]
        return max(rows, key=lambda c: c[key]) if reverse else min(rows, key=lambda c: c[key])

    summary = {
        "most_crowded_long": pick("funding_pct"),
        "most_crowded_short": pick("funding_pct", reverse=False),
        "widest_basis": pick("basis_pct"),
        "narrowest_basis": pick("basis_pct", reverse=False),
        "contract_count": len(contracts),
        "coins": sorted({c["coin"] for c in contracts if c["coin"]}),
    }
    return {
        "contracts": contracts,
        "alerts": alerts[:30],
        "summary": summary,
        "solana_spot": spot,
        "fetched_at": int(time.time()),
        "assumptions": "Funding is percent per period; annualized = rate x 3 x 365 (8h periods). Basis is CoinGecko's reported percent.",
    }


def get_payload():
    now = time.time()
    with _lock:
        if _cache["payload"] and now - _cache["ts"] < CACHE_TTL:
            return _cache["payload"], _cache["stale"], _cache["error"]
        try:
            payload = build_payload()
            _cache.update(ts=now, payload=payload, stale=False, error=None)
            return payload, False, None
        except urllib.error.HTTPError as e:
            err = f"CoinGecko HTTP {e.code}" + (" (rate limited)" if e.code == 429 else "")
        except Exception as e:  # network, JSON, etc.
            err = f"CoinGecko fetch failed: {e}"
        if _cache["payload"]:  # serve stale rather than blank
            _cache.update(stale=True, error=err)
            return _cache["payload"], True, err
        return None, True, err


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = (HERE / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/data":
            payload, stale, err = get_payload()
            if payload is None:
                self.send_json({"error": err, "stale": True}, code=502)
            else:
                self.send_json({**payload, "stale": stale, "error": err})
        elif self.path == "/health":
            self.send_json({"ok": True})
        else:
            self.send_json({"error": "not found"}, code=404)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8899")))
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Funding & Basis Monitor at http://127.0.0.1:{args.port}/")
    server.serve_forever()


if __name__ == "__main__":
    main()
