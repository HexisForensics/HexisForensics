"""
Vitrine animada da tela de entrada do Hexis Analytics: três cenas do
trabalho de análise, em rodízio.

1. Indexar — a pasta do caso vira galeria, cada item com sua procedência.
2. Vincular — o mesmo arquivo aparece em duas fontes e o hash costura o elo.
3. Localizar — o EXIF da foto marca o ponto no mapa, com o raio de incerteza.

Desenhada à mão com `QPainter`, num espaço de 360×262 escalado ao tamanho
do painel: sem imagem de terceiros (direito autoral) e nítida em qualquer
resolução. Mesma mecânica da vitrine do Forensics (seis segundos por cena,
troca suave, relógio que para quando a tela some) — identidade visual
coerente entre as duas ferramentas da suíte.
"""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from services.idioma import traduzir

AZUL = QColor("#3f8dfd")
VERDE = QColor("#19c3a6")
MARINHO = QColor("#0f1b2d")
LINHA = QColor("#5a7aa3")
TEXTO_TELA = QColor("#8fb4e6")
MONO = QColor("#5f84b3")
CLARO = QColor("#cfe2ff")
CINZA = QColor("#8fa3bb")
PAPEL = QColor("#e9eef5")
FUNDO_FOTO = QColor("#1d3352")
TRILHO = QColor("#1f3a5c")
INATIVO = QColor("#2c4466")
PASTA = QColor("#d8a24a")

LARGURA, ALTURA = 360.0, 262.0
SEGUNDOS_POR_CENA = 6.0
TRANSICAO = 0.5

LEGENDAS = (
    ("van_indexar_titulo", "van_indexar_sub"),
    ("van_vincular_titulo", "van_vincular_sub"),
    ("van_localizar_titulo", "van_localizar_sub"),
)


def _fonte(tamanho: float, peso=QFont.Normal, familia: str = "Segoe UI") -> QFont:
    fonte = QFont(familia)
    fonte.setPixelSize(max(1, round(tamanho)))
    fonte.setWeight(peso)
    return fonte


def _vidro(retangulo: QRectF) -> QBrush:
    gradiente = QLinearGradient(retangulo.topLeft(), retangulo.bottomLeft())
    gradiente.setColorAt(0, QColor("#16324f"))
    gradiente.setColorAt(1, QColor("#0b1626"))
    return QBrush(gradiente)


def _texto(p: QPainter, x: float, y: float, texto: str, fonte: QFont, cor: QColor,
           centro: bool = False) -> None:
    p.setFont(fonte)
    p.setPen(cor)
    if centro:
        x -= QFontMetricsF(fonte).horizontalAdvance(texto) / 2
    p.drawText(QPointF(x, y), texto)


def _miniatura(p: QPainter, x: float, y: float, lado: float, tipo: str) -> None:
    """Uma célula da galeria: moldura clara, 'foto' ao fundo e um ícone de tipo."""
    quadro = QRectF(x, y, lado, lado)
    p.setPen(Qt.NoPen)
    p.setBrush(PAPEL)
    p.drawRoundedRect(quadro, 4, 4)
    dentro = QRectF(x + 3, y + 3, lado - 6, lado - 6)
    p.setBrush(FUNDO_FOTO)
    p.drawRoundedRect(dentro, 2, 2)
    cx, cy = x + lado / 2, y + lado / 2
    if tipo == "foto":
        p.setBrush(QColor("#2b4d78"))
        p.drawPolygon(QPolygonF([QPointF(x + 7, y + lado - 6),
                                 QPointF(x + lado * 0.42, y + lado * 0.5),
                                 QPointF(x + lado * 0.62, y + lado - 6)]))
        p.setBrush(AZUL)
        p.drawEllipse(QPointF(x + lado - 12, y + 11), 4, 4)
    elif tipo == "video":
        p.setBrush(QColor("#2b4d78"))
        p.drawRoundedRect(dentro, 2, 2)
        p.setBrush(CLARO)
        p.drawPolygon(QPolygonF([QPointF(cx - 5, cy - 8), QPointF(cx - 5, cy + 8),
                                 QPointF(cx + 9, cy)]))
    else:  # documento
        p.setBrush(QColor("#223a5c"))
        p.setPen(QPen(MONO, 1))
        for i in range(3):
            p.drawLine(QPointF(x + 9, cy - 7 + i * 7), QPointF(x + lado - 9, cy - 7 + i * 7))
        p.setPen(Qt.NoPen)


