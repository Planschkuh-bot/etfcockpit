"""Aktualisiert Länderaufteilung in etf_alle.csv und erzeugt laender.json.

Quelle der Holdings sind die Emittenten (iShares, Vanguard, SPDR, Xtrackers,
Amundi, Invesco) über ucits-etf-issuer-holdings.

Beispiele:
  python tools/update_laender.py --refresh          # alle ETFs neu abrufen
  python tools/update_laender.py                    # nur fehlende/n.a. Zeilen
  python tools/update_laender.py --limit 10         # zum Testen
"""

import argparse
import csv
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import httpx
from ucits_etf_issuer_holdings import get_holdings

try:
    import pycountry

    def country_name(code):
        if not code:
            return "Unbekannt"
        c = pycountry.countries.get(alpha_2=code)
        return c.name if c else code
except ImportError:
    def country_name(code):
        return code or "Unbekannt"

COLUMNS = ["Laender_Anzahl", "Laender_Stand", "Laender_Aufteilung"]
NOT_AVAILABLE = "n/a"
JUSTETF_URL = "https://www.justetf.com/en/etf-profile.html?isin={isin}"
JUSTETF_COUNTRY_RE = re.compile(
    r'tl_etf-holdings_countries_value_name">([^<]+)</td>.*?'
    r'tl_etf-holdings_countries_value_percentage">([\d.,]+)%',
    re.S,
)
JUSTETF_MIN_INTERVAL = 1.0
_justetf_lock = threading.Lock()
_justetf_last = 0.0
HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36",
    "Accept-Language": "en",
}


def parse_args():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv", default=os.path.join(root, "data", "etf_alle.csv"))
    p.add_argument("--json", default=os.path.join(root, "data", "laender.json"))
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--refresh", action="store_true",
                   help="alle ETFs neu abrufen statt nur fehlende")
    p.add_argument("--limit", type=int, default=0, help="nur die ersten N Zeilen")
    p.add_argument("--match", default="", help="nur ETFs mit Text im Namen")
    return p.parse_args()


def read_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh, delimiter=";")
        return list(reader.fieldnames or []), list(reader)


def write_csv(path, fields, rows):
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, delimiter=";",
                                quoting=csv.QUOTE_MINIMAL, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp, path)


def format_pairs(pairs):
    pairs = sorted(pairs, key=lambda x: -x[1])
    return "; ".join(f"{name}:{w:.2f}%" for name, w in pairs if w >= 0.005)


def format_countries(weights):
    return format_pairs([(country_name(code), float(w)) for code, w in weights])


def fetch_justetf(isin):
    """UBS ETFs: the issuer blocks automated access, so use justETF's country table."""
    global _justetf_last
    with _justetf_lock:
        wait = JUSTETF_MIN_INTERVAL - (time.time() - _justetf_last)
        if wait > 0:
            time.sleep(wait)
        try:
            with httpx.Client(headers=HTTP_HEADERS, timeout=30,
                              follow_redirects=True) as client:
                resp = client.get(JUSTETF_URL.format(isin=isin))
                resp.raise_for_status()
        finally:
            _justetf_last = time.time()
    pairs = []
    for name, pct in JUSTETF_COUNTRY_RE.findall(resp.text):
        name = name.strip()
        name = name.replace("&amp;", "&")
        try:
            pairs.append((name, float(pct.replace(",", "."))))
        except ValueError:
            continue
    if not pairs:
        raise ValueError("keine Länderdaten bei justETF")
    return {
        "Laender_Anzahl": str(len(pairs)),
        "Laender_Stand": "",
        "Laender_Aufteilung": format_pairs(pairs),
    }


def fetch(row):
    isin = row["ISIN"].strip().upper()
    try:
        fund = get_holdings(isin)
        weights = list(fund.weights_by("country"))
        return {
            "Laender_Anzahl": str(len(weights)),
            "Laender_Stand": fund.as_of or "",
            "Laender_Aufteilung": format_countries(weights),
        }
    except Exception:
        if "ubs" not in row.get("Name", "").lower():
            raise
        return fetch_justetf(isin)


def has_data(row):
    value = row.get("Laender_Aufteilung", "")
    return bool(value) and value != NOT_AVAILABLE


def needs_update(row, refresh, match=""):
    if not row.get("ISIN"):
        return False
    if match and match.lower() not in row.get("Name", "").lower():
        return False
    if refresh:
        return True
    return not has_data(row)


def update_rows(rows, workers, refresh, limit, match=""):
    todo = [r for r in rows if needs_update(r, refresh, match)]
    if limit:
        todo = todo[:limit]
    if not todo:
        return 0, 0

    start = time.time()
    done = failed = 0
    failures = []
    pending = {}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        queue = iter(todo)
        while True:
            while len(pending) < workers:
                try:
                    row = next(queue)
                except StopIteration:
                    break
                pending[pool.submit(fetch, row)] = row
            if not pending:
                break
            time.sleep(0.2)
            for fut in [f for f in pending if f.done()]:
                row = pending.pop(fut)
                isin = row["ISIN"].strip().upper()
                try:
                    row.update(fut.result())
                    done += 1
                except Exception as exc:
                    failed += 1
                    failures.append((isin, f"{type(exc).__name__}: {exc}"))
                    if not has_data(row):
                        row.update({"Laender_Anzahl": "", "Laender_Stand": "",
                                    "Laender_Aufteilung": NOT_AVAILABLE})
                if (done + failed) % 100 == 0:
                    rate = (done + failed) / max(time.time() - start, 0.01)
                    print(f"{done + failed} verarbeitet, {done} ok, {failed} Fehler, "
                          f"{rate:.1f}/s", file=sys.stderr)

    for isin, reason in failures[:20]:
        print(f"{isin}: {reason[:160]}", file=sys.stderr)
    if len(failures) > 20:
        print(f"... {len(failures) - 20} weitere Fehler", file=sys.stderr)
    print(f"Abruf fertig: {done} aktualisiert, {failed} fehlgeschlagen, "
          f"{round(time.time() - start)} s", file=sys.stderr)
    return done, failed


def parse_allocation(value):
    countries = {}
    for part in value.split("; "):
        if not part:
            continue
        name, pct = part.rsplit(":", 1)
        try:
            countries[name] = round(float(pct.rstrip("%")), 4)
        except ValueError:
            continue
    return countries


def build_json(rows):
    funds = {}
    for row in rows:
        isin = row.get("ISIN", "").strip().upper()
        if not isin or not has_data(row):
            continue
        funds[isin] = {
            "name": row.get("Name", ""),
            "as_of": row.get("Laender_Stand", ""),
            "countries": parse_allocation(row["Laender_Aufteilung"]),
        }
    return {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0)
                        .isoformat().replace("+00:00", "Z"),
        "count": len(funds),
        "funds": funds,
    }


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
        fh.write("\n")
    os.replace(tmp, path)


def main():
    args = parse_args()
    fields, rows = read_rows(args.csv)
    for col in COLUMNS:
        if col not in fields:
            fields.append(col)
    for row in rows:
        for col in COLUMNS:
            row.setdefault(col, "")

    print(f"{len(rows)} Zeilen aus {args.csv}", file=sys.stderr)
    update_rows(rows, args.workers, args.refresh, args.limit, args.match)
    write_csv(args.csv, fields, rows)

    data = build_json(rows)
    write_json(args.json, data)
    size = os.path.getsize(args.json)
    print(f"{data['count']} ETFs in {args.json} ({size / 1024:.0f} KB)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
