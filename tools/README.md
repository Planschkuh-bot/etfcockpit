# Werkzeuge

- `fondsdaten.py` – fragt Fondsdaten (Länder, Sektoren, Top-Positionen,
  Positionszahl, Währungen) **lokal** beim Emittenten ab und schreibt eine
  JSON-Datei, die im Overlay „Zusammensetzung nachtragen“ über „JSON einlesen“
  übernommen wird. Voraussetzung: Python 3.10+ und
  `pip install -r tools/requirements.txt`.

  ```bash
  python3 tools/fondsdaten.py IE00B5BMR087 IE00B4L5Y983
  python3 tools/fondsdaten.py --portfolio depot.portfolio --justetf
  python3 tools/fondsdaten.py --file isins.txt --out fondsdaten.json
  echo IE00B5BMR087 | python3 tools/fondsdaten.py -
  ```

  Standardmäßig werden nur Emittenten-Holdings gelesen. `--justetf` ergänzt
  fehlende Länder oder Sektoren aus dem justETF-Profil (max. ein Abruf pro
  Sekunde, ggf. 403/429). Das Werkzeug läuft auf dem eigenen Rechner und lädt
  nichts in ein Repository. Alternativ erzeugt man denselben JSON-Inhalt ohne
  Programm: Im Overlay „Prompt kopieren“ drücken, den Prompt bei einer KI
  einfügen und deren Antwort (Text oder JSON-Datei, Top 100 inklusive) über
  „JSON einlesen“ übernehmen. Der Prompt nennt die Quellen-Reihenfolge
  (Emittent, Index-Factsheet, Aggregatoren) und fragt Quelle samt URL ab.

- `check_pp_scale.js` – prüft die Skalierung ganzzahliger Portfolio-Performance-
  Werte (10⁸) in `index.html`.
- `check_pp_xml.js` – liest die Fixtures aus `fixtures/` durch `ppXmlToCsv` und
  vergleicht Stückzahl und Preis beider Schreibweisen.

Die Prüfungen laufen ohne Zusatzpakete mit Node (`node tools/check_pp_xml.js`)
oder mit dem JavaScriptCore-CLI unter macOS (`jsc tools/check_pp_xml.js`).

## Fertige Programme (.exe / macOS / Linux)

Statt Python zu installieren, kannst du eine fertige Datei verwenden. Sie wird
beim Anwender gebaut bzw. über GitHub Actions erzeugt, nicht im Repository
abgelegt:

- GitHub → *Actions* → **Build fondsdaten binaries** → *Run workflow*.
- Nach dem Lauf stehen die Artifacts `fondsdaten-windows` (`.exe`),
  `fondsdaten-macos` und `fondsdaten-linux` zum Download bereit.

Lokal bauen (jeweils auf dem Zielsystem, PyInstaller kann nicht
plattformübergreifend kompilieren):

```bash
pip install -r tools/requirements.txt pyinstaller
cd tools
pyinstaller --onefile --name fondsdaten --collect-all pycountry \
  --collect-all ucits_etf_issuer_holdings --collect-all certifi fondsdaten.py
```

Aufruf der fertigen Datei identisch zum Skript, z. B.:

```text
fondsdaten.exe --portfolio depot.portfolio --justetf
```

Die Windows-Datei ist nicht signiert; SmartScreen kann beim ersten Start
warnen („Weitere Informationen“ → „Trotzdem ausführen“).
