"""
Exportar e imprimir um item do Indexador — sempre amarrado à procedência e ao
hash, nunca a foto pelada.

Duas saídas, as duas no NÍVEL DO CASO (`<caso>/exportados/`), jamais dentro da
aquisição selada (copiar para fora é leitura; não toca no selo):

- **Exportar** (`exportar_item`): copia o arquivo original para fora e, ao lado,
  grava um recibo de cadeia de custódia. O recibo recalcula o SHA-256 da CÓPIA e
  o confere contra o hash SELADO na aquisição — a cópia exportada se defende
  sozinha fora da ferramenta: diz de que caso e de que fonte veio, qual era o
  caminho original e se a integridade bate.
- **Imprimir** (`gerar_pdf_do_item`): monta um PDF de uma página com a mesma
  identidade dos documentos da suíte (cabeçalho com logo, rodapé com o selo do
  manifesto e "página N de M"), trazendo a procedência, a integridade e — quando
  o item é uma foto presente — a própria imagem. A UI abre esse PDF para o
  examinador imprimir.

Camada de serviço: conhece `core` e os serviços da suíte, nunca widgets.
"""
from __future__ import annotations

import platform
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from core.case import pasta_de_exportados
from core.hashing import calcular_sha256
from services import identidade_pdf as identidade
from services.idioma import traduzir
from services.relatorio_extracao_service import destino_livre

from analytics.services.indexacao_service import ItemComFonte

EXTS_IMAGEM = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff"}


class ErroExportacao(Exception):
    """Falha ao exportar ou imprimir um item (ex.: item ausente no disco)."""


@dataclass
class ResultadoExportacao:
    """O que a UI precisa relatar depois de exportar um item."""

    arquivo: Path            # a cópia exportada
    recibo: Path             # o recibo de cadeia de custódia ao lado
    sha_esperado: str        # hash selado na aquisição
    sha_conferido: str       # hash recalculado da cópia
    confere: bool            # os dois batem?


def _estacao() -> str:
    return platform.node() or traduzir("acc_estacao_desconhecida")


def _momento() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")


def _selo_do_manifesto(ic: ItemComFonte):
    """
    SHA-256 do manifesto que sela a fonte, para o rodapé do PDF.

    Fonte derivada (decifrada) não tem manifesto próprio: devolve `None`, e o
    rodapé diz "sem manifesto" em vez de inventar um selo.
    """
    manifesto = ic.fonte.manifesto
    if ic.fonte.selada and manifesto and Path(manifesto).is_file():
        return calcular_sha256(manifesto)
    return None


def exportar_item(pasta_caso: Path, ic: ItemComFonte, examinador: str) -> ResultadoExportacao:
    """
    Copia o item para `<caso>/exportados/` e grava o recibo de custódia ao lado.

    Nunca sobrescreve uma exportação anterior (carimbo de hora no nome, como os
    demais documentos). Levanta `ErroExportacao` se o item estiver ausente no
    disco — não há o que exportar de um arquivo que o selo lista mas sumiu.
    """
    it = ic.item
    if not it.presente:
        raise ErroExportacao(traduzir("exp_erro_ausente"))

    destino = pasta_de_exportados(pasta_caso)
    destino.mkdir(parents=True, exist_ok=True)
    nome = Path(it.nome)
    alvo = destino / nome.name
    if alvo.exists():  # reexportar é legítimo; a cópia de antes fica
        alvo = destino / f"{nome.stem}_{datetime.now():%Y%m%d_%H%M%S}{nome.suffix}"

    shutil.copy2(it.caminho, alvo)

    sha_conferido = calcular_sha256(alvo)
    sha_esperado = (it.sha256 or "").strip()
    confere = bool(sha_esperado) and sha_conferido.lower() == sha_esperado.lower()

    recibo = alvo.with_name(alvo.name + ".custodia.txt")
    recibo.write_text(_texto_do_recibo(ic, examinador, alvo, sha_esperado,
                                       sha_conferido, confere), encoding="utf-8")
    return ResultadoExportacao(alvo, recibo, sha_esperado, sha_conferido, confere)


