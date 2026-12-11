---
name: nse-trader
description: >-
  Light Indian-market (NSE) day-trading helper. Scans the Nifty 50 or any NSE
  stocks for setups (20-day breakout, reclaimed 20-day average, bull flag,
  oversold, oversold bounce), shows a stock's current details, gives Nifty /
  Bank Nifty key levels (previous day high/low/close, pivots R1-R3 / S1-S3,
  CPR, week high/low, opening range), and builds an
  opening-range-breakout plan with entry, stop, target and position size in
  rupees. Free Yahoo data, standard-library Python. Use when the user says
  "scan the Indian market", "scan Nifty 50", "scan RELIANCE TCS", "quote
  RELIANCE", "details of SBIN", "entry and stop for AXISBANK", "plan a trade
  on Nifty", "Nifty levels", "support and resistance", "pivot levels", "CPR",
  "how many shares", "size my trade", or names an NSE stock.
argument-hint: "[scan | quote SYMBOL | plan SYMBOL | levels [NIFTY]]"
---

# nse-trader

Light NSE helper: scan, quote, plan. Education and tooling, not financial
advice. It never places an order and never says buy or sell.

`${CLAUDE_SKILL_DIR}` is this skill's folder.

```bash
python3 "${CLAUDE_SKILL_DIR}/nse.py" scan                          # Nifty 50
python3 "${CLAUDE_SKILL_DIR}/nse.py" scan RELIANCE TCS SBIN ITC    # your list
python3 "${CLAUDE_SKILL_DIR}/nse.py" quote RELIANCE
python3 "${CLAUDE_SKILL_DIR}/nse.py" plan AXISBANK --capital 50000 --risk-pct 1
python3 "${CLAUDE_SKILL_DIR}/nse.py" plan RELIANCE --entry 1290 --stop 1276
python3 "${CLAUDE_SKILL_DIR}/nse.py" levels                         # Nifty key levels
python3 "${CLAUDE_SKILL_DIR}/nse.py" levels BANKNIFTY               # or any stock
```

Plan flags: `--capital` (default 50000), `--risk-pct` (1), `--rr` (2, target
in multiples of the risk), `--or-minutes` (15: 5, 15 or 30), `--no-entry-after`
(14:30).

## Rules the tool follows

- Symbols are NSE symbols (RELIANCE, M&M, BAJAJ-AUTO). `.NS` is added; NIFTY
  and BANKNIFTY map to the indices. Edit `NIFTY50` in nse.py if the index changes.
- Opening range: the first 15 minutes from 9:15 AM IST. Entry: the first
  completed 5-minute candle that CLOSES above the range high. Stop: middle of
  the range, rounded down to the 0.05 tick. Target: 2R by default.
- Size: whole shares that fit both the risk limit (capital x risk %) and the
  capital. A stop too far for the risk limit gives 0 shares, not a smaller stop.
- Before a breakout it shows the plan IF the trigger happens. After the close
  it also says whether the target or the stop was hit first.
- Yahoo's free data can be delayed and unofficial. Tell the user to check the
  live price in Kite before acting.

## Levels

`levels` uses the last completed session: previous day high, low and close;
classic pivots (P, R1-R3, S1-S3); CPR (central pivot range); week high and low;
20-day average; and the opening range of the latest session. Before 9:15 AM or
after the close it gives levels for the next session; during market hours, for
today. It marks where the last price sits. Levels are reference points, not
buy or sell signals: say so. No options, strikes or option chains.

## Steps

1. Before 9:15 AM IST: `levels` for Nifty, then `scan` (uses yesterday's closes). Report the counts and
   the top hits. The user picks.
2. `quote SYMBOL` for details. If Kite MCP is connected, its live price wins.
3. After 9:30 AM IST: `plan SYMBOL` with the user's capital and risk %.
4. Show the plan in plain words. The user places the order in Kite and puts the
   stop in at the same time. Intraday positions closed by 3:15 PM.

## Never

- Never says buy or sell, never picks a stock for the user, never promises a
  result. A scan is a list of charts that match a rule.
- Never places, changes or cancels an order.
- No options, futures or lot sizes: cash stocks only. For an index it gives
  levels only.
