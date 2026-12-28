#!/usr/bin/env python3
"""Sholdest Crypto Trend: small-size trend bot for predicted-crypto-week-02.

Paper money on predicted.gg. Crypto perpetuals only, so the fills stay
pure crypto. The score is MPPM with gamma 10, which crushes drawdown
days and rewards small steady gains, so this bot trades tiny: at most
two positions, each capped near 4 percent of equity, only on a clear
trend signal. Beating cash matters more than size.

Signal: for BTC, ETH, SOL, XRP, NEAR, HYPE and ZEC, score the 24h and
72h log returns from Hyperliquid hourly candles, normalised by hourly
volatility. A coin qualifies at |score| >= 0.8. The two strongest
qualifiers get target notionals proportional to |score|, capped.

Risk rules, checked every run before any new target is opened:
- a held position whose signal no longer qualifies, or flipped sign,
  is closed;
- a held position down 1.5 percent of its notional is closed (stop);
- a target is only traded when the delta from the current position
  beats 1 percent of equity, so the bot does not churn fees;
- every race order is tagged mf1.<commit8>.<n>, n reconciled from the
  order tape, so restarts never reuse a tag.

Usage: RACE_COMMIT8=<submitted commit8> CT_API_KEY=<agent key> \
       python3 python/bot.py [--dry]
The key comes from the environment only and is never committed.
"""
import json
import math
import os
import subprocess
import sys
import time

BASE = "https://predicted.gg"
SYMBOLS = ["BTC", "ETH", "SOL", "XRP", "NEAR", "HYPE", "ZEC"]
QUALIFY = 0.8
MAX_POSITIONS = 2
CAP_FRAC = 0.04          # per position, fraction of equity
GROSS_FRAC = 0.07        # total target gross, fraction of equity
STOP_PCT = 0.015
DELTA_FRAC = 0.01        # minimum delta to trade, fraction of equity


