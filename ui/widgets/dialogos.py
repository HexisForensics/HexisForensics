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

from typing import Optional

from PySide6.QtWidgets import QMessageBox, QWidget

from core.idioma import traduzir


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
