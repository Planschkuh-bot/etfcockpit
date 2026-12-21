# Werkzeuge

- `update_laender.py` – ruft Länder-, Sektor- und Top-Daten der ETFs ab, schreibt
  `data/etf_alle.csv`, `data/laender.json` und `data/fund_details.json`
  (Details siehe `data/README.md`).
- `export_full_holdings.py` – vollständige Holdings der Emittenten-ETFs als
  gzip-Shards unter `data/holdings/`.
- `check_pp_scale.js` – prüft die Skalierung ganzzahliger Portfolio-Performance-
  Werte (10⁸) in `index.html`.
- `check_pp_xml.js` – liest die Fixtures aus `fixtures/` durch `ppXmlToCsv` und
  vergleicht Stückzahl und Preis beider Schreibweisen.

Prüfungen laufen ohne Zusatzpakete mit Node (`node tools/check_pp_xml.js`)
oder mit dem JavaScriptCore-CLI unter macOS (`jsc tools/check_pp_xml.js`).
