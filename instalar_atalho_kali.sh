#!/usr/bin/env bash
#
# Cria o atalho de menu (ícone) do Hexis no Linux/Kali, apontando para esta
# cópia do repositório. Instalação de USUÁRIO — não precisa de sudo:
#
#     bash instalar_atalho_kali.sh
#
# Depois, "Hexis Forensics" aparece no menu de aplicativos (pode levar alguns
# segundos para o menu reindexar). O app em si NÃO precisa de root; só a
# Imagem do Disco (/dev/sdX) precisa, e para isso rode pelo terminal com sudo.
#
set -e

REPO="$(cd "$(dirname "$0")" && pwd)"
ICONE="$REPO/assets/marca/icone.png"
PY="$(command -v python3)"
DEST="$HOME/.local/share/applications"
ATALHO="$DEST/hexis-forensics.desktop"

if [ ! -f "$REPO/main.py" ]; then
    echo "main.py não encontrado em $REPO — rode este script de dentro do repositório." >&2
    exit 1
fi

mkdir -p "$DEST"
cat > "$ATALHO" <<DESKTOP
[Desktop Entry]
Type=Application
Version=1.0
Name=Hexis Forensics
Comment=Suíte de extração forense (ISO/IEC 27037)
Exec=$PY "$REPO/main.py"
Path=$REPO
Icon=$ICONE
Terminal=false
Categories=Utility;Security;
DESKTOP

chmod +x "$ATALHO"
# Reindexa o menu, quando a ferramenta existe (não é fatal se faltar).
command -v update-desktop-database >/dev/null 2>&1 && \
    update-desktop-database "$DEST" >/dev/null 2>&1 || true

echo "Atalho criado em: $ATALHO"
echo "Procure por 'Hexis Forensics' no menu de aplicativos do Kali."
