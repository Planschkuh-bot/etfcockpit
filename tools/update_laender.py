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

COLUMNS = ["Laender_Anzahl", "Laender_Stand", "Laender_Aufteilung",
           "Laender_Quelle", "Laender_Status", "Anzahl_Positionen",
           "Top10_Holdings", "Top100_Holdings", "Sektoren", "Waehrungen"]
DETAIL_COLUMNS = ["Anzahl_Positionen", "Top10_Holdings", "Top100_Holdings",
                  "Sektoren", "Waehrungen"]
NOT_AVAILABLE = "n/a"
PLACEHOLDER_NAMES = {"", "unbekannt", "unknown", "n/a", "na", "-", "–"}

NO_HOLDINGS_RE = re.compile(
    r"\b(bitcoin|ethereum|ether|crypto|ripple|xrp|solana|cardano|polkadot|"
    r"avalanche|chainlink|dogecoin|staked|staking)\b"
    r"|\b(etp|etc)\b"
    r"|\b(gold|silver|platinum|palladium) bullion\b"
    r"|\bphysical (gold|silver|platinum|palladium|copper|oil|brent|wti|"
    r"natural gas|commodities)\b"
    r"|\bxetra-gold\b|\beuwax gold\b"
    r"|\b(2x|3x|5x)\b|\bleveraged?\b|\binverse\b|\bvix\b|\bvolatility\b"
    r"|\bdaily (long|short)\b|\bwti crude\b|\bcrude oil\b|\bnatural gas\b"
    r"|\b(commodity|commodities|crude|brent|gasoline|heating oil|agricultur\w*|"
    r"livestock|carbon|emissions)\b",
    re.I,
)
EQUITY_HINT_RE = re.compile(r"\b(equity|equities|miners|producers|oil & gas)\b", re.I)


JUSTETF_URL = "https://www.justetf.com/en/etf-profile.html?isin={isin}"
JUSTETF_COUNTRY_RE = re.compile(
    r'tl_etf-holdings_countries_value_name">([^<]+)</td>.*?'
    r'tl_etf-holdings_countries_value_percentage">([\d.,]+)%',
    re.S,
)
JUSTETF_TOP_RE = re.compile(
    r'tl_etf-holdings_top-holdings_link_name"[^>]*title="([^"]+)".*?'
    r'tl_etf-holdings_top-holdings_value_percentage">([\d.,]+)%',
    re.S,
)
JUSTETF_SECTOR_RE = re.compile(
    r'tl_etf-holdings_sectors_value_name">([^<]+)</td>.*?'
    r'tl_etf-holdings_sectors_value_percentage">([\d.,]+)%',
    re.S,
)
JUSTETF_COUNT_RE = re.compile(
    r'tl_etf-holdings_top-holdings_count">out of ([\d,.]+)', re.I)
JUSTETF_MIN_INTERVAL = 1.0
JUSTETF_BLOCK_SECONDS = 1800
_justetf_lock = threading.Lock()
_justetf_last = 0.0
_justetf_blocked_until = 0.0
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
    p.add_argument("--no-fetch", action="store_true", help="nur CSV/JSON neu schreiben")
    p.add_argument("--details-only", action="store_true",
                   help="nur Emittenten-ETFs ohne Detaildaten abrufen")
    p.add_argument("--no-justetf", action="store_true",
                   help="justETF-Fallback deaktivieren")
    p.add_argument("--issuer-only", action="store_true",
                   help="nur ETFs mit Emittenten-Daten aktualisieren")
    p.add_argument("--justetf-details", action="store_true",
                   help="nur justETF-ETFs ohne Detaildaten abrufen")
    p.add_argument("--details",
                   default=os.path.join(root, "data", "fund_details.json"))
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


def clean_text(value):
    return re.sub(r"[;\r\n]+", " ", str(value or "")).strip()


def real_weights(pairs):
    """Gewichte ohne leere oder unbestimmte Schlüssel (Invesco liefert keine Länder)."""
    out = []
    for name, weight in pairs:
        label = str(name or "").strip()
        try:
            value = float(weight)
        except (TypeError, ValueError):
            continue
        if not label or label.lower() in PLACEHOLDER_NAMES or not value > 0:
            continue
        out.append((label, value))
    return out


def format_pairs(pairs):
    pairs = sorted(((clean_text(name), float(w)) for name, w in pairs
                    if clean_text(name) and float(w) >= 0.005),
                   key=lambda x: -x[1])
    return "; ".join(f"{name}:{w:.2f}%" for name, w in pairs)


def format_top(holdings, limit=10):
    top = sorted(holdings, key=lambda h: h.weight, reverse=True)[:limit]
    return "; ".join(
        f"{clean_text(h.name or h.ticker or h.isin)}:{float(h.weight):.2f}%"
        for h in top if float(h.weight) > 0
    )


def format_countries(weights):
    return format_pairs([(country_name(code), float(w)) for code, w in real_weights(weights)])


