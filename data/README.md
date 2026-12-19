# Länderaufteilungs-Daten

- `etf_alle.csv` – Quelle: alle ETFs mit ISIN, Ticker, TER, Volumen und den
  Spalten `Laender_Anzahl`, `Laender_Stand`, `Laender_Aufteilung`.
- `laender.json` – daraus erzeugt, für die App gedacht:
  `{ "generated_at": ..., "count": ..., "funds": { "<ISIN>": { "name": ..., "as_of": ..., "countries": { "<Land>": <Prozent> } } } }`

Aktualisierung: GitHub Action `.github/workflows/update-laender.yml` läuft
monatlich am 6. um 04:00 UTC (Monatsend-Holdings sind dann bei den Emittenten
veröffentlicht) oder manuell per „Run workflow“. Das Skript
`tools/update_laender.py --refresh` ruft die Holdings aller ETFs neu ab,
schreibt die CSV und erzeugt die JSON. Fehlgeschlagene Abrufe behalten die
bisherigen Werte; ohne bisherige Werte wird `n/a` gesetzt.

UBS-ETFs werden nicht von `ucits-etf-issuer-holdings` unterstützt; für sie
liest das Skript die Länderaufteilung aus der justETF-Profilseite (maximal
ein Abruf pro Sekunde). justETF fasst kleine Positionen als „Other“ zusammen
und nennt kein Holdings-Datum, daher bleibt `Laender_Stand` dort leer.
