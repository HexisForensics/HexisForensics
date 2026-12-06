"""
Serviço de indexação: a camada entre a UI e o núcleo do Indexador.

Fina de propósito — o trabalho real é do `analytics.core.indexador`. Aqui só
se orquestra: abrir um caso, listar suas fontes, achatar os itens de todas as
fontes num só conjunto para a galeria, mantendo em cada item a fonte de onde
veio (a procedência precisa dos dois: o caminho original e a aquisição).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List

from core.case import ler_caso, pasta_do_caso, tem_registro_do_caso

from analytics.core.indexador import (
    Fonte,
    ItemIndexado,
    ResultadoIndexacao,
    indexar_caso,
)
from analytics.core.registro_acesso import ABA_INDEXADOR, registrar_consulta


@dataclass
class ItemComFonte:
    """Um item da galeria com a fonte de onde veio — a procedência completa."""

    item: ItemIndexado
    fonte: Fonte


@dataclass
class CasoAberto:
    """O que a UI precisa de um caso aberto no Indexador."""

    pasta: Path
    identificador: str
    resultados: List[ResultadoIndexacao]
    itens: List[ItemComFonte]

    @property
    def tem_selo(self) -> bool:
        """`True` se ao menos uma fonte do caso está selada."""
        return any(r.fonte.selada for r in self.resultados)


def abrir_caso(pasta_caso: Path) -> CasoAberto:
    """
    Abre um caso: indexa todas as suas fontes seladas e devolve o conjunto de
    itens pronto para a galeria. Operação de leitura — não escreve nada.
    """
    caso = pasta_do_caso(pasta_caso)
    resultados = indexar_caso(caso)

    itens: List[ItemComFonte] = []
    for resultado in resultados:
        for item in resultado.itens:
            itens.append(ItemComFonte(item=item, fonte=resultado.fonte))

    identificador = caso.name
    if tem_registro_do_caso(caso):
        dados = ler_caso(caso)
        referencia = (dados.get("referencia") or "").strip()
        if referencia:
            identificador = f"{caso.name} · {referencia}"

    return CasoAberto(
        pasta=caso,
        identificador=identificador,
        resultados=resultados,
        itens=itens,
    )


def registrar_acesso_ao_caso(pasta_caso: Path, examinador: str,
                             aba: str = ABA_INDEXADOR) -> None:
    """
    Anota no registro de acesso do caso QUEM consultou e quando — o rastro que
    a tela de entrada promete. Escreve no nível do caso, nunca na aquisição
    selada. Separado de `abrir_caso` (leitura pura, usada sem sessão nos
    testes): a consulta só vira registro quando há examinador na frente.
    """
    registrar_consulta(pasta_caso, examinador, aba)
