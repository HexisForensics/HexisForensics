"""
No Linux, o tema de plataforma GTK3 não pode ser carregado — ele derruba o
processo sob root (ver `main.blindar_tema_linux` e `test_dialogos_arquivo`).

Este teste tranca a regra sem depender do sistema operacional do CI:
monkeypatcha a plataforma e o euid e confere o que a função deixa em
`QT_QPA_PLATFORMTHEME`.
"""

import os
import sys
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import main as app_main  # noqa: E402

falhas = []


def checar(nome, condicao):
    print(("  OK   " if condicao else " FALHA ") + nome)
    if not condicao:
        falhas.append(nome)


def cenario(plataforma, euid, tema_inicial):
    """Roda blindar_tema_linux num cenário e devolve o tema resultante."""
    plat_orig = app_main.sys.platform
    tinha_geteuid = hasattr(app_main.os, "geteuid")
    geteuid_orig = getattr(app_main.os, "geteuid", None)
    env_orig = os.environ.get("QT_QPA_PLATFORMTHEME")
    try:
        app_main.sys.platform = plataforma
        app_main.os.geteuid = lambda: euid
        if tema_inicial is None:
            os.environ.pop("QT_QPA_PLATFORMTHEME", None)
        else:
            os.environ["QT_QPA_PLATFORMTHEME"] = tema_inicial
        app_main.blindar_tema_linux()
        return os.environ.get("QT_QPA_PLATFORMTHEME")
    finally:
        app_main.sys.platform = plat_orig
        if tinha_geteuid:
            app_main.os.geteuid = geteuid_orig
        else:
            del app_main.os.geteuid
        if env_orig is None:
            os.environ.pop("QT_QPA_PLATFORMTHEME", None)
        else:
            os.environ["QT_QPA_PLATFORMTHEME"] = env_orig


print("\n[1] Sob root no Linux: sempre generic (o cenário da imagem de disco)")
checar("root + tema não definido -> generic", cenario("linux", 0, None) == "generic")
checar("root + gtk3 -> generic", cenario("linux", 0, "gtk3") == "generic")
checar("root + qt5ct -> generic (sob root nem a escolha do usuario salva do GTK)",
       cenario("linux", 0, "qt5ct") == "generic")

print("\n[2] Usuário comum no Linux: só sobrepõe quando resolveria para GTK")
checar("usuario + tema não definido -> generic (auto cairia no gtk3 sob root)",
       cenario("linux", 1000, None) == "generic")
checar("usuario + gtk3 -> generic", cenario("linux", 1000, "gtk3") == "generic")
checar("usuario + qt5ct -> respeitado (não toca GTK)", cenario("linux", 1000, "qt5ct") == "qt5ct")
checar("usuario + kde -> respeitado", cenario("linux", 1000, "kde") == "kde")

print("\n[3] Fora do Linux não mexe em nada")
checar("windows + qualquer -> intacto", cenario("win32", 0, "algumacoisa") == "algumacoisa")
checar("windows + não definido -> continua não definido", cenario("win32", 0, None) is None)

print("\n" + ("TODOS OS TESTES PASSARAM" if not falhas else f"{len(falhas)} FALHA(S): {falhas}"))
sys.exit(1 if falhas else 0)
