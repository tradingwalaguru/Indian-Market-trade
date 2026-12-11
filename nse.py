#!/usr/bin/env python3
"""nse.py - light NSE (India) scanner, quote and trade planner.

Free Yahoo Finance data (NSE symbols get .NS, Nifty 50 index is ^NSEI).
Standard library only. Education and tooling, not financial advice.

  python3 nse.py scan                       # Nifty 50, daily setups
  python3 nse.py scan RELIANCE TCS SBIN     # your own list
  python3 nse.py quote RELIANCE
  python3 nse.py levels                     # Nifty levels (pivots, CPR, prev day, week)
  python3 nse.py plan RELIANCE --capital 50000 --risk-pct 1
  python3 nse.py plan RELIANCE --entry 1520 --stop 1505   # your own levels
"""
import argparse, json, math, sys, time, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
UA = "Mozilla/5.0 (nse-trader skill)"
TICK = 0.05

# Nifty 50 constituents. Edit this list if the index changes; a symbol Yahoo
# does not know is reported as failed, never guessed.
NIFTY50 = """ADANIENT ADANIPORTS APOLLOHOSP ASIANPAINT AXISBANK BAJAJ-AUTO BAJFINANCE
BAJAJFINSV BEL BHARTIARTL CIPLA COALINDIA DRREDDY EICHERMOT ETERNAL GRASIM HCLTECH
HDFCBANK HDFCLIFE HEROMOTOCO HINDALCO HINDUNILVR ICICIBANK INDUSINDBK INFY ITC
JIOFIN JSWSTEEL KOTAKBANK LT M&M MARUTI NESTLEIND NTPC ONGC POWERGRID RELIANCE
SBILIFE SBIN SHRIRAMFIN SUNPHARMA TATACONSUM TMPV TATASTEEL TCS TECHM TITAN
TRENT ULTRACEMCO WIPRO""".split()


def ysym(s):
    s = s.strip().upper()
    if s in ("NIFTY", "NIFTY50", "^NSEI"):
        return "^NSEI"
    if s in ("BANKNIFTY", "^NSEBANK"):
        return "^NSEBANK"
    return s if s.endswith((".NS", ".BO")) or s.startswith("^") else s + ".NS"


def name(y):
    return {"^NSEI": "NIFTY 50", "^NSEBANK": "BANK NIFTY"}.get(y, y.replace(".NS", ""))


def fetch(sym, rng, interval):
    y = ysym(sym)
    url = ("https://query2.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=%s"
           % (urllib.request.quote(y), rng, interval))
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                res = json.load(r)["chart"]["result"][0]
            q = res["indicators"]["quote"][0]
            bars = []
            for i, ts in enumerate(res.get("timestamp") or []):
                o, h, l, c, v = (q[k][i] for k in ("open", "high", "low", "close", "volume"))
                if None in (o, h, l, c):
                    continue
                bars.append({"t": datetime.fromtimestamp(ts, IST), "o": o, "h": h, "l": l, "c": c, "v": v or 0})
            return res["meta"], bars
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 0:
                time.sleep(4); continue
            return None, []
        except Exception:
            if attempt == 0:
                time.sleep(1); continue
            return None, []
    return None, []


def rsi(closes, n=14):
    if len(closes) <= n:
        return None
    gains = [max(closes[i] - closes[i - 1], 0) for i in range(1, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0) for i in range(1, len(closes))]
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    for g, l in zip(gains[n:], losses[n:]):
        ag, al = (ag * (n - 1) + g) / n, (al * (n - 1) + l) / n
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


def setups(closes):
    out = []
    c = closes[-1]
    if len(closes) >= 21 and c > max(closes[-21:-1]):
        out.append("20-day breakout")
    if len(closes) >= 22:
        ma, ma_prev = sum(closes[-20:]) / 20, sum(closes[-21:-1]) / 20
        if closes[-2] < ma_prev and c > ma:
            out.append("reclaimed 20-day avg")
    if len(closes) >= 16:
        base, pole = closes[-16], closes[-6]
        last5 = closes[-5:]
        if base > 0 and (pole - base) / base > 0.10 and (max(last5) - min(last5)) / max(last5) <= 0.05:
            out.append("bull flag")
    r, r_prev = rsi(closes), rsi(closes[:-1])
    if r is not None and r < 30:
        out.append("oversold (RSI %.0f)" % r)
    if r_prev is not None and r_prev < 30 and c > closes[-2]:
        out.append("oversold bounce")
    return out


def inr(x):
    return "Rs " + format(x, ",.2f")


