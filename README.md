<p align="center"><img src="retouchinator/data/retouchinator.svg" width="120" alt=""></p>
<h1 align="center">Retouchinator</h1>
<p align="center">Fotobearbeitung mit Ebenen, lokaler KI und Astro-Werkzeugen für Linux und Windows<br><em>Layer based photo editor with local AI and astro tools for Linux and Windows</em></p>

![Retouchinator](docs/screenshot.jpg)

| KI-Freistellen | Neu beleuchten (Vorher/Nachher) |
|---|---|
| ![KI-Freistellen](docs/2-ki-freistellen.jpg) | ![Neu beleuchten](docs/3-neu-beleuchten.jpg) |
| **Bildfarben anpassen** | **Astro-Makros** |
| ![Bildfarben anpassen](docs/4-bildfarben.jpg) | ![Astro-Makros](docs/5-astro.jpg) |

**RAW-Entwicklung**

![RAW-Entwicklung](docs/6-raw-entwickeln.jpg)

<sub>Fotos in den Screenshots, im Programm bearbeitet: Papagei © [Martyn Wright](http://www.flickr.com/photos/35521221@N05/6688655167/), Silberreiher © [Antonio Machado](http://www.flickr.com/photos/96402848@N00/1176457890/), Kapelle © [waitscm](http://www.flickr.com/photos/78341140@N00/6717834001/), Zinnie © [Swami Stream](http://www.flickr.com/photos/21063397@N00/2706011516/) – alle [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/). Hubble Deep Field und Polarlicht (ISS): NASA.</sub>

**[Deutsch](#deutsch) · [English](#english)**

## Deutsch

Retouchinator bearbeitet Fotos zerstörungsfrei: Anpassungen und Filter liegen als eigene Ebenen über dem Bild und bleiben jederzeit veränderbar. Alle KI-Funktionen rechnen auf dem eigenen PC. Das Programm baut von sich aus keine Internetverbindung auf; Projektseite und Spendenlink öffnen sich erst nach einer Rückfrage im Browser.

### Installation

| System | Datei (unter „Releases“) | Befehl |
|---|---|---|
| Linux Mint 21+, Ubuntu 22.04+, Debian 12+ | `retouchinator_1.0.2_amd64.deb` | `sudo apt install ./retouchinator_1.0.2_amd64.deb` |
| Fedora | `retouchinator-1.0.2-1.x86_64.rpm` | `sudo dnf install ./retouchinator-1.0.2-1.x86_64.rpm` |
| Windows 10 / 11 (64 Bit) | `Retouchinator-1.0.2-Setup.exe` | doppelklicken |
| andere Linux-Systeme | `Retouchinator-1.0.2-x86_64.AppImage` | ausführbar machen, starten |

Der Windows-Installer ist nicht signiert. Zeigt Windows „Der Computer wurde durch Windows geschützt“, hilft „Weitere Informationen“ → „Trotzdem ausführen“.

Voraussetzung: 64-Bit-PC (x86-64), 8 GB Arbeitsspeicher empfohlen. Die KI nutzt über Vulkan (Linux) oder DirectX 12 (Windows) Grafikkarten von Nvidia, AMD und Intel ab 4 GB; ohne passende Karte rechnet der Prozessor. `retouchinator --selftest` prüft alles auf dem eigenen PC (Windows: `retouchinator-cli.exe --selftest` im Programmordner).

### Funktionen
- **Ebenen:** Pixel, Gruppen, Text, Formen, Pfade, Füllungen, Schnittmasken, 35 Mischmodi, Mischbereiche, Verknüpfungen, 9 Ebeneneffekte
- **Masken:** gemalt, Luminanz, Farbton, Frequenz, Sterne, KI-Tiefe – kombinierbar
- **33 Anpassungen und 56 Live-Filter:** Kurven (RGB, Lab, CMYK), Tonwerte, HSL, selektive Farbe, LUT, OpenColorIO, Softproof, Tone Mapping, Farbtonkurven, Bildfarben anpassen, Filmnegativ umwandeln, Verflüssigen, Marionettenverformung, Gitterverzerrung, Perspektive, Frequenztrennung …
- **Werkzeuge:** Pinsel mit Stiftdruck, Kopierstempel, Reparaturpinsel, Ausbessern, Abwedeln, Nachbelichten, Protokollpinsel, Zeichenstift, magnetisches Lasso, Zauberstab, Auswahlpinsel …
- **KI:** Motiv und Objekte auswählen, Objekte entfernen, Hintergrund entfernen, Bild erweitern, Entrauschen, Superauflösung bis 4×, Kolorieren, Tiefenunschärfe, Neu beleuchten, Sterne entfernen
- **Arbeitshilfen:** Vorher/Nachher geteilt, Befehlssuche (Strg+K), eingesetzte Ebene angleichen, Farbstimmung aus einem anderen Bild, Ebenen aufräumen
- **RAW** mit Objektivprofilen (Lensfun), **HDR**, **Panorama**, **Fokuskombination**, **Bildstapel**, **Astro-Stacking**
- **Astro-Makros** in zehn Gruppen: Streckung, Schärfung, Komposition (SHO, HOO …), Farbe, Kontrast, Sterne, Struktur, Entrauschen, Sonne und Mond
- **Makros und Stapelverarbeitung** (auch ohne Fenster: `retouchinator --stapel --ziel Ordner --makro "Film warm" *.jpg`), Protokoll, Schnappschüsse, Reservekanäle, Slices, 8/16/32 Bit, ICC
- **Formate:** RTN, PSD/PSB und OpenRaster (mit Ebenen), Krita (Gesamtbild), TIFF, PNG, JPEG, WebP, AVIF, JPEG XL, HEIC, EXR, HDR, FITS, PDF, SVG, EPS, GIF, BMP, TGA, JPEG 2000 und RAW

### Grenzen
- `.af`- und `.afphoto`-Dateien sind ein geschlossenes Format und lassen sich nicht öffnen. Austausch am besten über PSD.
- Beim Speichern als PSD werden Anpassungen und Filter in Pixel umgerechnet; vollständig bleibt alles nur im eigenen Format `.rtn`.
- Gearbeitet wird in RGB. CMYK gibt es als Softproof und Export (FOGRA39), Lab in den Kurven.
- Photoshop-Plugins (Windows) laufen nicht. Generatives Füllen nach Textbeschreibung gibt es nicht.
- JPEG XL, HEIC, WebP und AVIF werden mit 8 Bit gespeichert, Panoramen mit 8 Bit berechnet.

### Selbst bauen
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pyinstaller pytest
python tools/join_models.py          # KI-Modelle zusammensetzen
python -m retouchinator              # starten
python -m pytest tests               # prüfen
packaging/build.sh deb rpm           # Pakete bauen (für rpm: Paket „rpm“)
packaging/windows/build.sh           # Windows-Installer unter Linux bauen (nsis, gcc-mingw-w64-x86-64)
```
Eigene KI weitertrainieren: siehe [training/README.md](training/README.md).

### Lizenz
GPL-3.0-or-later, © 2026 Sascha Pape. Fremde Bestandteile: [THIRD_PARTY.md](THIRD_PARTY.md).
Wem das Programm gefällt: [Kaffee spendieren](https://www.paypal.me/saschapape).

## English

Retouchinator edits photos non-destructively: adjustments and filters are layers above the image and stay editable. All AI functions run on your own computer. The program never connects to the internet by itself; the project page and donation link only open in your browser after you confirm.

### Installation
| System | File (see "Releases") | Command |
|---|---|---|
| Linux Mint 21+, Ubuntu 22.04+, Debian 12+ | `retouchinator_1.0.2_amd64.deb` | `sudo apt install ./retouchinator_1.0.2_amd64.deb` |
| Fedora | `retouchinator-1.0.2-1.x86_64.rpm` | `sudo dnf install ./retouchinator-1.0.2-1.x86_64.rpm` |
| Windows 10 / 11 (64 bit) | `Retouchinator-1.0.2-Setup.exe` | double click |
| other Linux systems | `Retouchinator-1.0.2-x86_64.AppImage` | make executable, run |

The Windows installer is not signed. If Windows shows "Windows protected your PC", choose "More info" → "Run anyway".

Requires a 64-bit PC (x86-64); 8 GB RAM recommended. AI uses Vulkan (Linux) or DirectX 12 (Windows) on Nvidia, AMD and Intel graphics cards from 4 GB; without a suitable card it runs on the CPU. `retouchinator --selftest` checks everything on your PC. Language: Edit → Preferences.

### Features
- **Layers:** pixel, groups, text, shapes, paths, fills, clipping, 35 blend modes, blend ranges, linking, 9 layer effects
- **Masks:** painted, luminosity, hue, frequency, stars, AI depth – combinable
- **33 adjustments and 56 live filters**, hue curves, image colour swatches, film negative conversion, tone mapping, liquify, puppet warp, mesh warp, perspective, frequency separation
- **Tools:** pressure sensitive brushes, clone, heal, patch, dodge, burn, undo brush, pen, magnetic lasso, flood select, selection brush
- **AI:** select subject and objects, remove objects or background, expand image, denoise, up to 4× super resolution, colourise, depth blur, relighting, star removal
- **Helpers:** before/after split, command search (Ctrl+K), harmonise inserted layers, colour mood transfer, layer clean-up
- **RAW** with lens profiles, **HDR**, **panorama**, **focus merge**, **image stacks**, **astro stacking**, **astro macros**, macros and batch jobs

### Limits
- Closed `.af`/`.afphoto` files cannot be opened; use PSD to exchange files.
- Saving as PSD bakes adjustments and filters into pixels; only `.rtn` keeps everything.
- Editing happens in RGB. CMYK is available as soft proof and export (FOGRA39), Lab in curves.
- Windows Photoshop plug-ins do not run. There is no text-prompted generative fill.
- JPEG XL, HEIC, WebP and AVIF are saved in 8 bit; panoramas are computed in 8 bit.

### License
GPL-3.0-or-later, © 2026 Sascha Pape. Third-party parts: [THIRD_PARTY.md](THIRD_PARTY.md).
Not affiliated with Affinity, Canva or Adobe.
