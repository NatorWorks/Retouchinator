#!/bin/bash
# Baut .deb (Debian, Ubuntu, Mint), .rpm (Fedora) und .AppImage. Aufruf: packaging/build.sh [deb] [rpm] [appimage]
set -euo pipefail
cd "$(dirname "$0")/.."; V=$(python3 -c "import re;print(re.search(r'VERSION=\"([^\"]+)',open('retouchinator/__init__.py').read())[1])"); ID=io.github.natorworks.Retouchinator; W="${*:-deb rpm appimage}"
python3 tools/join_models.py
rm -rf build dist; mkdir -p out
python3 -m PyInstaller --noconfirm --onedir --name retouchinator --log-level WARN \
  --add-data "retouchinator/data:retouchinator/data" --collect-all rawpy --collect-all lensfunpy --collect-all pillow_heif --collect-all pillow_jxl --collect-all pypdfium2 --collect-all pypdfium2_raw --collect-all PyOpenColorIO --collect-all OpenEXR --collect-all onnxruntime --hidden-import PySide6.QtSvg --hidden-import Imath \
  --exclude-module tkinter --exclude-module torch --exclude-module matplotlib --exclude-module scipy --exclude-module sympy --exclude-module pandas --exclude-module onnx --exclude-module pytest --exclude-module IPython --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.QtNetwork --exclude-module pyarrow --exclude-module skimage --windowed packaging/launcher.py
