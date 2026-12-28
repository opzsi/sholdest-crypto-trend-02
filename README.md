# Sholdest Crypto Trend

[![make.fun bounty](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/opzsi/sholdest-crypto-trend-02/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/opzsi/sholdest-crypto-trend-02/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02)

A small-size trend bot racing live crypto perpetuals on predicted.gg
for the predicted-crypto-week-02 make.fun bounty. Paper money, crypto
fills only.

The score is MPPM with gamma 10: large swings are marked down hard and
steady risk-adjusted return wins, with a cash par floor to beat. So
this bot trades tiny on purpose. At most two positions, each capped
near 4 percent of equity, total gross near 7 percent. Beating cash by
a little, every day, beats swinging for a big week.

## Strategy

- Universe: BTC, ETH, SOL, XRP, NEAR, HYPE, ZEC perpetuals.
- Signal: 24h and 72h log returns from Hyperliquid hourly candles,
  normalised by hourly volatility. A coin qualifies at |score| >= 0.8.
- The two strongest qualifiers get target notionals proportional to
  signal strength, signed by direction, capped per position.
- A held position is closed when its signal stops qualifying, flips
  sign, or loses 1.5 percent of its notional.
- Targets only trade when the delta beats 1 percent of equity, so
  fees do not churn the account.
- Every race order is tagged mf1.<commit8>.<n> with n reconciled from
  the order tape, so restarts never reuse a tag.

## Files

- `main.py` entrypoint: copies `PREDICTED.json` to the output folder.
- `python/bot.py` the live bot, Python standard library only.
- `PREDICTED.json` bind-by-receipt file for the fresh agent
  sholdest-crypto-02, written by the kit bind helper, unedited.

Run a dry check with `RACE_COMMIT8=<commit8> CT_API_KEY=<key> python3
python/bot.py --dry`. The key stays in the environment, never in the
repo. MIT licensed.
