#!/usr/bin/env python3
"""Fetches E10 prices for the five stations near Kidlington, and Brent crude,
runs the forecast model and writes data.json for the web page. Standard library only."""
import datetime as dt
import html as htmllib
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data.json")

STATIONS = [
    ("BP Yarnton", "OX5 1PT", "Woodstock Road, Yarnton", "https://www.fuel-finder.uk/station/19376/bp-ox5-1pt/"),
    ("Shell Yarnton", "OX5 1PL", "Woodstock Road, Yarnton", "https://www.fuel-finder.uk/station/11513/shell-ox5-1pl/"),
    ("Sainsbury's Kidlington", "OX5 2PE", "Oxford Road, Kidlington", "https://www.fuel-finder.uk/station/17739/sainsburys-ox5-2pe/"),
    ("BP Woodstock Rd", "OX2 8AL", "A40 Woodstock Road, Oxford", "https://www.fuel-finder.uk/station/11512/bp-ox2-8al/"),
    ("Welcome Break Peartree", "OX2 8JZ", "Peartree services, Oxford", "https://www.fuel-finder.uk/station/14757/welcome-break-oxford-peartree-ox2-8jz/"),
]
# fuel-prices.eu station pages: these accept requests from GitHub's servers (fuel-finder.uk does not).
FPE = {
    "OX5 1PT": "https://www.fuel-prices.eu/live/uk/station/bp-yarnton-kidlington-20003482",
    "OX5 1PL": "https://www.fuel-prices.eu/live/uk/station/shell-kidlington-20007299",
    "OX5 2PE": "https://www.fuel-prices.eu/live/uk/station/sainsburys-kidlington-20001321",
    "OX2 8AL": "https://www.fuel-prices.eu/live/uk/station/bp-oxford-20003481",
    "OX2 8JZ": "https://www.fuel-prices.eu/live/uk/station/welcome-break-oxford-20001294",
}
DEBUG = os.environ.get("DEBUG_SOURCES") == "1"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"

# Crude-only forecast: pump change = K x (Brent last 7 days minus Brent in the 4 weeks before), in pence per litre.
# Fitted on DESNZ weekly UK unleaded prices, Jan 2024 - Nov 2026. Average error over the last 40 weeks: 1.4p and 3.1p.
K1, K2 = 0.297, 0.513
MAX_CRUDE_AGE_DAYS = 12
BRENT_CSV = "https://raw.githubusercontent.com/datasets/oil-prices/main/data/brent-daily.csv"
DUTY, DUTY_2027, DUTY_RISE = 52.95, 60.59, dt.date(2027, 7, 1)
LITRES_PER_BARREL = 158.987
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
DATE_PRICE = re.compile(r"(\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)[a-z]* 20\d\d)\s*\|?\s*(\d{2,3}\.\d)\s*p")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-GB,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8", "replace")


def text(page):
    s = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", page)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", htmllib.unescape(s)).strip()


def parse_date(s):
    d, m, y = s.split()
    for i, name in enumerate(MONTHS):
        if m.lower().startswith(name):
            return dt.date(int(y), i + 1, int(d))
    raise ValueError(s)


def station_history(page):
    t = text(page)
    start = -1
    for key in ("Unleaded petrol (E10) price", "Unleaded petrol (E10)"):
        start = t.find(key)
        if start >= 0:
            break
    start = max(start, 0)
    end = len(t)
    for stop in ("Diesel (B7) price", "Premium petrol (E5) price", "Premium diesel price", "Nearby stations",
                 "Fuel prices in the wider area"):
        i = t.find(stop, start + 30)
        if 0 < i < end:
            end = i
    out = {}
    for m in DATE_PRICE.finditer(t[start:end]):
        p = float(m.group(2))
        if 90 <= p <= 260:
            out.setdefault(parse_date(m.group(1)).isoformat(), p)
    return out


ISO = re.compile(r"(20\d\d-\d\d-\d\d)T\d\d:\d\d(?::\d\d)?(?:\.\d+)?(?:Z|[+-]\d\d:?\d\d)?")


