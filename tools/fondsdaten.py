#!/usr/bin/env python3
"""Fragt Fondsdaten lokal ab und schreibt eine Importdatei für ETFCockpit.

Das Werkzeug läuft auf dem Rechner des Anwenders, nicht zentral. Es liest die
Holdings beim Emittenten (iShares, Vanguard, SPDR, Xtrackers, Amundi, Invesco)
und leitet daraus Länder, Sektoren, Top-Positionen, Positionszahl und Währungen
ab. justETF wird nur mit --justetf ergänzend abgefragt, wenn der Emittent keine
Länder oder Sektoren liefert.

Beispiele:
  python3 tools/fondsdaten.py IE00B5BMR087 IE00B4L5Y983
  python3 tools/fondsdaten.py --portfolio depot.portfolio
  python3 tools/fondsdaten.py --file isins.txt --out fondsdaten.json
  echo IE00B5BMR087 | python3 tools/fondsdaten.py -
"""

import argparse
import json
import re
import sys
import threading
import time
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor

try:
    from ucits_etf_issuer_holdings import get_holdings
except ImportError:  # pragma: no cover - Hinweis statt Absturz
    get_holdings = None

try:
    import pycountry

    def country_name(code):
        if not code:
            return ""
        c = pycountry.countries.get(alpha_2=code)
        return c.name if c else code
except ImportError:  # pragma: no cover
    def country_name(code):
        return code or ""

import httpx

ISIN_RE = re.compile(r"\b([A-Z]{2}[A-Z0-9]{9}[0-9])\b")
JUSTETF_URL = "https://www.justetf.com/en/etf-profile.html?isin={isin}"
JUSTETF_COUNTRY_RE = re.compile(
    r'tl_etf-holdings_countries_value_name">([^<]+)</td>.*?'
    r'tl_etf-holdings_countries_value_percentage">([\d.,]+)%', re.S)
JUSTETF_TOP_RE = re.compile(
    r'tl_etf-holdings_top-holdings_link_name"[^>]*title="([^"]+)".*?'
    r'tl_etf-holdings_top-holdings_value_percentage">([\d.,]+)%', re.S)
JUSTETF_SECTOR_RE = re.compile(
    r'tl_etf-holdings_sectors_value_name">([^<]+)</td>.*?'
    r'tl_etf-holdings_sectors_value_percentage">([\d.,]+)%', re.S)
JUSTETF_COUNT_RE = re.compile(
    r'tl_etf-holdings_top-holdings_count">out of ([\d,.]+)', re.I)
HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36",
    "Accept-Language": "en",
}
PLACEHOLDER = {"", "unbekannt", "unknown", "n/a", "na", "-", "–"}

_justetf_lock = threading.Lock()
_justetf_last = 0.0


def real_weights(pairs):
    out = []
    for name, weight in pairs:
        label = str(name or "").strip()
        try:
            value = float(weight)
        except (TypeError, ValueError):
            continue
        if not label or label.lower() in PLACEHOLDER or not value > 0:
            continue
        out.append((label, value))
    return out


def round_map(pairs):
    return {name: round(value, 4) for name, value in real_weights(pairs)}


def top_list(holdings, limit):
    rows = sorted(holdings, key=lambda h: float(h.weight), reverse=True)[:limit]
    return [{"name": str(h.name or h.ticker or h.isin or "").strip(),
             "weight": round(float(h.weight), 4)}
            for h in rows if float(h.weight) > 0]


def fetch_justetf(isin):
    global _justetf_last
    with _justetf_lock:
        wait = 1.0 - (time.time() - _justetf_last)
        if wait > 0:
            time.sleep(wait)
        try:
            with httpx.Client(headers=HTTP_HEADERS, timeout=30,
                              follow_redirects=True) as client:
                resp = client.get(JUSTETF_URL.format(isin=isin))
        finally:
            _justetf_last = time.time()
    if resp.status_code in (403, 429):
        raise RuntimeError("justETF blockiert (HTTP %d) – bitte später erneut versuchen"
                           % resp.status_code)
    resp.raise_for_status()
    countries = round_map((n.strip().replace("&amp;", "&"),
                           p.replace(",", ".")) for n, p in JUSTETF_COUNTRY_RE.findall(resp.text))
    sectors = round_map((n.strip().replace("&amp;", "&"),
                         p.replace(",", ".")) for n, p in JUSTETF_SECTOR_RE.findall(resp.text))
    top = [(n.replace("&amp;", "&"), p.replace(",", "."))
           for n, p in JUSTETF_TOP_RE.findall(resp.text)]
    count = JUSTETF_COUNT_RE.search(resp.text)
    return {
        "countries": countries,
        "sectors": sectors,
        "top10": [{"name": n, "weight": round(float(p), 4)} for n, p in top[:10]],
        "positions": int(count.group(1).replace(",", "").replace(".", "")) if count else None,
        "as_of": "",
        "source": "justETF",
    }


def fetch_issuer(isin):
    fund = get_holdings(isin)
    countries = [(country_name(code), w) for code, w in real_weights(fund.weights_by("country"))]
    sectors = real_weights(fund.weights_by("sector"))
    return {
        "name": getattr(fund, "name", "") or "",
        "countries": round_map(countries),
        "sectors": round_map(sectors),
        "top10": top_list(fund.holdings, 10),
        "top100": top_list(fund.holdings, 100),
        "positions": len(fund.holdings),
        "currencies": round_map(fund.weights_by("currency")),
        "as_of": fund.as_of or "",
        "source": "Emittent",
    }


