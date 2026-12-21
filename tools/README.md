# Werkzeuge

- `check_pp_scale.js` – prüft die Skalierung vereinfachter Exporte.
- `check_pp_xml.js` – prüft die vereinfachten Exporte und eine Portfolio-Performance-
  XML-Datei mit Cent-Beträgen, acht Nachkommastellen bei Stückzahlen und einem
  Depotübertrag einschließlich der Spaltenzuordnung.

Die Prüfungen laufen ohne Zusatzpakete mit Node (`node tools/check_pp_xml.js`)
oder mit dem JavaScriptCore-CLI unter macOS (`jsc tools/check_pp_xml.js`).

Länder, Sektoren und Top-Positionen werden nicht im Repository gesammelt. Sie
werden in der App im Bereich „Regionale Verteilung“ über „Nachtragen“ erfasst;
„Prompt kopieren“ und „JSON einlesen“ übernehmen dieselben Angaben aus einer
KI-Antwort.
