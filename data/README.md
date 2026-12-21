# Länderaufteilungs-Daten

- `etf_alle.csv` – Quelle: alle ETFs mit ISIN, Ticker, TER, Volumen und den
  Spalten `Laender_Anzahl`, `Laender_Stand`, `Laender_Aufteilung`.
- `laender.json` – daraus erzeugt, für die App gedacht:
  `{ "generated_at": ..., "count": ..., "funds": { "<ISIN>": { "name": ..., "as_of": ..., "source": ..., "countries": { "<Land>": <Prozent> } } } }`
- `fund_details.json` – Detaildaten:
  `positions`, `top10` und `top100` (`[{name, weight}]`), `sectors`, `currencies`.
  Emittenten-ETFs liefern alles; für justETF-ETFs werden Top-10, Sektoren
  (Top-Werte plus „Other“) und die Positionszahl mitgelesen, aber keine
  Währungsaufteilung. justETF begrenzt Abrufe (403 nach ca. 130 Seiten),
  daher füllen sich die justETF-Details über mehrere monatliche Läufe.
- Zusätzliche Spalten in der CSV: `Laender_Quelle` (`Emittent` / `justETF`),
  `Laender_Status` (`ok`, `keine_holdings`, `abruf_fehler`) sowie
  `Anzahl_Positionen`, `Top10_Holdings`, `Top100_Holdings`, `Sektoren`,
  `Waehrungen`.
- `holdings/00.json.gz` … `7f.json.gz` – optional erzeugte vollständige
  Holdings der Emittenten-ETFs, gehasht auf 128 Shards (kompakte Felder
  `n`, `i`, `t`, `c`, `s`, `u`, `w`). Erzeugung per
  `tools/export_full_holdings.py`, im Workflow nur mit Häkchen
  „Vollständige Holdings als Shards“.

Aktualisierung: GitHub Action `.github/workflows/update-laender.yml`.

- Wöchentlich (sonntags 04:00 UTC): Emittenten-Daten neu abrufen, ohne
  justETF-Fallback (`--refresh --issuer-only --no-justetf`).
- Monatlich (6., 04:00 UTC): vollständiger Lauf inklusive justETF-Fallback
  (`--refresh`).

Manuell per „Run workflow“; ohne Häkchen bei „Vollständiger Lauf“ wird der
wöchentliche Modus verwendet. Das Skript schreibt die CSV und erzeugt beide
JSON-Dateien. Fehlgeschlagene Abrufe behalten die
bisherigen Werte; ohne bisherige Werte wird `n/a` gesetzt.

Für ETFs, die `ucits-etf-issuer-holdings` nicht abdeckt oder die der Emittent
blockt, liest das Skript die Länderaufteilung aus der justETF-Profilseite
(maximal ein Abruf pro Sekunde, Retry mit Pause bei 403/429). justETF fasst
kleine Positionen als „Other“ zusammen und nennt kein Holdings-Datum, daher
bleibt `Laender_Stand` dort leer.

Liefert ein Emittent zwar Holdings, aber keine Länder- oder Sektorangaben
(Invesco), werden die fehlenden Teile aus justETF ergänzt; Top-Positionen,
Positionszahl und Währungen bleiben vom Emittenten. Solche Zeilen haben den
Status `unvollstaendig`, solange Länder oder Sektoren fehlen, und werden im
nächsten Lauf erneut versucht. Leere oder unbestimmte Schlüssel (``,
`Unbekannt`, `unknown`, `n/a`) werden nicht als Land bzw. Sektor gespeichert;
sie gelten wie fehlende Daten. Die Warteschlange eines Laufs beginnt mit den
ETFs ohne echte Länderdaten, damit sie nicht hinter dem justETF-Limit
zurückbleiben.

Krypto-/Rohstoff-ETCs, Leveraged/Inverse-Produkte und ähnliche Vehikel ohne
Länderaufteilung werden anhand des Namens erkannt und als `keine_holdings`
geführt; transiente Abrufprobleme als `abruf_fehler` und im nächsten Lauf
erneut versucht. Bei erneutem 403/429 pausiert der justETF-Abruf für 30 Minuten,
damit der Lauf nicht in Endlos-Retries hängt. Stand: 3021 von 3652 ETFs mit
Daten (2077 Emittent, 944 justETF), 318 Abruffehlern und 313 Produkten ohne
Länderaufteilung.
