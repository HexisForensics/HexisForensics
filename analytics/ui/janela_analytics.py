"""
Janela principal do Hexis Analytics — Indexador.

Abre um caso, lista as fontes seladas e mostra o conteúdo como galeria, com
filtro por tipo e um painel de detalhe que traz a procedência (fonte selada +
caminho original) e a integridade (SHA-256 do selo) de cada item. Só lê — não
escreve na aquisição. Ao abrir um caso, anota QUEM consultou no registro de
acesso do caso (nível do caso, fora de qualquer selo).

Veste a mesma família visual da suíte: logo da marca no cabeçalho, a sessão do
examinador à direita e a paleta do perfil de marca (`services.branding_service`)
— nada de cor fixa fugindo do tema. Mapa e busca entram nos próximos incrementos.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMainWindow, QPushButton, QSplitter, QTextBrowser,
    QVBoxLayout, QWidget,
)

from services.branding_service import BrandConfig
from services.idioma import traduzir

from analytics.core.tipos import AUDIO, DOCUMENTO, FOTO, OUTRO, VIDEO
from analytics.services.indexacao_service import (
    CasoAberto, ItemComFonte, abrir_caso, registrar_acesso_ao_caso,
)

RAIZ = Path(__file__).resolve().parents[2]

# A pasta de casos é a MESMA da suíte: `services.branding_service` a resolve
# por `core.instalacao` — em desenvolvimento é `extracoes/`; instalado, vai
# para `<perfil>/HexisForensics-Casos`. Assim o Analytics abre onde o Forensics
# gravou, sem reimplementar a regra.
try:
    from services.branding_service import PASTA_EXTRACOES as PASTA_EXTRACOES_PADRAO
except Exception:
    PASTA_EXTRACOES_PADRAO = RAIZ / "extracoes"

# Chave de tipo → (chave de rótulo i18n, cor do glifo). As cores comunicam o
# tipo na miniatura desenhada; o azul segue o destaque da marca.
TIPOS = [
    (FOTO, "an_tipo_fotos", "#3f8dfd"),
    (VIDEO, "an_tipo_videos", "#5a7aa3"),
    (AUDIO, "an_tipo_audios", "#19c3a6"),
    (DOCUMENTO, "an_tipo_documentos", "#9fb6d6"),
    (OUTRO, "an_tipo_outros", "#6f7883"),
]
COR_TIPO = {chave: cor for chave, _, cor in TIPOS}

EXTS_IMAGEM_QT = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}


def _rotulo_tipo(tipo: str) -> str:
    for chave, rotulo_key, _ in TIPOS:
        if chave == tipo:
            return traduzir(rotulo_key)
    return tipo


def _iniciais(nome: str) -> str:
    partes = [p for p in nome.split() if p[:1].isalpha()]
    if not partes:
        return "?"
    return (partes[0][0] + (partes[-1][0] if len(partes) > 1 else "")).upper()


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
    def __init__(self, marca: Optional[BrandConfig] = None, examinador: str = ""):
        super().__init__()
        self.marca = marca or BrandConfig()
        self.examinador = (examinador or "").strip()
        self.caso: Optional[CasoAberto] = None
        self._filtros: Dict[str, QCheckBox] = {}
        self._icones_genericos: Dict[str, QIcon] = {}

        self.setWindowTitle("Hexis Analytics")
        self.resize(1160, 760)
        icone = self.marca.caminho_icone or (RAIZ / "assets" / "marca" / "icone.png")
        if icone and Path(icone).is_file():
            self.setWindowIcon(QIcon(str(icone)))

        self._montar()

    # ------------------------------------------------------------------
    # Construção da interface
    # ------------------------------------------------------------------
    def _cores(self):
        return self.marca.cores

    def _montar(self) -> None:
        central = QWidget(); raiz = QVBoxLayout(central)
        raiz.setContentsMargins(0, 0, 0, 0); raiz.setSpacing(0)

        raiz.addWidget(self._montar_topo())
        linha = QFrame(); linha.setObjectName("SeparadorAnalytics")
        linha.setFrameShape(QFrame.HLine); linha.setFixedHeight(1)
        raiz.addWidget(linha)

        corpo = QHBoxLayout(); corpo.setContentsMargins(0, 0, 0, 0); corpo.setSpacing(0)
        corpo.addWidget(self._montar_rail())

        divisor = QFrame(); divisor.setObjectName("SeparadorAnalytics")
        divisor.setFrameShape(QFrame.VLine); divisor.setFixedWidth(1)
        corpo.addWidget(divisor)

        split = QSplitter(Qt.Horizontal)
        self.galeria = QListWidget()
        self.galeria.setObjectName("GaleriaAnalytics")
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
        self.detalhe.setObjectName("DetalheAnalytics")
        self.detalhe.setOpenExternalLinks(False)
        self.detalhe.setMinimumWidth(360)
        self.detalhe.setHtml(self._html_vazio())
        split.addWidget(self.detalhe)
        split.setStretchFactor(0, 3); split.setStretchFactor(1, 2)
        corpo.addWidget(split, 1)

        raiz.addLayout(corpo, 1)
        self.setCentralWidget(central)
        self.setStyleSheet(self._estilo())

        self.statusBar().showMessage(traduzir("an_pronto"))

    def _montar_topo(self) -> QWidget:
        topo = QWidget(); topo.setObjectName("TopoAnalytics")
        lt = QHBoxLayout(topo); lt.setContentsMargins(18, 12, 18, 12); lt.setSpacing(12)

        # Logo da marca (ou o nome, na falta dele).
        pixmap = QPixmap(str(self.marca.caminho_logo)) if self.marca.caminho_logo else QPixmap()
        if not pixmap.isNull():
            logo = QLabel()
            logo.setPixmap(pixmap.scaled(QSize(168, 44), Qt.KeepAspectRatio,
                                         Qt.SmoothTransformation))
            lt.addWidget(logo)
        else:
            marca = QLabel("Hexis Analytics")
            marca.setObjectName("TituloAnalytics")
            lt.addWidget(marca)

        self.rotulo_caso = QLabel(traduzir("an_nenhum_caso"))
        self.rotulo_caso.setObjectName("CasoAnalytics")
        lt.addWidget(self.rotulo_caso)
        lt.addStretch(1)

        lt.addWidget(self._chip_sessao())
        btn_abrir = QPushButton(traduzir("an_abrir_caso"))
        btn_abrir.setObjectName("Primario")
        btn_abrir.setCursor(Qt.PointingHandCursor)
        btn_abrir.clicked.connect(self._escolher_caso)
        lt.addWidget(btn_abrir)
        return topo

    def _chip_sessao(self) -> QWidget:
        chip = QWidget(); chip.setObjectName("ChipSessao")
        layout = QHBoxLayout(chip); layout.setContentsMargins(4, 2, 10, 2); layout.setSpacing(8)
        avatar = QLabel(_iniciais(self.examinador) if self.examinador else "—")
        avatar.setObjectName("AvatarSessao")
        avatar.setFixedSize(30, 30); avatar.setAlignment(Qt.AlignCenter)
        layout.addWidget(avatar)
        nome = QLabel(self.examinador or traduzir("acc_sem_sessao"))
        nome.setObjectName("NomeSessao")
        nome.setToolTip(traduzir("an_sessao_tooltip"))
        layout.addWidget(nome)
        return chip

    def _montar_rail(self) -> QWidget:
        self.rail = QWidget(); self.rail.setObjectName("RailAnalytics")
        self.rail.setFixedWidth(248)
        rl = QVBoxLayout(self.rail); rl.setContentsMargins(16, 18, 16, 16); rl.setSpacing(6)
        rl.addWidget(self._titulo_secao(traduzir("an_secao_fonte")))
        self.rotulo_fonte = QLabel(traduzir("an_abra_para_comecar"))
        self.rotulo_fonte.setWordWrap(True); self.rotulo_fonte.setObjectName("TextoRail")
        rl.addWidget(self.rotulo_fonte)
        rl.addSpacing(10)
        rl.addWidget(self._titulo_secao(traduzir("an_secao_tipo")))
        for chave, rotulo_key, _ in TIPOS:
            cb = QCheckBox(traduzir(rotulo_key)); cb.setChecked(True)
            cb.stateChanged.connect(self._repovoar_galeria)
            self._filtros[chave] = cb
            rl.addWidget(cb)
        rl.addSpacing(10)
        nota = QLabel(traduzir("an_nota_rail"))
        nota.setWordWrap(True); nota.setObjectName("NotaRail")
        rl.addWidget(nota)
        rl.addStretch(1)
        return self.rail

    def _titulo_secao(self, texto: str) -> QLabel:
        lbl = QLabel(texto); lbl.setObjectName("SecaoRail")
        return lbl

    # ------------------------------------------------------------------
    # Ações
    # ------------------------------------------------------------------
    def _escolher_caso(self) -> None:
        inicial = str(PASTA_EXTRACOES_PADRAO if PASTA_EXTRACOES_PADRAO.is_dir() else RAIZ)
        pasta = QFileDialog.getExistingDirectory(self, traduzir("an_escolha_pasta"), inicial)
        if not pasta:
            return
        self._abrir(Path(pasta))

    def _abrir(self, pasta: Path) -> None:
        self.statusBar().showMessage(traduzir("an_indexando", nome=pasta.name))
        caso = abrir_caso(pasta)
        self.caso = caso
        # Quem consultou entra no registro de acesso do caso (fora do selo).
        registrar_acesso_ao_caso(caso.pasta, self.examinador)

        self.rotulo_caso.setText(caso.identificador)
        linhas = []
        for r in caso.resultados:
            if r.fonte.selada:
                selo = traduzir("an_selada")
            elif r.fonte.derivada:
                selo = traduzir("an_decifrado_de", de=r.fonte.derivada_de)
            else:
                selo = traduzir("an_sem_selo")
            linhas.append(f"{r.fonte.plataforma} · {r.fonte.rotulo}\n{selo} · "
                          + traduzir("an_n_itens", n=len(r.itens)))
        self.rotulo_fonte.setText("\n\n".join(linhas) if linhas
                                  else traduzir("an_nenhuma_fonte"))

        self._repovoar_galeria()
        total = len(caso.itens)
        ausentes = sum(1 for ic in caso.itens if not ic.item.presente)
        msg = traduzir("an_status_caso", id=caso.identificador, total=total,
                       n=len(caso.resultados))
        if ausentes:
            msg += "  " + traduzir("an_status_ausentes", n=ausentes)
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

    # ------------------------------------------------------------------
    # HTML do painel de detalhe
    # ------------------------------------------------------------------
    def _html_vazio(self) -> str:
        c = self._cores()
        return (f"<div style='color:{c.texto_secundario};padding:12px;font-family:Segoe UI;'>"
                + _esc(traduzir("an_detalhe_vazio")) + "</div>")

    def _html_detalhe(self, ic: ItemComFonte) -> str:
        it = ic.item; fonte = ic.fonte; c = self._cores()
        if fonte.selada:
            selo = f"<span style='color:#19c3a6;'>{_esc(traduzir('an_selada'))}</span>"
        elif fonte.derivada:
            selo = ("<span style='color:#19c3a6;'>"
                    + _esc(traduzir("an_decifrado_de", de=fonte.derivada_de)) + "</span>")
        else:
            selo = f"<span style='color:#d9a441;'>{_esc(traduzir('an_sem_selo'))}</span>"
        presente = (f"<span style='color:#19c3a6;'>{_esc(traduzir('an_presente'))}</span>"
                    if it.presente
                    else f"<span style='color:#d9a441;'>{_esc(traduzir('an_ausente'))}</span>")
        # Material derivado: o caminho é o do arquivo no aparelho, e o hash é o
        # do próprio decifrado (selado no caso), não o de um blob cifrado.
        if fonte.derivada:
            rotulo_caminho = traduzir("an_caminho_aparelho")
            nota_hash = traduzir("an_sha_nota_decifrado")
        else:
            rotulo_caminho = traduzir("an_caminho_original")
            nota_hash = traduzir("an_sha_nota_selo")
        return f"""
        <div style='font-family:Segoe UI;color:{c.texto};padding:10px;'>
          <div style='font-size:16px;font-weight:600;'>{_esc(it.nome)}</div>
          <div style='color:{c.texto_secundario};margin-bottom:10px;'>{_esc(_rotulo_tipo(it.tipo))}</div>

          <div style='color:{c.texto_secundario};font-weight:600;font-size:11px;margin-top:8px;'>{_esc(traduzir("an_procedencia"))}</div>
          <div><b>{_esc(traduzir("an_fonte_label"))}</b> {_esc(fonte.plataforma)} · {_esc(fonte.rotulo)} &nbsp; {selo}</div>
          <div><b>{_esc(rotulo_caminho)}</b></div>
          <div style='font-family:Consolas,monospace;color:#bcd4f2;word-wrap:break-word;'>{_esc(it.relativo)}</div>

          <div style='color:{c.texto_secundario};font-weight:600;font-size:11px;margin-top:12px;'>{_esc(traduzir("an_integridade"))}</div>
          <div><b>SHA-256</b> ({_esc(nota_hash)}):</div>
          <div style='font-family:Consolas,monospace;color:#bcd4f2;word-wrap:break-word;'>{_esc(it.sha256)}</div>

          <div style='color:{c.texto_secundario};font-weight:600;font-size:11px;margin-top:12px;'>{_esc(traduzir("an_arquivo"))}</div>
          <div><b>{_esc(traduzir("an_tamanho"))}</b> {_formatar_tamanho(it.tamanho)}</div>
          <div><b>{_esc(traduzir("an_estado"))}</b> {presente}</div>
        </div>
        """

    # ------------------------------------------------------------------
    # Estilo (paleta do perfil de marca)
    # ------------------------------------------------------------------
    def _estilo(self) -> str:
        c = self._cores()
        return f"""
        #TopoAnalytics {{ background-color: {c.fundo_alt}; }}
        #TituloAnalytics {{ font-size: 16px; font-weight: 700; color: {c.texto}; }}
        #CasoAnalytics {{ color: {c.texto_secundario}; }}
        #SeparadorAnalytics {{ background-color: {c.borda}; border: none; }}
        #RailAnalytics {{ background-color: {c.fundo_alt}; }}
        #SecaoRail {{ color: {c.texto_secundario}; font-weight: 700; font-size: 11px; }}
        #TextoRail {{ color: {c.texto_secundario}; }}
        #NotaRail {{ color: {c.texto_secundario}; font-size: 11px; }}
        #ChipSessao {{ background-color: {c.fundo}; border: 1px solid {c.borda};
            border-radius: 17px; }}
        #AvatarSessao {{ border-radius: 15px; background-color: {c.destaque};
            color: {c.texto_sobre_destaque}; font-weight: 700; font-size: 12px; }}
        #NomeSessao {{ color: {c.texto}; font-weight: 600; font-size: 12.5px; }}
        #Primario {{ background-color: {c.destaque}; color: {c.texto_sobre_destaque};
            font-weight: 600; border: none; border-radius: 6px; padding: 7px 18px; }}
        #Primario:hover {{ background-color: #5a9dfd; }}
        #GaleriaAnalytics, #DetalheAnalytics {{ background-color: {c.fundo};
            border: none; }}
        """


def _esc(texto: str) -> str:
    return (str(texto).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
