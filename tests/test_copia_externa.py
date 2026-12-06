"""
Testes da Cópia Integral da Mídia Externa (`core.computador.extractors.
copia_externa.CopiaExternaExtractor`).

O que travam:

  1. O GANHO sobre a Cópia Lógica: copia a unidade INTEIRA — o arquivo solto
     na raiz (que a Cópia Lógica deixava fora) e as subpastas de qualquer nome,
     não só as pastas de usuário reconhecidas.
  2. DOUTRINA: unidade sem arquivo algum é FALHA, nunca "concluída (0)".
  3. Recusa de acesso é contada e vira ressalva com chave que o serviço
     reconhece — o que faltou por recusa não é ausência na mídia.
  4. A cópia é selada (manifesto SHA-256), pronta para ser conferida e
     indexada.
  5. O módulo se registra sozinho e tem nome/descrição/limitações nos três
     idiomas.
"""
import sys
import tempfile
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

import core.computador as computador  # noqa: E402  (dispara a descoberta dos extratores)
from core.computador.extractors import copia_externa as _mod  # noqa: E402,F401
from core.computador.extractors.copia_externa import CopiaExternaExtractor  # noqa: E402
from core.hashing import conferir_manifesto, localizar_manifesto  # noqa: E402
from services.extraction_service import indica_ressalva  # noqa: E402

falhas = []


def checar(nome, condicao):
    print(("  OK   " if condicao else " FALHA ") + nome)
    if not condicao:
        falhas.append(nome)


def preparar(unidade):
    e = CopiaExternaExtractor()
    e.definir_unidade(str(unidade))
    return e


# ---------------------------------------------------------------------------
print("\n[1] Copia a unidade INTEIRA: raiz e subpastas de qualquer nome")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as tmp:
    unidade = Path(tmp) / "pendrive"
    unidade.mkdir()
    (unidade / "solto_na_raiz.jpg").write_bytes(b"foto na raiz")
    (unidade / "boleto.pdf").write_bytes(b"%PDF-fake")
    (unidade / "Pasta Qualquer").mkdir()
    (unidade / "Pasta Qualquer" / "nota.txt").write_text("conteudo", encoding="utf-8")
    (unidade / "fotos ferias").mkdir()
    (unidade / "fotos ferias" / "praia.png").write_bytes(b"png")
    saida = Path(tmp) / "aquisicao_a"
    saida.mkdir()

    resultado = preparar(unidade).executar(saida)
    destino = saida / "copia_externa"
    checar("é sucesso — dado foi obtido", resultado.sucesso)
    checar("copiou os 4 arquivos (raiz + subpastas)",
           resultado.detalhes["arquivos_copiados"] == 4)
    checar("o arquivo solto na raiz foi copiado (o que a Cópia Lógica perdia)",
           (destino / "solto_na_raiz.jpg").is_file())
    checar("a pasta de nome não reconhecido veio inteira",
           (destino / "Pasta Qualquer" / "nota.txt").is_file())
    checar("e a outra subpasta também", (destino / "fotos ferias" / "praia.png").is_file())
    checar("os bytes chegam intactos",
           (destino / "boleto.pdf").read_bytes() == b"%PDF-fake")

    # [2] A cópia é selada (manifesto) e confere — ainda dentro do tempdir.
    print("\n[2] A cópia é selada (manifesto) e confere")
    manifesto = localizar_manifesto(destino)
    checar("a cópia tem manifesto de hashes", manifesto is not None)
    checar("e a conferência do que foi copiado está íntegra",
           conferir_manifesto(destino).integro)

# ---------------------------------------------------------------------------
print("\n[3] Unidade vazia é FALHA, nunca 'concluída (0)'")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as tmp:
    unidade = Path(tmp) / "vazia"
    unidade.mkdir()
    saida = Path(tmp) / "aquisicao_b"
    saida.mkdir()

    resultado = preparar(unidade).executar(saida)
    checar("unidade sem arquivo é FALHA", not resultado.sucesso)
    checar("e diz que não havia o que copiar, não um erro de acesso",
           "nenhum arquivo" in resultado.mensagem.lower() or "não tem" in resultado.mensagem.lower())

# ---------------------------------------------------------------------------
print("\n[4] Recusa de acesso é contada e vira ressalva reconhecida")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as tmp:
    unidade = Path(tmp) / "unidade_negada"
    unidade.mkdir()
    (unidade / "ok.txt").write_text("copiavel", encoding="utf-8")
    (unidade / "negado.bin").write_bytes(b"nao le")
    saida = Path(tmp) / "aquisicao_c"
    saida.mkdir()

    extrator = preparar(unidade)
    # A recusa é simulada no ponto exato da cópia (shutil.copy2 de logical_copy).
    from core.computador.extractors import logical_copy as _lc
    original = _lc.shutil.copy2

    def copy2_falha(origem, destino, *a, **k):
        if Path(origem).name == "negado.bin":
            raise PermissionError("acesso negado pelo sistema")
        return original(origem, destino, *a, **k)

    _lc.shutil.copy2 = copy2_falha
    try:
        resultado = extrator.executar(saida)
    finally:
        _lc.shutil.copy2 = original

    checar("o que deu para copiar foi copiado — segue sucesso", resultado.sucesso)
    checar("copiou exatamente 1 (o outro foi recusado)",
           resultado.detalhes["arquivos_copiados"] == 1)
    checar("a recusa foi contada", resultado.detalhes.get("acesso_negado") == 1)
    checar("e é reconhecida como ressalva pelo serviço",
           indica_ressalva(resultado.detalhes))
    checar("a mensagem traz a ressalva de recusa",
           "RESSALVA" in resultado.mensagem)

# ---------------------------------------------------------------------------
print("\n[5] Registra-se sozinho e é trilíngue")
# ---------------------------------------------------------------------------
ids = {e.id for e in computador.listar_extratores()}
checar("o módulo está registrado na plataforma Computador",
       "computador_copia_externa" in ids)
checar("os nomes diferem entre os três idiomas (há tradução, não fallback)",
       len({CopiaExternaExtractor.nome_no_idioma(i) for i in ("pt", "es", "en")}) == 3)
checar("tem 4 limitações declaradas em PT",
       len(CopiaExternaExtractor.limitacoes_no_idioma("pt")) == 4)
checar("e nenhuma limitação saiu como chave crua (todas traduzidas em EN)",
       all(not t.startswith("mod_computador_copia_externa_")
           for t in CopiaExternaExtractor.limitacoes_no_idioma("en")))

print("\n" + "=" * 60)
if falhas:
    print(f"RESULTADO: {len(falhas)} FALHA(S): " + "; ".join(falhas))
    sys.exit(1)
print("RESULTADO: todos os testes da cópia externa passaram.")
sys.exit(0)
