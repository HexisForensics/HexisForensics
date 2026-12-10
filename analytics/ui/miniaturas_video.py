"""
Gerador de miniaturas de vídeo para a galeria — um quadro por vídeo.

Extrair o primeiro quadro é LEITURA: decodifica, não altera o arquivo nem o
selo. Roda de forma assíncrona (um vídeo por vez, no laço de eventos) para a
galeria não travar enquanto os quadros são decodificados: cada miniatura chega
pronta e troca o glifo genérico pela imagem. O resultado é guardado em cache
pelo caminho, então reabrir o caso ou alternar filtros não redecodifica.

Depende de QtMultimedia; sem ele, `disponivel()` é falso e a galeria fica com
o glifo genérico (nenhum erro).
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QPixmap

try:
    from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
    _TEM_MM = True
except Exception:
    _TEM_MM = False


def disponivel() -> bool:
    return _TEM_MM


class GeradorMiniaturasVideo(QObject):
    """Decodifica o primeiro quadro de cada vídeo enfileirado e o devolve."""

    pronto = Signal(str, QPixmap)  # (caminho, miniatura já escalada)

    def __init__(self, parent=None, lado: int = 128, espera_ms: int = 5000):
        super().__init__(parent)
        self._lado = lado
        self._espera_ms = espera_ms
        self._fila: list[str] = []
        self._vistos: set[str] = set()
        self._ocupado = False
        self._atual = ""
        self._capturado = False
        # O motor de mídia (QtMultimedia/Media Foundation) é caro e nativo:
        # NÃO é criado no construtor. A bancada é construída no login, e abrir
        # a bancada não pode depender de inicializar um backend de mídia — isso
        # já tirou a entrada do ar. O motor nasce só no primeiro vídeo
        # enfileirado (ver `_garantir_motor`).
        self._motor_pronto = False
        self._player = None
        self._sink = None
        self._prazo = None

    def _garantir_motor(self) -> bool:
        """Cria o motor de mídia sob demanda. Devolve se há motor utilizável.

        Fora do caminho de login: só é chamado ao enfileirar o primeiro vídeo.
        A criação é protegida — um backend de mídia quebrado degrada para o
        glifo genérico (nenhum vídeo decodificado), nunca derruba o programa."""
        if self._motor_pronto:
            return self._player is not None
        self._motor_pronto = True
        if not _TEM_MM:
            return False
        try:
            self._player = QMediaPlayer(self)
            self._sink = QVideoSink(self)
            self._player.setVideoSink(self._sink)
            self._sink.videoFrameChanged.connect(self._quadro)
            self._prazo = QTimer(self)
            self._prazo.setSingleShot(True)
            self._prazo.setInterval(self._espera_ms)
            self._prazo.timeout.connect(self._desistir)
        except Exception:
            self._player = None
            return False
        return True

    def enfileirar(self, caminho) -> None:
        if not _TEM_MM:
            return
        s = str(caminho)
        if s in self._vistos:
            return
        self._vistos.add(s)
        self._fila.append(s)
        self._tocar_proximo()

    def _tocar_proximo(self) -> None:
        if self._ocupado or not self._fila:
            return
        if not self._garantir_motor():
            # Sem motor utilizável: nada a decodificar, fica no glifo genérico.
            self._fila.clear()
            return
        self._ocupado = True
        self._capturado = False
        self._atual = self._fila.pop(0)
        # Sem saída de áudio: a decodificação do quadro é silenciosa.
        self._player.setSource(QUrl.fromLocalFile(self._atual))
        self._player.play()
        self._prazo.start()

    def _quadro(self, frame) -> None:
        if self._capturado or not frame.isValid():
            return
        imagem = frame.toImage()
        if imagem.isNull():
            return
        self._capturado = True
        self._prazo.stop()
        pix = QPixmap.fromImage(imagem).scaled(
            self._lado, self._lado, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self._player.stop()
        self.pronto.emit(self._atual, pix)
        self._encerrar_atual()

    def _desistir(self) -> None:
        # Vídeo ilegível ou lento: desiste deste e segue (fica no glifo genérico).
        if self._player is not None:
            self._player.stop()
        self._encerrar_atual()

    def _encerrar_atual(self) -> None:
        self._ocupado = False
        self._atual = ""
        QTimer.singleShot(0, self._tocar_proximo)

    def parar(self) -> None:
        if self._player is not None:
            self._prazo.stop()
            self._player.stop()
            self._player.setSource(QUrl())
        self._fila.clear()
        self._ocupado = False
