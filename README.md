# HOPP

Læringsapp for barn ca. 5–7 år. Norsk, vanilla HTML/CSS/JS, ingen avhengigheter.

## Lokal kjøring

Bildene ligger i en egen `images/`-mappe og lastes via HTTP. Du må derfor
kjøre en lokal server — `file:///Users/.../HOPP/index.html` fungerer **ikke**
lenger fordi Safari blokkerer fetch av lokale filer fra `file://`-URL.

Start en server fra denne mappen:

```bash
python3 -m http.server 8000
```

Åpne deretter http://localhost:8000 i nettleseren.

Andre alternativer (samme effekt):
- `npx http-server -p 8000` (krever Node.js)
- VS Code-utvidelsen "Live Server"

## Deploy til Netlify

Drag hele `HOPP/`-mappen (ikke bare `index.html`) til Netlify. Netlify må
ha både HTML-filen og `images/`-mappen for å servere appen riktig.

Hvis du tidligere har dratt bare `index.html`, vil bildene være borte etter
M3 — drag mappen i sin helhet for ny deploy.

## Strukturen

```
HOPP/
├── index.html            # appen — én fil med inline CSS/JS
├── images/               # 34 fargeleggings-PNGer + 12 maske-JPEGer
├── scripts/
│   └── extract-images.py # engangs-skript som flyttet base64 ut av index.html
├── README.md
└── .gitignore
```

## Vedlikehold

- Hvis nye bilder legges til som inline `data:image/...;base64,...` i
  `COLORING_PAGES` eller `MASK_PAGES`, kan `python3 scripts/extract-images.py`
  kjøres på nytt for å eksternalisere dem. Skriptet er idempotent — gjør
  ingenting på allerede konvertert HTML.
- Endringer i print-flyten (popup-vindu med tilbake-knapp) er i
  `printCurrentColoring()` og `printCurrentMask()` i `index.html`.
