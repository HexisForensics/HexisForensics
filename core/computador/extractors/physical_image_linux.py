"""
Imagem bit-a-bit do disco no Linux — contraparte de `ImagemFisicaExtractor`
(Windows). Compartilha a DOUTRINA pela base `_ImagemBitABit` (hash na
aquisição, erro distinto de fim, excesso = falha); o que muda é a leitura do
dispositivo e, com ela, o que a imagem contém.

Diferenças que importam, medidas no Kali real:

- O alvo é o **disco de bloco inteiro** (`/dev/sdb`), não a letra de uma
  partição montada. A imagem, portanto, CONTÉM a tabela de partição, todas
  as partições e o espaço não alocado — o oposto da limitação nº 1 do
  Windows. As limitações declaradas aqui refletem isso, e seria desonesto
  reusar as do Windows.
- A leitura bruta exige **root**: `open('/dev/sdX', 'rb')` sem privilégio
  levanta `PermissionError`, tratada como abertura que falhou — nunca como
  imagem vazia. O privilégio é checado em `disponivel()`, para não descobrir
  depois de horas de cópia.
- O tamanho de referência vem de `/sys/block/<nome>/size` (em setores de
  512 bytes, convenção do kernel), que **não exige root** e não lê o
  conteúdo do disco. É o equivalente ao `IOCTL_DISK_GET_LENGTH_INFO` do
  Windows e à partição declarada no Android: a referência de completude.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional, Tuple

from core.base_extractor import ResultadoExtracao
from core.hashing import EscritorComHash
from core.registry import registrar_extrator

from .. import disk_client
from ..disk_client_linux import usuario_e_root
from .physical_image import (
    BLOCOS_ENTRE_AVISOS,
    TAMANHO_BLOCO,
    _ImagemBitABit,
)

_SETOR = 512  # /sys/block/<nome>/size é sempre em setores de 512 bytes

# Chaves de mensagem do caminho Linux (fala "disco" e "erro do sistema").
_MSG_LINUX = {
    "abrindo": "lg_id_abrindo",
    "nao_abriu": "lg_id_nao_abriu",
    "comprimento": "lg_id_comprimento",
    "sem_comprimento": "lg_id_sem_comprimento",
    "iniciando": "lg_id_iniciando",
    "transmitindo": "lg_pi_transmitindo",  # genérica: não diz "volume"
    "progresso": "lg_pi_progresso",        # genérica
    "sha": "lg_pi_sha",                    # genérica
    "erro_leitura": "lg_id_erro_leitura",
    "msg_ok": "lg_id_msg_ok",
    "concluido": "lg_id_concluido",
    "zero": "lg_id_zero",
    "tam_nao_obtido": "lg_id_tam_nao_obtido",
    "tam_maior": "lg_id_tam_maior",
    "tam_margem": "lg_id_tam_margem",
    "tam_incompleta": "lg_id_tam_incompleta",
}


@registrar_extrator
class ImagemDiscoExtractor(_ImagemBitABit):
    id = "computador_imagem_disco"
    nome_exibicao = "Imagem do Disco (Bit-a-Bit)"
    ordem = 90
    descricao = (
        "Gera uma imagem bit-a-bit (.img) do disco de bloco selecionado "
        "(/dev/sdX) no Linux, com SHA-256 calculado durante a aquisição e "
        "conferência do tamanho ao final. Requer privilégios de root (sudo)."
    )
    rotulo_privilegio = "requer root"

    # Limitações VERDADEIRAS no Linux: imagem do disco inteiro. O que ela
    # não resolve é o bloqueio físico de escrita e a recuperação de dado já
    # sobrescrito — nunca "é só do volume", que aqui seria falso.
    limitacoes_conhecidas = (
        "A imagem é do disco de bloco inteiro (/dev/sdX): inclui a tabela de "
        "partição, todas as partições e o espaço não alocado. Uma partição "
        "isolada não é o alvo deste módulo.",
        "A ferramenta abre o dispositivo somente para leitura e nada grava "
        "nele, mas não interpõe bloqueador de escrita por hardware: nada pode "
        "afirmar sobre o que o sistema operacional tenha escrito no disco ao "
        "montá-lo automaticamente, antes desta execução.",
        "A imagem preserva o que o disco continha no momento da coleta. Cópia "
        "bit-a-bit não é sinônimo de recuperação integral: dado já sobrescrito "
        "não é recuperado por ela.",
    )

    _MSG = _MSG_LINUX

    def _plataforma_ok(self) -> bool:
        return disk_client.rodando_no_linux()

    def _msg_plataforma(self) -> str:
        return "lg_cb_so_linux"

    def disponivel(self) -> Tuple[bool, str]:
        disponivel_base, motivo = super().disponivel()
        if not disponivel_base:
            return disponivel_base, motivo

        if not usuario_e_root():
            return False, self._t("lg_id_sem_root")
        return True, ""

    def executar(self, pasta_caso: Path) -> ResultadoExtracao:
        self.definir_idioma_do_selo(pasta_caso)
        caminho_dev = self.unidade_obrigatoria()
        pasta_fisica = pasta_caso / "physical"
        pasta_fisica.mkdir(parents=True, exist_ok=True)
        nome_dev = os.path.basename(caminho_dev.rstrip("/"))
        caminho_imagem = pasta_fisica / f"imagem_disco_{nome_dev}.img"

        self.log(self._t(self._MSG["abrindo"], caminho=caminho_dev))
        try:
            origem = open(caminho_dev, "rb", buffering=0)
        except OSError as erro:
            # Sem root a abertura levanta PermissionError. Abertura que falha
            # NUNCA vira imagem de 0 byte: encerra com falha explícita.
            mensagem = self._t(self._MSG["nao_abriu"], caminho=caminho_dev,
                               erro=erro.errno if erro.errno is not None else erro)
            self.log(self._t("lg_falha", valor=mensagem))
            return ResultadoExtracao(False, mensagem, detalhes={"acesso_negado": True})

        tamanho_disco = self._tamanho_do_disco(caminho_dev)
        if tamanho_disco:
            self.log(self._t(self._MSG["comprimento"], valor=self._formatar(tamanho_disco)))
        else:
            self.log(self._t("lg_ressalva", valor=self._t(self._MSG["sem_comprimento"])))

        erro_leitura: Optional[int] = None
        try:
            with open(caminho_imagem, "wb") as arquivo_saida:
                escritor = EscritorComHash(arquivo_saida)
                blocos = 0

                self.log(self._t(self._MSG["iniciando"]))
                self.log(self._t(self._MSG["transmitindo"]))

                while not self.cancelado:
                    try:
                        bloco = origem.read(TAMANHO_BLOCO)
                    except OSError as erro:
                        # Erro de I/O (setor defeituoso, mídia retirada) é
                        # distinto de fim do disco: imagem truncada por erro
                        # nunca sai como completa.
                        erro_leitura = erro.errno if erro.errno is not None else -1
                        break
                    if not bloco:
                        break

                    escritor.escrever(bloco)
                    blocos += 1

                    if tamanho_disco:
                        self.progresso(
                            min(99, int(escritor.bytes_gravados / tamanho_disco * 100))
                        )
                    if blocos % BLOCOS_ENTRE_AVISOS == 0:
                        self.log(self._t(self._MSG["progresso"],
                                         valor=self._formatar(escritor.bytes_gravados)))

                bytes_gravados = escritor.bytes_gravados
                hash_imagem = escritor.hash_hex
        finally:
            origem.close()

        return self._finalizar_imagem(
            caminho_imagem, bytes_gravados, hash_imagem, tamanho_disco,
            erro_leitura, caminho_dev,
        )

    def _tamanho_do_disco(self, caminho_dev: str) -> Optional[int]:
        """
        Tamanho total do disco, em bytes. Lê `/sys/block/<nome>/size` (setores
        de 512 bytes, sem root e sem tocar no conteúdo). Best effort: se não
        houver o nó (ou for um arquivo comum, como nos testes), cai para o
        tamanho do próprio arquivo; não obtendo nada, a aquisição segue sem
        conferência de completude, e a ausência é declarada — nunca suprimida.
        """
        nome = os.path.basename(caminho_dev.rstrip("/"))
        caminho_sys = Path(f"/sys/block/{nome}/size")
        try:
            if caminho_sys.exists():
                setores = int(caminho_sys.read_text().strip())
                if setores > 0:
                    return setores * _SETOR
        except (OSError, ValueError):
            pass
        # Fallback: dispositivos de bloco dão st_size 0 no stat, então isto só
        # tem efeito para um arquivo comum (fixture de teste ou imagem solta).
        try:
            tamanho = os.stat(caminho_dev).st_size
            return tamanho or None
        except OSError:
            return None
