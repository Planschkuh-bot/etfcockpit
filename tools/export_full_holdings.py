"""Schreibt die vollständigen Holdings je ETF in gehashte, gzip-gepackte Shards.

Nur ETFs mit Emittenten-Daten haben vollständige Holdings; justETF liefert
nur die Top 10. Standard: 128 Shards unter data/holdings/00.json.gz ...
7f.json.gz, damit kein einzelnes File zu groß wird und die App später nur
einen Shard laden muss.

Beispiele:
  python tools/export_full_holdings.py
  python tools/export_full_holdings.py --limit 10
  python tools/export_full_holdings.py --only-missing
"""

import argparse
import csv
import gzip
import hashlib
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from ucits_etf_issuer_holdings import get_holdings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_PATH = os.path.join(ROOT, "data", "etf_alle.csv")


def bucket_of(isin, shards):
    digest = hashlib.sha1(isin.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % shards


def holding_record(h):
    if not h.weight or h.weight <= 0:
        return None
    return {
        "n": h.name or h.ticker or h.isin or "",
        "i": h.isin or "",
        "t": h.ticker or "",
        "c": h.country or "",
        "s": h.sector or "",
        "u": h.currency or "",
        "w": round(float(h.weight), 4),
    }


def load_existing(outdir, shards):
    existing = {}
    for n in range(shards):
        path = os.path.join(outdir, f"{n:02x}.json.gz")
        if not os.path.exists(path):
            continue
        try:
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                data = json.load(fh)
            for isin in data.get("funds", {}):
                existing[isin] = n
        except (OSError, ValueError):
            continue
    return existing


def merge_shard(path, funds):
    existing = {}
    if os.path.exists(path):
        try:
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                existing = json.load(fh).get("funds", {})
        except (OSError, ValueError):
            existing = {}
    existing.update(funds)
    return {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0)
                        .isoformat().replace("+00:00", "Z"),
        "count": len(existing),
        "funds": existing,
    }


def write_shard(path, payload):
    tmp = path + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", default=CSV_PATH)
    parser.add_argument("--outdir", default=os.path.join(ROOT, "data", "holdings"))
    parser.add_argument("--shards", type=int, default=128)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--only-missing", action="store_true",
                        help="ETFs überspringen, die bereits in einem Shard stehen")
    args = parser.parse_args()

    with open(args.csv, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh, delimiter=";"))
    todo = [r for r in rows
            if r.get("Laender_Quelle") == "Emittent" and r.get("ISIN")]
    if args.only_missing:
        have = load_existing(args.outdir, args.shards)
        todo = [r for r in todo if r["ISIN"].strip().upper() not in have]
    if args.limit:
        todo = todo[:args.limit]
    print(f"{len(todo)} ETFs, {args.shards} Shards", file=sys.stderr)
    os.makedirs(args.outdir, exist_ok=True)

    lock = threading.Lock()
    buckets = {}
    done = failed = 0
    failures = []
    start = time.time()

    def work(row):
        isin = row["ISIN"].strip().upper()
        fund = get_holdings(isin)
        records = [r for r in (holding_record(h) for h in fund.holdings) if r]
        return isin, {
            "name": fund.fund_name,
            "as_of": fund.as_of or "",
            "holdings": records,
        }

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(work, row): row for row in todo}
        for i, (fut, row) in enumerate(futures.items(), start=1):
            try:
                isin, payload = fut.result()
                with lock:
                    buckets.setdefault(bucket_of(isin, args.shards), {})[isin] = payload
                done += 1
            except Exception as exc:
                failed += 1
                failures.append((row["ISIN"], f"{type(exc).__name__}: {exc}"))
            if i % 100 == 0:
                print(f"{i}/{len(todo)} verarbeitet, {done} ok, {failed} Fehler",
                      file=sys.stderr)

    for n, funds in sorted(buckets.items()):
        path = os.path.join(args.outdir, f"{n:02x}.json.gz")
        write_shard(path, merge_shard(path, funds))

    for isin, reason in failures[:10]:
        print(f"{isin}: {reason[:140]}", file=sys.stderr)
    print(f"Fertig: {done} ETFs in {len(buckets)} Shards, {failed} Fehler, "
          f"{round(time.time() - start)} s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