D=dist/retouchinator; mkdir -p $D/_internal/models; cp models/*.onnx $D/_internal/models/
# Bibliotheken des Bausystems nicht mitliefern (sie braeuchten dessen neue glibc); die Pakete verlangen sie von der Zieldistribution.
# Behalten: nur was Python selbst braucht und je nach Distribution anders heisst.
for f in $D/_internal/*.so*; do n=$(basename "$f"); case "$n" in libbz2.so.1.0|libffi.so.*|libpython*|libQt6*|libpyside6*|libshiboken6*) continue;; esac
  if [ -e /usr/lib/x86_64-linux-gnu/$n ] || [ -e /lib/x86_64-linux-gnu/$n ] || [ "$n" = stops-python-without-memory.so ]; then rm -f "$f"; fi; done
rm -f $D/_internal/lib{stdc++,gcc_s,vulkan,z,mvec}.so* $D/_internal/libQt6{EglFS,EglFs,WebEngine,Pdf}* $D/_internal/PySide6/Qt/plugins/platformthemes/libqgtk3.so $D/_internal/PySide6/Qt/plugins/platforms/libq{eglfs,linuxfb,minimalegl,vnc,vkkhrdisplay}.so; rm -rf $D/_internal/PySide6/Qt/plugins/{egldeviceintegrations,networkinformation,tls,generic}
# Netzwerkteil von Qt ganz weglassen: das Programm braucht ihn nicht
find $D/_internal \( -name 'libQt6Network.so*' -o -name 'libQt6Egl*' -o -name 'libQt6EGL*' \) -delete
rm -rf $D/_internal/PySide6/Qt/qml $D/_internal/PySide6/Qt/lib/libQt6{Quick,Qml,Pdf,Designer}* $D/_internal/onnxruntime/{transformers,quantization,tools,datasets} 2>/dev/null || true
find $D -name "*.so*" -type f -exec strip --strip-unneeded {} + 2>/dev/null || true
R=build/root; mkdir -p $R/opt $R/usr/bin $R/usr/share/{applications,metainfo,mime/packages,icons/hicolor/scalable/apps,doc/retouchinator}
cp -a $D $R/opt/retouchinator; printf '#!/bin/sh\nexec /opt/retouchinator/retouchinator "$@"\n' > $R/usr/bin/retouchinator; chmod 755 $R/usr/bin/retouchinator
cp packaging/$ID.desktop $R/usr/share/applications/; cp packaging/$ID.metainfo.xml $R/usr/share/metainfo/; cp packaging/retouchinator-mime.xml $R/usr/share/mime/packages/; cp retouchinator/data/retouchinator.svg $R/usr/share/icons/hicolor/scalable/apps/$ID.svg; cp LICENSE THIRD_PARTY.md CHANGES.txt $R/usr/share/doc/retouchinator/; cp LICENSE $R/usr/share/doc/retouchinator/copyright
for s in 256 128 64 48; do mkdir -p $R/usr/share/icons/hicolor/${s}x$s/apps; QT_QPA_PLATFORM=offscreen python3 -c "
import sys;from PySide6.QtGui import QGuiApplication,QImage,QPainter;from PySide6.QtSvg import QSvgRenderer
a=QGuiApplication([]);s=$s;i=QImage(s,s,QImage.Format_ARGB32);i.fill(0);p=QPainter(i);QSvgRenderer('retouchinator/data/retouchinator.svg').render(p);p.end();i.save('$R/usr/share/icons/hicolor/${s}x$s/apps/$ID.png')"; done
find $R -type d -exec chmod 755 {} +; SZ=$(du -sk $R | cut -f1)
if [[ $W == *deb* ]]; then
  mkdir -p $R/DEBIAN; cat > $R/DEBIAN/control <<C
Package: retouchinator
Version: $V
Section: graphics
Priority: optional
Architecture: amd64
Installed-Size: $SZ
Maintainer: Sascha Pape <noreply@github.com>
Homepage: https://github.com/NatorWorks/Retouchinator
Depends: libc6 (>= 2.35), libstdc++6, libegl1, libgl1, libfontconfig1, libdbus-1-3, libxkbcommon0, libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-shape0, libxcb-image0, libxcb-render-util0, libxcb-xinerama0, libxcb-glx0, libxcb-randr0, libxcb-render0, libxcb-shm0, libxcb-sync1, libxcb-xfixes0, libxcb-xkb1, libx11-xcb1, libsm6, libice6, libglib2.0-0 | libglib2.0-0t64, libfreetype6, zlib1g, libzstd1
Recommends: libvulkan1, mesa-vulkan-drivers, libwayland-client0, libwayland-cursor0, libwayland-egl1
Suggests: ghostscript
Description: Fotobearbeitung mit Ebenen, lokaler KI und Astro-Werkzeugen
 Zerstoerungsfreie Bildbearbeitung mit Ebenen, Masken, Live-Filtern, RAW,
 Retusche, HDR, Panorama, Fokus- und Astro-Stacking. KI rechnet lokal.
C
  cat > $R/DEBIAN/postinst <<'C'
#!/bin/sh
for c in "update-desktop-database -q" "update-mime-database /usr/share/mime" "gtk-update-icon-cache -qtf /usr/share/icons/hicolor"; do command -v ${c%% *} >/dev/null 2>&1 && $c || true; done
exit 0
C
  sed -i '1r packaging/schreibtisch.sh' $R/DEBIAN/postinst  # Symbol auf dem Schreibtisch
  cp $R/DEBIAN/postinst $R/DEBIAN/postrm; chmod 755 $R/DEBIAN/post*
  dpkg-deb --root-owner-group -Zzstd -z9 --build $R out/retouchinator_${V}_amd64.deb; rm -rf $R/DEBIAN
fi
if [[ $W == *rpm* ]]; then
  cat > build/r.spec <<C
%global __os_install_post %{nil}
%global debug_package %{nil}
%global _build_id_links none
%define _binary_payload w19T0.zstdio
AutoReqProv: no
Name: retouchinator
Version: $V
Release: 1
Summary: Photo editor with layers, local AI and astro tools
License: GPL-3.0-or-later
URL: https://github.com/NatorWorks/Retouchinator
Requires: glibc >= 2.35, libstdc++, mesa-libEGL, mesa-libGL, fontconfig, dbus-libs, libxkbcommon, libxkbcommon-x11, xcb-util-cursor, xcb-util-wm, xcb-util-keysyms, xcb-util-image, xcb-util-renderutil, libX11-xcb, libxcb, libSM, libICE, glib2, freetype, zlib, libzstd
Recommends: vulkan-loader, mesa-vulkan-drivers, libwayland-client, libwayland-cursor, libwayland-egl
%description
Non-destructive photo editor with layers, masks, live filters, RAW, retouching, HDR, panorama, focus and astro stacking. AI runs locally.
%install
cp -a $PWD/$R/. %{buildroot}/
%post
update-desktop-database -q >/dev/null 2>&1 || :
update-mime-database /usr/share/mime >/dev/null 2>&1 || :
%postun
update-desktop-database -q >/dev/null 2>&1 || :
%files
%defattr(-,root,root)
/opt/retouchinator
/usr/bin/retouchinator
/usr/share/applications/$ID.desktop
/usr/share/metainfo/$ID.metainfo.xml
/usr/share/mime/packages/retouchinator-mime.xml
/usr/share/icons/hicolor/*/apps/$ID.*
/usr/share/doc/retouchinator
C
  sed -i -e '/^%post$/r packaging/schreibtisch.sh' -e '/^%postun$/r packaging/schreibtisch.sh' build/r.spec  # Symbol auf dem Schreibtisch
  rpmbuild -bb --quiet --define "_topdir $PWD/build/rpm" --define "_rpmdir $PWD/out" --target x86_64 build/r.spec; mv out/x86_64/*.rpm out/retouchinator-$V-1.x86_64.rpm; rmdir out/x86_64
fi
if [[ $W == *appimage* ]]; then
  A=build/AppDir; rm -rf $A; mkdir -p $A; cp -a $R/opt $R/usr $A/; printf '#!/bin/sh\nexec "$(dirname "$(readlink -f "$0")")/opt/retouchinator/retouchinator" "$@"\n' > $A/AppRun; chmod 755 $A/AppRun; cp packaging/$ID.desktop $A/; cp $R/usr/share/icons/hicolor/256x256/apps/$ID.png $A/; cp $A/$ID.png $A/.DirIcon
  T=${APPIMAGETOOL:-appimagetool}; ARCH=x86_64 $T --appimage-extract-and-run -n --comp zstd ${APPIMAGE_RUNTIME:+--runtime-file $APPIMAGE_RUNTIME} $A out/Retouchinator-$V-x86_64.AppImage
fi
(cd out; rm -f SHA256SUMS; sha256sum retouchinator* Retouchinator* > SHA256SUMS 2>/dev/null || true); ls -la out
