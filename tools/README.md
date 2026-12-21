# Werkzeuge

- `check_pp_scale.js` – prüft die Skalierung ganzzahliger Portfolio-Performance-
  Werte (10⁸) in `index.html`.
- `check_pp_xml.js` – liest die Fixtures aus `fixtures/` durch `ppXmlToCsv` und
  vergleicht Stückzahl und Preis beider Schreibweisen.

Die Prüfungen laufen ohne Zusatzpakete mit Node (`node tools/check_pp_xml.js`)
oder mit dem JavaScriptCore-CLI unter macOS (`jsc tools/check_pp_xml.js`).

Länder, Sektoren und Top-Positionen werden nicht im Repository gesammelt. Sie
werden in der App im Bereich „Regionale Verteilung“ über „Nachtragen“ erfasst;
„Prompt kopieren“ und „JSON einlesen“ übernehmen dieselben Angaben aus einer
KI-Antwort.
