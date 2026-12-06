"""
Classificação de um item pelo tipo de conteúdo, a partir da extensão.

É uma classificação de conveniência para a galeria e os filtros — não uma
afirmação pericial sobre o conteúdo real do arquivo. A extensão pode mentir
(um `.jpg` que é outra coisa); por isso o tipo aqui serve para ORGANIZAR a
exibição, nunca para concluir o que o arquivo é. A verdade do item continua
sendo o seu hash e a sua procedência, não o rótulo de tipo.
"""
from __future__ import annotations

from pathlib import Path

FOTO = "foto"
VIDEO = "video"
AUDIO = "audio"
DOCUMENTO = "documento"
OUTRO = "outro"

# A ordem não importa: cada extensão pertence a um único tipo.
EXTENSOES = {
    FOTO: {".jpg", ".jpeg", ".png", ".heic", ".heif", ".gif", ".bmp",
           ".webp", ".tif", ".tiff"},
    VIDEO: {".mp4", ".mov", ".3gp", ".3gpp", ".mkv", ".avi", ".webm", ".m4v"},
    AUDIO: {".m4a", ".mp3", ".aac", ".ogg", ".oga", ".opus", ".wav", ".amr", ".flac"},
    DOCUMENTO: {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
                ".txt", ".rtf", ".csv", ".odt", ".ods", ".odp"},
}

# Índice inverso extensão -> tipo, montado uma vez.
_POR_EXTENSAO = {ext: tipo for tipo, exts in EXTENSOES.items() for ext in exts}


def classificar_tipo(caminho) -> str:
    """
    Tipo de conteúdo de um caminho pela extensão: `foto`, `video`, `audio`,
    `documento` ou `outro` (qualquer coisa não reconhecida — bancos, logs,
    etc.). Nunca lê o arquivo; é só o sufixo.
    """
    sufixo = Path(str(caminho)).suffix.lower()
    return _POR_EXTENSAO.get(sufixo, OUTRO)