def no_holdings_reason(name):
    if not name:
        return ""
    if EQUITY_HINT_RE.search(name) and not re.search(
            r"\betp\b|\betc\b|bitcoin|ethereum", name, re.I):
        return ""
    m = NO_HOLDINGS_RE.search(name)
    return (m.group(1) or m.group(0)).lower() if m else ""


def fetch_justetf(isin):
    """UBS ETFs: the issuer blocks automated access, so use justETF's country table."""
    global _justetf_last, _justetf_blocked_until
    with _justetf_lock:
        if time.time() < _justetf_blocked_until:
            raise RuntimeError("justETF vorübergehend gesperrt (403/429)")
        resp = None
        for attempt in range(3):
            wait = JUSTETF_MIN_INTERVAL - (time.time() - _justetf_last)
            if wait > 0:
                time.sleep(wait)
            try:
                with httpx.Client(headers=HTTP_HEADERS, timeout=30,
                                  follow_redirects=True) as client:
                    resp = client.get(JUSTETF_URL.format(isin=isin))
                _justetf_last = time.time()
                if resp.status_code in (403, 429):
                    if attempt < 1:
                        time.sleep(20)
                        continue
                    _justetf_blocked_until = time.time() + JUSTETF_BLOCK_SECONDS
                    resp.raise_for_status()
                resp.raise_for_status()
                break
            finally:
                _justetf_last = time.time()
        if resp is None:
            raise RuntimeError("kein justETF-Abruf möglich")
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
    top = [(name.replace("&amp;", "&"), float(pct.replace(",", ".")))
           for name, pct in JUSTETF_TOP_RE.findall(resp.text)]
    sectors = [(name.strip().replace("&amp;", "&"), float(pct.replace(",", ".")))
               for name, pct in JUSTETF_SECTOR_RE.findall(resp.text)]
    count = JUSTETF_COUNT_RE.search(resp.text)
    return {
        "Laender_Anzahl": str(len(pairs)),
        "Laender_Stand": "",
        "Laender_Aufteilung": format_pairs(pairs),
        "Laender_Quelle": "justETF",
        "Laender_Status": "ok",
        "Anzahl_Positionen": count.group(1).replace(",", "").replace(".", "")
                             if count else "",
        "Top10_Holdings": format_pairs(top[:10]),
        "Sektoren": format_pairs(sectors),
        "Waehrungen": "",
    }


def fetch(row, allow_justetf=True):
    isin = row["ISIN"].strip().upper()
    name = row.get("Name", "")
    reason = no_holdings_reason(name)
    if reason and not has_data(row):
        return {
            "Laender_Anzahl": "",
            "Laender_Stand": "",
            "Laender_Aufteilung": NOT_AVAILABLE,
            "Laender_Quelle": "",
            "Laender_Status": "keine_holdings",
            "Anzahl_Positionen": "",
            "Top10_Holdings": "",
            "Top100_Holdings": "",
            "Sektoren": "",
            "Waehrungen": "",
        }
    try:
        fund = get_holdings(isin)
    except Exception:
        if not allow_justetf:
            raise
        return fetch_justetf(isin)

    countries = real_weights(fund.weights_by("country"))
    sectors = real_weights(fund.weights_by("sector"))
    fallback = None
    if not countries or not sectors:
        if allow_justetf:
            try:
                fallback = fetch_justetf(isin)
            except Exception:
                fallback = None
        if not countries and not fallback:
            raise ValueError("Emittent ohne Länderaufteilung")

    data = {
        "Laender_Anzahl": str(len(countries)),
        "Laender_Stand": fund.as_of or "",
        "Laender_Aufteilung": format_countries(countries),
        "Laender_Quelle": "Emittent",
        "Laender_Status": "ok",
        "Anzahl_Positionen": str(len(fund.holdings)),
        "Top10_Holdings": format_top(fund.holdings),
        "Top100_Holdings": format_top(fund.holdings, 100),
        "Sektoren": format_pairs(sectors),
        "Waehrungen": format_pairs(fund.weights_by("currency")),
    }
    if fallback:
        if not countries:
            data["Laender_Anzahl"] = fallback["Laender_Anzahl"]
            data["Laender_Aufteilung"] = fallback["Laender_Aufteilung"]
            data["Laender_Quelle"] = "justETF"
            data["Laender_Stand"] = ""
        if not sectors:
            data["Sektoren"] = fallback["Sektoren"]
        for key in ("Top10_Holdings", "Top100_Holdings", "Anzahl_Positionen"):
            if not data[key]:
                data[key] = fallback[key]
    if not data["Laender_Aufteilung"] or not data["Sektoren"]:
        data["Laender_Status"] = "unvollstaendig"
    return data


def has_data(row):
    value = row.get("Laender_Aufteilung", "")
    if not value or value == NOT_AVAILABLE:
        return False
    return bool(parse_allocation(value))


