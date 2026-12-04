"""
Os botões da confirmação Sim/Não saem no idioma selecionado.

Relato de campo (04/12/2026): no diálogo "Esta pasta já está selada", ao
gerar o manifesto, os botões saíam "Yes"/"No" em inglês mesmo com português
selecionado. A causa: `QMessageBox.question()` usa os botões PADRÃO do Qt,
cujo texto vem da tradução do próprio Qt (não carregada), e não de `traduzir`.

A correção é o helper `confirmar`/`montar_confirmacao`, que constrói os botões
com `traduzir("dlg_sim")`/`traduzir("dlg_nao")`. Este teste tranca os três
idiomas e garante que o botão afirmativo é o primeiro (a ordem que `confirmar`
usa para ler a resposta).
"""

import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

from PySide6.QtWidgets import QApplication  # noqa: E402

from core.idioma import definir_idioma  # noqa: E402
from ui.widgets.dialogos import montar_confirmacao  # noqa: E402

aplicacao = QApplication.instance() or QApplication(sys.argv)
falhas = []

ESPERADO = {
    "pt": ("Sim", "Não"),
    "es": ("Sí", "No"),
    "en": ("Yes", "No"),
}


def igual(nome, obtido, esperado):
    if obtido != esperado:
        print(f" FALHA {nome}\n    esperado: {esperado!r}\n    obtido:   {obtido!r}")
        falhas.append(nome)
    else:
        print("  OK   " + nome)


for lingua, (sim, nao) in ESPERADO.items():
    definir_idioma(lingua)
    caixa = montar_confirmacao(None, "título", "corpo")
    textos = [botao.text() for botao in caixa.buttons()]
    igual(f"[{lingua}] rótulos Sim/Não traduzidos", textos, [sim, nao])
    igual(f"[{lingua}] botão afirmativo é o primeiro",
          caixa._botao_afirmativo.text(), sim)
    # Sem padrão afirmativo, o Enter recai no negativo (mais seguro).
    igual(f"[{lingua}] padrão negativo por omissão",
          caixa.defaultButton().text(), nao)
    caixa_afirm = montar_confirmacao(None, "título", "corpo", padrao_afirmativo=True)
    igual(f"[{lingua}] padrão afirmativo quando pedido",
          caixa_afirm.defaultButton().text(), sim)

definir_idioma("pt")
print("\n" + ("TODOS OS TESTES PASSARAM" if not falhas else f"{len(falhas)} FALHA(S): {falhas}"))
sys.exit(1 if falhas else 0)
