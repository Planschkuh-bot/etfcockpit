# Werkzeuge

- `check_pp_scale.js` – prüft die Skalierung ganzzahliger Portfolio-Performance-
  Werte (10⁸) in `index.html`.
- `check_pp_xml.js` – liest die Fixtures aus `fixtures/` durch `ppXmlToCsv` und
  vergleicht Stückzahl und Preis beider Schreibweisen.

Beide Prüfungen laufen ohne Zusatzpakete mit Node (`node tools/check_pp_xml.js`)
oder mit dem JavaScriptCore-CLI unter macOS (`jsc tools/check_pp_xml.js`).

Die früheren Skripte zum Abruf von Emittenten- und justETF-Daten wurden
entfernt: Fondsdaten werden nicht mehr automatisch beschafft oder
veröffentlicht.