def collect(isin, use_justetf):
    """Länder/Sektoren beim Emittenten holen, fehlende Teile optional aus justETF."""
    data = fetch_issuer(isin)
    missing = not data["countries"] or not data["sectors"]
    if missing and use_justetf:
        try:
            fallback = fetch_justetf(isin)
        except Exception as exc:  # noqa: BLE001 - Hinweis und weiter
            print("  justETF nicht nutzbar: %s" % exc, file=sys.stderr)
            fallback = None
        if fallback:
            if not data["countries"]:
                data["countries"] = fallback["countries"]
                data["as_of"] = ""
                data["source"] = "justETF"
            if not data["sectors"]:
                data["sectors"] = fallback["sectors"]
            if not data["top10"]:
                data["top10"] = fallback["top10"]
            if not data["positions"]:
                data["positions"] = fallback["positions"]
    if not data["countries"]:
        raise RuntimeError("keine Länderangaben (Emittent liefert keine)"
                           + ("" if use_justetf else "; --justetf probieren"))
    if not data["sectors"]:
        print("  Hinweis: keine Sektorangaben – später in der App nachtragen",
              file=sys.stderr)
    return data


def read_isins(args):
    found = []
    if args.portfolio:
        text = open(args.portfolio, encoding="utf-8", errors="replace").read()
        found += ISIN_RE.findall(text)
    if args.file:
        text = open(args.file, encoding="utf-8", errors="replace").read()
        found += ISIN_RE.findall(text)
    for token in args.isins:
        if token == "-":
            found += ISIN_RE.findall(sys.stdin.read())
        else:
            found += ISIN_RE.findall(token.upper())
    seen, unique = set(), []
    for isin in found:
        if isin not in seen:
            seen.add(isin)
            unique.append(isin)
    return unique


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("isins", nargs="*", help="ISINs; '-' liest sie aus der Standardeingabe")
    parser.add_argument("--file", help="Datei mit ISINs (eine oder mehrere je Zeile)")
    parser.add_argument("--portfolio", help="Portfolio-Performance-Datei; ISINs werden daraus gelesen")
    parser.add_argument("--out", default="fondsdaten.json", help="Zieldatei (Standard: fondsdaten.json)")
    parser.add_argument("--justetf", action="store_true",
                        help="fehlende Länder/Sektoren aus justETF ergänzen (langsam, ggf. 403)")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--yes", action="store_true", help="ohne Rückfrage starten")
    args = parser.parse_args()

    if get_holdings is None:
        print("Fehlendes Paket: pip install -r tools/requirements.txt", file=sys.stderr)
        return 2
    isins = read_isins(args)
    if not isins:
        print("Keine ISIN gefunden. Beispiele:\n"
              "  python3 tools/fondsdaten.py IE00B5BMR087\n"
              "  python3 tools/fondsdaten.py --portfolio depot.portfolio\n"
              "  python3 tools/fondsdaten.py --file isins.txt", file=sys.stderr)
        return 2
    if args.limit:
        isins = isins[:args.limit]
    print("%d Wertpapiere, Ausgabe nach %s%s" % (
        len(isins), args.out, " (mit justETF-Ergänzung)" if args.justetf else ""))
    if not args.yes and sys.stdin.isatty():
        if input("Fortfahren? [j/N] ").strip().lower() not in ("j", "ja", "y", "yes"):
            return 1

    funds_l, funds_d, errors = {}, {}, []
    lock = threading.Lock()

    def work(isin):
        try:
            data = collect(isin, args.justetf)
        except Exception as exc:  # noqa: BLE001
            with lock:
                errors.append((isin, str(exc)))
            print("  Fehler: %s" % exc, file=sys.stderr)
            return
        with lock:
            funds_l[isin] = {
                "name": data.get("name") or isin,
                "as_of": data.get("as_of") or "",
                "source": data.get("source") or "Emittent",
                "countries": data["countries"],
            }
            funds_d[isin] = {
                "name": data.get("name") or isin,
                "as_of": data.get("as_of") or "",
                "source": data.get("source") or "Emittent",
                "positions": data.get("positions"),
                "top10": data.get("top10") or [],
                "top100": data.get("top100") or data.get("top10") or [],
                "sectors": data.get("sectors") or {},
                "currencies": data.get("currencies") or {},
            }
            print("  ok: %d Länder, %d Sektoren" % (
                len(data["countries"]), len(data.get("sectors") or {})))

    if args.workers > 1:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(work, isins))
    else:
        for isin in isins:
            work(isin)

    if not funds_l:
        print("Keine Daten abgerufen.", file=sys.stderr)
        return 1
    stamp = int(time.time() * 1000)
    payload = {
        "app": "etf-cockpit",
        "kind": "fondsdaten",
        "v": 1,
        "ts": stamp,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0)
                                 .isoformat().replace("+00:00", "Z"),
        "l": {"ts": stamp, "gen": "", "funds": funds_l},
        "d": {"ts": stamp, "gen": "", "funds": funds_d},
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    print("%d Wertpapiere geschrieben: %s (%d Fehler)" % (
        len(funds_l), args.out, len(errors)))
    print("In der App unter „Daten importieren“ → „Fondsdaten importieren“ einlesen.")
    for isin, reason in errors[:10]:
        print("  %s: %s" % (isin, reason[:120]), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
