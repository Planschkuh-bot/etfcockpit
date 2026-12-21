# ETFCockpit

Web-App zur Auswertung eines ETF-Depots: Transaktionsbuch, Kurse, Renditen,
Vorabpauschale, Entnahmeplaner und Zusammensetzung (Regionen, Sektoren,
Top-Positionen). Läuft vollständig im Browser, die Daten bleiben lokal.

- App: https://planschkuh-bot.github.io/etfcockpit/
- Import: CSV/TXT, Excel (.xlsx), Portfolio-Performance-Dateien (.portfolio, XML)
- Zusammensetzung: Länder, Sektoren und Top-Positionen werden im Bereich
  „Regionale Verteilung“ über „Nachtragen“ selbst erfasst. Es gibt keinen
  automatischen Abruf und keine zentrale Datensammlung im Repository.
- Optional: „Prompt kopieren“ im Overlay „Zusammensetzung nachtragen“ erzeugt
  eine Wertpapierliste samt Anweisung und JSON-Format für eine KI; die Antwort
  wird dort über „JSON einlesen“ übernommen. Alternativ fragt
  `tools/fondsdaten.py` die Holdings lokal beim Emittenten ab und schreibt
  dieselbe JSON-Struktur.

## Lizenz

Der Quellcode steht unter der [MIT-Lizenz](LICENSE).

Nicht von der Lizenz umfasst sind Daten und Inhalte Dritter, etwa Kurse und
Stammdaten von Yahoo Finance sowie Firmenlogos über Clearbit/Google. Diese
unterliegen den Bedingungen der jeweiligen Anbieter. Fondsdaten (Länder,
Sektoren, Top-Positionen) werden vom Projekt weder beschafft noch
veröffentlicht; sie entstehen ausschließlich durch Eingaben der Anwender.

## Hinweis

Privates Hobbyprojekt ohne kommerzielles Angebot und ohne Gewähr für
Vollständigkeit oder Richtigkeit. Die Auswertungen und Steuerangaben sind
Schätzungen; maßgeblich sind die Angaben des Brokers bzw. Finanzamts.
