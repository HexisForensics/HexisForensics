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

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from core.case import descrever_aquisicao, e_pasta_de_aquisicao, pasta_do_caso
from core.hashing import ler_manifesto, localizar_manifesto

from .tipos import classificar_tipo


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


def indexar_caso(pasta_caso: Path) -> List[ResultadoIndexacao]:
    """Indexa todas as aquisições seladas de um caso, uma por fonte."""
    return [indexar_aquisicao(fonte) for fonte in fontes_do_caso(pasta_caso)]