def cmd_scan(a):
    syms = a.symbols or NIFTY50
    print("Scanning %d NSE symbols (daily closes, Yahoo, can be delayed)..." % len(syms))
    hits, failed, done, last_date = [], [], 0, None
    for s in syms:
        meta, bars = fetch(s, "6mo", "1d")
        time.sleep(0.25)
        if not bars or len(bars) < 22:
            failed.append(s); continue
        done += 1
        closes = [b["c"] for b in bars]
        last_date = bars[-1]["t"].date()
        st = setups(closes)
        chg = (closes[-1] / closes[-2] - 1) * 100
        if st:
            hits.append((bars[-1]["c"] * bars[-1]["v"], name(ysym(s)), closes[-1], chg, rsi(closes), ", ".join(st)))
    print("Fetched %d of %d (%s). Closes through %s." % (done, len(syms), ("failed: " + " ".join(failed)) if failed else "none failed", last_date))
    if not hits:
        print("No setups matched."); return 1
    hits.sort(reverse=True)
    print("%d matched a setup, most traded first:\n" % len(hits))
    print("  %-12s %12s %8s %6s  %s" % ("SYMBOL", "PRICE", "DAY", "RSI", "SETUP"))
    for _, n, p, chg, r, st in hits[: a.show]:
        print("  %-12s %12s %+7.2f%% %6.1f  %s" % (n, format(p, ",.2f"), chg, r or 0, st))
    print("\nA scan is a list of charts that match a rule, not a buy list. Next: quote SYMBOL, plan SYMBOL.")
    return 0


def cmd_quote(a):
    meta, daily = fetch(a.symbol, "1y", "1d")
    if not daily:
        print("No data for %s on Yahoo (check the NSE symbol)." % a.symbol); return 1
    closes = [b["c"] for b in daily]
    price = meta.get("regularMarketPrice") or closes[-1]
    prev = daily[-2]
    t = datetime.fromtimestamp(meta.get("regularMarketTime", 0), IST)
    yh = [b["h"] for b in daily[-252:]]; yl = [b["l"] for b in daily[-252:]]
    ma20 = sum(closes[-20:]) / 20; ma50 = sum(closes[-50:]) / 50 if len(closes) >= 50 else None
    print("%s  %s   %+.2f%% vs prev close %s   (price at %s IST, can be delayed)" % (
        name(ysym(a.symbol)), inr(price), (price / prev["c"] - 1) * 100, format(prev["c"], ",.2f"), t.strftime("%d %b %H:%M")))
    d = daily[-1]
    print("Today      open %s  high %s  low %s  volume %s" % (format(d["o"], ",.2f"), format(d["h"], ",.2f"), format(d["l"], ",.2f"), format(int(d["v"]), ",")))
    print("Prev day   high %s  low %s  close %s" % (format(prev["h"], ",.2f"), format(prev["l"], ",.2f"), format(prev["c"], ",.2f")))
    print("52 weeks   high %s  low %s" % (format(max(yh), ",.2f"), format(min(yl), ",.2f")))
    print("Trend      20-day avg %s (%s)%s   RSI 14: %.1f" % (
        format(ma20, ",.2f"), "above" if price > ma20 else "below",
        ("   50-day avg %s (%s)" % (format(ma50, ",.2f"), "above" if price > ma50 else "below")) if ma50 else "", rsi(closes) or 0))
    st = setups(closes)
    print("Setups     %s" % (", ".join(st) if st else "none of the scan's rules today"))
    return 0


def floor_tick(x):
    return math.floor(x / TICK + 1e-9) * TICK


def size(a, entry, stop):
    risk = entry - stop
    budget_risk = a.capital * a.risk_pct / 100
    by_risk = math.floor(budget_risk / risk)
    by_cash = math.floor(a.capital / entry)
    qty = min(by_risk, by_cash)
    why = "your %.1f%% risk (%s)" % (a.risk_pct, inr(budget_risk)) if by_risk <= by_cash else "your capital (%s)" % inr(a.capital)
    return qty, risk, why


