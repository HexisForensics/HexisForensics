"""
Testes do núcleo do Indexador (Hexis Analytics).

O que estes testes travam:

  1. O manifesto é o inventário: cada item indexado sai com o HASH SELADO e a
     procedência (caminho relativo), sem recalcular nada.
  2. A classificação por tipo (foto/vídeo/áudio/documento/outro) organiza a
     galeria.
  3. Item que o selo lista mas sumiu do disco é AUSENTE — não se inventa o que
     não está lá.
  4. DOUTRINA: indexar é leitura inócua. Depois de indexar, nenhum arquivo novo
     aparece na aquisição e a conferência do manifesto continua ÍNTEGRA. Ler a
     evidência não pode alterar o selo.
  5. Aquisição sem manifesto não é indexada como se fosse selada.
"""
import sys
import tempfile
from datetime import datetime
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

import json

from core.case import PASTA_DECIFRADOS, criar_pasta_aquisicao, pasta_do_caso
from core.hashing import conferir_manifesto, gerar_manifesto, ler_manifesto
from analytics.core.indexador import (
    SUFIXO_PROCEDENCIA,
    indexar_aquisicao,
    indexar_caso,
    fontes_do_caso,
)
from analytics.core.tipos import classificar_tipo

falhas = []


def checar(nome, condicao):
    print(("  OK   " if condicao else " FALHA ") + nome)
    if not condicao:
        falhas.append(nome)


def _arquivos(pasta):
    return {p.relative_to(pasta).as_posix() for p in Path(pasta).rglob("*") if p.is_file()}


def _montar_aquisicao_selada(raiz):
    """Cria uma aquisição com conteúdo variado e a SELA (gera o manifesto)."""
    pasta = criar_pasta_aquisicao(raiz, "CASO_001", "Android", datetime(2026, 12, 6, 10, 0, 0))
    (pasta / "media" / "Camera").mkdir(parents=True)
    (pasta / "media" / "Camera" / "IMG_0001.jpg").write_bytes(b"conteudo-foto-1")
    (pasta / "media" / "Camera" / "VID_0002.mp4").write_bytes(b"conteudo-video-2")
    (pasta / "media" / "Audio").mkdir(parents=True)
    (pasta / "media" / "Audio" / "AUD_0003.m4a").write_bytes(b"conteudo-audio-3")
    (pasta / "documentos").mkdir()
    (pasta / "documentos" / "comprovante.pdf").write_bytes(b"%PDF-1.4 fake")
    (pasta / "banco.db").write_bytes(b"SQLite format 3\x00 fake")
    gerar_manifesto(pasta)
    return pasta


# ---------------------------------------------------------------------------
print("\n[1] Classificacao por tipo (so a extensao, nunca le o arquivo)")
# ---------------------------------------------------------------------------
checar("jpg e foto", classificar_tipo("a/IMG.JPG") == "foto")
checar("heic e foto", classificar_tipo("x.heic") == "foto")
checar("mp4 e video", classificar_tipo("VID.mp4") == "video")
checar("m4a e audio", classificar_tipo("nota.m4a") == "audio")
checar("pdf e documento", classificar_tipo("doc.pdf") == "documento")
checar("db e outro", classificar_tipo("banco.db") == "outro")
checar("sem extensao e outro", classificar_tipo("INDICE") == "outro")

# ---------------------------------------------------------------------------
print("\n[2] Cada item sai com o hash SELADO e a procedencia")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    raiz = Path(td)
    pasta = _montar_aquisicao_selada(raiz)
    manifesto = ler_manifesto(sorted(pasta.glob("manifesto_hashes*.txt"))[0])

    resultado = indexar_aquisicao(pasta)
    checar("a fonte esta selada", resultado.fonte.selada)
    checar("a plataforma foi reconhecida", resultado.fonte.plataforma == "Android")

    por_rel = {it.relativo: it for it in resultado.itens}
    foto = por_rel.get("media/Camera/IMG_0001.jpg")
    checar("a foto foi indexada pela procedencia (caminho relativo)", foto is not None)
    if foto:
        checar("o tipo da foto e foto", foto.tipo == "foto")
        checar("o hash do item e o hash do manifesto (nao recalculado)",
               foto.sha256 == manifesto["media/Camera/IMG_0001.jpg"])
        checar("a foto esta presente no disco", foto.presente)
        checar("o tamanho confere", foto.tamanho == len(b"conteudo-foto-1"))

    contagem = resultado.contagem_por_tipo()
    checar("contagem: 1 foto", contagem.get("foto") == 1)
    checar("contagem: 1 video", contagem.get("video") == 1)
    checar("contagem: 1 audio", contagem.get("audio") == 1)
    checar("do_tipo(foto, video) devolve 2 itens", len(resultado.do_tipo("foto", "video")) == 2)

