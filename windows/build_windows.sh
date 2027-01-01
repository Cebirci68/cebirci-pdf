#!/usr/bin/env bash
set -euo pipefail

WIN_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "$WIN_DIR/.." && pwd)"
source "$PROJECT_DIR/../../env.sh"

VENV_PY="$PROJECT_DIR/.venv/bin/python"
CACHE_DIR="$HOME/.cache/cebirci-pdf-win"
STAGE_DIR="$WIN_DIR/build/stage"
OUT_DIR="$RELEASES_DIR/cebirci-pdf"

PYTHON_EMBED_URL="https://www.python.org/ftp/python/3.12.9/python-3.12.9-embed-amd64.zip"
PYTHON_EMBED_ZIP="$CACHE_DIR/python-3.12.9-embed-amd64.zip"
INNO_URL="https://github.com/jrsoftware/issrc/releases/download/is-7_1_1/innosetup-7.1.1-x64.exe"
INNO_EXE="$CACHE_DIR/innosetup-7.1.1-x64.exe"
WINE_PREFIX="$CACHE_DIR/wineprefix"

mkdir -p "$CACHE_DIR" "$OUT_DIR"

echo "=== Cebirci PDF Windows (.exe) Kurulum Paketi Derleniyor ==="

# 1. Çoklu çözünürlüklü .ico üret
"$VENV_PY" "$WIN_DIR/make_ico.py"

# 2. Python 3.12 Embeddable indir (önbellekli)
if [[ ! -f "$PYTHON_EMBED_ZIP" ]]; then
    echo "Python 3.12.9 Embeddable indiriliyor..."
    curl -fsSL "$PYTHON_EMBED_URL" -o "$PYTHON_EMBED_ZIP"
fi

# 3. Staging dizinini hazırla
rm -rf "$STAGE_DIR"
mkdir -p "$STAGE_DIR/Lib/site-packages"
7z x -y "$PYTHON_EMBED_ZIP" -o"$STAGE_DIR" >/dev/null

# Embeddable Python yol yapılandırması
cat > "$STAGE_DIR/python312._pth" <<'PTH'
python312.zip
.
Lib\site-packages
import site
PTH

# 4. Windows x64 wheel paketlerini indir ve aç
echo "Windows x64 Python bağımlılıkları hazırlanıyor..."
uv pip install \
    --python-platform x86_64-pc-windows-msvc \
    --python-version 3.12 \
    --target "$STAGE_DIR/Lib/site-packages" \
    PyQt6 "pymupdf<2" python-docx openpyxl pillow

# Kullanılmayan PyQt6 / Qt6 dosyalarını temizle (boyut optimizasyonu)
PYQT_DIR="$STAGE_DIR/Lib/site-packages/PyQt6"
find "$PYQT_DIR" -type f -name "*.pyi" -delete
rm -rf "$PYQT_DIR/bindings" "$PYQT_DIR/uic" "$PYQT_DIR/Qt6/qml" "$PYQT_DIR/Qt6/resources"

find "$PYQT_DIR" -maxdepth 1 -type f -name "*.pyd" \
    ! -name "QtCore.pyd" \
    ! -name "QtGui.pyd" \
    ! -name "QtWidgets.pyd" \
    ! -name "QtSvg.pyd" \
    ! -name "QtSvgWidgets.pyd" \
    ! -name "QtPrintSupport.pyd" \
    ! -name "QtNetwork.pyd" \
    ! -name "sip*.pyd" \
    -delete

find "$PYQT_DIR/Qt6/bin" -maxdepth 1 -type f -name "Qt6*.dll" \
    ! -name "Qt6Core.dll" \
    ! -name "Qt6Gui.dll" \
    ! -name "Qt6Widgets.dll" \
    ! -name "Qt6Svg.dll" \
    ! -name "Qt6SvgWidgets.dll" \
    ! -name "Qt6PrintSupport.dll" \
    ! -name "Qt6Network.dll" \
    -delete

# QtMultimedia için gelen FFmpeg DLL'lerini de temizle
rm -f "$PYQT_DIR/Qt6/bin"/avcodec-*.dll \
      "$PYQT_DIR/Qt6/bin"/avformat-*.dll \
      "$PYQT_DIR/Qt6/bin"/avutil-*.dll \
      "$PYQT_DIR/Qt6/bin"/swresample-*.dll \
      "$PYQT_DIR/Qt6/bin"/swscale-*.dll

