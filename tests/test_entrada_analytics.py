"""
Entrada do Hexis Analytics: herança da sessão do Forensics e registro de
acesso por caso.

O que travam:

  1. Quem já entrou na suíte Forensics (mesma estação) herda a sessão no
     Analytics SEM reconferir a senha — e o registro de acessos marca a
     herança, nunca "autenticado". Nome fora do cadastro não herda.
  2. Abrir um caso no Analytics anota QUEM consultou, no nível do CASO
     (`acesso_analytics.log`) — NUNCA dentro da aquisição selada. Cabeçalho
     uma vez só, depois append. Sem sessão vira ausência dita, não branco.
"""
import sys
import tempfile
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

from core.acesso import NOME_REGISTRO as REGISTRO_DE_ACESSOS  # noqa: E402
from analytics.core.registro_acesso import (  # noqa: E402
    ABA_INDEXADOR, NOME_REGISTRO, caminho_do_registro, registrar_consulta,
)
from services import sessao_service  # noqa: E402

falhas = []


def checar(nome, condicao):
    print(("  OK   " if condicao else " FALHA ") + nome)
    if not condicao:
        falhas.append(nome)


# ---------------------------------------------------------------------------
print("\n[1] Sessão herdada do Forensics: sem reconferir senha")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as tmp:
    sessao_service.usar_pasta(Path(tmp))
    try:
        sessao_service.cadastrar_e_entrar(
            {"nome": "Ana R. Lima", "registro_funcional": "RF 1", "unidade": "Perícia",
             "email": ""}, "senha123")
        sessao_service.encerrar()

        checar("examinador cadastrado herda a sessão",
               sessao_service.abrir_sessao_herdada("Ana R. Lima") is True)
        checar("e a sessão fica aberta no nome dele", sessao_service.nome() == "Ana R. Lima")
        checar("nome fora do cadastro NÃO herda",
               sessao_service.abrir_sessao_herdada("Fulano de Tal") is False)
        checar("nome vazio NÃO herda", sessao_service.abrir_sessao_herdada("") is False)

        registro = (Path(tmp) / REGISTRO_DE_ACESSOS).read_text(encoding="utf-8")
        checar("o registro de acessos marca a HERANÇA",
               "SESSÃO HERDADA DO FORENSICS" in registro)
        checar("e NÃO diz 'autenticado'/'senha conferida'",
               "senha não reconferida" in registro)
    finally:
        sessao_service.encerrar()
        sessao_service.usar_pasta(None)


# ---------------------------------------------------------------------------
print("\n[2] Registro de acesso por caso: no caso, nunca na aquisição selada")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as tmp:
    caso = Path(tmp) / "CASO_TESTE"
    aquisicao = caso / "ios_20260101_000000"      # nome no padrão de aquisição
    aquisicao.mkdir(parents=True)
    (aquisicao / "manifesto_hashes.txt").write_text("selo", encoding="utf-8")

    # Chamado com a pasta da AQUISIÇÃO: o registro tem de subir para o caso.
    alvo = registrar_consulta(aquisicao, "Ana R. Lima", ABA_INDEXADOR)
    checar("gravou o registro", alvo is not None and alvo.is_file())
    checar("no nível do CASO, não na aquisição",
           alvo == caso / NOME_REGISTRO)
    checar("nada foi escrito dentro da aquisição selada",
           not (aquisicao / NOME_REGISTRO).exists()
           and sorted(p.name for p in aquisicao.iterdir()) == ["manifesto_hashes.txt"])

    conteudo = alvo.read_text(encoding="utf-8").splitlines()
    checar("o cabeçalho abre o arquivo", conteudo[0].startswith("Registro de acesso"))
    checar("a linha traz o examinador", "Ana R. Lima" in conteudo[1])
    checar("a linha traz a aba (Indexador)", "Indexador" in conteudo[1])

    # Segunda consulta: append, cabeçalho não se repete.
    registrar_consulta(caso, "Carlos Nunes", ABA_INDEXADOR)
    linhas = alvo.read_text(encoding="utf-8").splitlines()
    checar("segunda consulta foi acrescentada", len(linhas) == 3)
    checar("o cabeçalho NÃO se repete",
           sum(1 for ln in linhas if ln.startswith("Registro de acesso")) == 1)
    checar("a segunda consulta é do outro examinador", "Carlos Nunes" in linhas[2])

    # Sem sessão: ausência dita, não campo em branco.
    with tempfile.TemporaryDirectory() as tmp2:
        caso2 = Path(tmp2) / "CASO_SEM_SESSAO"
        caso2.mkdir()
        alvo2 = registrar_consulta(caso2, "", ABA_INDEXADOR)
        checar("sem sessão, a consulta é anotada mesmo assim", alvo2 is not None)
        checar("e diz '(sem sessão)', não deixa em branco",
               "(sem sessão)" in caminho_do_registro(caso2).read_text(encoding="utf-8"))


print("\n" + "=" * 60)
if falhas:
    print(f"RESULTADO: {len(falhas)} FALHA(S): " + "; ".join(falhas))
    sys.exit(1)
print("RESULTADO: todos os testes da entrada do Analytics passaram.")
sys.exit(0)
