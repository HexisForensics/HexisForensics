"""
Ponto de entrada do Hexis Analytics.

Programa separado da suíte de aquisição (Hexis Forensics). Abre a bancada de
indexação/análise das aquisições já seladas — lê, nunca escreve na aquisição.

Uso:
    py main_analytics.py
"""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication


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

    try:
        from core.idioma import aplicar_idioma_salvo
        from services.branding_service import carregar_branding
        from ui.style import aplicar_tema

        marca = carregar_branding()
        app.setApplicationName("Hexis Analytics")
        app.setOrganizationName(marca.nome_exibicao)
        aplicar_tema(app, marca)
        aplicar_idioma_salvo()
    except Exception:
        marca = None

    from analytics.ui.janela_analytics import JanelaAnalytics

    janela = JanelaAnalytics(marca)
    janela.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