def print_plan(a, label, entry, stop, note):
    if stop >= entry:
        print("Refused: the stop (%.2f) must be below the entry (%.2f)." % (stop, entry)); return 1
    risk = entry - stop
    target = entry + a.rr * risk
    qty, risk, why = size(a, entry, stop)
    if ysym(a.symbol).startswith("^"):
        qty = None
    print("\n%s\n  Entry    %s   %s\n  Stop     %s   %s\n  Target   %s   %gR (%g x the risk)\n  Risk     %s a share" % (
        label, inr(entry), note[0], inr(stop), note[1], inr(target), a.rr, a.rr, inr(risk)))
    if qty is None:
        print("\nSize     not shown: an index cannot be bought directly. Use these as levels (futures/options/ETF sizing differs).")
        return 0
    if qty < 1:
        print("\nSize     0 shares: one share risks %s, more than your %.1f%% (%s). Skip it or use a closer stop." % (
            inr(risk), a.risk_pct, inr(a.capital * a.risk_pct / 100)))
        return 0
    print("\nSize     %d shares (set by %s)\n  Capital needed  %s\n  Max loss at stop  %s (can be worse in a fast market)\n  Profit at target  %s" % (
        qty, why, inr(qty * entry), inr(qty * risk), inr(qty * (target - entry))))
    print("\nYou place the order yourself (Kite). Put the stop in at the same time. Intraday: close by 3:15 PM.")
    return 0


def cmd_plan(a):
    if a.entry and a.stop:
        return print_plan(a, "%s  your levels" % name(ysym(a.symbol)), a.entry, a.stop, ("(yours)", "(yours)"))
    meta, bars = fetch(a.symbol, "5d", "5m")
    if not bars:
        print("No 5-minute data for %s (check the NSE symbol)." % a.symbol); return 1
    day = bars[-1]["t"].date()
    today = [b for b in bars if b["t"].date() == day]
    now = datetime.now(IST)
    n_or = a.or_minutes // 5
    if len(today) <= n_or:
        print("%s: the %d-min opening range is not complete yet (%s). NSE opens 9:15 AM IST." % (name(ysym(a.symbol)), a.or_minutes, day)); return 1
    rng = today[:n_or]
    hi, lo = max(b["h"] for b in rng), min(b["l"] for b in rng)
    mid = floor_tick((hi + lo) / 2)
    live = day == now.date() and now.time() < datetime.strptime("15:30", "%H:%M").time()
    done = [b for b in today[n_or:] if not live or b["t"] + timedelta(minutes=5) <= now]
    last = done[-1] if done else rng[-1]
    print("%s  session %s%s. Opening range %s to %s: %s to %s. Last 5-min close %s." % (
        name(ysym(a.symbol)), day.strftime("%a %d %b"), " (live, delayed data)" if live else " (closed session)",
        rng[0]["t"].strftime("%H:%M"), (rng[-1]["t"] + timedelta(minutes=5)).strftime("%H:%M"),
        format(lo, ",.2f"), format(hi, ",.2f"), format(last["c"], ",.2f")))
    trig = next((b for b in done if b["c"] > hi), None)
    if trig:
        t = (trig["t"] + timedelta(minutes=5)).strftime("%H:%M")
        late = trig["t"].time() >= datetime.strptime(a.no_entry_after, "%H:%M").time()
        r = print_plan(a, "BREAKOUT: the %s-%s candle closed at %s, above the range high %s" % (
            trig["t"].strftime("%H:%M"), t, format(trig["c"], ",.2f"), format(hi, ",.2f")),
            trig["c"], mid, ("close of the breakout candle, %s IST" % t, "middle of the opening range"))
        if late:
            print("Note: it triggered after %s IST, late for a day trade." % a.no_entry_after)
        entry, risk = trig["c"], trig["c"] - mid
        target = entry + a.rr * risk
        after = [b for b in done if b["t"] > trig["t"]]
        out = None
        for b in after:
            hs, ht = b["l"] <= mid, b["h"] >= target
            if hs and ht:
                out = "both the stop and the target inside the %s candle (order unclear)" % b["t"].strftime("%H:%M"); break
            if hs:
                out = "STOP hit first, %s candle" % b["t"].strftime("%H:%M"); break
            if ht:
                out = "TARGET hit first, %s candle" % b["t"].strftime("%H:%M"); break
        if out is None and after:
            out = "neither by the last candle; last close %s (%+.2fR)" % (format(after[-1]["c"], ",.2f"), (after[-1]["c"] - entry) / risk)
        if out:
            print("\nWhat happened after entry%s: %s." % (" so far" if live else "", out))
        return r
    print("\nNo breakout yet: no completed 5-min candle has closed above %s." % format(hi, ",.2f"))
    return print_plan(a, "IF it breaks out (plan ahead, entry is only a trigger)", hi, mid,
                      ("a 5-min candle must CLOSE above this", "middle of the opening range"))


