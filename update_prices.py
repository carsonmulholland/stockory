"""Stockory daily price updater.

Runs inside GitHub Actions every weekday after the US market closes.
For each stock in prices.json it fetches new daily closing prices from
two sources (Yahoo Finance and Stooq), keeps a day only when they agree,
and saves the result back to prices.json. Netlify then republishes the site.
"""
import csv
import io
import json
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
FILE = "prices.json"
TOLERANCE = 0.02          # dollars the two sources may differ by
MUST_HAVE = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA",
             "JPM", "XOM", "WMT", "KO", "NFLX", "SPY"]
UA = {"User-Agent": "Mozilla/5.0 (StockoryPriceBot)"}


DOWN = {}                 # site -> failed requests in a row
GIVE_UP = 3               # after this many in a row, stop asking that site today


def get(url, tries=3):
    site = url.split("/")[2]
    if DOWN.get(site, 0) >= GIVE_UP:
        raise ConnectionError(site + " is not answering today")
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=20) as r:
                text = r.read().decode("utf-8", "replace")
                DOWN[site] = 0
                return text
        except Exception as e:  # network hiccup: wait and retry
            last = e
            time.sleep(2 + i * 3)
    DOWN[site] = DOWN.get(site, 0) + 1
    raise last


def yahoo(ticker):
    """{date: close} for about the last month."""
    sym = ticker.replace(".", "-")
    data = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=1mo&interval=1d"))
    res = data["chart"]["result"][0]
    closes = res["indicators"]["quote"][0]["close"]
    out = {}
    for ts, c in zip(res.get("timestamp") or [], closes):
        if c is None:
            continue
        d = datetime.fromtimestamp(ts, timezone.utc).astimezone(NY).date().isoformat()
        out[d] = round(float(c), 2)
    return out


def stooq(ticker):
    """{date: close} for about the last month."""
    sym = ticker.replace(".", "-").lower() + ".us"
    end = datetime.now(NY).date()
    start = end - timedelta(days=35)
    text = get(f"https://stooq.com/q/d/l/?s={sym}&i=d&d1={start:%Y%m%d}&d2={end:%Y%m%d}")
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        try:
            out[row["Date"]] = round(float(row["Close"]), 2)
        except (KeyError, ValueError):
            pass
    return out


def session_closed(day, now):
    """True when that trading day's close (4 PM New York) has passed, plus a safety margin."""
    return day < now.date().isoformat() or (day == now.date().isoformat() and now.hour * 60 + now.minute >= 16 * 60 + 30)


def main():
    now = datetime.now(NY)
    with open(FILE) as f:
        docs = json.load(f)
    meta = next((x for x in docs if x["id"] == "_meta"), None)
    added, problems = {}, []
    second_ok = 0

    for doc in docs:
        if doc["id"].startswith("_"):
            continue
        d = doc["d"]
        t = d.get("t", doc["id"])
        last = d["dates"][-1]
        try:
            a = yahoo(t)
        except Exception as e:
            problems.append(f"{t}: Yahoo unavailable ({e.__class__.__name__})")
            continue
        try:
            b = stooq(t)
            if b:
                second_ok += 1
        except Exception:
            b = {}
        new = sorted(day for day in a if day > last and session_closed(day, now))
        prev = d["closes"][-1]
        for day in new:
            ca = a[day]
            cb = b.get(day)
            if cb is not None and abs(ca - cb) > TOLERANCE:
                problems.append(f"{t} {day}: sources disagree ({ca} vs {cb}), skipped")
                break
            if cb is None and b:
                problems.append(f"{t} {day}: missing from second source, skipped")
                break
            if not 0.6 < ca / prev < 1.6:
                problems.append(f"{t} {day}: {prev} -> {ca} looks like a split, skipped")
                break
            d["dates"].append(day)
            d["closes"].append(ca)
            prev = ca
            added.setdefault(day, []).append(t)

    if second_ok == 0:
        problems.append("Second source (Stooq) gave no data today, so Yahoo prices were used alone.")

    # Mark the data date only when every required stock is complete through it
    by_t = {x["d"].get("t", x["id"]): x["d"] for x in docs if not x["id"].startswith("_")}
    have = [by_t[t]["dates"][-1] for t in MUST_HAVE if t in by_t]
    if meta and len(have) == len(MUST_HAVE):
        common = min(have)
        if common > meta["d"].get("asOf", ""):
            meta["d"]["asOf"] = common
            meta["d"]["updated"] = int(time.time() * 1000)
            meta["d"]["source"] = "Yahoo Finance, checked against Stooq"

    # Save the main prices first, so the slower step below can never lose them
    with open(FILE, "w") as f:
        json.dump(docs, f, separators=(",", ":"))

    # S&P 500 prices for portfolios, and the day's market headlines
    try:
        import update_sp500
        update_sp500.add_to(docs)
    except Exception as e:
        problems.append(f"S&P 500 and news step skipped ({e.__class__.__name__})")

    with open(FILE, "w") as f:
        json.dump(docs, f, separators=(",", ":"))

    for day in sorted(added):
        print(f"Added {day}: {len(added[day])} stocks")
    if not added:
        print("No new closing prices yet.")
    for p in problems:
        print("Note:", p)
    print("Data through:", meta["d"].get("asOf") if meta else "?")


if __name__ == "__main__":
    sys.exit(main())
