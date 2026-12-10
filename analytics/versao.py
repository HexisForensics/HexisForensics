"""
Versão do Hexis Analytics — fonte única.

O Analytics tem a PRÓPRIA versão: começa em 0.1, NÃO acompanha o número da
suíte de aquisição (Forensics). Pela mesma doutrina do projeto, só sobe
quando um teste em caso real a lastrear. Tanto a tela de entrada (rodapé)
quanto o empacotador leem daqui, para nunca divergirem.
"""
from __future__ import annotations

VERSAO_ANALYTICS = "0.1.0"
NOME_ANALYTICS = "Hexis Analytics"


def identificacao_analytics() -> str:
    """Nome e versão, como aparecem no rodapé da entrada e no instalador."""
    return f"{NOME_ANALYTICS} {VERSAO_ANALYTICS}"
