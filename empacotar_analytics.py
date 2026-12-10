"""
Gera o instalador do Hexis Analytics: `dist/HexisAnalytics-Setup-<versão>.exe`.

A MESMA fórmula do Forensics (ver `empacotar.py`): monta a pasta portátil
provada — interpretador Python assinado pelo fabricante + o código, legível —
e a embrulha num instalador Inno Setup que cria o atalho na área de trabalho.
O Analytics viaja no mesmo bundle; aqui só se compila o `.iss` dele.

Uso:
    py empacotar_analytics.py

Requer o Inno Setup 6 (ISCC.exe), como o instalador do Forensics.
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

from empacotar import LOCAIS_DO_INNO, RAIZ, empacotar_portatil, falhar

# Versão numa fonte única (ver `analytics/versao.py`): o rodapé da entrada e
# este instalador leem do mesmo lugar, para nunca divergirem.
sys.path.insert(0, str(RAIZ))
from analytics.versao import VERSAO_ANALYTICS

SCRIPT = RAIZ / "instalador" / "HexisAnalytics.iss"


def gerar_instalador_analytics() -> None:
    iscc = next((c for c in LOCAIS_DO_INNO if c.is_file()), None)
    if iscc is None:
        falhar("o Inno Setup 6 não foi encontrado (ISCC.exe). Instale-o e repita.")

    # Monta e VERIFICA a pasta portátil (suíte + as duas janelas abrindo).
    empacotar_portatil()

    # Termos de uso, da mesma fonte da suíte, para o aceite do instalador.
    sys.path.insert(0, str(RAIZ))
    from core.termos import texto as texto_dos_termos

    (SCRIPT.parent / "TERMOS_DE_USO.txt").write_text(
        texto_dos_termos().replace("\n", "\r\n"), encoding="utf-8-sig", newline="")

    print(f"\n[instalador] Compilando o Hexis Analytics {VERSAO_ANALYTICS} com {iscc} ...")
    processo = subprocess.run(
        [str(iscc), f"/DVersao={VERSAO_ANALYTICS}", str(SCRIPT)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if processo.returncode != 0:
        falhar("o Inno Setup não compilou o instalador:\n" + (processo.stdout or "")[-1500:]
               + (processo.stderr or "")[-500:])

    instalador = RAIZ / "dist" / f"HexisAnalytics-Setup-{VERSAO_ANALYTICS}.exe"
    if not instalador.is_file():
        falhar(f"o Inno Setup terminou sem erro, mas {instalador.name} não foi gerado.")
    resumo = hashlib.sha256(instalador.read_bytes()).hexdigest()
    instalador.with_suffix(".exe.sha256").write_text(
        f"{resumo} *{instalador.name}\n", encoding="utf-8", newline="\n"
    )
    print(f"[CONCLUÍDO] {instalador}  ({instalador.stat().st_size / 1024 / 1024:.0f} MB)")
    print(f"            SHA-256: {resumo}")
    print("            O instalador NÃO tem assinatura digital.")


if __name__ == "__main__":
    gerar_instalador_analytics()
