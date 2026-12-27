# Training der eigenen KI-Modelle

Zwei Netze stammen aus eigenem Training: `denoise` (Entrauschen) und `stars` (Sterne entfernen).
Beide sind kleine U-Netze mit 1,95 Mio. Gewichten und rechnen in 512er-Kacheln.

**Daten:** 1500 Fotos aus CommonCatalog CC-BY (Autoren: `PHOTO_CREDITS.tsv`), verkleinert, damit sie rauschfrei sind.
Rauschen, Sterne, Nebel und Galaxien werden beim Training laufend neu erzeugt (`synth.py`). 40 Fotos dienen nur der Kontrolle.

**Weitertrainieren** (auf einer Nvidia-Karte sehr viel schneller als auf dem Prozessor):
```bash
cd ein-arbeitsordner; cp -r .../training train
pip install torch numpy opencv-python-headless pyarrow onnx
python train/get_photos.py 1500            # lädt die Fotos (mehrere GB)
python train/train.py stars 60000 16       # Modell, Gesamtschritte, Bilder je Schritt
python train/train.py noise 60000 16 train/stars.pt
mkdir -p models; python train/export_own.py stars noise
```
Das Training lässt sich jederzeit abbrechen und mit demselben Befehl und höherer Schrittzahl fortsetzen, solange `train/*.pt` vorhanden ist.
Die fertigen Gewichte liegen als `training/stars.pt` und `training/noise.pt` bei.
