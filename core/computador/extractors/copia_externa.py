"""
Cópia integral de mídia externa: copia TODO o conteúdo de arquivos da unidade
selecionada (pendrive, cartão de memória, HD externo), preservando a estrutura
de pastas, com hash SHA-256 por arquivo no momento da aquisição.

Por que existe, ao lado da Cópia Lógica: a Cópia Lógica só alcança pastas de
usuário reconhecidas (Documentos/Desktop/Downloads/Imagens). Numa mídia
removível o material quase nunca está nessas pastas — está solto na raiz. A
primeira execução contra pendrive real (30/08/2026) devolveu "6 arquivos
copiados" tendo deixado de fora justamente o arquivo solto na raiz; a Cópia
Lógica passou a CONTAR o que ficou fora, e a apontar para cá e para a Imagem
do Volume. Este módulo é esse "cá": copia a unidade inteira, para que o
conteúdo exista de fato — pronto para ser conferido e navegado (Indexador),
não apenas catalogado como no Índice de Arquivos.

Reusa as primitivas já endurecidas da Cópia Lógica (`CopiaLogicaExtractor`):
a varredura com `os.walk(followlinks=False)` que não entra em ciclo de
link/junção, o descarte de placeholders de nuvem (OneDrive/Google Drive) que
travariam a cópia, a recusa de acesso contada sem abortar, e a exclusão
dinâmica da própria instalação da suíte (periciar o disco onde a suíte roda,
comum em teste sem mídia à mão, copiaria o próprio código/saída num loop).
"""

from __future__ import annotations

from pathlib import Path

from core.base_extractor import ResultadoExtracao
from core.hashing import gerar_manifesto
from core.registry import registrar_extrator

from .logical_copy import CopiaLogicaExtractor


@registrar_extrator
class CopiaExternaExtractor(CopiaLogicaExtractor):
    id = "computador_copia_externa"
    nome_exibicao = "Cópia Integral da Mídia Externa (pendrive, cartão, HD)"
    ordem = 5
    descricao = (
        "Copia TODO o conteúdo de arquivos da unidade externa selecionada "
        "(pendrive, cartão de memória, HD externo), preservando a estrutura de "
        "pastas, com hash SHA-256 por arquivo para a cadeia de custódia. É a "
        "cópia indicada quando o material está solto na mídia, e não em pastas "
        "de usuário. Não requer privilégios especiais."
    )

    limitacoes_conhecidas = (
        "Copia os arquivos existentes no sistema de arquivos. Arquivos apagados e "
        "espaço não alocado não são alcançados — isso exige a Imagem do Volume.",
        "Arquivo que exista somente na nuvem (OneDrive/Google Drive) e não tenha "
        "sido baixado para a mídia é pulado, e contado como tal: o conteúdo não "
        "está fisicamente na mídia para ser copiado, e a ferramenta não o busca no "
        "serviço remoto.",
        "Recusa de leitura de arquivo ou de pasta é contada e declarada. O que "
        "faltar na cópia por esse motivo nunca é reportado como ausência na mídia.",
        "A leitura é feita na unidade já montada pelo sistema. A ferramenta nada "
        "grava nela, mas não interpõe bloqueador de escrita e nada pode afirmar "
        "sobre o que o sistema operacional tenha escrito ao montá-la.",
    )

    def executar(self, pasta_caso: Path) -> ResultadoExtracao:
        self.definir_idioma_do_selo(pasta_caso)
        raiz_unidade = Path(self.unidade_obrigatoria())
        pasta_destino = pasta_caso / "copia_externa"
        pasta_destino.mkdir(parents=True, exist_ok=True)
        pastas_ignoradas = self.pastas_a_ignorar(pasta_caso)

        self.log(self._t("lg_ce_copiando", raiz=raiz_unidade))

        self.log(self._t("lg_cl_contando"))
        self._total_arquivos = self._contar_arquivos(raiz_unidade, pastas_ignoradas)
        self._arquivos_processados = 0
        self.log(self._t("lg_cl_a_copiar", n=self._total_arquivos))

        if self._total_arquivos == 0:
            mensagem = self._t("lg_ce_vazia")
            self.log(self._t("lg_cl_sem_pastas_log", valor=mensagem))
            return ResultadoExtracao(False, mensagem, caminho_saida=pasta_destino)

        copiados, pulados_nuvem, negados = self._copiar_pasta(
            raiz_unidade, pasta_destino, pastas_ignoradas
        )

        if self.cancelado:
            return ResultadoExtracao(
                False,
                self._t("lg_cl_cancelada", n=copiados),
                caminho_saida=pasta_destino,
                detalhes={"incompleta": True, "cancelada": True},
            )

        self.log(self._t("lg_cl_manifesto"))
        gerar_manifesto(
            pasta_destino,
            log_callback=self.log,
            progress_callback=lambda p: self.progresso(80 + int(p * 0.2)),
        )

        detalhes: dict = {
            "arquivos_copiados": copiados,
            "arquivos_sem_acesso": negados,
        }
        if pulados_nuvem:
            detalhes["arquivos_pulados_nuvem"] = pulados_nuvem
        if negados:
            detalhes["acesso_negado"] = negados

        if copiados == 0:
            return ResultadoExtracao(
                False,
                self._t("lg_ce_nada_msg", n=negados),
                caminho_saida=pasta_destino,
                detalhes=detalhes,
            )

        mensagem = self._t("lg_ce_msg_ok", n=copiados)
        if pulados_nuvem:
            mensagem += self._t("lg_cl_nuvem", n=pulados_nuvem)
        if negados:
            mensagem += self._t("lg_cl_ress_negado", n=negados)

        self.log(self._t("lg_concluido", valor=mensagem))
        return ResultadoExtracao(
            True, mensagem, caminho_saida=pasta_destino, detalhes=detalhes
        )
