#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$PROJECT_DIR/../../env.sh"

echo "=== Cebirci PDF Derleme ve Kurulum ==="

# 1. Sistem PyQt6 kontrolü
if ! python3 -c "import PyQt6.QtWidgets" >/dev/null 2>&1; then
    echo "PyQt6 kuruluyor (KDE şifre penceresi açılabilir)..."
    pkexec pacman -S --needed --noconfirm python-pyqt6
fi

# 2. Proje .venv ve PyMuPDF kontrolü
VENV_PY="$PROJECT_DIR/.venv/bin/python"
if [[ ! -x "$VENV_PY" ]]; then
    echo ".venv oluşturuluyor..."
    uv venv --python /usr/bin/python3 --system-site-packages "$PROJECT_DIR/.venv"
fi

if ! "$VENV_PY" -c "import PyQt6.QtWidgets, PyQt6.QtSvg, pymupdf, docx, openpyxl, pdf2docx, PIL" >/dev/null 2>&1; then
    echo "PyMuPDF, python-docx, openpyxl, pdf2docx ve pillow .venv içine kuruluyor..."
    uv pip install --python "$VENV_PY" --reinstall-package pymupdf pymupdf python-docx openpyxl pdf2docx pillow
fi

# 2b. Otomatik sürüm artırma (atlamak için: SKIP_VERSION_BUMP=1 ./derle.sh)
if [[ "${SKIP_VERSION_BUMP:-0}" != "1" ]]; then
    "$VENV_PY" - "$PROJECT_DIR/cebirci_pdf/__init__.py" "$PROJECT_DIR/windows/launcher.rc" <<'PY'
import re, sys
from pathlib import Path

init_path = Path(sys.argv[1])
rc_path = Path(sys.argv[2])

init_text = init_path.read_text(encoding="utf-8")
m = re.search(r'(__version__\s*=\s*["\'])(\d+\.\d+\.)(\d+)(["\'])', init_text)
if not m:
    raise SystemExit("HATA: cebirci_pdf/__init__.py içinde __version__ okunamadı")

new_ver = f"{m.group(2)}{int(m.group(3)) + 1}"
init_path.write_text(
    init_text[:m.start()] + f"{m.group(1)}{new_ver}{m.group(4)}" + init_text[m.end():],
    encoding="utf-8",
)

if rc_path.is_file():
    rc_text = rc_path.read_text(encoding="utf-8")
    comma_ver = new_ver.replace(".", ",") + ",0"
    dot_ver = new_ver + ".0"
    rc_text = re.sub(r"(FILEVERSION\s+)\d+,\d+,\d+,\d+", rf"\g<1>{comma_ver}", rc_text)
    rc_text = re.sub(r"(PRODUCTVERSION\s+)\d+,\d+,\d+,\d+", rf"\g<1>{comma_ver}", rc_text)
    rc_text = re.sub(r'("FileVersion",\s*)"[^"]+"', rf'\g<1>"{dot_ver}"', rc_text)
    rc_text = re.sub(r'("ProductVersion",\s*)"[^"]+"', rf'\g<1>"{dot_ver}"', rc_text)
    rc_path.write_text(rc_text, encoding="utf-8")

print(f"✓ Sürüm artırıldı: v{new_ver}")
PY
fi

# 3. Sözdizimi ve otomatik testler
echo "Python dosyaları derleniyor..."
"$VENV_PY" -m compileall -q "$PROJECT_DIR/cebirci_pdf" "$PROJECT_DIR/run.py" "$PROJECT_DIR/tests/test_engine.py" "$PROJECT_DIR/tests/test_ui.py"

echo "Motor ve kalıcılık testleri çalıştırılıyor..."
"$VENV_PY" "$PROJECT_DIR/tests/test_engine.py"

echo "Arayüz etkileşim testleri (offscreen) çalıştırılıyor..."
QT_QPA_PLATFORM=offscreen "$VENV_PY" "$PROJECT_DIR/tests/test_ui.py"

echo "Arayüz başlangıç testi (offscreen) çalıştırılıyor..."
QT_QPA_PLATFORM=offscreen "$VENV_PY" "$PROJECT_DIR/run.py" --self-test-ui

# 4. Başlatıcı, ikon ve masaüstü kısayollarını kur
LOCAL_BIN="$HOME/.local/bin"
LOCAL_APPS="$HOME/.local/share/applications"
LOCAL_ICONS="$HOME/.local/share/icons/hicolor/scalable/apps"
LOCAL_MIME_ICONS="$HOME/.local/share/icons/hicolor/scalable/mimetypes"
mkdir -p "$LOCAL_BIN" "$LOCAL_APPS" "$LOCAL_ICONS" "$LOCAL_MIME_ICONS" "$SHORTCUTS_DIR"

cat > "$LOCAL_BIN/cebirci-pdf" <<EOF
#!/usr/bin/env bash
exec "$PROJECT_DIR/.venv/bin/python" "$PROJECT_DIR/run.py" "\$@"
EOF
chmod +x "$LOCAL_BIN/cebirci-pdf"