# ---------------------------------------------------------------------------
print("\n[3] Item selado que sumiu do disco entra como AUSENTE")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    raiz = Path(td)
    pasta = _montar_aquisicao_selada(raiz)
    (pasta / "media" / "Camera" / "IMG_0001.jpg").unlink()

    resultado = indexar_aquisicao(pasta)
    foto = {it.relativo: it for it in resultado.itens}.get("media/Camera/IMG_0001.jpg")
    checar("a foto apagada continua no indice (o selo a lista)", foto is not None)
    if foto:
        checar("a foto apagada e marcada como ausente", not foto.presente)
    checar("ausentes traz exatamente 1 item", len(resultado.ausentes) == 1)

# ---------------------------------------------------------------------------
print("\n[4] DOUTRINA: indexar nao toca o selo (leitura inocua)")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    raiz = Path(td)
    pasta = _montar_aquisicao_selada(raiz)

    antes = _arquivos(pasta)
    indexar_aquisicao(pasta)
    indexar_aquisicao(pasta)   # indexar de novo tambem nao pode escrever
    depois = _arquivos(pasta)
    checar("indexar nao cria, move nem apaga arquivo algum", antes == depois)

    conferencia = conferir_manifesto(pasta)
    checar("a conferencia do manifesto continua INTEGRA depois de indexar",
           conferencia.integro)
    checar("nenhum arquivo foi acrescentado pela indexacao",
           conferencia.acrescentados == [])

# ---------------------------------------------------------------------------
print("\n[5] Aquisicao sem manifesto nao e indexada como selada")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    raiz = Path(td)
    pasta = criar_pasta_aquisicao(raiz, "CASO_009", "Android", datetime(2026, 12, 6, 11, 0, 0))
    (pasta / "media").mkdir()
    (pasta / "media" / "solta.jpg").write_bytes(b"sem selo")

    resultado = indexar_aquisicao(pasta)
    checar("fonte sem manifesto nao e selada", not resultado.fonte.selada)
    checar("sem selo, nada e indexado", resultado.itens == [])

    # E as fontes do caso ainda assim sao encontradas pela nomenclatura.
    fontes = fontes_do_caso(pasta)
    checar("fontes_do_caso encontra a aquisicao pela nomenclatura", pasta in fontes)

# ---------------------------------------------------------------------------
print("\n[6] Material decifrado entra como fonte DERIVADA, declarada como tal")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    raiz = Path(td)
    pasta = _montar_aquisicao_selada(raiz)  # aquisicao selada do caso CASO_001
    caso = pasta_do_caso(pasta)

    # Simula o que a decifragem grava: <caso>/decifrados/<aquisicao>/... com a
    # foto em claro e a procedencia ao lado.
    dec = caso / PASTA_DECIFRADOS / pasta.name / "CameraRollDomain" / "Media"
    dec.mkdir(parents=True)
    foto = dec / "IMG_1001.HEIC"
    foto.write_bytes(b"foto-em-claro-decifrada")
    procedencia = {
        "origem": "CameraRollDomain/Media/DCIM/100APPLE/IMG_1001.HEIC",
        "blob_no_backup": "backup_cifrado/UDID/aa/aabbcc",
        "sha256_do_blob": "a" * 64,
        "sha256_do_blob_no_manifesto": "a" * 64,
        "sha256_do_decifrado": "b" * 64,
        "bytes_do_decifrado": len(b"foto-em-claro-decifrada"),
    }
    Path(str(foto) + SUFIXO_PROCEDENCIA).write_text(
        json.dumps(procedencia, ensure_ascii=False), encoding="utf-8")

    resultados = indexar_caso(caso)
    seladas = [r for r in resultados if r.fonte.selada]
    derivadas = [r for r in resultados if r.fonte.derivada]
    checar("o caso tem uma fonte selada e uma derivada",
           len(seladas) == 1 and len(derivadas) == 1)
    checar("fontes seladas vem antes das derivadas", resultados[0].fonte.selada)

    if derivadas:
        dv = derivadas[0]
        checar("a fonte derivada declara de qual aquisicao veio",
               dv.fonte.derivada_de == pasta.name and not dv.fonte.selada)
        itens = dv.itens
        checar("o decifrado foi indexado (procedencia json nao vira item)",
               len(itens) == 1 and itens[0].nome == "IMG_1001.HEIC")
        if itens:
            it = itens[0]
            checar("a procedencia e o caminho do arquivo NO APARELHO",
                   it.relativo == "CameraRollDomain/Media/DCIM/100APPLE/IMG_1001.HEIC")
            checar("o hash e o do proprio decifrado (lido da procedencia)",
                   it.sha256 == "b" * 64)
            checar("o tipo foi classificado (heic = foto)", it.tipo == "foto")

# ---------------------------------------------------------------------------
print("\n" + "=" * 60)
if falhas:
    print(f"RESULTADO: {len(falhas)} FALHA(S): " + "; ".join(falhas))
    sys.exit(1)
print("RESULTADO: todos os testes do indexador passaram.")
sys.exit(0)