find "$PYQT_DIR/Qt6/plugins" -mindepth 1 -maxdepth 1 -type d \
    ! -name "platforms" \
    ! -name "styles" \
    ! -name "imageformats" \
    ! -name "iconengines" \
    ! -name "printsupport" \
    ! -name "tls" \
    ! -name "networkinformation" \
    -exec rm -rf {} +

if [[ -d "$PYQT_DIR/Qt6/translations" ]]; then
    find "$PYQT_DIR/Qt6/translations" -type f \
        ! -name "qtbase_tr.qm" \
        ! -name "qt_tr.qm" \
        ! -name "qtbase_en.qm" \
        ! -name "qt_en.qm" \
        -delete
fi

# Boyutu küçültmek için gereksiz önbellekleri temizle
find "$STAGE_DIR/Lib/site-packages" -type d -name "__pycache__" -prune -exec rm -rf {} +

# Qt6'nın güncel MSVC runtime DLL'lerini pythonw.exe yanına kopyala (eski Windows 10 System32 çakışmasını önler)
for crt_dll in msvcp140.dll msvcp140_1.dll msvcp140_2.dll msvcp140_atomic_wait.dll msvcp140_codecvt_ids.dll vcruntime140.dll vcruntime140_1.dll vcruntime140_threads.dll concrt140.dll; do
    if [[ -f "$PYQT_DIR/Qt6/bin/$crt_dll" ]]; then
        cp -f "$PYQT_DIR/Qt6/bin/$crt_dll" "$STAGE_DIR/$crt_dll"
    fi
done

# Uygulama kaynak dosyalarını kopyala
cp -r "$PROJECT_DIR/cebirci_pdf" "$STAGE_DIR/"
cp -r "$PROJECT_DIR/assets" "$STAGE_DIR/"
cp -f "$PROJECT_DIR/run.py" "$STAGE_DIR/"
cp -f "$PROJECT_DIR/LICENSE" "$STAGE_DIR/"
cp -f "$PROJECT_DIR/THIRD_PARTY_LICENSES.md" "$STAGE_DIR/"
find "$STAGE_DIR/cebirci_pdf" -type d -name "__pycache__" -prune -exec rm -rf {} +

# 4b. Yerel Windows GUI başlatıcısı (CebirciPDF.exe — tek süreçli Py_Main + hızlı Named Pipe IPC) derle
echo "Yerel Windows başlatıcısı (CebirciPDF.exe) derleniyor..."
llvm-dlltool -m i386:x86-64 -d "$WIN_DIR/kernel32.def" -l "$WIN_DIR/build/kernel32.lib"
llvm-dlltool -m i386:x86-64 -d "$WIN_DIR/user32.def" -l "$WIN_DIR/build/user32.lib"
llvm-dlltool -m i386:x86-64 -d "$WIN_DIR/python312.def" -l "$WIN_DIR/build/python312.lib"
llvm-rc -I "$PROJECT_DIR/assets" /FO "$WIN_DIR/build/launcher.res" "$WIN_DIR/launcher.rc"
clang --target=x86_64-pc-windows-msvc -Os -ffreestanding -fno-builtin -fno-stack-protector -mno-stack-arg-probe \
    -c "$WIN_DIR/launcher.c" -o "$WIN_DIR/build/launcher.obj"
lld-link /subsystem:windows /entry:entry /nodefaultlib \
    /out:"$STAGE_DIR/CebirciPDF.exe" \
    "$WIN_DIR/build/launcher.obj" "$WIN_DIR/build/launcher.res" \
    "$WIN_DIR/build/kernel32.lib" "$WIN_DIR/build/user32.lib" "$WIN_DIR/build/python312.lib"

if [[ ! -f "$STAGE_DIR/CebirciPDF.exe" ]]; then
    echo "HATA: $STAGE_DIR/CebirciPDF.exe oluşturulamadı!" >&2
    exit 1
fi
file "$STAGE_DIR/CebirciPDF.exe"
strings -el "$STAGE_DIR/CebirciPDF.exe" | grep -E "Cebirci PDF|CebirciPDF" | head -n 6 || true

# 5. Wine içinde Inno Setup kontrolü / kurulumu
export WINEPREFIX="$WINE_PREFIX"
export WINEDLLOVERRIDES="mscoree,mshtml="
export WINEDEBUG="-all"