cp -f "$PROJECT_DIR/assets/cebirci-pdf.svg" "$LOCAL_ICONS/cebirci-pdf.svg"
cp -f "$PROJECT_DIR/assets/cebirci-pdf-doc.svg" "$LOCAL_MIME_ICONS/application-pdf.svg"

DESKTOP_CONTENT="[Desktop Entry]
Type=Application
Name=Cebirci PDF
GenericName=PDF Görüntüleyici ve Düzenleyici
Comment=CachyOS için hızlı, sade PDF görüntüleyici ve düzenleyici
Exec=$LOCAL_BIN/cebirci-pdf %U
Icon=cebirci-pdf
Terminal=false
Categories=Office;Viewer;Utility;
MimeType=application/pdf;
StartupNotify=true
StartupWMClass=cebirci-pdf
"

printf '%s' "$DESKTOP_CONTENT" > "$LOCAL_APPS/cebirci-pdf.desktop"
chmod +x "$LOCAL_APPS/cebirci-pdf.desktop"

printf '%s' "$DESKTOP_CONTENT" > "$SHORTCUTS_DIR/Cebirci_PDF.desktop"
chmod +x "$SHORTCUTS_DIR/Cebirci_PDF.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$LOCAL_APPS" >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true
fi

# 5. yayinlar/cebirci-pdf/ içine evrensel Linux kurulum paketi oluştur
OUT_PDF_DIR="${OUT_PDF_DIR:-$RELEASES_DIR/cebirci-pdf}"
mkdir -p "$OUT_PDF_DIR"
ARCHIVE_NAME="cebirci-pdf-linux.tar.gz"
INSTALLER_PATH="$OUT_PDF_DIR/Cebirci-PDF-Kur.sh"

rm -f "$OUT_PDF_DIR"/cebirci-pdf-*-cachyos.tar.gz "$OUT_PDF_DIR/$ARCHIVE_NAME"
tar -C "$PROJECT_DIR" \
    --exclude=".venv" \
    --exclude="__pycache__" \
    --exclude="*.pyc" \
    -czf "$OUT_PDF_DIR/$ARCHIVE_NAME" \
    cebirci_pdf assets run.py tests LICENSE THIRD_PARTY_LICENSES.md README.md

cat > "$INSTALLER_PATH" <<'INSTALLER_EOF'
#!/usr/bin/env bash
set -euo pipefail

# Cebirci PDF - Evrensel Linux Kurulum Betiği (Ubuntu, Pardus, Debian, Fedora, Arch, CachyOS, Mint, openSUSE)
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ARCHIVE_URL="https://github.com/Cebirci68/cebirci-pdf/releases/download/cebirci-pdf/cebirci-pdf-linux.tar.gz"
ARCHIVE_FILE="$SCRIPT_DIR/cebirci-pdf-linux.tar.gz"
INSTALL_DIR="$HOME/.local/share/cebirci-pdf"
LOCAL_BIN="$HOME/.local/bin"
LOCAL_APPS="$HOME/.local/share/applications"
LOCAL_ICONS="$HOME/.local/share/icons/hicolor/scalable/apps"
LOCAL_MIME_ICONS="$HOME/.local/share/icons/hicolor/scalable/mimetypes"

if [[ "${1:-}" == "--kaldir" ]]; then
    rm -rf "$INSTALL_DIR" "$LOCAL_BIN/cebirci-pdf" "$LOCAL_APPS/cebirci-pdf.desktop" "$LOCAL_ICONS/cebirci-pdf.svg" "$LOCAL_MIME_ICONS/application-pdf.svg"
    command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$LOCAL_APPS" >/dev/null 2>&1 || true
    command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true
    echo "✓ Cebirci PDF sistemden kaldırıldı."
    exit 0
fi

echo "=== Cebirci PDF Kurulumu (Linux) ==="
if ! command -v python3 >/dev/null 2>&1; then
    echo "HATA: python3 bulunamadı. Lütfen Python 3.10+ kurun (ör. sudo apt install python3 python3-venv)." >&2
    exit 1
fi

TMP_ARCHIVE=""
cleanup() {
    [[ -n "$TMP_ARCHIVE" && -f "$TMP_ARCHIVE" ]] && rm -f "$TMP_ARCHIVE" || true
}
trap cleanup EXIT

if [[ ! -f "$ARCHIVE_FILE" ]]; then
    TMP_ARCHIVE="$(mktemp /tmp/cebirci-pdf-linux.XXXXXX.tar.gz)"
    echo "Uygulama arşivi GitHub'dan indiriliyor..."
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL "$ARCHIVE_URL" -o "$TMP_ARCHIVE"
    elif command -v wget >/dev/null 2>&1; then
        wget -qO "$TMP_ARCHIVE" "$ARCHIVE_URL"
    else
        echo "HATA: Ne yerel arşiv ne de curl/wget bulundu." >&2
        exit 1
    fi
    ARCHIVE_FILE="$TMP_ARCHIVE"
fi

mkdir -p "$INSTALL_DIR" "$LOCAL_BIN" "$LOCAL_APPS" "$LOCAL_ICONS" "$LOCAL_MIME_ICONS"
tar -xzf "$ARCHIVE_FILE" -C "$INSTALL_DIR"

