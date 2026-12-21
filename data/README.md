# Daten

Dieses Repository enthält **keine** Fondsdaten mehr. Länder-, Sektor- und
Top-Positionsangaben werden nicht mehr zentral erzeugt, committet oder
ausgeliefert; die App ruft sie auch nicht im Netz ab.

- Länder, Sektoren und Top-Positionen erfasst jeder Anwender selbst über
  „Nachtragen“ im Bereich „Regionale Verteilung“ (je Wertpapier, gespeichert im
  Browser und in der Depotbuch-Sicherung).
- Optional erzeugen zwei Wege dieselben Angaben lokal: „Prompt kopieren“ im
  Overlay „Zusammensetzung nachtragen“ liefert eine Wertpapierliste samt
  Anweisung und JSON-Format für eine KI (Antwort über „JSON einlesen“), oder
  `tools/fondsdaten.py` fragt die Holdings beim Emittenten ab. Beides bleibt
  beim Anwender.
  Für Windows/macOS/Linux gibt es zusätzlich fertige Programme über den
  Workflow „Build fondsdaten binaries“ (Artifacts, kein Download im Repo).
- Bereits geladene Angaben bleiben im Browser-Speicher (`cockpit-comp`) und in
  bestehenden Depotbuch-Dateien erhalten; sie werden nur nicht mehr
  aktualisiert.
- Frühere Auslieferungen (GitHub, jsDelivr, Forks, Archive) lassen sich nicht
  zurückholen. Neue Daten entstehen nicht mehr im Repo.

Hintergrund: Holdings- und Länderdaten der Emittenten und von justETF sind
urheber- bzw. datenbankrechtlich geschützt; eine Weiterverbreitung bräuchte eine
schriftliche Erlaubnis.