find_iscc() {
    find "$WINE_PREFIX/drive_c" -iname "ISCC.exe" 2>/dev/null | head -n 1 || true
}

ISCC_PATH="$(find_iscc)"
if [[ -z "$ISCC_PATH" ]]; then
    if [[ ! -f "$INNO_EXE" ]]; then
        echo "Inno Setup indiriliyor..."
        curl -fsSL "$INNO_URL" -o "$INNO_EXE"
    fi
    echo "Inno Setup Wine ortamına kuruluyor..."
    wine "$INNO_EXE" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER >/dev/null 2>&1 || true
    ISCC_PATH="$(find_iscc)"
fi

if [[ -z "$ISCC_PATH" ]]; then
    echo "HATA: ISCC.exe bulunamadı!" >&2
    exit 1
fi

ISCC_DIR="$(dirname "$ISCC_PATH")"
LANG_FILE="compiler:Default.isl"
if [[ -f "$ISCC_DIR/Languages/Turkish.isl" ]]; then
    LANG_FILE="compiler:Languages\\Turkish.isl"
fi

WIN_STAGE="$(winepath -w "$STAGE_DIR")"
WIN_OUT="$(winepath -w "$OUT_DIR")"
WIN_ICON="$(winepath -w "$PROJECT_DIR/assets/cebirci-pdf.ico")"
WIN_ISS="$(winepath -w "$WIN_DIR/cebirci-pdf.iss")"

echo "Windows Python 3.12 bayt kodu (.pyc, unchecked-hash) tüm paketler için ön-derleniyor..."
wine "$WIN_STAGE\\python.exe" -m compileall --invalidation-mode unchecked-hash -q -f \
    "$WIN_STAGE\\cebirci_pdf" "$WIN_STAGE\\run.py" "$WIN_STAGE\\Lib\\site-packages"
test -f "$STAGE_DIR/Lib/site-packages/pymupdf/__pycache__/mupdf.cpython-312.pyc" || { echo "HATA: pymupdf .pyc ön-derleme eksik!" >&2; exit 1; }
wine "$WIN_STAGE\\python.exe" -B -c "import PyQt6.sip, pymupdf, docx, openpyxl, PIL; print('WIN_IMPORTS_OK')"
echo "CebirciPDF.exe (tek süreçli başlatıcı) Wine smoke testi çalıştırılıyor..."
CEBIRCI_PDF_NO_SINGLE=1 wine "$WIN_STAGE\\CebirciPDF.exe" --smoke-launcher
compgen -G "$PYQT_DIR/sip*.pyd" >/dev/null || { echo "HATA: Eksik PyQt6 modülü: sip*.pyd" >&2; exit 1; }
test -f "$STAGE_DIR/msvcp140.dll" || { echo "HATA: Eksik CRT DLL: msvcp140.dll" >&2; exit 1; }
for req in QtCore.pyd QtGui.pyd QtWidgets.pyd QtSvg.pyd QtPrintSupport.pyd QtNetwork.pyd; do
    test -f "$PYQT_DIR/$req" || { echo "HATA: Eksik PyQt6 modülü: $req" >&2; exit 1; }
done

APP_VERSION="$("$VENV_PY" -c "import re, pathlib; m = re.search(r'__version__\s*=\s*[\x27\x22]([^\x27\x22]+)[\x27\x22]', pathlib.Path('$PROJECT_DIR/cebirci_pdf/__init__.py').read_text(encoding='utf-8')); print(m.group(1) if m else '1.2.0')")"

echo "Inno Setup ile Cebirci-PDF-Setup.exe (v$APP_VERSION) derleniyor..."
wine "$ISCC_PATH" \
    "/DSourceDir=$WIN_STAGE" \
    "/DOutputDir=$WIN_OUT" \
    "/DIconPath=$WIN_ICON" \
    "/DLangFile=$LANG_FILE" \
    "/DAppVersion=$APP_VERSION" \
    "$WIN_ISS"

rm -rf "$WIN_DIR/build"

SETUP_EXE="$OUT_DIR/Cebirci-PDF-Setup.exe"
if [[ ! -f "$SETUP_EXE" ]]; then
    echo "HATA: $SETUP_EXE oluşturulamadı!" >&2
    exit 1
fi

echo "✓ Windows kurulum dosyası hazır: $SETUP_EXE ($(du -h "$SETUP_EXE" | cut -f1))"