def debug(label, page):
    if not DEBUG:
        return
    t = text(page)
    print(f"--- {label}: {len(page)} bytes")
    for m in list(re.finditer(r"E10", t))[:4]:
        print("  E10 ctx:", t[max(0, m.start() - 60): m.start() + 140])
    for m in list(ISO.finditer(page))[:6]:
        print("  ISO ctx:", page[max(0, m.start() - 80): m.end() + 10].replace("\n", " "))
    for m in list(re.finditer(r"Updated", t))[:3]:
        print("  Updated ctx:", t[max(0, m.start() - 40): m.start() + 80])


def fpe_station(page):
    """Current E10 price and the date it was reported, from a fuel-prices.eu station page.
    The station's own price follows "Unleaded Petrol (E10)"; earlier "UK avg E10" banners are brand averages."""
    t = text(page)
    m = re.search(r"Unleaded Petrol \(E10\)\s+(?:[A-Za-z0-9]+\s+){0,2}?(\d{3}\.\d)\s*p", t, re.I)
    if not m:
        return None
    price = float(m.group(1))
    if not 90 <= price <= 260:
        return None
    d = None
    for pat in (r'"dateModified"\s*:\s*"([^"]+)"', r'class="[^"]*fp-ago[^"]*"\s+datetime="([^"]+)"', r'property="og:updated_time"\s+content="([^"]+)"'):
        mm = re.search(pat, page)
        if mm and ISO.match(mm.group(1)):
            d = mm.group(1)[:10]
            break
    return (d, price)


EIA_URL = "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=RBRTE&f=D"
ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist-90d.xml"


def eia_brent(page):
    """Daily Brent spot ($/bbl) from the EIA history table: one row per week, Monday to Friday."""
    out = {}
    for row in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", page):
        cells = [re.sub(r"(?s)<[^>]+>|&nbsp;", " ", c).strip() for c in re.findall(r"(?is)<td[^>]*>(.*?)</td>", row)]
        if len(cells) < 6:
            continue
        m = re.match(r"(\d{4})\s+([A-Z][a-z]{2})-\s*(\d{1,2})\s+to", cells[0])
        if not m:
            continue
        try:
            monday = parse_date(f"{m.group(3)} {m.group(2)} {m.group(1)}")
        except ValueError:
            continue
        for i, c in enumerate(cells[1:6]):
            try:
                out[monday + dt.timedelta(days=i)] = float(c.replace(",", ""))
            except ValueError:
                pass
    return out


def ecb_gbpusd(xml):
    """GBP/USD from ECB euro reference rates (USD per EUR divided by GBP per EUR)."""
    out = {}
    for day, body in re.findall(r'<Cube time="(\d{4}-\d\d-\d\d)">(.*?)</Cube>\s*(?=<Cube time|</Cube>)', xml, re.S):
        usd = re.search(r'currency="USD" rate="([\d.]+)"', body)
        gbp = re.search(r'currency="GBP" rate="([\d.]+)"', body)
        if usd and gbp:
            out[dt.date.fromisoformat(day)] = float(usd.group(1)) / float(gbp.group(1))
    return out


def brent_inputs(brent, fx):
    fx_days = sorted(fx)
    ppl = {}
    for d, usd in brent.items():
        rate = None
        for f in fx_days:
            if f <= d:
                rate = fx[f]
        rate = rate or fx[fx_days[0]]
        ppl[d] = usd / rate / LITRES_PER_BARREL * 100
    last = max(ppl)

    def mean(a, b):
        v = [p for d, p in ppl.items() if last - dt.timedelta(days=a) < d <= last - dt.timedelta(days=b)]
        return sum(v) / len(v) if v else None

    now, base = mean(7, 0), mean(35, 7)
    if now is None or base is None:
        return None
    usd5 = [brent[d] for d in sorted(brent)[-5:]]
    return {"now": round(now, 3), "base": round(base, 3), "usd": round(sum(usd5) / len(usd5), 2), "asOf": last.isoformat()}


