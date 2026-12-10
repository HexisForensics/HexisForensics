"""
Testes de Exportar/Imprimir item (Hexis Analytics) — saída amarrada à custódia.

O que estes testes travam:

  1. Exportar copia o arquivo para `<caso>/exportados/` (NÍVEL DO CASO) e grava
     um recibo ao lado; o recibo recalcula o SHA-256 da cópia e o CONFERE contra
     o hash selado na aquisição.
  2. DOUTRINA: exportar é leitura inócua. Depois de exportar, a aquisição selada
     continua ÍNTEGRA e NENHUM arquivo novo aparece dentro dela — a saída mora
     fora do selo.
  3. Item que o selo lista mas sumiu do disco não se exporta (erro claro).
  4. Imprimir gera um PDF de custódia não vazio, também fora do selo.
"""
import sys
import tempfile
from datetime import datetime
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

from core.idioma import definir_idioma
definir_idioma("pt")

from core.case import PASTA_EXPORTADOS, criar_pasta_aquisicao, pasta_do_caso
from core.hashing import conferir_manifesto, gerar_manifesto, ler_manifesto
from analytics.services.indexacao_service import abrir_caso
from analytics.services import exportacao_service as X

falhas = []


def checar(nome, condicao):
    print(("  OK   " if condicao else " FALHA ") + nome)
    if not condicao:
        falhas.append(nome)


def _arquivos(pasta):
    return {p.relative_to(pasta).as_posix() for p in Path(pasta).rglob("*") if p.is_file()}


def _montar_aquisicao_selada(raiz):
    pasta = criar_pasta_aquisicao(raiz, "CASO_001", "Android", datetime(2026, 12, 6, 10, 0, 0))
    (pasta / "media" / "Camera").mkdir(parents=True)
    (pasta / "media" / "Camera" / "IMG_0001.jpg").write_bytes(b"conteudo-foto-1")
    (pasta / "documentos").mkdir()
    (pasta / "documentos" / "comprovante.pdf").write_bytes(b"%PDF-1.4 fake")
    gerar_manifesto(pasta)
    return pasta


# ---------------------------------------------------------------------------
print("\n[1] Exportar copia para <caso>/exportados/ e o recibo CONFERE o hash")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    raiz = Path(td)
    pasta = _montar_aquisicao_selada(raiz)
    caso = pasta_do_caso(pasta)
    manifesto = ler_manifesto(sorted(pasta.glob("manifesto_hashes*.txt"))[0])

    aberto = abrir_caso(caso)
    foto = next(ic for ic in aberto.itens if ic.item.nome == "IMG_0001.jpg")

    r = X.exportar_item(caso, foto, "Filipe de Morais")
    checar("a cópia exportada existe no disco", r.arquivo.is_file())
    checar("o recibo de custódia foi gravado ao lado", r.recibo.is_file())
    checar("a exportação mora em <caso>/exportados/ (nível do caso)",
           r.arquivo.parent == caso / PASTA_EXPORTADOS)
    checar("o SHA-256 da cópia bate com o selado na aquisição",
           r.confere and r.sha_conferido == manifesto["media/Camera/IMG_0001.jpg"])
    texto = r.recibo.read_text(encoding="utf-8")
    checar("o recibo traz o SHA-256 selado", r.sha_esperado in texto)
    checar("o recibo declara a conferência", "CONFERE" in texto)

# ---------------------------------------------------------------------------
print("\n[2] DOUTRINA: exportar nao toca o selo (saida fora da aquisicao)")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    raiz = Path(td)
    pasta = _montar_aquisicao_selada(raiz)
    caso = pasta_do_caso(pasta)

    antes = _arquivos(pasta)
    aberto = abrir_caso(caso)
    foto = next(ic for ic in aberto.itens if ic.item.nome == "IMG_0001.jpg")
    X.exportar_item(caso, foto, "Filipe de Morais")
    X.gerar_pdf_do_item(caso, foto, "Filipe de Morais")
    depois = _arquivos(pasta)

    checar("nenhum arquivo novo apareceu DENTRO da aquisição selada", antes == depois)
    conferencia = conferir_manifesto(pasta)
    checar("a aquisição continua ÍNTEGRA depois de exportar/imprimir", conferencia.integro)
    checar("nada foi acrescentado à aquisição", conferencia.acrescentados == [])
    checar("a pasta de exportados fica no caso, irmã da aquisição",
           (caso / PASTA_EXPORTADOS).is_dir() and (caso / PASTA_EXPORTADOS) != pasta)

# ---------------------------------------------------------------------------
print("\n[3] Item ausente no disco nao se exporta (erro claro)")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    raiz = Path(td)
    pasta = _montar_aquisicao_selada(raiz)
    caso = pasta_do_caso(pasta)
    (pasta / "media" / "Camera" / "IMG_0001.jpg").unlink()  # some do disco

    aberto = abrir_caso(caso)
    foto = next(ic for ic in aberto.itens if ic.item.nome == "IMG_0001.jpg")
    checar("a foto apagada é ausente", not foto.item.presente)
    try:
        X.exportar_item(caso, foto, "Filipe de Morais")
        checar("exportar item ausente levanta ErroExportacao", False)
    except X.ErroExportacao:
        checar("exportar item ausente levanta ErroExportacao", True)

# ---------------------------------------------------------------------------
print("\n[4] Imprimir gera PDF de custodia nao vazio, fora do selo")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    raiz = Path(td)
    pasta = _montar_aquisicao_selada(raiz)
    caso = pasta_do_caso(pasta)

    aberto = abrir_caso(caso)
    doc = next(ic for ic in aberto.itens if ic.item.nome == "comprovante.pdf")
    pdf = X.gerar_pdf_do_item(caso, doc, "Filipe de Morais")
    checar("o PDF foi gerado em <caso>/exportados/", pdf.is_file() and pdf.parent == caso / PASTA_EXPORTADOS)
    checar("o PDF não está vazio", pdf.stat().st_size > 1000)
    checar("o PDF é um arquivo PDF", pdf.read_bytes()[:5] == b"%PDF-")

# ---------------------------------------------------------------------------
print("\n" + "=" * 60)
if falhas:
    print(f"RESULTADO: {len(falhas)} FALHA(S): " + "; ".join(falhas))
    sys.exit(1)
print("RESULTADO: todos os testes de exportacao passaram.")
sys.exit(0)
