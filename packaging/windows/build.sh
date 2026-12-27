#!/bin/bash
# Baut den Windows-Installer unter Linux. Braucht: nsis, gcc-mingw-w64-x86-64, python3 mit pip und PySide6/Pillow, Internet fuer die Windows-Teile.
# Aufruf: packaging/windows/build.sh   (WINCACHE = Ordner mit schon geladenen Teilen)
set -euo pipefail
cd "$(dirname "$0")/../.."; C=${WINCACHE:-build/wincache}; PV=3.13.11; mkdir -p "$C/wheels" build out; python3 tools/join_models.py
[ -f "$C/pe.zip" ] || curl -fL -o "$C/pe.zip" https://www.python.org/ftp/python/$PV/python-$PV-embed-amd64.zip
python3 -m pip download -q --only-binary=:all: --platform win_amd64 --python-version 313 --implementation cp --abi cp313 --abi abi3 --abi none -d "$C/wheels" -r requirements.txt
S=$(mktemp -d "$PWD/build/win.XXXXXX"); R=$S/root; mkdir -p "$R/lib" "$R/app" "$R/models"
python3 - "$C" "$R" <<'P'
import sys, glob, zipfile, os, shutil
c, r = sys.argv[1:]; zipfile.ZipFile(c + "/pe.zip").extractall(r); os.rename(r + "/LICENSE.txt", r + "/PYTHON-LICENSE.txt")
for w in glob.glob(c + "/wheels/*.whl"):
    with zipfile.ZipFile(w) as z:
        for n in z.namelist():
            p = n.split("/"); q = n
            if p[0].endswith(".data"):
                if p[1] not in ("purelib", "platlib"): continue
                q = "/".join(p[2:])
            if n.endswith("/") or not q: continue
            t = os.path.join(r, "lib", q); os.makedirs(os.path.dirname(t), exist_ok=True); open(t, "wb").write(z.read(n))
drop = ["PySide6/qml", "PySide6/translations", "PySide6/include", "PySide6/typesystems", "PySide6/resources", "PySide6/scripts", "PySide6/support", "PySide6/doc", "PySide6/metatypes", "PySide6/plugins/qmltooling", "PySide6/plugins/tls", "PySide6/plugins/networkinformation", "PySide6/plugins/generic", "PySide6/plugins/sqldrivers", "PySide6/plugins/designer", "PySide6/plugins/vectorimageformats", "PySide6/plugins/platforminputcontexts", "PySide6/plugins/qmllint", "PySide6/plugins/qmlls", "onnxruntime/transformers", "onnxruntime/quantization", "onnxruntime/tools", "onnxruntime/datasets", "numpy/_core/include", "numpy/_core/lib", "numpy/f2py", "google"]
for d in drop: shutil.rmtree(os.path.join(r, "lib", d), ignore_errors=True)
keep = {"Core", "Gui", "Widgets", "Svg", "OpenGL"}
for f in glob.glob(r + "/lib/PySide6/*"):
    b = os.path.basename(f)
    if b.endswith((".exe", ".pyi", ".lib", ".pdb")) or b.startswith("pyside6qml") or (b.startswith("Qt6") and b[3:].split(".")[0] not in keep) or (b.startswith("Qt") and not b.startswith("Qt6") and b.endswith(".pyd") and b[2:].split(".")[0] not in keep): os.remove(f)
for d, _, fs in os.walk(r + "/lib"):
    for f in fs:
        if f.endswith((".pyi", ".lib", ".pdb")) or f in ("opencv_videoio_ffmpeg5100_64.dll",) or f.startswith("opencv_videoio_ffmpeg"): os.remove(os.path.join(d, f))
os.path.exists(r + "/lib/PySide6/plugins/imageformats/qpdf.dll") and os.remove(r + "/lib/PySide6/plugins/imageformats/qpdf.dll")
for b in ("_ssl.pyd", "_socket.pyd", "libssl-3.dll", "libcrypto-3.dll", "_sqlite3.pyd", "sqlite3.dll", "_asyncio.pyd", "_overlapped.pyd", "winsound.pyd", "python.exe", "pythonw.exe", "python.cat"):
    if b not in ("_socket.pyd", "libcrypto-3.dll"): os.path.exists(f"{r}/{b}") and os.remove(f"{r}/{b}")
for m in glob.glob(r + "/lib/PySide6/msvcp140*.dll") + glob.glob(r + "/lib/PySide6/concrt140.dll") + glob.glob(r + "/lib/PySide6/vcruntime140*.dll"): shutil.copy(m, r)
open(r + "/python313._pth", "w").write("python313.zip\r\n.\r\nlib\r\napp\r\n")
P
cp -r retouchinator "$R/app/"; find "$R/app" -name __pycache__ -type d -prune -exec rm -r {} +; cp packaging/windows/run.py "$R/app/"; cp models/*.onnx "$R/models/"; cp LICENSE "$R/LICENSE.txt"; cp THIRD_PARTY.md "$R/THIRD_PARTY.txt"
QT_QPA_PLATFORM=offscreen python3 - "$S/app.ico" <<'P'
import sys, io
from PySide6.QtGui import QGuiApplication, QImage, QPainter; from PySide6.QtSvg import QSvgRenderer; from PIL import Image
a = QGuiApplication([]); L = []
for s in (256, 128, 64, 48, 32, 24, 16): i = QImage(s, s, QImage.Format_RGBA8888); i.fill(0); p = QPainter(i); QSvgRenderer("retouchinator/data/retouchinator.svg").render(p); p.end(); L.append(Image.frombytes("RGBA", (s, s), bytes(i.constBits()), "raw", "RGBA", i.bytesPerLine()))
L[0].save(sys.argv[1], sizes=[x.size for x in L], append_images=L[1:])
P
cp packaging/windows/app.rc "$S/"; (cd "$S"; x86_64-w64-mingw32-windres app.rc app.o); G="x86_64-w64-mingw32-gcc -O2 -s -static packaging/windows/launcher.c $S/app.o -lshell32"
$G -mwindows -o "$R/Retouchinator.exe"; $G -mconsole -o "$R/retouchinator-cli.exe"
makensis -V2 -INPUTCHARSET UTF8 -DSRC="$R" -DICO="$S/app.ico" -DOUT="$PWD/out/Retouchinator-1.0.1-Setup.exe" -DKB=$(du -sk "$R" | cut -f1) packaging/windows/setup.nsi
echo "$S"; du -sh "$R"; ls -la out/*Setup.exe
