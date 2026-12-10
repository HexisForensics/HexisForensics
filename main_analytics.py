"""
Ponto de entrada do Hexis Analytics.

Programa separado da suíte de aquisição (Hexis Forensics). Abre a bancada de
indexação/análise das aquisições já seladas — lê, nunca escreve na aquisição.

Entrada em duas vias, como combinado:

- **Autônomo** (`py main_analytics.py`): abre a MESMA tela de entrada da suíte
  (`ui.widgets.tela_entrada`), cadastro de examinador compartilhado. Ninguém
  consulta sem entrar — a sessão é quem assina o registro de acesso de cada
  caso.
- **Aberto pelo Forensics**: a suíte lança o Analytics já com o examinador da
  sessão (variável `HEXIS_ANALYTICS_EXAMINADOR`); a sessão é herdada sem pedir
  a senha de novo (o Forensics já autenticou, na mesma estação).

Uso:
    py main_analytics.py
"""
from __future__ import annotations

import os
import sys

from PySide6.QtWidgets import QApplication

# Variável pela qual o Forensics passa o examinador já autenticado.
ENV_EXAMINADOR = "HEXIS_ANALYTICS_EXAMINADOR"


def main() -> int:
    # No Windows, agrupa a janela sob o ícone do Analytics na barra de tarefas,
    # não sob o do interpretador Python.
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("HexisAnalytics.Bancada")
    except (AttributeError, OSError):
        pass

    # Reusa o tema e a marca da suíte (mesma família visual).
    from main import blindar_tema_linux

    blindar_tema_linux()
    app = QApplication(sys.argv)
    # A tela de entrada (bloqueio, troca de examinador) esconde a principal; o
    # programa só encerra quando a principal fecha, não quando some uma janela.
    app.setQuitOnLastWindowClosed(False)

    try:
        from core.idioma import aplicar_idioma_salvo
        from services.branding_service import carregar_branding
        from ui.style import aplicar_tema

        # Marca PRÓPRIA do Analytics: mesmo logo/paleta do Forensics, só a
        # palavra trocada (HEXIS ANALYTICS). Perfil em branding/analytics/.
        marca = carregar_branding("analytics")
        app.setApplicationName("Hexis Analytics")
        app.setOrganizationName(marca.nome_exibicao)
        aplicar_tema(app, marca)
        aplicar_idioma_salvo()
    except Exception:
        # A tela de entrada e a bancada contam com uma marca válida (logo,
        # cores): na falha, cai para o perfil embutido, nunca para None.
        from services.branding_service import BrandConfig
        marca = BrandConfig()

    from services import sessao_service
    from ui.widgets.tela_entrada import TelaEntrada, abrir_entrada
    from analytics.ui.vitrine_analytics import VitrineAnalytics
    from analytics.versao import identificacao_analytics

    # Via Forensics: sessão herdada (sem pedir senha). Autônomo, ou herança que
    # não vingou (nome fora do cadastro desta estação): a tela de entrada, com
    # a vitrine e o rodapé PRÓPRIOS do Analytics (não os do Forensics).
    herdado = (os.environ.get(ENV_EXAMINADOR) or "").strip()
    entrou = sessao_service.abrir_sessao_herdada(herdado) if herdado else False
    if not entrou:
        if abrir_entrada(
            marca,
            vitrine_factory=VitrineAnalytics,
            identificacao=identificacao_analytics(),
        ) != TelaEntrada.Accepted:
            return 0

    from analytics.ui.janela_analytics import JanelaAnalytics

    janela = JanelaAnalytics(marca, examinador=sessao_service.nome())
    janela.show()
    # Com a sessão aberta, fechar a bancada encerra o programa.
    app.setQuitOnLastWindowClosed(True)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
