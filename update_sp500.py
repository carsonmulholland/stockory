"""Stockory: prices for every S&P 500 stock (for portfolios) and market headlines.

Runs in GitHub Actions after update_prices.py. Writes sp500.json and news.json.
A closing price is kept only when Yahoo Finance and Stooq agree within 2 cents.
If Stooq is unreachable for the whole run, Yahoo prices are used and a note is printed.
"""
import csv
import io
import json
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from update_prices import get, yahoo, stooq, NY, TOLERANCE, session_closed

LIST_URL = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
NEWS_URL = "https://news.google.com/rss/search?q=stock+market+OR+%22S%26P+500%22+when:1d&hl=en-US&gl=US&ceid=US:en"
KEEP_DAYS = 90
TIME_LIMIT = 40 * 60       # seconds; stop looking up more stocks after this and save what we have


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def constituents(old):
    try:
        rows = list(csv.DictReader(io.StringIO(get(LIST_URL))))
        out = {}
        for r in rows:
            t = (r.get("Symbol") or "").strip().upper()
            if not t:
                continue
            out[t] = {"n": (r.get("Security") or r.get("Name") or t).strip(),
                      "s": (r.get("GICS Sector") or r.get("Sector") or "").strip()}
        if len(out) > 400:
            return out
        print("Note: company list looked too short, kept the old one.")
    except Exception as e:
        print("Note: could not load the company list,", e.__class__.__name__)
    return {t: {"n": old.get("names", {}).get(t, t), "s": old.get("sectors", {}).get(t, "")} for t in old.get("c", {})}


def build_sp500(main, old):
    """Returns the S&P 500 price table, or None. main = the prices.json documents."""
    now = datetime.now(NY)
    spy = next((x["d"] for x in main if x["id"] == "SPY"), None)
    if not spy:
        print("No SPY in prices.json; skipping S&P 500 prices.")
        return None
    axis = [d for d in spy["dates"] if session_closed(d, now)][-KEEP_DAYS:]
    old = old or {}
    cos = constituents(old)
    old_axis = old.get("dates", [])
    old_c = old.get("c", {})
    c = {}
    stooq_ok = 0
    disagree = 0
    started = time.monotonic()
    skipped = 0
    for i, t in enumerate(sorted(cos)):
        prev = dict(zip(old_axis, old_c.get(t, [])))
        row = [prev.get(d) for d in axis]
        missing = [d for d, v in zip(axis, row) if v is None]
        if missing and time.monotonic() - started > TIME_LIMIT:
            skipped += 1
        elif missing:
            try:
                a = yahoo_long(t) if len(missing) >= 20 else yahoo(t)
            except Exception:
                a = {}
            try:
                b = stooq_long(t) if len(missing) >= 20 else stooq(t)
                if b:
                    stooq_ok += 1
            except Exception:
                b = {}
            for k, d in enumerate(axis):
                if row[k] is not None or d not in a:
                    continue
                cb = b.get(d)
                if cb is not None and abs(a[d] - cb) > TOLERANCE:
                    disagree += 1
                    continue
                if cb is None and b:
                    continue
                row[k] = a[d]
            time.sleep(0.15)
        if any(v is not None for v in row):
            c[t] = row
        if i % 100 == 99:
            print(f"...{i + 1} stocks checked")
    out = {"updated": int(time.time() * 1000), "dates": axis, "c": c,
           "names": {t: cos[t]["n"] for t in c}, "sectors": {t: cos[t]["s"] for t in c},
           "source": "Yahoo Finance, checked against Stooq"}
    print(f"S&P 500 prices: {len(c)} stocks, {len(axis)} days through {axis[-1] if axis else '?'}.")
    if skipped:
        print(f"Note: ran out of time, {skipped} stocks will be tried again next run.")
    if disagree:
        print(f"Note: {disagree} prices skipped because the two sources disagreed.")
    if stooq_ok == 0:
        print("Note: Stooq gave no data, so only prices it confirmed earlier were kept for new days.")
    return out


def yahoo_long(ticker):
    sym = ticker.replace(".", "-")
    data = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=6mo&interval=1d"))
    res = data["chart"]["result"][0]
    out = {}
    for ts, cl in zip(res.get("timestamp") or [], res["indicators"]["quote"][0]["close"]):
        if cl is not None:
            out[datetime.fromtimestamp(ts, timezone.utc).astimezone(NY).date().isoformat()] = round(float(cl), 2)
    return out


def stooq_long(ticker):
    sym = ticker.replace(".", "-").lower() + ".us"
    end = datetime.now(NY).date()
    start = end - timedelta(days=200)
    text = get(f"https://stooq.com/q/d/l/?s={sym}&i=d&d1={start:%Y%m%d}&d2={end:%Y%m%d}")
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        try:
            out[r["Date"]] = round(float(r["Close"]), 2)
        except (KeyError, ValueError):
            pass
    return out


def build_news():
    """Returns {updated, items} with today's market headlines, or None."""
    try:
        root = ET.fromstring(get(NEWS_URL))
    except Exception as e:
        print("Note: news not updated,", e.__class__.__name__)
        return None
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        src = (it.findtext("source") or "").strip()
        when = it.findtext("pubDate") or ""
        try:
            ms = int(parsedate_to_datetime(when).timestamp() * 1000)
        except Exception:
            ms = 0
        if src and title.endswith(" - " + src):
            title = title[: -len(" - " + src)]
        if title and link.startswith("http"):
            items.append({"title": title[:200], "link": link, "source": src[:60], "t": ms})
    items.sort(key=lambda x: -x["t"])
    seen, out = set(), []
    for x in items:
        k = x["title"].lower()[:60]
        if k in seen:
            continue
        seen.add(k)
        out.append(x)
        if len(out) == 15:
            break
    if not out:
        return None
    print(f"News: {len(out)} headlines.")
    return {"updated": int(time.time() * 1000), "items": out}


def add_to(docs):
    """Adds or refreshes the _sp500 and _news entries inside the prices.json documents."""
    def put(key, val):
        for x in docs:
            if x["id"] == key:
                x["d"] = val
                return
        docs.append({"id": key, "d": val})
    old = next((x["d"] for x in docs if x["id"] == "_sp500"), None)
    try:
        sp = build_sp500(docs, old)
        if sp and sp["c"]:
            put("_sp500", sp)
    except Exception as e:
        print("Note: S&P 500 prices not updated,", e.__class__.__name__)
    try:
        news = build_news()
        if news:
            put("_news", news)
    except Exception as e:
        print("Note: news not updated,", e.__class__.__name__)
