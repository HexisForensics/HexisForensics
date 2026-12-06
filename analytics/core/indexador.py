"""
Indexador: torna o conteúdo de uma aquisição selada navegável, **sem tocar
no selo**.

Princípio da leitura inócua: o Analytics só LÊ a aquisição. Nenhuma função
deste módulo escreve dentro da pasta de aquisição — indexar não gera arquivo,
não move nada, não regera manifesto. Lê é lê. O teste de ponta a ponta prova
isso: depois de indexar, a conferência do manifesto continua ÍNTEGRA.

Fonte da verdade do inventário: o **manifesto de hashes** (`core.hashing`).
Ele lista exatamente o que foi selado, cada caminho com o SHA-256 gravado no
momento da aquisição. Então cada item indexado já nasce com:

  - a **procedência**: o caminho relativo dentro da aquisição (onde o arquivo
    estava), e a aquisição/plataforma de origem;
  - a **integridade**: o hash selado — sem recalcular nada, é o do selo.

Itens que o manifesto lista mas não estão mais no disco entram como
`presente=False` (ausentes): o Indexador não inventa o que sumiu.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from core.case import (
    PASTA_DECIFRADOS,
    descrever_aquisicao,
    e_pasta_de_aquisicao,
    pasta_do_caso,
)
from core.hashing import ler_manifesto, localizar_manifesto

from .tipos import classificar_tipo

# Sufixo do arquivo de procedência que a decifragem grava ao lado de cada
# material em claro. Espelha `services.relatorio_service.SUFIXO_PROCEDENCIA`
# — o Analytics é outro programa e `core` não importa `services`, então a
# convenção é repetida aqui de propósito, não por esquecimento.
SUFIXO_PROCEDENCIA = ".procedencia.json"


@dataclass
class ItemIndexado:
    """Um arquivo selado da aquisição, com procedência e hash do selo."""

    relativo: str          # caminho relativo à aquisição (a procedência de origem)
    caminho: Path          # caminho absoluto no disco
    tipo: str              # foto | video | audio | documento | outro
    sha256: str            # hash SELADO no manifesto (não recalculado aqui)
    tamanho: int           # bytes no disco (0 quando ausente)
    presente: bool         # o arquivo selado ainda está no disco?

    @property
    def nome(self) -> str:
        return Path(self.relativo).name


@dataclass
class Fonte:
    """Uma aquisição vista pelo Analytics (um aparelho ou export, já selado)."""

    pasta: Path
    plataforma: str
    momento: Optional[datetime]
    selada: bool                 # tem manifesto (selo)?
    manifesto: Optional[Path]
    # Fonte derivada: material que NÃO saiu direto do selo, mas foi decifrado a
    # partir de uma aquisição (mídia e documentos do backup cifrado do iPhone).
    # `derivada_de` é o nome da aquisição de origem; vazio quando é a própria
    # aquisição selada.
    derivada_de: str = ""

    @property
    def derivada(self) -> bool:
        return bool(self.derivada_de)

    @property
    def rotulo(self) -> str:
        return self.pasta.name


@dataclass
class ResultadoIndexacao:
    """O que o Indexador extraiu de uma fonte: a fonte e seus itens."""

    fonte: Fonte
    itens: List[ItemIndexado] = field(default_factory=list)

    def contagem_por_tipo(self) -> Dict[str, int]:
        """Quantidade de itens por tipo, para os filtros do rail."""
        contagem: Dict[str, int] = {}
        for item in self.itens:
            contagem[item.tipo] = contagem.get(item.tipo, 0) + 1
        return contagem

    def do_tipo(self, *tipos: str) -> List[ItemIndexado]:
        """Itens de um ou mais tipos, na ordem indexada."""
        alvo = set(tipos)
        return [item for item in self.itens if item.tipo in alvo]

    @property
    def ausentes(self) -> List[ItemIndexado]:
        """Itens que o selo lista mas não estão no disco."""
        return [item for item in self.itens if not item.presente]


def indexar_aquisicao(pasta_aquisicao: Path) -> ResultadoIndexacao:
    """
    Indexa UMA aquisição selada: lê o manifesto e resolve cada entrada a um
    arquivo no disco, já com tipo, hash selado e procedência.

    Não escreve nada. Uma aquisição sem manifesto (não selada) devolve fonte
    com `selada=False` e lista de itens vazia — o Analytics não indexa o que
    não foi selado, para nunca apresentar como íntegro o que não tem selo.
    """
    pasta = Path(pasta_aquisicao)
    plataforma, momento = descrever_aquisicao(pasta.name)
    manifesto = localizar_manifesto(pasta)

    fonte = Fonte(
        pasta=pasta,
        plataforma=plataforma or pasta.name,
        momento=momento,
        selada=manifesto is not None,
        manifesto=manifesto,
    )

    itens: List[ItemIndexado] = []
    if manifesto is not None:
        for relativo, sha in ler_manifesto(manifesto).items():
            caminho = pasta / relativo
            presente = caminho.is_file()
            try:
                tamanho = caminho.stat().st_size if presente else 0
            except OSError:
                tamanho = 0
                presente = False
            itens.append(
                ItemIndexado(
                    relativo=relativo,
                    caminho=caminho,
                    tipo=classificar_tipo(relativo),
                    sha256=sha,
                    tamanho=tamanho,
                    presente=presente,
                )
            )

    itens.sort(key=lambda item: item.relativo)
    return ResultadoIndexacao(fonte=fonte, itens=itens)


def indexar_decifrados(pasta_decifrados: Path, derivada_de: str) -> ResultadoIndexacao:
    """
    Indexa UMA pasta de material decifrado (`<caso>/decifrados/<aquisição>/`).

    Esse material é DERIVADO: não saiu direto do selo, foi decifrado do backup
    cifrado. A honestidade está em dizer isso — a fonte é marcada
    `derivada_de=<aquisição>`. Ainda assim cada item tem procedência e hash,
    lidos do arquivo de procedência que a decifragem gravou ao lado (o blob
    selado de origem, o hash desse blob no manifesto e o hash do decifrado).

    Não escreve nada. Arquivos de procedência (`*.procedencia.json`) não entram
    como itens — são o metadado, não o conteúdo.
    """
    pasta = Path(pasta_decifrados)
    fonte = Fonte(
        pasta=pasta,
        plataforma=(descrever_aquisicao(derivada_de)[0] or derivada_de),
        momento=descrever_aquisicao(derivada_de)[1],
        selada=False,
        manifesto=None,
        derivada_de=derivada_de,
    )

    itens: List[ItemIndexado] = []
    if pasta.is_dir():
        for caminho in pasta.rglob("*"):
            if not caminho.is_file() or caminho.name.endswith(SUFIXO_PROCEDENCIA):
                continue
            proc = _ler_procedencia(Path(str(caminho) + SUFIXO_PROCEDENCIA))
            # A procedência de origem é o caminho do arquivo no aparelho; na
            # falta dela, o caminho relativo dentro de `decifrados/`.
            relativo = proc.get("origem") or caminho.relative_to(pasta).as_posix()
            try:
                tamanho = caminho.stat().st_size
            except OSError:
                tamanho = 0
            itens.append(
                ItemIndexado(
                    relativo=relativo,
                    caminho=caminho,
                    tipo=classificar_tipo(caminho.name),
                    # Hash do próprio decifrado, gravado pela decifragem (não
                    # recalculado aqui). É o que o selo do caso cobre.
                    sha256=proc.get("sha256_do_decifrado", ""),
                    tamanho=tamanho,
                    presente=True,
                )
            )

    itens.sort(key=lambda item: item.relativo)
    return ResultadoIndexacao(fonte=fonte, itens=itens)


def _ler_procedencia(caminho: Path) -> Dict[str, object]:
    """Lê o arquivo de procedência ao lado do decifrado; {} se não houver."""
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def fontes_do_caso(pasta_caso: Path) -> List[Path]:
    """
    As pastas de aquisição de um caso, da mais antiga à mais recente.

    Aceita a pasta do caso ou a de uma aquisição (sobe ao caso), reusando a
    nomenclatura de `core.case` — não reimplementa o reconhecimento de pasta.
    """
    caso = pasta_do_caso(pasta_caso)
    if not caso.is_dir():
        return []
    return sorted(
        sub for sub in caso.iterdir()
        if sub.is_dir() and e_pasta_de_aquisicao(sub.name)
    )


def decifrados_do_caso(pasta_caso: Path) -> List[Path]:
    """
    As pastas de material decifrado de um caso (`<caso>/decifrados/<aquisição>/`),
    uma por aquisição que teve conteúdo decifrado. Vazio quando não há nenhuma.
    """
    caso = pasta_do_caso(pasta_caso)
    raiz = caso / PASTA_DECIFRADOS
    if not raiz.is_dir():
        return []
    return sorted(sub for sub in raiz.iterdir() if sub.is_dir())


def indexar_caso(pasta_caso: Path) -> List[ResultadoIndexacao]:
    """
    Indexa um caso inteiro: primeiro as aquisições seladas (uma fonte cada),
    depois o material decifrado de cada aquisição (fontes derivadas, declaradas
    como tais). As fontes seladas vêm antes das derivadas.
    """
    resultados = [indexar_aquisicao(fonte) for fonte in fontes_do_caso(pasta_caso)]
    for decifrados in decifrados_do_caso(pasta_caso):
        resultados.append(indexar_decifrados(decifrados, derivada_de=decifrados.name))
    return resultados
