"""
Registro de acesso do Analytics — quem consultou cada caso, e quando.

A tela de entrada promete isto ao examinador: *"o nome entra no registro de
acesso de cada caso aberto no Analytics — data, hora e aba"*. É o que dá
auditabilidade à consulta: o Analytics só lê a aquisição, mas deixar rastro
de QUEM abriu o caso é dever de quem opera sobre prova.

Onde mora: `<caso>/acesso_analytics.log`, no nível do CASO — nunca dentro da
aquisição selada. Ler e indexar não altera a aquisição; anotar a consulta é
uma escrita no caso, fora de qualquer selo, append-only (nunca reescreve).

Camada `core`: não importa PySide6 nem `services`.
"""

from __future__ import annotations

import platform
from datetime import datetime
from pathlib import Path

from core.case import idioma_para_selar, pasta_do_caso
from core.idioma import traduzir

NOME_REGISTRO = "acesso_analytics.log"

# Abas do Analytics, como chaves estáveis (o rótulo traduz na escrita).
ABA_INDEXADOR = "indexador"
ABA_ANALISADOR = "analisador"


def caminho_do_registro(pasta: Path) -> Path:
    """O arquivo de registro de acesso, no nível do caso."""
    return pasta_do_caso(Path(pasta)) / NOME_REGISTRO


def registrar_consulta(pasta: Path, examinador: str, aba: str = ABA_INDEXADOR) -> Path | None:
    """
    Anota uma consulta: data/hora, examinador, aba e estação. Devolve o caminho
    do registro, ou `None` se não foi possível gravar — a consulta não depende
    de o registro ter sido escrito (nunca travar a leitura por causa do log),
    mas a falha não passa por sucesso.

    `examinador` vazio vira "(sem sessão)": ausência dita, não campo em branco.
    """
    caso = pasta_do_caso(Path(pasta))
    idi = idioma_para_selar(caso)
    alvo = caso / NOME_REGISTRO
    nome = (examinador or "").strip() or traduzir("acc_sem_sessao", idi)
    rotulo_aba = traduzir(f"acc_aba_{aba}", idi)
    estacao = platform.node() or traduzir("acc_estacao_desconhecida", idi)
    agora = datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        novo = not alvo.exists()
        caso.mkdir(parents=True, exist_ok=True)
        with open(alvo, "a", encoding="utf-8") as arquivo:
            if novo:
                arquivo.write(traduzir("acc_cabecalho", idi) + "\n")
            arquivo.write(f"{agora}  {nome}  ·  {rotulo_aba}  ·  {estacao}\n")
        return alvo
    except OSError:
        return None
