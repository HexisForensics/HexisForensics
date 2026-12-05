#!/usr/bin/env bash
#
# Empacota o Hexis como AppImage (Linux x86_64) — o executável único e
# portátil do Linux, contraparte do instalador Windows (empacotar.py).
#
#     bash empacotar_appimage.sh
#
# Não precisa de root. Leva um Python 3.12 relocável (do projeto
# python-appimage) com Qt e todas as dependências embutidos — fica
# independente do Python/PySide6 do sistema (por isso roda onde o apt não
# tem wheel, como o Python 3.14 do Kali). Saída:
#     dist-linux/Hexis_Forensics-x86_64.AppImage
#
# O app grava fora do pacote (perfis em ~/HexisForensics, casos em
# ~/HexisForensics-Casos): o mount do AppImage é só-leitura, e isso já é
# resolvido por core.instalacao (sem .git => não é modo desenvolvimento).
#
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
TRAB="$REPO/build-appimage"
SAIDA="$REPO/dist-linux"
PYVER="3.12"
ARCH="x86_64"

command -v wget >/dev/null || { echo "faltou wget"; exit 1; }
command -v curl >/dev/null || { echo "faltou curl"; exit 1; }

rm -rf "$TRAB"
mkdir -p "$TRAB" "$SAIDA"
cd "$TRAB"

echo "[1/7] Procurando o Python $PYVER relocável (python-appimage)..."
URL_PY=$(curl -s "https://api.github.com/repos/niess/python-appimage/releases?per_page=100" \
  | grep -oE "https://[^\"]*python${PYVER}\.[0-9]+-cp[0-9]+-cp[0-9]+-manylinux2014_${ARCH}\.AppImage" \
  | head -1)
[ -n "$URL_PY" ] || { echo "não encontrei o AppImage do Python $PYVER"; exit 1; }
echo "      $URL_PY"
wget -q --show-progress "$URL_PY" -O python.AppImage
chmod +x python.AppImage

echo "[2/7] Baixando o appimagetool..."
wget -q --show-progress \
  "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${ARCH}.AppImage" \
  -O appimagetool
chmod +x appimagetool

echo "[3/7] Extraindo o Python para formar o AppDir..."
./python.AppImage --appimage-extract >/dev/null
rm -rf AppDir && mv squashfs-root AppDir
APPDIR="$TRAB/AppDir"

# Caminho real do interpretador embutido (robusto ao nome da pasta).
PYBIN=$(ls "$APPDIR"/opt/python*/bin/python${PYVER} 2>/dev/null | head -1)
[ -n "$PYBIN" ] || PYBIN=$(ls "$APPDIR"/opt/python*/bin/python3* | grep -E "python3\.[0-9]+$" | head -1)
PYHOME=$(dirname "$(dirname "$PYBIN")")
REL_PYBIN="${PYBIN#$APPDIR/}"
REL_PYHOME="${PYHOME#$APPDIR/}"
echo "      interpretador: $REL_PYBIN"

echo "[4/7] Instalando as dependências no Python embutido (pode demorar)..."
"$APPDIR/AppRun" -m pip install --no-warn-script-location --upgrade pip >/dev/null
"$APPDIR/AppRun" -m pip install --no-warn-script-location -r "$REPO/requirements.txt"

echo "[5/7] Copiando a suíte para o AppDir..."
DEST="$APPDIR/opt/hexis"
mkdir -p "$DEST"
cp "$REPO/main.py" "$DEST/"
cp -r "$REPO/core" "$REPO/services" "$REPO/ui" "$REPO/idiomas" "$REPO/assets" "$REPO/branding" "$DEST/"
find "$DEST" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true

echo "[6/7] AppRun, ícone e atalho..."
# Fora com o .desktop/ícone do Python; entra o do Hexis.
rm -f "$APPDIR"/*.desktop "$APPDIR"/.DirIcon "$APPDIR"/python*.png 2>/dev/null || true
cp "$REPO/assets/marca/icone.png" "$APPDIR/hexis.png"
cp "$REPO/assets/marca/icone.png" "$APPDIR/.DirIcon"
cat > "$APPDIR/hexis-forensics.desktop" <<'DESK'
[Desktop Entry]
Type=Application
Name=Hexis Forensics
Comment=Suíte de extração forense (ISO/IEC 27037)
Exec=AppRun
Icon=hexis
Categories=Utility;Security;
Terminal=false
DESK
mkdir -p "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp "$APPDIR/hexis-forensics.desktop" "$APPDIR/usr/share/applications/"
cp "$REPO/assets/marca/icone.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/hexis.png"

# AppRun: lança o app com o Python embutido. printf (não heredoc) para o
# escape dos $ ficar explícito e sem surpresa.
# O AppDir do python-appimage traz um AppRun que é SYMLINK para
# usr/bin/python3.12; sem apagar antes, o `>` escreve ATRAVÉS do link (no
# alvo errado) e o AppRun continua apontando para o lugar errado.
rm -f "$APPDIR/AppRun"
{
  printf '%s\n' '#!/bin/bash'
  printf '%s\n' 'HERE="$(dirname "$(readlink -f "${0}")")"'
  printf '%s\n' 'export APPDIR="$HERE"'
  printf '%s\n' "export PYTHONHOME=\"\$HERE/$REL_PYHOME\""
  printf '%s\n' 'export PYTHONDONTWRITEBYTECODE=1'
  printf '%s\n' "export LD_LIBRARY_PATH=\"\$HERE/$REL_PYHOME/lib:\${LD_LIBRARY_PATH:-}\""
  printf '%s\n' "exec \"\$HERE/$REL_PYBIN\" \"\$HERE/opt/hexis/main.py\" \"\$@\""
} > "$APPDIR/AppRun"
chmod +x "$APPDIR/AppRun"

echo "[7/7] Empacotando o AppImage..."
ALVO="$SAIDA/Hexis_Forensics-${ARCH}.AppImage"
rm -f "$ALVO"
# O Python relocável extrai pastas em modo 0700; o appimagetool recusa
# empacotar (o AppImage roda com outro usuário e daria "Permission denied").
chmod -R a+rX "$APPDIR"
# --appimage-extract-and-run: o appimagetool é ele mesmo um AppImage e o
# Kali pode não ter FUSE2; assim ele roda sem montar via FUSE.
ARCH="$ARCH" ./appimagetool --appimage-extract-and-run --no-appstream "$APPDIR" "$ALVO"

echo
echo "PRONTO: $ALVO"
ls -lh "$ALVO"
echo "Rode com:  \"$ALVO\"   (ou dê dois cliques no gerenciador de arquivos)"