def cmd_levels(a):
    """Key price levels for an index or stock: no orders, no options."""
    meta, daily = fetch(a.symbol, "3mo", "1d")
    _, bars = fetch(a.symbol, "5d", "5m")
    if not daily or len(daily) < 21:
        print("No data for %s on Yahoo." % a.symbol); return 1
    now = datetime.now(IST)
    nm = name(ysym(a.symbol))
    last_day = daily[-1]["t"].date()
    live = last_day == now.date() and now.time() < datetime.strptime("15:30", "%H:%M").time()
    # "previous day" = the session before the one being traded next
    if live or last_day < now.date() and now.time() < datetime.strptime("09:15", "%H:%M").time():
        prev = daily[-2] if live else daily[-1]
    else:
        prev = daily[-1]  # after the close: levels for the NEXT session
    nxt = "today" if live else "the next session"
    h, l, c = prev["h"], prev["l"], prev["c"]
    pp = (h + l + c) / 3
    r1, s1 = 2 * pp - l, 2 * pp - h
    r2, s2 = pp + (h - l), pp - (h - l)
    r3, s3 = h + 2 * (pp - l), l - 2 * (h - pp)
    bc = (h + l) / 2; tc = 2 * pp - bc
    closes = [b["c"] for b in daily]
    wk = [b for b in daily if b["t"].date() > prev["t"].date() - timedelta(days=7) and b["t"].date() <= prev["t"].date()]
    f = lambda x: format(x, ",.2f")
    price = meta.get("regularMarketPrice") or closes[-1]
    print("%s levels for %s   (last price %s at %s IST, can be delayed)" % (
        nm, nxt, f(price), datetime.fromtimestamp(meta.get("regularMarketTime", 0), IST).strftime("%d %b %H:%M")))
    print("Based on %s: high %s  low %s  close %s\n" % (prev["t"].strftime("%a %d %b"), f(h), f(l), f(c)))
    rows = [("R3", r3), ("R2", r2), ("R1", r1), ("Prev day high", h), ("Pivot (P)", pp),
            ("CPR top", max(tc, bc)), ("CPR bottom", min(tc, bc)), ("Prev day close", c),
            ("Prev day low", l), ("S1", s1), ("S2", s2), ("S3", s3)]
    if wk:
        rows += [("Week high", max(b["h"] for b in wk)), ("Week low", min(b["l"] for b in wk))]
    rows += [("20-day average", sum(closes[-20:]) / 20)]
    rows.sort(key=lambda r: -r[1])
    marked = False
    for lab, v in rows:
        if not marked and price > v:
            print("  %-16s %12s   <- price is here" % ("LAST PRICE", f(price))); marked = True
        print("  %-16s %12s" % (lab, f(v)))
    if not marked:
        print("  %-16s %12s   <- price is here" % ("LAST PRICE", f(price)))
    cpr_w = abs(tc - bc) / pp * 100
    print("\nCPR width %.2f%% of price (%s: narrow often means a trending day, wide a range day; not a rule)." % (
        cpr_w, "narrow" if cpr_w < 0.25 else "wide" if cpr_w > 0.6 else "normal"))
    if bars:
        day = bars[-1]["t"].date()
        today = [b for b in bars if b["t"].date() == day]
        n = a.or_minutes // 5
        if day == now.date() and len(today) > n or not live and len(today) > n and day == last_day:
            rng = today[:n]
            print("Opening range (%s, first %d min): high %s  low %s" % (
                day.strftime("%d %b"), a.or_minutes, f(max(b["h"] for b in rng)), f(min(b["l"] for b in rng))))
    print("Levels are reference points, not signals. Education only, not financial advice.")
    return 0


def main():
    p = argparse.ArgumentParser(description="Light NSE scanner and planner (education, not advice)")
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("scan"); s.add_argument("symbols", nargs="*"); s.add_argument("--show", type=int, default=15)
    q = sp.add_parser("quote"); q.add_argument("symbol")
    pl = sp.add_parser("plan"); pl.add_argument("symbol")
    pl.add_argument("--capital", type=float, default=50000); pl.add_argument("--risk-pct", type=float, default=1.0)
    pl.add_argument("--rr", type=float, default=2.0); pl.add_argument("--or-minutes", type=int, default=15, choices=[5, 15, 30])
    pl.add_argument("--entry", type=float); pl.add_argument("--stop", type=float)
    pl.add_argument("--no-entry-after", default="14:30")
    lv = sp.add_parser("levels"); lv.add_argument("symbol", nargs="?", default="NIFTY")
    lv.add_argument("--or-minutes", type=int, default=15, choices=[5, 15, 30])
    a = p.parse_args()
    sys.exit({"scan": cmd_scan, "quote": cmd_quote, "plan": cmd_plan, "levels": cmd_levels}[a.cmd](a))


if __name__ == "__main__":
    main()