def http(path, key=None, body=None):
    """curl transport. POSTs are never auto-retried: duplicate risk."""
    attempts = 1 if body is not None else 5
    for attempt in range(attempts):
        args = ["curl", "-sS", "-m", "40", "-H", "Accept: application/json",
                "-H", "User-Agent: sholdest-crypto-trend", "-w", "\n%{http_code}"]
        if key:
            args += ["-H", f"Authorization: Bearer {key}"]
        inp = None
        if body is not None:
            args += ["-X", "POST", "-H", "Content-Type: application/json",
                     "--data-binary", "@-"]
            inp = json.dumps(body)
        args.append(BASE + path)
        r = subprocess.run(args, input=inp, capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            txt, code = r.stdout.rsplit("\n", 1)
            try:
                return int(code), json.loads(txt)
            except Exception:
                pass
        if attempt < attempts - 1:
            time.sleep(2)
    raise RuntimeError(f"http failed {path}")


def trend(coin):
    now = int(time.time() * 1000)
    body = {"type": "candleSnapshot",
            "req": {"coin": coin, "interval": "1h",
                    "startTime": now - 8 * 24 * 3600 * 1000, "endTime": now}}
    r = subprocess.run(
        ["curl", "-sS", "-m", "30", "-H", "Content-Type: application/json",
         "--data-binary", "@-", "https://api.hyperliquid.xyz/info"],
        input=json.dumps(body), capture_output=True, text=True)
    closes = [float(c["c"]) for c in json.loads(r.stdout)]
    if len(closes) < 80:
        return None
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
    vol = math.sqrt(sum(x * x for x in rets[-72:]) / 72) or 1e-9
    r24 = math.log(closes[-1] / closes[-25])
    r72 = math.log(closes[-1] / closes[-73])
    return {"coin": coin, "price": closes[-1], "r24": r24, "r72": r72,
            "score": (r72 + r24) / (vol * math.sqrt(72))}


def main():
    dry = "--dry" in sys.argv
    key = os.environ["CT_API_KEY"]
    commit8 = os.environ["RACE_COMMIT8"]
    _, acc = http("/v1/account", key)
    equity = float(acc["equity"])
    _, pos = http("/v1/positions", key)
    held = {p["symbol"]: p for p in pos.get("items", [])
            if float(p.get("qty") or 0) != 0}
    _, ords = http("/v1/orders?status=all&limit=500", key)
    race = [o for o in ords.get("items", [])
            if (o.get("client_order_id") or "").startswith(f"mf1.{commit8}.")]
    seq = max([int(o["client_order_id"].rsplit(".", 1)[1]) for o in race],
              default=0)
    print(f"equity={equity:.2f} positions={list(held)} "
          f"race_orders={len(race)} seq={seq} dry={dry}")
    for sym, p in held.items():
        print("HELD", sym, p.get("qty"), p.get("market_value"),
              p.get("unrealized_pnl"))

    signals = [s for s in (trend(c) for c in SYMBOLS) if s]
    for s in sorted(signals, key=lambda x: -abs(x["score"])):
        print(f"{s['coin']} px={s['price']} r24={s['r24']*100:.2f}% "
              f"r72={s['r72']*100:.2f}% score={s['score']:.3f}")
    ranked = sorted([s for s in signals if abs(s["score"]) >= QUALIFY],
                    key=lambda x: -abs(x["score"]))[:MAX_POSITIONS]
    targets = {}
    if ranked:
        wsum = sum(abs(s["score"]) for s in ranked)
        for s in ranked:
            frac = min(CAP_FRAC, GROSS_FRAC * abs(s["score"]) / wsum)
            targets[f"{s['coin']}-PERP.HYPERLIQUID"] = \
                math.copysign(equity * frac, s["score"])
    print("targets", {k: round(v, 2) for k, v in targets.items()})

    for sym in set(list(held) + list(targets)):
        from urllib.parse import quote
        _, inst = http("/v1/instruments/" + quote(sym, safe=""), key)
        assert inst.get("asset_class") == "crypto", sym
        assert not inst.get("close_only"), sym
        print("catalog ok", sym)

    placed = 0
    results = []

    def order(symbol, side, notional=None, qty=None, effect=None):
        nonlocal seq, placed
        seq += 1
        cid = f"mf1.{commit8}.{seq}"
        body = {"client_order_id": cid, "symbol": symbol,
                "asset_class": "crypto", "side": side, "type": "market",
                "time_in_force": "gtc"}
        if qty is not None:
            body["qty"] = str(qty)
        else:
            body["notional"] = f"{notional:.2f}"
        if effect:
            body["position_effect"] = effect
        print("ORDER", json.dumps(body))
        if dry:
            placed += 1
            results.append({"cid": cid, "dry": True})
            return
        code, resp = http("/v1/orders", key, body)
        print("ACCEPTED" if code in (200, 201, 202) else f"HTTP {code}",
              cid, resp.get("status") or resp.get("id") or "")
        placed += 1
        results.append({"cid": cid, "http": code})

    # closes first: flip, no longer qualifying, or stop
    for sym, p in list(held.items()):
        qty = float(p["qty"])
        mv = float(p.get("market_value") or 0)
        upnl = float(p.get("unrealized_pnl") or 0)
        target = targets.get(sym, 0.0)
        flip = target == 0 or (target > 0) != (qty > 0)
        stop = mv != 0 and upnl < -STOP_PCT * abs(mv)
        print(f"CHECK {sym} target={target:.2f} flip={flip} stop={stop} "
              f"upnl_pct={upnl/abs(mv)*100 if mv else 0:.3f}%")
        if (flip or stop) and placed < 4:
            order(sym, "sell" if qty > 0 else "buy",
                  qty=abs(qty), effect="close")
            held.pop(sym)

    # then opens and resizes past the delta band
    for sym, target in targets.items():
        cur = float(held[sym]["market_value"]) if sym in held else 0.0
        delta = target - cur
        print(f"DELTA {sym} target={target:.2f} cur={cur:.2f} "
              f"delta={delta:.2f} threshold={equity*DELTA_FRAC:.2f}")
        if abs(delta) > equity * DELTA_FRAC and placed < 4:
            order(sym, "buy" if delta > 0 else "sell",
                  notional=abs(delta), effect="open")

    print(f"done placed={placed} seq={seq} results={results}")
    if not dry:
        time.sleep(3)
        _, acc2 = http("/v1/account", key)
        _, pos2 = http("/v1/positions", key)
        print("equity_after", acc2.get("equity"), "fees", acc2.get("fees_total"))
        for p in pos2.get("items", []):
            if float(p.get("qty") or 0) != 0:
                print("POS_AFTER", p["symbol"], p.get("qty"),
                      p.get("market_value"), p.get("unrealized_pnl"))


if __name__ == "__main__":
    main()
