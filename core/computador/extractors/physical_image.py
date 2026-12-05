"""
Imagem bit-a-bit do alvo selecionado, com SHA-256 calculado durante a
aquisição e conferência de completude ao final.

Há duas plataformas, e cada uma lê o dispositivo de um jeito — mas a
DOUTRINA é uma só, e mora na base `_ImagemBitABit`:

1. **Falha de abertura nunca passa por sucesso.** No Windows isso exigiu
   declarar os tipos de retorno do `ctypes` (ver abaixo); no Linux, abrir
   `/dev/sdX` sem root levanta `PermissionError`. Nos dois casos a abertura
   que falha encerra com falha explícita, não com "imagem de 0 byte".
2. **Erro de leitura é distinto de fim do dispositivo.** Setor defeituoso,
   falha de I/O ou mídia retirada no meio encerram com falha; só leitura
   bem-sucedida de zero byte é fim. Imagem truncada por erro nunca sai como
   completa.
3. **Hash no momento da aquisição** (`EscritorComHash`), gravado antes de
   qualquer conclusão, e total conferido contra o tamanho real do alvo.
   Excesso só pode vir de bytes que não são do alvo — por isso é sempre
   fatal, como na extração física do Android.

A contraparte Windows (`ImagemFisicaExtractor`, aqui) lê o **volume** da
letra selecionada pela API do Windows (`CreateFileW`/`ReadFile` via
`ctypes`). A contraparte Linux (`ImagemDiscoExtractor`, em
`physical_image_linux.py`) lê o **disco inteiro** (`/dev/sdX`) — por isso
têm limitações declaradas diferentes: no Windows a imagem não contém a
tabela de partição nem as demais partições; no Linux, contém.

O defeito histórico do Windows, preservado em comentário porque um teste o
tranca (`tests/test_computador_conclusoes.py`): `CreateFileW` devolve
`INVALID_HANDLE_VALUE` ao falhar, mas sem `restype` declarado o `ctypes`
devolvia o handle num `c_long` (-1), nunca igual ao sentinela
(`18446744073709551615`). A checagem jamais disparava, o `ReadFile` falhava
no primeiro bloco, e o módulo retornava **sucesso** com "0.00 MB". Os tipos
agora são declarados em `disk_client.kernel32_tipado()`.
"""

from __future__ import annotations

import ctypes
from pathlib import Path
from typing import Optional, Tuple

from core.base_extractor import Perfil, ResultadoExtracao
from core.hashing import EscritorComHash, gravar_hash_avulso
from core.registry import registrar_extrator

from .. import disk_client
from .base import ComputadorExtractor

# As constantes de abertura de volume e o `kernel32_tipado()` vivem em
# `disk_client` — a camada de API do Windows desta plataforma. Ficavam
# aqui, e a deteccao de volume bloqueado precisou dos mesmos tipos: duas
# implementacoes do mesmo `argtypes` seria exatamente o modo de o defeito
# do handle truncado voltar por uma delas.
from ..disk_client import (
    FILE_SHARE_READ,
    FILE_SHARE_WRITE,
    GENERIC_READ,
    INVALID_HANDLE_VALUE,
    OPEN_EXISTING,
    kernel32_tipado,
)

TAMANHO_BLOCO = 1024 * 1024  # 1 MiB por leitura

# Devolve o comprimento total do volume, em bytes. É o equivalente ao
# tamanho declarado da partição no Android — a referência de completude.
IOCTL_DISK_GET_LENGTH_INFO = 0x0007405C

MARGEM_TOLERANCIA = 0.99  # imagem aceitável a partir de 99% do comprimento do alvo

BLOCOS_ENTRE_AVISOS = 200