VENV_PY="$INSTALL_DIR/.venv/bin/python"
if [[ ! -x "$VENV_PY" ]]; then
    if command -v uv >/dev/null 2>&1; then
        uv venv --python "$(command -v python3)" "$INSTALL_DIR/.venv"
    else
        python3 -m venv "$INSTALL_DIR/.venv"
    fi
fi

if ! "$VENV_PY" -c "import PyQt6.QtWidgets, PyQt6.QtSvg, pymupdf, docx, openpyxl, PIL" >/dev/null 2>&1; then
    echo "Gerekli Python paketleri (.venv içine) kuruluyor..."
    if command -v uv >/dev/null 2>&1; then
        uv pip install --python "$VENV_PY" PyQt6 pymupdf python-docx openpyxl pillow
    else
        "$VENV_PY" -m pip install --upgrade pip >/dev/null 2>&1 || true
        "$VENV_PY" -m pip install PyQt6 pymupdf python-docx openpyxl pillow
    fi
fi

cat > "$LOCAL_BIN/cebirci-pdf" <<EOF
#!/usr/bin/env bash
exec "$INSTALL_DIR/.venv/bin/python" "$INSTALL_DIR/run.py" "\$@"
EOF
chmod +x "$LOCAL_BIN/cebirci-pdf"

cp -f "$INSTALL_DIR/assets/cebirci-pdf.svg" "$LOCAL_ICONS/cebirci-pdf.svg"
cp -f "$INSTALL_DIR/assets/cebirci-pdf-doc.svg" "$LOCAL_MIME_ICONS/application-pdf.svg"

cat > "$LOCAL_APPS/cebirci-pdf.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Cebirci PDF
GenericName=PDF Görüntüleyici ve Düzenleyici
Comment=Hızlı, sade PDF görüntüleyici ve düzenleyici
Exec=$LOCAL_BIN/cebirci-pdf %U
Icon=cebirci-pdf
Terminal=false
Categories=Office;Viewer;Utility;
MimeType=application/pdf;
StartupNotify=true
StartupWMClass=cebirci-pdf
EOF
chmod +x "$LOCAL_APPS/cebirci-pdf.desktop"

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$LOCAL_APPS" >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true

echo "✓ Cebirci PDF kuruldu!"
echo "  Başlatmak için: $LOCAL_BIN/cebirci-pdf (veya uygulama menüsünden 'Cebirci PDF')"
echo "  Kaldırmak için: $0 --kaldir"
INSTALLER_EOF
chmod +x "$INSTALLER_PATH"

if [[ "${SKIP_WINDOWS:-0}" != "1" ]]; then
    bash "$PROJECT_DIR/windows/build_windows.sh"
fi

# 6. versions.json üret (GitHub güncelleme denetimi için)
"$VENV_PY" - "$PROJECT_DIR/cebirci_pdf/__init__.py" "$OUT_PDF_DIR/versions.json" <<'PY'
import datetime, json, re, sys
from pathlib import Path

init_text = Path(sys.argv[1]).read_text(encoding="utf-8")
m = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', init_text)
version = m.group(1) if m else "1.2.0"

versions_path = Path(sys.argv[2])
existing = {}
if versions_path.is_file():
    try:
        existing = json.loads(versions_path.read_text(encoding="utf-8"))
    except Exception:
        existing = {}

data = {
    "version": version,
    "message": "PDF düzenleme, birebir Word (.docx) dönüştürme, karakter hassasiyetinde metin seçimi, ekran görüntüsü alma ve otomatik güncelleme denetimi.",
    "downloadAndroid": "https://github.com/Cebirci68/cebirci-pdf/releases/download/cebirci-pdf/Cebirci_PDF.apk",
    "downloadLinux": "https://github.com/Cebirci68/cebirci-pdf/releases/download/cebirci-pdf/Cebirci-PDF-Kur.sh",
    "downloadLinuxArchive": "https://github.com/Cebirci68/cebirci-pdf/releases/download/cebirci-pdf/cebirci-pdf-linux.tar.gz",
    "downloadWindows": "https://github.com/Cebirci68/cebirci-pdf/releases/download/cebirci-pdf/Cebirci-PDF-Setup.exe",
    "releasePage": "https://github.com/Cebirci68/cebirci-pdf/releases/latest",
    "repoUrl": "https://github.com/Cebirci68/cebirci-pdf",
    "updatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
}
for k in ("androidVersion", "androidVersionCode", "androidSha256"):
    if k in existing:
        data[k] = existing[k]
versions_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"✓ versions.json oluşturuldu: v{version}")
PY

echo "✓ Cebirci PDF hazır!"
echo "  Komut   : $LOCAL_BIN/cebirci-pdf"
echo "  Kısayol : $LOCAL_APPS/cebirci-pdf.desktop"
echo "  APK_YAP : $SHORTCUTS_DIR/Cebirci_PDF.desktop"
echo "  Yayın   : $OUT_PDF_DIR/"
