"""
Visualizador de item — o "ampliar" ao clicar na miniatura.

Abre o item no visualizador certo para o seu tipo, sempre com a tira de
procedência (fonte selada + caminho original + SHA-256) fixa embaixo — quem
ampliou nunca perde de vista de onde o item veio:

  - imagem  → prévia grande, com Ajustar/100%;
  - vídeo   → player com imagem, reproduzir/pausar e barra de posição;
  - áudio   → player (reproduzir/pausar e barra de posição);
  - PDF     → visualizador de PDF paginado, rolável;
  - demais  → glifo do tipo e nota honesta (a bancada não transcodifica).

Reproduzir/abrir é leitura: não altera o arquivo nem o selo. O player é parado
e a fonte liberada ao fechar. Daqui saem Exportar e Imprimir, executados pela
janela principal (via callbacks).

Apresentação pura: recebe o item já resolvido e dois callbacks; não fala com
serviços nem com `core`.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, QSize, QUrl
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSlider, QVBoxLayout,
    QWidget,
)

from services.idioma import traduzir

from analytics.core.tipos import AUDIO, DOCUMENTO, FOTO, VIDEO
from analytics.services.indexacao_service import ItemComFonte

EXTS_IMAGEM_QT = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}

# Dependências opcionais: se o build não trouxer multimídia/PDF, o visualizador
# cai para o glifo com nota, em vez de quebrar.
try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PySide6.QtMultimediaWidgets import QVideoWidget
    TEM_MULTIMIDIA = True
except Exception:
    TEM_MULTIMIDIA = False

try:
    from PySide6.QtPdf import QPdfDocument
    from PySide6.QtPdfWidgets import QPdfView
    TEM_PDF = True
except Exception:
    TEM_PDF = False


def _esc(texto) -> str:
    return (str(texto).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _mmss(ms: int) -> str:
    s = max(0, ms // 1000)
    return f"{s // 60:d}:{s % 60:02d}"


class VisualizadorItem(QDialog):
    def __init__(self, ic: ItemComFonte, cores, parent=None,
                 ao_exportar: Callable[[], None] = None,
                 ao_imprimir: Callable[[], None] = None):
        super().__init__(parent)
        self.ic = ic
        self.cores = cores
        self._ajustar = True
        self._pixmap_cheio = QPixmap()
        self._player = None
        self._audio = None
        self._doc_pdf = None
        self.btn_zoom = None
        self.btn_play = None

        it = ic.item
        self.setWindowTitle(it.nome)
        self.setModal(True)
        self.resize(900, 700)
        self.setStyleSheet(self._estilo())

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        raiz.addWidget(self._construir_conteudo(), 1)
        transporte = self._transporte()
        if transporte is not None:
            raiz.addWidget(transporte)
        raiz.addWidget(self._tira_procedencia())
        raiz.addWidget(self._barra_acoes(ao_exportar, ao_imprimir))

    # ------------------------------------------------------------------
    # Conteúdo por tipo
    # ------------------------------------------------------------------
    def _construir_conteudo(self) -> QWidget:
        it = self.ic.item
        sufixo = it.caminho.suffix.lower()
        if it.presente and it.tipo == FOTO and sufixo in EXTS_IMAGEM_QT:
            return self._conteudo_imagem()
        if it.presente and it.tipo == VIDEO and TEM_MULTIMIDIA:
            return self._conteudo_video()
        if it.presente and it.tipo == AUDIO and TEM_MULTIMIDIA:
            return self._conteudo_audio()
        if it.presente and it.tipo == DOCUMENTO and sufixo == ".pdf" and TEM_PDF:
            return self._conteudo_pdf()
        return self._conteudo_glifo()

    def _conteudo_imagem(self) -> QWidget:
        self.area = QScrollArea()
        self.area.setObjectName("AreaVisual")
        self.area.setWidgetResizable(True)
        self.area.setAlignment(Qt.AlignCenter)
        self.rotulo_imagem = QLabel()
        self.rotulo_imagem.setAlignment(Qt.AlignCenter)
        self.area.setWidget(self.rotulo_imagem)
        pix = QPixmap(str(self.ic.item.caminho))
        self._pixmap_cheio = pix
        self._aplicar_zoom()
        return self.area

    def _conteudo_video(self) -> QWidget:
        caixa = QWidget()
        caixa.setObjectName("AreaVisual")
        v = QVBoxLayout(caixa)
        v.setContentsMargins(0, 0, 0, 0)
        self._video = QVideoWidget()
        v.addWidget(self._video, 1)
        self._montar_player(video=self._video)
        return caixa

    def _conteudo_audio(self) -> QWidget:
        caixa = QWidget()
        caixa.setObjectName("AreaVisual")
        v = QVBoxLayout(caixa)
        v.setAlignment(Qt.AlignCenter)
        glifo = QLabel()
        glifo.setAlignment(Qt.AlignCenter)
        glifo.setPixmap(self._cartao_tipo(AUDIO, True, nota=""))
        v.addWidget(glifo)
        self._montar_player(video=None)
        return caixa

    def _montar_player(self, video) -> None:
        self._player = QMediaPlayer(self)
        self._audio = QAudioOutput(self)
        self._player.setAudioOutput(self._audio)
        if video is not None:
            self._player.setVideoOutput(video)
        self._player.setSource(QUrl.fromLocalFile(str(self.ic.item.caminho)))
        self._player.positionChanged.connect(self._posicao_mudou)
        self._player.durationChanged.connect(self._duracao_mudou)
        self._player.playbackStateChanged.connect(self._estado_mudou)

    def _conteudo_pdf(self) -> QWidget:
        self._doc_pdf = QPdfDocument(self)
        self._doc_pdf.load(str(self.ic.item.caminho))
        vista = QPdfView(self)
        vista.setObjectName("AreaVisual")
        vista.setDocument(self._doc_pdf)
        try:
            vista.setPageMode(QPdfView.PageMode.MultiPage)
        except Exception:
            pass
        return vista

    def _conteudo_glifo(self) -> QWidget:
        self.area = QScrollArea()
        self.area.setObjectName("AreaVisual")
        self.area.setWidgetResizable(True)
        self.area.setAlignment(Qt.AlignCenter)
        rotulo = QLabel()
        rotulo.setAlignment(Qt.AlignCenter)
        rotulo.setPixmap(self._cartao_tipo(self.ic.item.tipo, self.ic.item.presente))
        self.area.setWidget(rotulo)
        return self.area

    # ------------------------------------------------------------------
    # Zoom (imagem)
    # ------------------------------------------------------------------
    def _aplicar_zoom(self) -> None:
        if self._pixmap_cheio.isNull():
            return
        if self._ajustar:
            alvo = self.area.viewport().size() - QSize(24, 24)
            pix = self._pixmap_cheio.scaled(alvo, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.area.setWidgetResizable(True)
        else:
            pix = self._pixmap_cheio
            self.area.setWidgetResizable(False)
        self.rotulo_imagem.setPixmap(pix)
        self.rotulo_imagem.resize(pix.size())

    def _alternar_zoom(self) -> None:
        self._ajustar = not self._ajustar
        self.btn_zoom.setText(traduzir("vis_zoom_100") if self._ajustar
                              else traduzir("vis_zoom_ajustar"))
        self._aplicar_zoom()

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        if self.btn_zoom is not None and self._ajustar and not self._pixmap_cheio.isNull():
            self._aplicar_zoom()

    # ------------------------------------------------------------------
    # Transporte (vídeo/áudio)
    # ------------------------------------------------------------------
    def _transporte(self):
        if self._player is None:
            return None
        barra = QWidget()
        barra.setObjectName("Transporte")
        h = QHBoxLayout(barra)
        h.setContentsMargins(16, 8, 16, 8)
        h.setSpacing(10)
        self.btn_play = QPushButton(traduzir("vis_reproduzir"))
        self.btn_play.setObjectName("Secundario")
        self.btn_play.setCursor(Qt.PointingHandCursor)
        self.btn_play.clicked.connect(self._play_pause)
        h.addWidget(self.btn_play)
        self.tempo = QLabel("0:00 / 0:00")
        self.tempo.setObjectName("ProcTexto")
        self.barra_pos = QSlider(Qt.Horizontal)
        self.barra_pos.setRange(0, 0)
        self.barra_pos.sliderMoved.connect(self._player.setPosition)
        h.addWidget(self.barra_pos, 1)
        h.addWidget(self.tempo)
        return barra

    def _play_pause(self) -> None:
        if self._player.playbackState() == QMediaPlayer.PlayingState:
            self._player.pause()
        else:
            self._player.play()

    def _estado_mudou(self, estado) -> None:
        tocando = estado == QMediaPlayer.PlayingState
        self.btn_play.setText(traduzir("vis_pausar") if tocando else traduzir("vis_reproduzir"))

    def _posicao_mudou(self, pos) -> None:
        if not self.barra_pos.isSliderDown():
            self.barra_pos.setValue(pos)
        self.tempo.setText(f"{_mmss(pos)} / {_mmss(self._player.duration())}")

    def _duracao_mudou(self, dur) -> None:
        self.barra_pos.setRange(0, dur)
        self.tempo.setText(f"{_mmss(self._player.position())} / {_mmss(dur)}")

    def closeEvent(self, evento) -> None:
        # Para o player e solta o arquivo antes de sair (nada fica aberto).
        if self._player is not None:
            self._player.stop()
            self._player.setSource(QUrl())
        super().closeEvent(evento)

    # ------------------------------------------------------------------
    def _cartao_tipo(self, tipo: str, presente: bool, nota=None) -> QPixmap:
        pix = QPixmap(360, 300)
        pix.fill(QColor("#0e1621"))
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        cor = QColor({FOTO: "#3f8dfd", VIDEO: "#5a7aa3", AUDIO: "#19c3a6",
                      DOCUMENTO: "#9fb6d6"}.get(tipo, "#6f7883"))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#17263b"))
        p.drawRoundedRect(40, 40, 280, 180, 14, 14)
        letra = {FOTO: "IMG", VIDEO: "VID", AUDIO: "AUD", DOCUMENTO: "DOC"}.get(tipo, "•••")
        f = QFont("Segoe UI"); f.setPixelSize(48); f.setWeight(QFont.DemiBold)
        p.setFont(f); p.setPen(cor)
        p.drawText(40, 40, 280, 180, Qt.AlignCenter, letra)
        # `nota=None` usa o texto padrão; `nota=""` desenha o cartão sem nota
        # (áudio, que tem player e não é "sem prévia").
        if nota is None:
            nota = traduzir("vis_sem_previa") if presente else traduzir("an_ausente")
        if nota:
            f2 = QFont("Segoe UI"); f2.setPixelSize(14)
            p.setFont(f2); p.setPen(QColor("#8fa3bb"))
            p.drawText(20, 236, 320, 50, Qt.AlignHCenter | Qt.TextWordWrap, nota)
        p.end()
        return pix

    # ------------------------------------------------------------------
    def _tira_procedencia(self) -> QWidget:
        it = self.ic.item
        fonte = self.ic.fonte
        if fonte.selada:
            selo = f"<span style='color:#19c3a6;'>{_esc(traduzir('an_selada'))}</span>"
            rotulo_caminho = traduzir("an_caminho_original")
        elif fonte.derivada:
            selo = ("<span style='color:#19c3a6;'>"
                    + _esc(traduzir("an_decifrado_de", de=fonte.derivada_de)) + "</span>")
            rotulo_caminho = traduzir("an_caminho_aparelho")
        else:
            selo = f"<span style='color:#d9a441;'>{_esc(traduzir('an_sem_selo'))}</span>"
            rotulo_caminho = traduzir("an_caminho_original")

        tira = QWidget()
        tira.setObjectName("TiraProcedencia")
        v = QVBoxLayout(tira)
        v.setContentsMargins(16, 10, 16, 10)
        v.setSpacing(2)
        linha1 = QLabel(f"<b>{_esc(traduzir('an_fonte_label'))}</b> "
                        f"{_esc(fonte.plataforma)} · {_esc(fonte.rotulo)} &nbsp; {selo}")
        linha1.setTextFormat(Qt.RichText)
        cam = QLabel(f"<b>{_esc(rotulo_caminho)}</b> "
                     f"<span style='font-family:Consolas;color:#bcd4f2;'>{_esc(it.relativo)}</span>")
        cam.setWordWrap(True)
        sha = QLabel(f"<b>SHA-256:</b> "
                     f"<span style='font-family:Consolas;color:#bcd4f2;'>{_esc(it.sha256)}</span>")
        sha.setWordWrap(True)
        for w in (linha1, cam, sha):
            w.setObjectName("ProcTexto")
            v.addWidget(w)
        return tira

    def _barra_acoes(self, ao_exportar, ao_imprimir) -> QWidget:
        barra = QWidget()
        barra.setObjectName("BarraAcoes")
        h = QHBoxLayout(barra)
        h.setContentsMargins(16, 10, 16, 12)
        h.setSpacing(10)
        if not self._pixmap_cheio.isNull():  # só imagem tem zoom
            self.btn_zoom = QPushButton(traduzir("vis_zoom_100"))
            self.btn_zoom.setObjectName("Secundario")
            self.btn_zoom.setCursor(Qt.PointingHandCursor)
            self.btn_zoom.clicked.connect(self._alternar_zoom)
            h.addWidget(self.btn_zoom)
        h.addStretch(1)

        presente = self.ic.item.presente
        btn_exportar = QPushButton(traduzir("an_exportar"))
        btn_exportar.setObjectName("Secundario")
        btn_exportar.setCursor(Qt.PointingHandCursor)
        btn_exportar.setEnabled(presente and ao_exportar is not None)
        if ao_exportar:
            btn_exportar.clicked.connect(lambda: ao_exportar())
        h.addWidget(btn_exportar)

        btn_imprimir = QPushButton(traduzir("an_imprimir"))
        btn_imprimir.setObjectName("Primario")
        btn_imprimir.setCursor(Qt.PointingHandCursor)
        btn_imprimir.setEnabled(ao_imprimir is not None)
        if ao_imprimir:
            btn_imprimir.clicked.connect(lambda: ao_imprimir())
        h.addWidget(btn_imprimir)

        btn_fechar = QPushButton(traduzir("vis_fechar"))
        btn_fechar.setObjectName("Secundario")
        btn_fechar.setCursor(Qt.PointingHandCursor)
        btn_fechar.clicked.connect(self.accept)
        h.addWidget(btn_fechar)
        return barra

    def _estilo(self) -> str:
        c = self.cores
        return f"""
        QDialog {{ background: {c.fundo}; }}
        #AreaVisual {{ background: #0b1119; border: none; }}
        #Transporte {{ background: {c.fundo_alt}; border-top: 1px solid #333a42; }}
        #TiraProcedencia {{ background: {c.fundo_alt}; border-top: 1px solid #333a42; }}
        #ProcTexto {{ color: {c.texto}; font-size: 12px; }}
        #BarraAcoes {{ background: {c.fundo_alt}; }}
        #Primario {{ background: {c.destaque}; color: {c.texto_sobre_destaque};
            font-weight: 600; border: none; border-radius: 6px; padding: 8px 18px; }}
        #Primario:hover {{ background: #5a9dfd; }}
        #Secundario {{ background: #2a303a; color: {c.texto}; border: 1px solid #3a4150;
            border-radius: 6px; padding: 8px 16px; }}
        #Secundario:disabled {{ color: #6f7883; }}
        #Secundario:hover:enabled {{ background: #333b46; }}
        """