class _ImagemBitABit(ComputadorExtractor):
    """
    Base comum às imagens bit-a-bit de Windows e Linux. Não se registra:
    carrega só a doutrina compartilhada (conferência de completude, hash
    gravado antes de concluir, montagem do resultado). Cada plataforma
    concreta lê o dispositivo e aponta as mensagens pela tabela `_MSG`.
    """

    requer_privilegio_root = True
    perfil_minimo = Perfil.DES

    # Tabela de chaves de i18n por plataforma: o algoritmo é um só, o
    # SUBSTANTIVO ("volume" no Windows, "disco" no Linux) e a origem do
    # código de erro ("erro do Windows" x "erro do sistema") mudam com a
    # plataforma, e seria desonesto o Linux dizer "volume"/"erro do Windows".
    _MSG: dict = {}

    def _finalizar_imagem(
        self,
        caminho_imagem: Path,
        bytes_gravados: int,
        hash_imagem: str,
        tamanho_alvo: Optional[int],
        erro_leitura: Optional[int],
        alvo_bruto: str,
    ) -> ResultadoExtracao:
        """
        Encerra a aquisição a partir do que foi lido: grava o hash avulso
        ANTES de qualquer conclusão, distingue erro de leitura, cancelamento
        e completude, e devolve o `ResultadoExtracao`. É o mesmo desfecho
        para as duas plataformas — a regra de completude não pode divergir
        entre elas.
        """
        caminho_hash = gravar_hash_avulso(caminho_imagem, hash_imagem)
        self.log(self._t(self._MSG["sha"], hash=hash_imagem))
        self.log(self._t("lg_px_hash_gravado", nome=caminho_hash.name))

        if erro_leitura is not None:
            mensagem = self._t(self._MSG["erro_leitura"],
                               valor=self._formatar(bytes_gravados), erro=erro_leitura)
            self.log(self._t("lg_falha", valor=mensagem))
            return ResultadoExtracao(
                False, mensagem, caminho_saida=caminho_imagem,
                detalhes={
                    "incompleta": True, "erro_so": erro_leitura,
                    "bytes": bytes_gravados, "esperado": tamanho_alvo, "sha256": hash_imagem,
                },
            )

        if self.cancelado:
            mensagem = self._t("lg_pi_cancelada", valor=self._formatar(bytes_gravados))
            self.log(self._t("lg_cl_sem_pastas_log", valor=mensagem))
            return ResultadoExtracao(
                False, mensagem, caminho_saida=caminho_imagem,
                detalhes={
                    "incompleta": True, "cancelada": True,
                    "bytes": bytes_gravados, "esperado": tamanho_alvo, "sha256": hash_imagem,
                },
            )

        completa, ressalva = self._conferir_tamanho(bytes_gravados, tamanho_alvo)
        self.progresso(100)

        if not completa:
            self.log(self._t("lg_falha", valor=ressalva))
            return ResultadoExtracao(
                False, ressalva, caminho_saida=caminho_imagem,
                detalhes={
                    "incompleta": True, "bytes": bytes_gravados,
                    "esperado": tamanho_alvo, "sha256": hash_imagem,
                },
            )

        mensagem = self._t(self._MSG["msg_ok"],
                           valor=self._formatar(bytes_gravados), hash=hash_imagem)
        detalhes = {
            "bytes": bytes_gravados, "esperado": tamanho_alvo,
            "sha256": hash_imagem, "alvo": alvo_bruto,
        }
        if ressalva:
            mensagem += self._t("lg_px_ress_sep", ressalva=ressalva)
            self.log(self._t("lg_ressalva", valor=ressalva))
            detalhes["copia_incompleta"] = ressalva

        self.log(self._t("lg_concluido", valor=self._t(self._MSG["concluido"])))
        return ResultadoExtracao(True, mensagem, caminho_saida=caminho_imagem, detalhes=detalhes)

    def _conferir_tamanho(self, gravados: int, esperado: Optional[int]) -> Tuple[bool, str]:
        """
        Compara o gravado com o tamanho real do alvo. Devolve
        `(completa, ressalva)`.

        A regra é a mesma da extração física do Android, pela mesma razão.
        Falta pode vir de arredondamento do dispositivo; **excesso só pode
        vir de bytes que não são do alvo**, e por isso é sempre fatal.
        """
        if gravados == 0:
            return False, self._t(self._MSG["zero"])

        if not esperado:
            return True, self._t(self._MSG["tam_nao_obtido"])

        if gravados == esperado:
            return True, ""

        if gravados > esperado:
            excedente = gravados - esperado
            return False, self._t(self._MSG["tam_maior"], gravados=self._formatar(gravados),
                                   esperado=self._formatar(esperado), excedente=excedente)

        proporcao = gravados / esperado
        if proporcao >= MARGEM_TOLERANCIA:
            return True, self._t(self._MSG["tam_margem"], proporcao=f"{proporcao:.2%}")

        return False, self._t(self._MSG["tam_incompleta"], proporcao=f"{proporcao:.2%}",
                              gravados=self._formatar(gravados), esperado=self._formatar(esperado))

    @staticmethod
    def _formatar(quantidade_bytes: int) -> str:
        """Bytes em unidade legível, para o log e para o texto do resultado."""
        valor = float(quantidade_bytes)
        if valor < 1024:
            return f"{int(valor)} B"
        for unidade in ("KiB", "MiB", "GiB", "TiB"):
            valor /= 1024
            if valor < 1024 or unidade == "TiB":
                return f"{valor:.2f} {unidade}"
        return f"{valor:.2f} TiB"