class VitrineAnalytics(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(330)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")
        self._inicio = time.monotonic()
        self._relogio = QTimer(self)
        self._relogio.setInterval(33)  # ~30 quadros por segundo
        self._relogio.timeout.connect(self.update)

    def showEvent(self, evento) -> None:
        self._relogio.start()
        super().showEvent(evento)

    def hideEvent(self, evento) -> None:
        self._relogio.stop()
        super().hideEvent(evento)

    # ------------------------------------------------------------------
    def paintEvent(self, _evento) -> None:
        t = time.monotonic() - self._inicio
        ciclo = SEGUNDOS_POR_CENA * len(LEGENDAS)
        cena = int((t % ciclo) // SEGUNDOS_POR_CENA)
        local = t % SEGUNDOS_POR_CENA
        if local < TRANSICAO:
            opacidade, deslocamento = local / TRANSICAO, 18 * (1 - local / TRANSICAO)
        elif local > SEGUNDOS_POR_CENA - TRANSICAO:
            fim = (SEGUNDOS_POR_CENA - local) / TRANSICAO
            opacidade, deslocamento = fim, -18 * (1 - fim)
        else:
            opacidade, deslocamento = 1.0, 0.0

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)

        area_legenda = 70.0
        palco = QRectF(0, 0, self.width(), max(10.0, self.height() - area_legenda))
        escala = min(palco.width() / LARGURA, palco.height() / ALTURA)
        origem_x = (palco.width() - LARGURA * escala) / 2

        p.save()
        p.setOpacity(opacidade)
        p.translate(origem_x + deslocamento * escala, palco.top())
        p.scale(escala, escala)
        (self._indexar, self._vincular, self._localizar)[cena](p, t)
        p.restore()

        # --- legenda e indicador
        y = palco.bottom() + 22
        titulo_key, sub_key = LEGENDAS[cena]
        p.setOpacity(opacidade)
        _texto(p, 0, y, traduzir(titulo_key), _fonte(15, QFont.DemiBold), QColor("#e8f0fb"))
        _texto(p, 0, y + 19, traduzir(sub_key), _fonte(12), CINZA)
        p.setOpacity(1.0)
        x = 0.0
        for indice in range(len(LEGENDAS)):
            largura = 20.0 if indice == cena else 7.0
            p.setPen(Qt.NoPen)
            p.setBrush(AZUL if indice == cena else INATIVO)
            p.drawRoundedRect(QRectF(x, y + 34, largura, 7), 3.5, 3.5)
            x += largura + 7
        p.end()

    # ------------------------------------------------------------------
    # Cena 1 — Indexar: a pasta do caso vira galeria com procedência
    # ------------------------------------------------------------------
    def _indexar(self, p: QPainter, t: float) -> None:
        # Pasta do caso, à esquerda.
        p.setPen(Qt.NoPen)
        aba = QColor(PASTA)
        aba.setAlphaF(0.85)
        p.setBrush(aba)
        p.drawRoundedRect(QRectF(26, 70, 54, 14), 3, 3)
        corpo = QColor(PASTA)
        p.setBrush(corpo)
        p.drawRoundedRect(QRectF(26, 78, 72, 70), 6, 6)
        p.setBrush(QColor("#f0c984"))
        p.drawRoundedRect(QRectF(26, 86, 72, 62), 6, 6)
        _texto(p, 62, 170, traduzir("van_cena_pasta"), _fonte(11, QFont.DemiBold),
               TEXTO_TELA, centro=True)

        # Fluxo de itens correndo da pasta para a galeria.
        caminho = QPainterPath(QPointF(100, 112))
        caminho.cubicTo(QPointF(128, 112), QPointF(132, 100), QPointF(150, 100))
        caneta = QPen(LINHA, 3)
        caneta.setCapStyle(Qt.RoundCap)
        p.setPen(caneta)
        p.drawPath(caminho)
        p.setPen(Qt.NoPen)
        for atraso, alfa in ((0.0, 1.0), (0.7, 0.6)):
            fracao = ((t - atraso) % 1.6) / 1.6
            pacote = QColor(VERDE)
            pacote.setAlphaF(alfa)
            p.setBrush(pacote)
            p.drawEllipse(caminho.pointAtPercent(fracao), 4, 4)

        # Galeria 3×2: as células surgem uma a uma, como quem indexa.
        tipos = ("foto", "foto", "video", "documento", "foto", "video")
        lado, passo = 52.0, 62.0
        bx, by = 150.0, 62.0
        visiveis = min(6, int((t % SEGUNDOS_POR_CENA) / 0.45) + 1)
        for indice in range(visiveis):
            coluna, linha = indice % 3, indice // 3
            x, y = bx + coluna * passo, by + linha * passo
            _miniatura(p, x, y, lado, tipos[indice])
            # Etiqueta de procedência no rodapé da célula.
            p.setPen(Qt.NoPen)
            chip = QColor(AZUL)
            chip.setAlphaF(0.85)
            p.setBrush(chip)
            p.drawRoundedRect(QRectF(x, y + lado - 11, 20, 11), 3, 3)

    # ------------------------------------------------------------------
    # Cena 2 — Vincular: o mesmo arquivo em duas fontes, costurado pelo hash
    # ------------------------------------------------------------------
    def _vincular(self, p: QPainter, t: float) -> None:
        for x, rotulo in ((34, "van_fonte_a"), (246, "van_fonte_b")):
            cartao = QRectF(x, 58, 80, 108)
            p.setPen(QPen(AZUL, 2))
            p.setBrush(_vidro(cartao))
            p.drawRoundedRect(cartao, 8, 8)
            _miniatura(p, x + 14, 74, 52, "foto")
            _texto(p, x + 40, 152, traduzir(rotulo), _fonte(11, QFont.DemiBold),
                   TEXTO_TELA, centro=True)

        # O elo: linha entre as duas fontes, com o hash no meio.
        meio_y = 100.0
        p.setPen(QPen(INATIVO, 2))
        p.drawLine(QPointF(114, meio_y), QPointF(150, meio_y))
        p.drawLine(QPointF(210, meio_y), QPointF(246, meio_y))

        hexagono = QPolygonF([QPointF(180, 74), QPointF(210, 92), QPointF(210, 128),
                              QPointF(180, 146), QPointF(150, 128), QPointF(150, 92)])
        p.setPen(QPen(AZUL, 2))
        p.setBrush(MARINHO)
        p.drawPolygon(hexagono)
        _texto(p, 180, 104, "SHA-256", _fonte(10, QFont.Bold), QColor("white"), centro=True)
        _texto(p, 180, 122, "a6c1…77d4", _fonte(10, familia="Consolas"), CLARO, centro=True)

        # Casa quando a cena "assenta": o elo verde e o visto aparecem.
        assentou = (t % SEGUNDOS_POR_CENA) > 2.2
        if assentou:
            caneta = QPen(VERDE, 3)
            caneta.setCapStyle(Qt.RoundCap)
            p.setPen(caneta)
            p.drawLine(QPointF(114, meio_y), QPointF(150, meio_y))
            p.drawLine(QPointF(210, meio_y), QPointF(246, meio_y))
            p.setPen(Qt.NoPen)
            p.setBrush(VERDE)
            p.drawEllipse(QPointF(180, 168), 13, 13)
            visto = QPen(QColor("#0b1626"), 3)
            visto.setCapStyle(Qt.RoundCap)
            p.setPen(visto)
            p.drawPolyline(QPolygonF([QPointF(174, 168), QPointF(179, 173),
                                      QPointF(187, 163)]))
        _texto(p, 180, 206, traduzir("van_vincular_nota"), _fonte(11), CINZA, centro=True)

    # ------------------------------------------------------------------
    # Cena 3 — Localizar: o EXIF marca o ponto no mapa
    # ------------------------------------------------------------------
    def _localizar(self, p: QPainter, t: float) -> None:
        mapa = QRectF(40, 56, 210, 150)
        p.setPen(QPen(AZUL, 2))
        p.setBrush(QColor("#102134"))
        p.drawRoundedRect(mapa, 10, 10)
        p.setClipRect(mapa)
        # Malha de ruas, discreta.
        p.setPen(QPen(TRILHO, 2))
        for gx in range(70, 250, 34):
            p.drawLine(QPointF(gx, 56), QPointF(gx, 206))
        for gy in range(80, 206, 30):
            p.drawLine(QPointF(40, gy), QPointF(250, gy))
        # Um "rio" atravessando, para o mapa não ficar só grade.
        rio = QPainterPath(QPointF(40, 120))
        rio.cubicTo(QPointF(95, 150), QPointF(150, 95), QPointF(250, 130))
        p.setPen(QPen(QColor("#23527d"), 5))
        p.drawPath(rio)
        p.setClipping(False)

        # Ponto do EXIF, com o raio de incerteza pulsando.
        centro = QPointF(150, 128)
        pulso = 24 + 5 * math.sin(t / 1.1 * 2 * math.pi)
        halo = QColor(AZUL)
        halo.setAlphaF(0.18)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(centro, pulso, pulso)
        contorno = QColor(AZUL)
        contorno.setAlphaF(0.5)
        p.setPen(QPen(contorno, 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(centro, pulso, pulso)

        # O alfinete.
        pino = QPainterPath()
        topo = QPointF(150, 96)
        pino.moveTo(topo)
        pino.cubicTo(QPointF(133, 96), QPointF(133, 118), QPointF(150, 132))
        pino.cubicTo(QPointF(167, 118), QPointF(167, 96), topo)
        p.setPen(Qt.NoPen)
        p.setBrush(VERDE)
        p.drawPath(pino)
        p.setBrush(QColor("#0b1626"))
        p.drawEllipse(QPointF(150, 110), 6, 6)

        # Etiqueta de coordenada (número é neutro de idioma).
        etiqueta = QRectF(168, 150, 92, 34)
        p.setPen(QPen(AZUL, 1))
        p.setBrush(QColor("#11202f"))
        p.drawRoundedRect(etiqueta, 6, 6)
        _texto(p, 176, 164, "-23.5614", _fonte(11, familia="Consolas"), CLARO)
        _texto(p, 176, 178, "-46.6559", _fonte(11, familia="Consolas"), CLARO)

        _texto(p, 145, 228, traduzir("van_localizar_nota"), _fonte(11), CINZA, centro=True)

    @staticmethod
    def _piscar(p: QPainter, t: float, centro: QPointF, raio: float) -> None:
        cor = QColor(VERDE)
        cor.setAlphaF(0.25 + 0.75 * (0.5 + 0.5 * math.cos(t / 1.2 * 2 * math.pi)))
        p.setPen(Qt.NoPen)
        p.setBrush(cor)
        p.drawEllipse(centro, raio, raio)
