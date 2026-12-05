"""
O seletor de arquivo da suíte não pode depender do diálogo nativo fora do
Windows.

Relato de campo (Kali, sob sudo, 04/12/2026): anexar a foto da peça derrubava
o processo inteiro com `Fatal Python error: Aborted` dentro de `libgtk-3.so`
(`g_assertion`). O seletor nativo do Linux é o do GTK, que exige DBus de
sessão e um portal (`xdg-desktop-portal`) ausentes/ inacessíveis para o root —
e o GTK, sem eles, ABORTA em vez de degradar. Forçar o diálogo próprio do Qt
(`DontUseNativeDialog`) fora do Windows elimina a dependência. Este teste
tranca essa escolha nos dois sentidos, para que ninguém a reverta sem quebrá-lo.
"""

import sys
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

import os  # noqa: E402
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QFileDialog  # noqa: E402

import ui.widgets.dialogos as dialogos  # noqa: E402

falhas = []


def checar(nome, condicao):
    print(("  OK   " if condicao else " FALHA ") + nome)
    if not condicao:
        falhas.append(nome)


plat_original = dialogos.sys.platform
try:
    dialogos.sys.platform = "linux"
    opc = dialogos._opcoes_de_arquivo()
    checar("fora do Windows, o diálogo nativo é dispensado (DontUseNativeDialog)",
           bool(opc & QFileDialog.Option.DontUseNativeDialog))

    dialogos.sys.platform = "win32"
    opc = dialogos._opcoes_de_arquivo()
    checar("no Windows, o nativo (estável lá) é mantido",
           not (opc & QFileDialog.Option.DontUseNativeDialog))
finally:
    dialogos.sys.platform = plat_original

# Os quatro atalhos existem e são o único caminho para abrir arquivo na UI.
for nome in ("abrir_arquivo", "abrir_arquivos", "salvar_arquivo", "escolher_pasta"):
    checar(f"a suíte expõe o seletor '{nome}'", callable(getattr(dialogos, nome, None)))

# Nenhum widget pode chamar QFileDialog direto de novo: isso traria o diálogo
# nativo de volta e, com ele, o crash. Todo seletor passa por dialogos.py.
import subprocess  # noqa: E402
raiz_ui = RAIZ_PROJETO / "ui"
diretos = []
for arq in raiz_ui.rglob("*.py"):
    if arq.name == "dialogos.py":
        continue
    texto = arq.read_text(encoding="utf-8")
    if "QFileDialog.get" in texto:
        diretos.append(arq.relative_to(RAIZ_PROJETO).as_posix())
checar(f"nenhum widget chama QFileDialog.get* direto ({diretos})", not diretos)

print("\n" + ("TODOS OS TESTES PASSARAM" if not falhas else f"{len(falhas)} FALHA(S): {falhas}"))
sys.exit(1 if falhas else 0)