# Chaves de mensagem do caminho Windows (fala "volume" e "erro do Windows").
_MSG_WINDOWS = {
    "abrindo": "lg_pi_abrindo",
    "nao_abriu": "lg_pi_nao_abriu",
    "comprimento": "lg_pi_comprimento",
    "sem_comprimento": "lg_pi_sem_comprimento",
    "iniciando": "lg_pi_iniciando",
    "transmitindo": "lg_pi_transmitindo",
    "progresso": "lg_pi_progresso",
    "sha": "lg_pi_sha",
    "erro_leitura": "lg_pi_erro_leitura",
    "msg_ok": "lg_pi_msg_ok",
    "concluido": "lg_pi_concluido",
    "zero": "lg_pi_zero",
    "tam_nao_obtido": "lg_pi_tam_nao_obtido",
    "tam_maior": "lg_pi_tam_maior",
    "tam_margem": "lg_pi_tam_margem",
    "tam_incompleta": "lg_pi_tam_incompleta",
}


@registrar_extrator
class ImagemFisicaExtractor(_ImagemBitABit):
    id = "computador_imagem_fisica"
    nome_exibicao = "Imagem do Volume (Bit-a-Bit)"
    ordem = 90
    descricao = (
        "Gera uma imagem bit-a-bit (.img) do volume selecionado, lendo o dispositivo "
        "bruto pela API do Windows, com SHA-256 calculado durante a aquisição e "
        "conferência do tamanho ao final. Requer privilégios de Administrador."
    )
    rotulo_privilegio = "requer administrador"

    # A primeira limitação corrige o nome que este módulo exibia — "Imagem
    # Física Completa" — que afirmava mais do que a operação entrega: o que
    # é lido é o volume da letra selecionada, não o disco.
    limitacoes_conhecidas = (
        "A imagem é do volume correspondente à letra selecionada, não do disco "
        "físico inteiro: não contém a tabela de partição, as demais partições, "
        "nem o espaço não alocado fora do volume.",
        "Áreas do disco que o sistema operacional não expõe pela letra de unidade "
        "não são alcançadas por esta leitura.",
        "A leitura é feita na unidade já montada pelo Windows. A ferramenta abre o "
        "volume somente para leitura e nada grava nele, mas não interpõe bloqueador "
        "de escrita e nada pode afirmar sobre o que o sistema operacional tenha "
        "escrito na unidade ao montá-la, antes desta execução.",
        "A imagem preserva o que o volume continha no momento da coleta. Cópia "
        "bit-a-bit não é sinônimo de recuperação integral: dado já sobrescrito "
        "pelo sistema de arquivos não é recuperado por ela.",
    )

    _MSG = _MSG_WINDOWS

    def disponivel(self) -> Tuple[bool, str]:
        disponivel_base, motivo = super().disponivel()
        if not disponivel_base:
            return disponivel_base, motivo

        if not disk_client.usuario_e_administrador():
            return False, self._t("lg_pi_sem_admin")
        return True, ""

    def executar(self, pasta_caso: Path) -> ResultadoExtracao:
        self.definir_idioma_do_selo(pasta_caso)
        caminho_unidade = self.unidade_obrigatoria()
        pasta_fisica = pasta_caso / "physical"
        pasta_fisica.mkdir(parents=True, exist_ok=True)
        letra = caminho_unidade.rstrip("\\").rstrip(":")
        caminho_bruto = "\\\\.\\" + letra + ":"
        caminho_imagem = pasta_fisica / f"imagem_volume_{letra}.img"

        kernel32 = kernel32_tipado()

        self.log(self._t(self._MSG["abrindo"], caminho=caminho_bruto))
        handle = kernel32.CreateFileW(
            caminho_bruto,
            GENERIC_READ,
            FILE_SHARE_READ | FILE_SHARE_WRITE,
            None,
            OPEN_EXISTING,
            0,
            None,
        )

        if not handle or handle == INVALID_HANDLE_VALUE:
            erro = kernel32.GetLastError()
            mensagem = self._t(self._MSG["nao_abriu"], caminho=caminho_bruto, erro=erro)
            self.log(self._t("lg_falha", valor=mensagem))
            return ResultadoExtracao(False, mensagem, detalhes={"acesso_negado": True})

        tamanho_volume = self._obter_tamanho_volume(kernel32, handle)
        if tamanho_volume:
            self.log(self._t(self._MSG["comprimento"], valor=self._formatar(tamanho_volume)))
        else:
            self.log(self._t("lg_ressalva", valor=self._t(self._MSG["sem_comprimento"])))

        erro_leitura: Optional[int] = None
        try:
            with open(caminho_imagem, "wb") as arquivo_saida:
                escritor = EscritorComHash(arquivo_saida)
                buffer = ctypes.create_string_buffer(TAMANHO_BLOCO)
                bytes_lidos = ctypes.c_uint32(0)
                blocos = 0

                self.log(self._t(self._MSG["iniciando"]))
                self.log(self._t(self._MSG["transmitindo"]))

                while not self.cancelado:
                    sucesso = kernel32.ReadFile(
                        handle, buffer, TAMANHO_BLOCO, ctypes.byref(bytes_lidos), None
                    )
                    # Erro e fim de volume deixam de ser a mesma condição.
                    # `ReadFile` falso é erro do dispositivo, e imagem
                    # truncada por erro nunca pode sair como completa.
                    if not sucesso:
                        erro_leitura = kernel32.GetLastError()
                        break
                    if bytes_lidos.value == 0:
                        break

                    escritor.escrever(buffer.raw[: bytes_lidos.value])
                    blocos += 1

                    if tamanho_volume:
                        self.progresso(
                            min(99, int(escritor.bytes_gravados / tamanho_volume * 100))
                        )
                    # Contagem por blocos, e não pelo resto da divisão do
                    # total: uma leitura curta desalinha o total e o aviso
                    # de progresso some sem que nada indique isso.
                    if blocos % BLOCOS_ENTRE_AVISOS == 0:
                        self.log(self._t(self._MSG["progresso"],
                                         valor=self._formatar(escritor.bytes_gravados)))

                bytes_gravados = escritor.bytes_gravados
                hash_imagem = escritor.hash_hex
        finally:
            kernel32.CloseHandle(handle)

        return self._finalizar_imagem(
            caminho_imagem, bytes_gravados, hash_imagem, tamanho_volume,
            erro_leitura, caminho_bruto,
        )

    def _obter_tamanho_volume(self, kernel32, handle) -> Optional[int]:
        """
        Comprimento total do volume, em bytes, perguntado ao próprio
        dispositivo. Best effort: se o `IOCTL` não for atendido, a
        aquisição prossegue sem conferência de tamanho, e a ausência da
        verificação é declarada no resultado — nunca suprimida.
        """
        tamanho = ctypes.c_ulonglong(0)
        retornado = ctypes.c_uint32(0)
        try:
            sucesso = kernel32.DeviceIoControl(
                handle,
                IOCTL_DISK_GET_LENGTH_INFO,
                None,
                0,
                ctypes.byref(tamanho),
                ctypes.sizeof(tamanho),
                ctypes.byref(retornado),
                None,
            )
        except OSError:
            return None
        if not sucesso or retornado.value < ctypes.sizeof(tamanho) or tamanho.value <= 0:
            return None
        return tamanho.value
