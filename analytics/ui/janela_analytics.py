"""
Janela principal do Hexis Analytics — Indexador (fatia mínima funcional).

Abre um caso, lista as fontes seladas e mostra o conteúdo como galeria, com
filtro por tipo e um painel de detalhe que traz a procedência (fonte selada +
caminho original) e a integridade (SHA-256 do selo) de cada item. Só lê — não
escreve nada na aquisição.

Esta é a fatia que liga as telas desenhadas ao núcleo já testado. Mapa, busca
e login do examinador entram nos próximos incrementos.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMainWindow, QPushButton, QSplitter, QTextBrowser,
    QVBoxLayout, QWidget,
)

from analytics.core.tipos import AUDIO, DOCUMENTO, FOTO, OUTRO, VIDEO
from analytics.services.indexacao_service import CasoAberto, ItemComFonte, abrir_caso

RAIZ = Path(__file__).resolve().parents[2]

# A pasta de casos é a MESMA da suíte: `services.branding_service` a resolve
# por `core.instalacao` — em desenvolvimento é `extracoes/`; instalado, vai
# para `<perfil>/HexisForensics-Casos`. Assim o Analytics abre onde o Forensics
# gravou, sem reimplementar a regra.
try:
    from services.branding_service import PASTA_EXTRACOES as PASTA_EXTRACOES_PADRAO
except Exception:
    PASTA_EXTRACOES_PADRAO = RAIZ / "extracoes"

# Rótulo e cor de cada tipo (o verde/azul da marca; cinza para "outro").
TIPOS = [
    (FOTO, "Fotos", "#3f8dfd"),
    (VIDEO, "Vídeos", "#5a7aa3"),
    (AUDIO, "Áudios", "#19c3a6"),
    (DOCUMENTO, "Documentos", "#9fb6d6"),
    (OUTRO, "Outros", "#6f7883"),
]
ROTULO_TIPO = {chave: rotulo for chave, rotulo, _ in TIPOS}
COR_TIPO = {chave: cor for chave, _, cor in TIPOS}

EXTS_IMAGEM_QT = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}


def _formatar_tamanho(n: float) -> str:
    if n < 1024:
        return f"{int(n)} B"
    for unidade in ("KiB", "MiB", "GiB"):
        n /= 1024
        if n < 1024 or unidade == "GiB":
            return f"{n:.1f} {unidade}"
    return f"{n:.1f} GiB"


def _icone_generico(tipo: str, lado: int = 128) -> QIcon:
    """Miniatura desenhada para itens sem imagem (um glifo por tipo)."""
    pix = QPixmap(lado, lado)
    pix.fill(QColor("#0e1621"))
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    cor = QColor(COR_TIPO.get(tipo, "#6f7883"))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#17263b"))
    p.drawRoundedRect(10, 10, lado - 20, lado - 20, 10, 10)
    p.setBrush(cor)
    letra = {FOTO: "IMG", VIDEO: "VID", AUDIO: "AUD", DOCUMENTO: "DOC"}.get(tipo, "•••")
    f = QFont("Segoe UI"); f.setPixelSize(22); f.setWeight(QFont.DemiBold)
    p.setFont(f); p.setPen(cor)
    p.drawText(pix.rect(), Qt.AlignCenter, letra)
    p.end()
    return QIcon(pix)


class JanelaAnalytics(QMainWindow):
    def __init__(self, marca=None):
        super().__init__()
        self.marca = marca
        self.caso: Optional[CasoAberto] = None
        self._filtros: Dict[str, QCheckBox] = {}
        self._icones_genericos: Dict[str, QIcon] = {}

        self.setWindowTitle("Hexis Analytics")
        self.resize(1100, 720)
        icone = RAIZ / "assets" / "marca" / "icone.png"
        if icone.is_file():
            self.setWindowIcon(QIcon(str(icone)))

        self._montar()

    # ---- construção da interface
    def _montar(self) -> None:
        central = QWidget(); raiz = QVBoxLayout(central)
        raiz.setContentsMargins(0, 0, 0, 0); raiz.setSpacing(0)

        # topo
        topo = QWidget(); topo.setObjectName("TopoAnalytics")
        lt = QHBoxLayout(topo); lt.setContentsMargins(16, 10, 16, 10)
        titulo = QLabel("Hexis Analytics"); titulo.setStyleSheet("font-weight:600;font-size:15px;")
        self.rotulo_caso = QLabel("—  nenhum caso aberto")
        self.rotulo_caso.setStyleSheet("color:#9aa4af;")
        btn_abrir = QPushButton("Abrir caso…"); btn_abrir.clicked.connect(self._escolher_caso)
        lt.addWidget(titulo); lt.addWidget(self.rotulo_caso); lt.addStretch(1); lt.addWidget(btn_abrir)
        raiz.addWidget(topo)

        linha = QFrame(); linha.setFrameShape(QFrame.HLine); linha.setStyleSheet("color:#333a42;")
        raiz.addWidget(linha)

        # corpo: rail + galeria + detalhe
        corpo = QHBoxLayout(); corpo.setContentsMargins(0, 0, 0, 0); corpo.setSpacing(0)

        self.rail = QWidget(); self.rail.setFixedWidth(236)
        self.rail.setStyleSheet("background:#16191e;")
        rl = QVBoxLayout(self.rail); rl.setContentsMargins(16, 18, 16, 16); rl.setSpacing(6)
        rl.addWidget(self._titulo_secao("FONTE"))
        self.rotulo_fonte = QLabel("abra um caso para começar")
        self.rotulo_fonte.setWordWrap(True); self.rotulo_fonte.setStyleSheet("color:#9aa4af;")
        rl.addWidget(self.rotulo_fonte)
        rl.addSpacing(10)
        rl.addWidget(self._titulo_secao("TIPO"))
        for chave, rotulo, _ in TIPOS:
            cb = QCheckBox(rotulo); cb.setChecked(True)
            cb.stateChanged.connect(self._repovoar_galeria)
            self._filtros[chave] = cb
            rl.addWidget(cb)
        rl.addSpacing(10)
        nota = QLabel("Cada item traz a procedência (fonte selada + caminho original) "
                      "e o hash do selo. O Analytics só lê — não altera a aquisição.")
        nota.setWordWrap(True); nota.setStyleSheet("color:#7d8792;font-size:11px;")
        rl.addWidget(nota)
        rl.addStretch(1)
        corpo.addWidget(self.rail)

        divisor = QFrame(); divisor.setFrameShape(QFrame.VLine); divisor.setStyleSheet("color:#333a42;")
        corpo.addWidget(divisor)

        split = QSplitter(Qt.Horizontal)
        self.galeria = QListWidget()
        self.galeria.setViewMode(QListWidget.IconMode)
        self.galeria.setIconSize(QSize(128, 128))
        self.galeria.setGridSize(QSize(160, 176))
        self.galeria.setResizeMode(QListWidget.Adjust)
        self.galeria.setMovement(QListWidget.Static)
        self.galeria.setWordWrap(True)
        self.galeria.setSpacing(8)
        self.galeria.currentItemChanged.connect(self._mostrar_detalhe)
        split.addWidget(self.galeria)

        self.detalhe = QTextBrowser()
        self.detalhe.setOpenExternalLinks(False)
        self.detalhe.setMinimumWidth(340)
        self.detalhe.setHtml(self._html_vazio())
        split.addWidget(self.detalhe)
        split.setStretchFactor(0, 3); split.setStretchFactor(1, 2)
        corpo.addWidget(split, 1)

        raiz.addLayout(corpo, 1)
        self.setCentralWidget(central)

        # barra de status
        self.statusBar().showMessage("Pronto. Abra um caso para indexar.")

    def _titulo_secao(self, texto: str) -> QLabel:
        lbl = QLabel(texto)
        lbl.setStyleSheet("color:#6f7883;font-weight:600;font-size:11px;")
        return lbl

    # ---- ações
    def _escolher_caso(self) -> None:
        inicial = str(PASTA_EXTRACOES_PADRAO if PASTA_EXTRACOES_PADRAO.is_dir() else RAIZ)
        pasta = QFileDialog.getExistingDirectory(self, "Escolha a pasta do caso", inicial)
        if not pasta:
            return
        self._abrir(Path(pasta))

    def _abrir(self, pasta: Path) -> None:
        self.statusBar().showMessage(f"Indexando {pasta.name}…")
        caso = abrir_caso(pasta)
        self.caso = caso

        self.rotulo_caso.setText(f"—  {caso.identificador}")
        # resumo da(s) fonte(s)
        linhas = []
        for r in caso.resultados:
            if r.fonte.selada:
                selo = "selada ✓"
            elif r.fonte.derivada:
                selo = f"decifrado de {r.fonte.derivada_de} ✓"
            else:
                selo = "SEM SELO"
            linhas.append(f"{r.fonte.plataforma} · {r.fonte.rotulo}\n{selo} · {len(r.itens)} itens")
        self.rotulo_fonte.setText("\n\n".join(linhas) if linhas else "nenhuma fonte selada neste caso")

        self._repovoar_galeria()
        total = len(caso.itens)
        ausentes = sum(1 for ic in caso.itens if not ic.item.presente)
        msg = f"{caso.identificador}: {total} itens em {len(caso.resultados)} fonte(s)."
        if ausentes:
            msg += f"  {ausentes} item(ns) do selo ausente(s) no disco."
        self.statusBar().showMessage(msg)

    def _tipos_ativos(self) -> set:
        return {chave for chave, cb in self._filtros.items() if cb.isChecked()}

    def _repovoar_galeria(self) -> None:
        self.galeria.clear()
        self.detalhe.setHtml(self._html_vazio())
        if not self.caso:
            return
        ativos = self._tipos_ativos()
        for ic in self.caso.itens:
            if ic.item.tipo not in ativos:
                continue
            item = QListWidgetItem(ic.item.nome)
            item.setIcon(self._icone_para(ic.item))
            item.setData(Qt.UserRole, ic)
            item.setToolTip(ic.item.relativo)
            self.galeria.addItem(item)

    def _icone_para(self, item) -> QIcon:
        if item.tipo == FOTO and item.presente and item.caminho.suffix.lower() in EXTS_IMAGEM_QT:
            pix = QPixmap(str(item.caminho))
            if not pix.isNull():
                return QIcon(pix.scaled(128, 128, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if item.tipo not in self._icones_genericos:
            self._icones_genericos[item.tipo] = _icone_generico(item.tipo)
        return self._icones_genericos[item.tipo]

    def _mostrar_detalhe(self, atual, _anterior) -> None:
        if atual is None:
            self.detalhe.setHtml(self._html_vazio()); return
        ic: ItemComFonte = atual.data(Qt.UserRole)
        self.detalhe.setHtml(self._html_detalhe(ic))

    # ---- HTML do painel de detalhe
    def _html_vazio(self) -> str:
        return ("<div style='color:#7d8792;padding:12px;font-family:Segoe UI;'>"
                "Selecione um item para ver a procedência, o hash do selo e o caminho "
                "original.</div>")

    def _html_detalhe(self, ic: ItemComFonte) -> str:
        it = ic.item; fonte = ic.fonte
        if fonte.selada:
            selo = "<span style='color:#19c3a6;'>selada &#10003;</span>"
        elif fonte.derivada:
            selo = ("<span style='color:#19c3a6;'>decifrado de "
                    f"{_esc(fonte.derivada_de)} &#10003;</span>")
        else:
            selo = "<span style='color:#d9a441;'>SEM SELO</span>"
        presente = ("<span style='color:#19c3a6;'>presente no disco</span>"
                    if it.presente else "<span style='color:#d9a441;'>AUSENTE no disco</span>")
        # Material derivado: o caminho é o do arquivo no aparelho, e o hash é o
        # do próprio decifrado (selado no caso), não o de um blob cifrado.
        if fonte.derivada:
            rotulo_caminho = "Caminho no aparelho:"
            nota_hash = "do decifrado, selado no caso"
        else:
            rotulo_caminho = "Caminho original:"
            nota_hash = "do selo, não recalculado"
        return f"""
        <div style='font-family:Segoe UI;color:#e2e6ea;padding:10px;'>
          <div style='font-size:16px;font-weight:600;'>{_esc(it.nome)}</div>
          <div style='color:#9aa4af;margin-bottom:10px;'>{_esc(ROTULO_TIPO.get(it.tipo, it.tipo))}</div>

          <div style='color:#6f7883;font-weight:600;font-size:11px;margin-top:8px;'>PROCEDÊNCIA</div>
          <div><b>Fonte:</b> {_esc(fonte.plataforma)} · {_esc(fonte.rotulo)} &nbsp; {selo}</div>
          <div><b>{rotulo_caminho}</b></div>
          <div style='font-family:Consolas,monospace;color:#bcd4f2;word-wrap:break-word;'>{_esc(it.relativo)}</div>

          <div style='color:#6f7883;font-weight:600;font-size:11px;margin-top:12px;'>INTEGRIDADE</div>
          <div><b>SHA-256</b> ({nota_hash}):</div>
          <div style='font-family:Consolas,monospace;color:#bcd4f2;word-wrap:break-word;'>{_esc(it.sha256)}</div>

          <div style='color:#6f7883;font-weight:600;font-size:11px;margin-top:12px;'>ARQUIVO</div>
          <div><b>Tamanho:</b> {_formatar_tamanho(it.tamanho)}</div>
          <div><b>Estado:</b> {presente}</div>
        </div>
        """


def _esc(texto: str) -> str:
    return (str(texto).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
