"""
Detecção de unidades de disco no Linux — contraparte do caminho Windows
(`disk_client.py`, que fala ctypes/API do Windows).

No Linux o "dispositivo" é um disco de bloco (`/dev/sdb`, `/dev/nvme0n1`),
não uma letra de unidade. Diferenças que importam, medidas no Kali real:

- **enumerar e identificar NÃO exigem root.** `lsblk` (saída JSON, tamanhos
  em bytes) dá nome, tipo, tamanho, removível, sistema de arquivos, rótulo e
  ponto de montagem; `udevadm` dá o serial, modelo, fabricante e barramento
  que a mídia declara. (A leitura BRUTA do disco — imagem física e bloqueio
  de escrita — é que exige root; fica nos extratores, não aqui.)
- a **estação do examinador** é o disco com uma partição montada em `/` — o
  equivalente Linux de "o disco onde a suíte está instalada". Vem marcada
  daqui, como no Windows a letra da estação vem marcada no serviço.
- o Linux enxerga discos que o Windows não dá letra (ext4, APFS, sem
  partição montada): eles aparecem na lista mesmo assim.

Toda chamada externa é tolerante: `lsblk`/`udevadm` ausentes ou com erro
devolvem lista/identidade vazia, nunca derrubam a aplicação. As funções de
parsing são separadas das chamadas ao sistema para poderem ser exercitadas
com a saída real capturada em aparelho, sem depender de um disco no CI.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from typing import List

from .disk_client import (
    DRIVE_FIXED,
    DRIVE_REMOVABLE,
    _DESCRICAO_TIPO,
    IdentidadeMidia,
    UnidadeDisco,
)

# Colunas pedidas ao lsblk. `-b` dá o tamanho em BYTES (sem isso vem
# "3,6G", que não serve para cálculo). `PATH` é o `/dev/sdb` completo.
_COLUNAS_LSBLK = "NAME,PATH,TYPE,SIZE,RM,RO,MODEL,SERIAL,VENDOR,FSTYPE,LABEL,MOUNTPOINT,TRAN"


def usuario_e_root() -> bool:
    """`True` se o processo roda como root — exigido só para leitura bruta."""
    return hasattr(os, "geteuid") and os.geteuid() == 0


def _para_bool(valor) -> bool:
    """lsblk ora devolve booleano (JSON novo), ora '0'/'1' (JSON antigo)."""
    if isinstance(valor, bool):
        return valor
    return str(valor).strip() in ("1", "true", "True")


def _para_int(valor) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return 0


def _montado_na_raiz(dev: dict) -> bool:
    """O disco (ou uma de suas partições) está montado em `/`? → é a estação."""
    if dev.get("mountpoint") == "/":
        return True
    for filho in dev.get("children", []) or []:
        if _montado_na_raiz(filho):
            return True
    return False


def _unidade_de(dev: dict) -> UnidadeDisco:
    removivel = _para_bool(dev.get("rm"))
    tipo_codigo = DRIVE_REMOVABLE if removivel else DRIVE_FIXED
    caminho = dev.get("path") or f"/dev/{dev.get('name', '')}"
    return UnidadeDisco(
        letra="",  # Linux não tem letra de unidade; o alvo é o /dev
        caminho=caminho,
        tipo_codigo=tipo_codigo,
        tipo_descricao=_DESCRICAO_TIPO.get(tipo_codigo, "Desconhecido"),
        rotulo=dev.get("label") or "",
        sistema_arquivos=dev.get("fstype") or "",
        bytes_livres=0,  # disco bruto não tem "espaço livre"; só um FS montado
        bytes_total=_para_int(dev.get("size")),
        e_estacao_do_sistema=_montado_na_raiz(dev),
    )


def interpretar_lsblk(saida_json: str, apenas_removiveis: bool = False) -> List[UnidadeDisco]:
    """
    Converte a saída JSON do `lsblk` na lista de discos. Só discos inteiros
    (`type == "disk"`) — o alvo da imagem física no Linux é o dispositivo
    todo (`/dev/sdb`), com tabela de partição e espaço não alocado, não uma
    partição isolada.
    """
    try:
        dados = json.loads(saida_json)
    except (ValueError, TypeError):
        return []
    unidades: List[UnidadeDisco] = []
    for dev in dados.get("blockdevices", []):
        if dev.get("type") != "disk":
            continue
        if apenas_removiveis and not _para_bool(dev.get("rm")):
            continue
        unidades.append(_unidade_de(dev))
    return unidades


def listar_unidades(apenas_removiveis: bool = False) -> List[UnidadeDisco]:
    """Lista os discos de bloco do Linux. Sem `lsblk` ou com erro, lista vazia."""
    if not shutil.which("lsblk"):
        return []
    try:
        saida = subprocess.run(
            ["lsblk", "-J", "-b", "-o", _COLUNAS_LSBLK],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if saida.returncode != 0:
        return []
    return interpretar_lsblk(saida.stdout, apenas_removiveis)


def interpretar_udevadm(saida: str) -> dict:
    """Saída de `udevadm info -q property` (linhas `CHAVE=valor`) → dicionário."""
    props = {}
    for linha in saida.splitlines():
        if "=" in linha:
            chave, _, valor = linha.partition("=")
            props[chave.strip()] = valor.strip()
    return props


def identidade_de_props(props: dict) -> IdentidadeMidia:
    """Monta a `IdentidadeMidia` a partir das propriedades do udev."""
    return IdentidadeMidia(
        fabricante=props.get("ID_VENDOR", ""),
        produto=props.get("ID_MODEL", ""),
        revisao=props.get("ID_REVISION", ""),
        # ID_SERIAL_SHORT é o serial "limpo" (3E91F9CD); ID_SERIAL é o
        # composto (Generic_Flash_Disk_3E91F9CD-0:0). O curto, quando há.
        numero_serie=props.get("ID_SERIAL_SHORT", "") or props.get("ID_SERIAL", ""),
        barramento=(props.get("ID_BUS", "") or "").upper(),
        # Num disco inteiro não há UUID de sistema de arquivos (a tabela de
        # partição é que manda); fica vazio = não apurado, como no Windows
        # quando o volume não declara série.
        serie_do_volume=props.get("ID_FS_UUID", ""),
    )


def identificar_midia(dev: str) -> IdentidadeMidia:
    """
    Identidade da mídia pelo udev (serial, modelo, fabricante, barramento).
    Não exige root e nada é lido do conteúdo do disco.
    """
    if not dev or not shutil.which("udevadm"):
        return IdentidadeMidia()
    try:
        saida = subprocess.run(
            ["udevadm", "info", "-q", "property", "-n", dev],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return IdentidadeMidia()
    if saida.returncode != 0:
        return IdentidadeMidia()
    return identidade_de_props(interpretar_udevadm(saida.stdout))
