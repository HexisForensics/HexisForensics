"""
Confirmação Sim/Não com rótulos traduzidos.

O `QMessageBox.question()` padrão do Qt rotula os botões em inglês
("Yes"/"No", "OK"/"Cancel"): esse texto vem da tradução do PRÓPRIO Qt, que a
suíte não carrega, e saía em inglês mesmo com português ou espanhol
selecionado — relato de campo no diálogo do manifesto ("Esta pasta já está
selada"). Aqui os botões são construídos com `traduzir`, como todo botão da
suíte, e a resposta é lida pelo botão CLICADO, não por um enum padrão do Qt.

Uma única montagem, para que todo diálogo de confirmação da suíte fale o
idioma do caso — e para que o rótulo do botão seja testável sem abrir a
janela (ver `montar_confirmacao`).
"""

from __future__ import annotations

import sys
from typing import List, Optional, Tuple

from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from core.idioma import traduzir


def _opcoes_de_arquivo() -> QFileDialog.Option:
    """
    Opções para TODO seletor de arquivo da suíte.

    Fora do Windows, força o diálogo PRÓPRIO do Qt (`DontUseNativeDialog`).
    O seletor nativo do Linux é o do GTK, que depende do DBus de sessão e de
    um portal (`xdg-desktop-portal`) — ausentes num Kali enxuto e, pior,
    inacessíveis quando a suíte roda sob `sudo` (a imagem de disco exige
    root). Sem eles o GTK não degrada: ele **aborta**, e leva o processo
    inteiro junto — o Hexis caía ao anexar a foto da peça
    (`device_info_dialog._adicionar_fotos`), com `g_assertion` dentro de
    `libgtk-3.so`. O diálogo do Qt não depende de nada disso. No Windows o
    nativo é estável e familiar, e continua sendo usado.
    """
    if sys.platform.startswith("win"):
        return QFileDialog.Option(0)
    return QFileDialog.Option.DontUseNativeDialog


def abrir_arquivo(parent, titulo: str, diretorio: str = "", filtro: str = "") -> Tuple[str, str]:
    """`QFileDialog.getOpenFileName` robusto a desktop sem portal/DBus (ver `_opcoes_de_arquivo`)."""
    return QFileDialog.getOpenFileName(parent, titulo, diretorio, filtro, options=_opcoes_de_arquivo())


def abrir_arquivos(parent, titulo: str, diretorio: str = "", filtro: str = "") -> Tuple[List[str], str]:
    """`QFileDialog.getOpenFileNames` robusto a desktop sem portal/DBus."""
    return QFileDialog.getOpenFileNames(parent, titulo, diretorio, filtro, options=_opcoes_de_arquivo())


def salvar_arquivo(parent, titulo: str, diretorio: str = "", filtro: str = "") -> Tuple[str, str]:
    """`QFileDialog.getSaveFileName` robusto a desktop sem portal/DBus."""
    return QFileDialog.getSaveFileName(parent, titulo, diretorio, filtro, options=_opcoes_de_arquivo())


def escolher_pasta(parent, titulo: str, diretorio: str = "") -> str:
    """`QFileDialog.getExistingDirectory` robusto a desktop sem portal/DBus."""
    return QFileDialog.getExistingDirectory(
        parent, titulo, diretorio,
        options=_opcoes_de_arquivo() | QFileDialog.Option.ShowDirsOnly,
    )


def montar_confirmacao(
    parent: Optional[QWidget], titulo: str, corpo: str, padrao_afirmativo: bool = False
) -> QMessageBox:
    """
    Monta (sem exibir) uma confirmação Sim/Não com botões traduzidos.

    O botão afirmativo fica guardado em `caixa._botao_afirmativo`, para que
    `confirmar` saiba qual foi clicado e o teste leia o rótulo sem `exec`.
    `padrao_afirmativo` escolhe qual botão responde ao Enter: por padrão é o
    negativo, mais seguro para ações que alteram ou substituem.
    """
    caixa = QMessageBox(parent)
    caixa.setIcon(QMessageBox.Icon.Question)
    caixa.setWindowTitle(titulo)
    caixa.setText(corpo)
    botao_sim = caixa.addButton(traduzir("dlg_sim"), QMessageBox.ButtonRole.YesRole)
    botao_nao = caixa.addButton(traduzir("dlg_nao"), QMessageBox.ButtonRole.NoRole)
    caixa.setDefaultButton(botao_sim if padrao_afirmativo else botao_nao)
    caixa._botao_afirmativo = botao_sim
    return caixa


def confirmar(
    parent: Optional[QWidget], titulo: str, corpo: str, padrao_afirmativo: bool = False
) -> bool:
    """`True` se o examinador escolheu o botão afirmativo."""
    caixa = montar_confirmacao(parent, titulo, corpo, padrao_afirmativo)
    caixa.exec()
    return caixa.clickedButton() is caixa._botao_afirmativo