def _texto_do_recibo(ic: ItemComFonte, examinador: str, arquivo: Path,
                     sha_esperado: str, sha_conferido: str, confere: bool) -> str:
    it = ic.item
    fonte = ic.fonte
    if fonte.selada:
        procedencia = traduzir("an_selada")
        rotulo_caminho = traduzir("an_caminho_original")
    elif fonte.derivada:
        procedencia = traduzir("an_decifrado_de", de=fonte.derivada_de)
        rotulo_caminho = traduzir("an_caminho_aparelho")
    else:
        procedencia = traduzir("an_sem_selo")
        rotulo_caminho = traduzir("an_caminho_original")

    conferencia = traduzir("exp_confere_ok") if confere else (
        traduzir("exp_confere_sem_selo") if not sha_esperado
        else traduzir("exp_confere_falha"))

    linhas = [
        traduzir("exp_recibo_titulo"),
        "=" * 60,
        f"{traduzir('exp_rec_ferramenta')}: {_identificacao()}",
        f"{traduzir('exp_rec_examinador')}: {examinador or traduzir('acc_sem_sessao')}",
        f"{traduzir('exp_rec_estacao')}: {_estacao()}",
        f"{traduzir('exp_rec_momento')}: {_momento()}",
        "",
        f"{traduzir('exp_rec_item')}: {it.nome}",
        f"{traduzir('an_fonte_label')} {fonte.plataforma} · {fonte.rotulo}  ({procedencia})",
        f"{rotulo_caminho} {it.relativo}",
        f"{traduzir('exp_rec_arquivo')}: {arquivo.name}",
        "",
        f"{traduzir('exp_rec_sha_selo')}: {sha_esperado or '—'}",
        f"{traduzir('exp_rec_sha_copia')}: {sha_conferido}",
        f"{traduzir('exp_rec_conferencia')}: {conferencia}",
        "",
        traduzir("exp_rec_nota"),
    ]
    return "\n".join(linhas) + "\n"


def gerar_pdf_do_item(pasta_caso: Path, ic: ItemComFonte, examinador: str) -> Path:
    """
    Monta o PDF de custódia de UM item e devolve onde ficou (`<caso>/exportados/`).

    Mesma identidade dos documentos da suíte: cabeçalho com logo, rodapé com o
    selo do manifesto e "página N de M". A UI abre o PDF para imprimir.
    """
    from reportlab.platypus import Paragraph, Spacer

    it = ic.item
    fonte = ic.fonte
    e = identidade.estilos()
    largura = identidade.largura_util()

    if fonte.selada:
        procedencia = traduzir("an_selada")
        rotulo_caminho = traduzir("an_caminho_original")
        nota_hash = traduzir("an_sha_nota_selo")
    elif fonte.derivada:
        procedencia = traduzir("an_decifrado_de", de=fonte.derivada_de)
        rotulo_caminho = traduzir("an_caminho_aparelho")
        nota_hash = traduzir("an_sha_nota_decifrado")
    else:
        procedencia = traduzir("an_sem_selo")
        rotulo_caminho = traduzir("an_caminho_original")
        nota_hash = traduzir("an_sha_nota_selo")

    estado = traduzir("an_presente") if it.presente else traduzir("an_ausente")
    pares = [
        (traduzir("exp_rec_item"), identidade.escapar(it.nome)),
        (traduzir("an_fonte_label").rstrip(":"),
         identidade.escapar(f"{fonte.plataforma} · {fonte.rotulo} ({procedencia})")),
        (rotulo_caminho, Paragraph(identidade.escapar(it.relativo), e["mono"])),
        ("SHA-256 (" + nota_hash + ")", Paragraph(identidade.escapar(it.sha256), e["mono"])),
        (traduzir("an_tamanho").rstrip(":"), _formatar_tamanho(it.tamanho)),
        (traduzir("an_estado").rstrip(":"), identidade.escapar(estado)),
    ]

    historia = [
        Spacer(1, 6),
        Paragraph(identidade.escapar(traduzir("exp_pdf_titulo")), e["titulo"]),
        Paragraph(identidade.escapar(traduzir("exp_pdf_sub", caso=pasta_do_nome(pasta_caso),
                                              examinador=examinador or traduzir("acc_sem_sessao"))),
                  e["subtitulo"]),
        identidade.tabela_de_pares(pares, largura),
    ]

    # Se é foto presente e legível, a própria imagem entra como anexo.
    if it.presente and it.caminho.suffix.lower() in EXTS_IMAGEM:
        imagem = identidade.imagem_ajustada(it.caminho, largura, 12 * 28.35)  # ~12cm
        if imagem is not None:
            historia += [Spacer(1, 10),
                         Paragraph(identidade.escapar(traduzir("exp_pdf_anexo")), e["subsecao"]),
                         imagem]

    historia += [Spacer(1, 10), Paragraph(identidade.escapar(traduzir("exp_rec_nota")), e["nota"])]

    destino = pasta_de_exportados(pasta_caso)
    caminho = destino_livre(destino, f"item_{Path(it.nome).stem}")
    identidade.montar_documento(
        caminho,
        traduzir("exp_pdf_titulo"),
        historia,
        rastreio=f"{pasta_do_nome(pasta_caso)} · {fonte.rotulo}",
        selo=_selo_do_manifesto(ic),
        autor=examinador or "",
    )
    return caminho


def pasta_do_nome(pasta_caso: Path) -> str:
    from core.case import pasta_do_caso
    return pasta_do_caso(pasta_caso).name


def _identificacao() -> str:
    from analytics.versao import identificacao_analytics
    return identificacao_analytics()


def _formatar_tamanho(n: float) -> str:
    if n < 1024:
        return f"{int(n)} B"
    for unidade in ("KiB", "MiB", "GiB"):
        n /= 1024
        if n < 1024 or unidade == "GiB":
            return f"{n:.1f} {unidade}"
    return f"{n:.1f} GiB"
