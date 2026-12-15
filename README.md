# kaiser-ulrich.de

Persönliche Homepage von Prof. Dr. Ulrich Kaiser (Musiktheorie, OER, Publikationen).

![Screenshot der Landing Page](public/images/screenshot.png)

## Stack

- Statischer Seitengenerator in reinem Python (`build.py`, nur Standardbibliothek, keine Abhängigkeiten)
- Seiten als HTML-Fragmente in `src/pages/` (Kopfdaten im Kommentar am Dateianfang)
- Vorlagen in `src/templates/`, CSS/JS in `src/assets/`
- Inhalte als JSON in `data/` (Menü: `navigation.json`, Weiterleitungen: `redirects.json`)
- Lehrveranstaltungen in `data/unterricht.json`: optionale Property `"Link": "https://…"` verlinkt den Kurs im Kalender und in der Liste mit seiner Seminarseite
- Dateien aus `public/` werden unverändert übernommen

## Lokal arbeiten

```bash
python build.py          # einmal bauen
python build.py --watch  # bei jeder Änderung neu bauen
```

In VS Code startet der Watch-Modus beim Öffnen des Ordners automatisch (`.vscode/tasks.json`).
Vorschau mit der Erweiterung Live Server („Go Live“), die `out/` ausliefert.

## Build & Deployment

Jeder Push auf `main` baut die Seite per GitHub Actions (`python build.py`) und veröffentlicht `out/` auf GitHub Pages.

## Hinweise

Mediendateien (Videos, Audio) sind **nicht** im Repository enthalten (`.gitignore`). Sie liegen direkt auf dem Webserver bzw. werden über externe CDN-Links eingebunden.

## Lizenzen

Dieses Projekt enthält Inhalte unter verschiedenen Lizenzen:

| Bereich | Lizenz |
|---|---|
| Code (Next.js, Komponenten, CSS) | [MIT](LICENSE) |
| Eigene Texte, Audiodateien und Medieninhalte von Ulrich Kaiser | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Buch-Cover und Abbildungen aus Verlagspublikationen | Urheberrechtlich geschützt – alle Rechte bei den jeweiligen Rechteinhabern |

Wo eine abweichende Lizenz direkt am Inhalt angegeben ist, gilt diese vorrangig.
