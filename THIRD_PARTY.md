# Fremde Bestandteile / Third-party components

Eigener Code: GPL-3.0-or-later, © 2026 Sascha Pape.

## KI-Modelle / AI models
| Datei | Herkunft | Lizenz | Änderung |
|---|---|---|---|
| denoise.onnx, stars.onnx | eigenes Netz, eigenes Training (Ordner `training/`) | GPL-3.0-or-later | – |
| isnet.onnx | IS-Net / DIS, Xuebin Qin u. a., https://github.com/xuebinqin/DIS (ONNX: rembg) | Apache-2.0 | Gewichte als float16 gespeichert |
| sam_encoder.onnx, sam_decoder.onnx | MobileSAM, https://github.com/ChaoningZhang/MobileSAM (Segment Anything, Meta) | Apache-2.0 | nach ONNX gewandelt, float16 |
| inpaint.onnx | LaMa, Samsung AI, https://github.com/advimman/lama (ONNX: Carve) | Apache-2.0 | Gewichte als int8 je Kanal gespeichert |
| depth.onnx | Depth Anything V2 Small, https://github.com/DepthAnything/Depth-Anything-V2 (ONNX: fabio-sim) | Apache-2.0 | float16 |
| colorize.onnx | DDColor (tiny), https://github.com/piddnad/DDColor | Apache-2.0 | nach ONNX gewandelt, Gewichte als int8 je Kanal gespeichert |
| upscale.onnx | Real-ESRGAN general-x4v3, Xintao Wang, https://github.com/xinntao/Real-ESRGAN | BSD-3-Clause | zwei Gewichtssätze gemischt (60/40), ONNX, float16 |

Die Trainingsfotos für `denoise` und `stars` stammen aus CommonCatalog CC-BY (Flickr, CC BY 2.0).
Alle Bildautoren: `training/PHOTO_CREDITS.tsv`. Die Fotos selbst sind nicht enthalten.

## Bibliotheken im Paket / Bundled libraries
| Bibliothek | Lizenz | Quelltext |
|---|---|---|
| Python | PSF | https://www.python.org |
| Qt 6 / PySide6 | LGPL-3.0 | https://code.qt.io |
| NumPy | BSD-3-Clause | https://github.com/numpy/numpy |
| OpenCV (mit FFmpeg LGPL-2.1) | Apache-2.0 | https://github.com/opencv/opencv-python |
| Pillow, Little CMS | MIT-CMU, MIT | https://github.com/python-pillow/Pillow |
| ONNX Runtime (WebGPU/Dawn) | MIT, BSD-3-Clause | https://github.com/microsoft/onnxruntime |
| rawpy, LibRaw | MIT, LGPL-2.1 / CDDL-1.0 | https://github.com/letmaik/rawpy |
| lensfunpy, Lensfun | MIT, LGPL-3.0, Datenbank CC BY-SA 3.0 | https://github.com/lensfun/lensfun |
| psd-tools | MIT | https://github.com/psd-tools/psd-tools |
| tifffile | BSD-3-Clause | https://github.com/cgohlke/tifffile |
| OpenEXR, OpenColorIO | BSD-3-Clause | https://github.com/AcademySoftwareFoundation |
| pypdfium2, PDFium | Apache-2.0 / BSD-3-Clause | https://github.com/pypdfium2-team/pypdfium2 |
| pillow-heif, libheif, libde265, x265 | BSD-3-Clause, LGPL-3.0, GPL-2.0 | https://github.com/bigcat88/pillow_heif |
| pillow-jxl-plugin, libjxl | GPL-3.0, BSD-3-Clause | https://github.com/Isotr0py/pillow-jpegxl-plugin |
| python-zstandard | BSD-3-Clause | https://github.com/indygreg/python-zstandard |
| Nur Windows: Microsoft Visual C++ Laufzeit | Microsoft Software License (weitergebbar) | https://learn.microsoft.com/cpp |
| Nur Windows: NSIS (Installer) | zlib | https://nsis.sourceforge.io |
| Farbprofil FOGRA39L_coated.icc | zlib | https://ctan.org/pkg/colorprofiles |

Astro-Makros: eigenständig programmiert, thematisch angeregt durch die „JR Astrophotography Macros“ von James Ritson
(https://jamesritson.gumroad.com/l/jr_astrophotography_macros). Es sind keine Dateien oder Codeteile daraus enthalten.
Retouchinator steht in keiner Verbindung zu Affinity, Canva, Serif, Adobe oder James Ritson.
