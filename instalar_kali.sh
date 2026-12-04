#!/usr/bin/env bash
#
# Instala, no Debian/Kali, os módulos PySide6 (Qt 6) que a GUI do Hexis usa.
#
# No Debian/Kali o PySide6 vem FATIADO por módulo: a base (libpyside6-py3)
# instala só o namespace, sem QtCore/QtWidgets/etc. Sem estes subpacotes a
# janela não abre (ImportError: cannot import name 'QtCore'). Rode uma vez:
#
#     sudo bash instalar_kali.sh
#
# As dependências Python de perícia (pymobiledevice3, construct, pytsk...)
# ficam no requirements.txt e entram por:
#     pip install -r requirements.txt --break-system-packages
#
set -e

if [ "$(id -u)" -ne 0 ]; then
    echo "Rode com sudo:  sudo bash instalar_kali.sh" >&2
    exit 1
fi

apt update
apt install -y \
    python3-pyside6.qtcore \
    python3-pyside6.qtgui \
    python3-pyside6.qtwidgets \
    python3-pyside6.qtpdf \
    python3-pyside6.qtpdfwidgets \
    python3-pyside6.qtprintsupport

echo
echo "Módulos Qt instalados. Conferindo o carregamento da GUI..."
python3 -c "from PySide6.QtWidgets import QApplication; from PySide6.QtPdfWidgets import QPdfView; print('GUI OK — PySide6 pronto')"