def needs_update(row, refresh, match=""):
    if not row.get("ISIN"):
        return False
    if match and match.lower() not in row.get("Name", "").lower():
        return False
    if refresh:
        return True
    if row.get("Laender_Quelle") == "Emittent" and not row.get("Top100_Holdings"):
        return True
    if row.get("Laender_Status") == "keine_holdings":
        return False
    if row.get("Laender_Status") == "unvollstaendig":
        return True
    return not has_data(row) or row.get("Laender_Status") == "abruf_fehler"


def update_rows(rows, workers, refresh, limit, match="", details_only=False,
                issuer_only=False, allow_justetf=True, justetf_details=False):
    if justetf_details:
        todo = [r for r in rows if r.get("Laender_Quelle") == "justETF"
                and not r.get("Top10_Holdings")]
    elif details_only:
        todo = [r for r in rows if r.get("Laender_Quelle") == "Emittent"
                and not r.get("Top100_Holdings")]
    elif issuer_only:
        todo = [r for r in rows
                if r.get("Laender_Quelle") == "Emittent"
                or (not has_data(r)
                    and r.get("Laender_Quelle") != "justETF"
                    and r.get("Laender_Status") != "keine_holdings")]
        todo = [r for r in todo if needs_update(r, refresh, match)]
    else:
        todo = [r for r in rows if needs_update(r, refresh, match)]
    todo.sort(key=has_data)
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
                pending[pool.submit(fetch, row, allow_justetf)] = row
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
                    no_source = "keine Länderdaten" in str(exc)
                    status = "keine_holdings" if no_source else "abruf_fehler"
                    if not has_data(row):
                        row.update({
                            "Laender_Anzahl": "",
                            "Laender_Stand": "",
                            "Laender_Aufteilung": NOT_AVAILABLE,
                            "Laender_Quelle": "",
                            "Laender_Status": status,
                        })
                    else:
                        row["Laender_Status"] = status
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
        name = name.strip()
        if not name or name.lower() in PLACEHOLDER_NAMES:
            continue
        try:
            weight = round(float(pct.rstrip("%")), 4)
        except ValueError:
            continue
        if weight > 0:
            countries[name] = weight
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
            "source": row.get("Laender_Quelle", ""),
            "countries": parse_allocation(row["Laender_Aufteilung"]),
        }
    return {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0)
                        .isoformat().replace("+00:00", "Z"),
        "count": len(funds),
        "funds": funds,
    }


def parse_top(value):
    out = []
    for part in value.split("; "):
        if not part:
            continue
        name, pct = part.rsplit(":", 1)
        try:
            out.append({"name": name, "weight": round(float(pct.rstrip("%")), 4)})
        except ValueError:
            continue
    return out


def build_details(rows):
    funds = {}
    for row in rows:
        isin = row.get("ISIN", "").strip().upper()
        if not isin:
            continue
        positions = row.get("Anzahl_Positionen", "").strip()
        top = row.get("Top10_Holdings", "").strip()
        if not positions and not top:
            continue
        try:
            count = int(positions) if positions else None
        except ValueError:
            count = None
        top100 = parse_top(row.get("Top100_Holdings", "") or top)
        funds[isin] = {
            "name": row.get("Name", ""),
            "as_of": row.get("Laender_Stand", ""),
            "source": row.get("Laender_Quelle", ""),
            "positions": count,
            "top10": parse_top(top) if top else top100[:10],
            "top100": top100,
            "sectors": parse_allocation(row.get("Sektoren", "")),
            "currencies": parse_allocation(row.get("Waehrungen", "")),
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
    if not args.no_fetch:
        update_rows(rows, args.workers, args.refresh, args.limit, args.match,
                    args.details_only, args.issuer_only, not args.no_justetf,
                    args.justetf_details)
    for row in rows:
        if has_data(row):
            if not row.get("Laender_Status"):
                row["Laender_Status"] = "ok"
            if not row.get("Laender_Quelle"):
                row["Laender_Quelle"] = "Emittent"
            continue
        row["Laender_Anzahl"] = ""
        row["Laender_Stand"] = ""
        row["Laender_Aufteilung"] = NOT_AVAILABLE
        if row.get("Laender_Status") not in ("keine_holdings", "unvollstaendig"):
            reason = no_holdings_reason(row.get("Name", ""))
            row["Laender_Status"] = "keine_holdings" if reason else "abruf_fehler"
    write_csv(args.csv, fields, rows)

    data = build_json(rows)
    write_json(args.json, data)
    size = os.path.getsize(args.json)
    print(f"{data['count']} ETFs in {args.json} ({size / 1024:.0f} KB)", file=sys.stderr)

    details = build_details(rows)
    write_json(args.details, details)
    dsize = os.path.getsize(args.details)
    print(f"{details['count']} ETFs in {args.details} ({dsize / 1024:.0f} KB)",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