def brent_csv(raw):
    out = {}
    for line in raw.splitlines()[1:]:
        day, _, price = line.strip().partition(",")
        try:
            out[dt.date.fromisoformat(day)] = float(price)
        except ValueError:
            pass
    return dict(sorted(out.items())[-60:])


def forecast(b, today):
    """Pump price change one and two weeks ahead from the crude trend. Empty if the crude data is too old."""
    if not b or "base" not in b or (today - dt.date.fromisoformat(b["asOf"])).days > MAX_CRUDE_AGE_DAYS:
        return {}
    step = lambda n: 1.2 * (DUTY_2027 - DUTY) if today < DUTY_RISE <= today + dt.timedelta(days=n) else 0
    move = b["now"] - b["base"]
    d1, d2 = K1 * move + step(7), K2 * move + step(14)
    return {"d1": round(d1, 2), "d2": round(d2, 2), "crudeChange": round(move, 2),
            "trend": "fall" if d2 <= -1 else "rise" if d2 >= 1 else "steady", "dutyRise": step(14) > 0}


def main():
    old = json.load(open(DATA)) if os.path.exists(DATA) else {}
    old_st = {s["postcode"]: s for s in old.get("stations", [])}
    errors, read = [], 0
    today = dt.datetime.now(dt.timezone.utc).date()
    cutoff = (today - dt.timedelta(days=180)).isoformat()

    stations = []
    for name, pc, place, url in STATIONS:
        hist = dict(old_st.get(pc, {}).get("history", {}))
        got = False
        try:
            fresh = station_history(get(url))
            if fresh:
                hist.update(fresh)
                got = True
        except Exception as e:
            print(f"{name}: fuel-finder.uk {e}")
        if not got:
            try:
                page = get(FPE[pc])
                debug(name, page)
                cur = fpe_station(page)
                if cur:
                    day, price = cur[0] or today.isoformat(), cur[1]
                    last = hist[max(hist)] if hist else None
                    if last is None or abs(last - price) >= 0.05:
                        hist[max(day, max(hist)) if hist else day] = price
                    got = True
                else:
                    errors.append(f"{name}: no E10 price found")
            except Exception as e:
                errors.append(f"{name}: {e}")
        read += 1 if got else 0
        hist = {d: p for d, p in sorted(hist.items()) if d >= cutoff}
        stations.append({"name": name, "postcode": pc, "place": place, "url": url,
                         "maps": "https://www.google.com/maps/search/?api=1&query=" + urllib.request.quote(f"{name} {pc}"),
                         "history": hist})

    brent, b = old.get("brent"), None
    for label, url, parse in (("US EIA Brent spot price", BRENT_CSV, brent_csv), ("US EIA Brent spot price", EIA_URL, eia_brent)):
        try:
            b = brent_inputs(parse(get(url)), ecb_gbpusd(get(ECB_URL)))
            if b:
                b["source"] = label
                break
        except Exception as e:
            print(f"Brent from {url}: {e}")
    if b:
        brent = b
    else:
        errors.append("Crude price: no source answered")
    fc = forecast(brent, today)

    latest = [(s["name"], s["history"][max(s["history"])]) for s in stations if s["history"]]
    low = min(p for _, p in latest) if latest else None
    now_iso = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    data = {
        # Only counts as a check if most stations were really read; otherwise the page shows the older time and warns.
        "updated": now_iso if read >= 3 or not old.get("updated") else old["updated"],
        "attempted": now_iso,
        "stationsRead": read,
        "cheapest": {"price": low, "stations": [n for n, p in latest if low is not None and abs(p - low) < 0.05]},
        "stations": stations, "brent": brent, "forecast": fc, "errors": errors,
    }
    with open(DATA, "w") as f:
        json.dump(data, f, indent=1)
    print(f"read {read}/5 stations, cheapest {low}, errors: {errors}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
