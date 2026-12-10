"""
Janela principal do Hexis Analytics — Indexador.

Abre um caso, lista as fontes seladas e mostra o conteúdo como galeria, com
filtro por tipo e um painel de detalhe que traz a procedência (fonte selada +
caminho original) e a integridade (SHA-256 do selo) de cada item. Só lê — não
escreve na aquisição. Ao abrir um caso, anota QUEM consultou no registro de
acesso do caso (nível do caso, fora de qualquer selo).

Veste a MESMA barra lateral da suíte (mesmos object names do tema `ui.style`):
logo da marca no topo, seções de navegação e a sessão do examinador no rodapé.
A marca é a do Analytics (logo HEXIS ANALYTICS, perfil `branding/analytics`).
Mapa e busca entram nos próximos incrementos.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from PySide6.QtCore import Qt, QSize, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QPushButton, QSizePolicy, QSplitter,
    QTextBrowser, QVBoxLayout, QWidget,
)

from services import sessao_service
from services.branding_service import BrandConfig
from services.idioma import traduzir

from analytics.core.tipos import AUDIO, DOCUMENTO, FOTO, OUTRO, VIDEO
from analytics.services.indexacao_service import (
    CasoAberto, ItemComFonte, abrir_caso, registrar_acesso_ao_caso,
)
from analytics.services import exportacao_service
from analytics.ui.visualizador_item import VisualizadorItem
from analytics.ui.miniaturas_video import GeradorMiniaturasVideo

# Documentos que o visualizador interno não abre em prévia são abertos no
# programa do sistema (txt → Bloco de Notas, etc.). PDF tem visualizador próprio.
EXTS_DOC_EXTERNO = {".txt", ".rtf", ".csv", ".doc", ".docx", ".xls", ".xlsx",
                    ".ppt", ".pptx", ".odt", ".ods", ".odp"}

RAIZ = Path(__file__).resolve().parents[2]

# Logo da sidebar: reduz (nunca amplia) mantendo a proporção, como na suíte.
TAMANHO_MAXIMO_LOGO = QSize(224, 78)

# A pasta de casos é a MESMA da suíte: `services.branding_service` a resolve
# por `core.instalacao` — em desenvolvimento é `extracoes/`; instalado, vai
# para `<perfil>/HexisForensics-Casos`.
try:
    from services.branding_service import PASTA_EXTRACOES as PASTA_EXTRACOES_PADRAO
except Exception:
    PASTA_EXTRACOES_PADRAO = RAIZ / "extracoes"

# Chave de tipo → (chave de rótulo i18n, cor do glifo da miniatura desenhada).
TIPOS = [
    (FOTO, "an_tipo_fotos", "#3f8dfd"),
    (VIDEO, "an_tipo_videos", "#5a7aa3"),
    (AUDIO, "an_tipo_audios", "#19c3a6"),
    (DOCUMENTO, "an_tipo_documentos", "#9fb6d6"),
    (OUTRO, "an_tipo_outros", "#6f7883"),
]
COR_TIPO = {chave: cor for chave, _, cor in TIPOS}

# Emoji por tipo, só para enfeitar o filtro da barra lateral (como os ícones do
# menu da suíte). Não entra no rótulo "oficial" do tipo (detalhe, recibo, PDF).
EMOJI_TIPO = {FOTO: "📷", VIDEO: "🎬", AUDIO: "🎵", DOCUMENTO: "📄", OUTRO: "🗂️"}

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


class _LinhaTipo(QWidget):
    """Filtro de tipo como LINHA CLICÁVEL do menu, no padrão do Forensics
    (`ui/widgets/sidebar._adicionar_item`): ícone + rótulo à esquerda, contagem
    à direita; clicar na linha liga/desliga. Sem caixa de seleção — o estado é a
    cor: ligado em `texto_secundario` (como os itens da suíte), desligado
    esmaecido. Tipo sem itens fica desabilitado (não clica, bem apagado).

    É um QWidget (não QPushButton) porque a linha tem rótulo + contagem em lados
    opostos: QPushButton não desenha widgets-filhos. O hover vem do tema
    (`#SidebarLinhaTipo:hover`), como no item do Forensics."""

    alternado = Signal()      # emitido quando o operador liga/desliga o tipo
    LIGADO = "#9aa4af"        # texto_secundario — igual aos itens do Forensics
    DESLIGADO = "#5b636d"     # esmaecido: filtro oculto ou tipo sem itens

    def __init__(self, emoji: str, nome: str):
        super().__init__()
        self.setObjectName("SidebarLinhaTipo")
        self.setCursor(Qt.PointingHandCursor)
        self._ligado = True
        linha = QHBoxLayout(self)
        linha.setContentsMargins(20, 9, 18, 9)  # mesmo recuo/altura do SidebarItem
        linha.setSpacing(0)
        self._rotulo = QLabel(f"{emoji}  {nome}".strip())
        self._contagem = QLabel("")
        for w in (self._rotulo, self._contagem):
            w.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        linha.addWidget(self._rotulo)
        linha.addStretch(1)
        linha.addWidget(self._contagem)
        self._pintar()

    # Interface no estilo do QCheckBox que a janela já usava.
    def isChecked(self) -> bool:  # noqa: N802 (espelha a API do Qt)
        return self._ligado

    def setChecked(self, ligado: bool) -> None:  # noqa: N802
        self._ligado = bool(ligado)
        self._pintar()

    def setEnabled(self, habilitado: bool) -> None:  # noqa: N802
        super().setEnabled(habilitado)
        self._pintar()

    def set_contagem(self, n: int) -> None:
        self._contagem.setText(str(n))
        self._pintar()

    def mousePressEvent(self, evento) -> None:
        if self.isEnabled() and evento.button() == Qt.LeftButton:
            self._ligado = not self._ligado
            self._pintar()
            self.alternado.emit()
        super().mousePressEvent(evento)

    def _pintar(self) -> None:
        cor = self.LIGADO if (self._ligado and self.isEnabled()) else self.DESLIGADO
        self._rotulo.setStyleSheet(f"color:{cor}; background:transparent;")
        self._contagem.setStyleSheet(f"color:{cor}; background:transparent; font-size:11px;")


class JanelaAnalytics(QMainWindow):
    def __init__(self, marca: Optional[BrandConfig] = None, examinador: str = ""):
        super().__init__()
        self.marca = marca or BrandConfig()
        self.examinador = (examinador or "").strip()
        self.caso: Optional[CasoAberto] = None
        self._filtros: Dict[str, "_LinhaTipo"] = {}
        self._icones_genericos: Dict[str, QIcon] = {}
        # Miniaturas de vídeo (um quadro por vídeo), preenchidas de forma
        # assíncrona: o glifo genérico aparece primeiro e é trocado quando o
        # quadro fica pronto. Cache por caminho.
        self._thumbs_video: Dict[str, QIcon] = {}
        self._gerador_thumbs = GeradorMiniaturasVideo(self, lado=128)
        self._gerador_thumbs.pronto.connect(self._miniatura_pronta)

        self.setWindowTitle(self.marca.nome_exibicao)
        self.resize(1200, 780)
        icone = self.marca.caminho_icone or (RAIZ / "assets" / "marca" / "icone.png")
        if icone and Path(icone).is_file():
            self.setWindowIcon(QIcon(str(icone)))

        self._montar()

    def _cores(self):
        return self.marca.cores

    # ------------------------------------------------------------------
    # Construção — barra lateral (como a suíte) + conteúdo
    # ------------------------------------------------------------------
    def _montar(self) -> None:
        central = QWidget()
        linha = QHBoxLayout(central)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.setSpacing(0)
        linha.addWidget(self._montar_sidebar())
        linha.addWidget(self._montar_conteudo(), 1)
        self.setCentralWidget(central)

        self.setStatusBar(self.statusBar())
        self.statusBar().showMessage(traduzir("an_pronto"))
        self.setStyleSheet(self._estilo())

    def _montar_sidebar(self) -> QWidget:
        barra = QWidget()
        barra.setObjectName("Sidebar")
        barra.setFixedWidth(260)
        col = QVBoxLayout(barra)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)

        col.addWidget(self._cabecalho_logo())

        corpo = QVBoxLayout()
        corpo.setContentsMargins(0, 12, 0, 0)
        corpo.setSpacing(2)
        # Seções separadas só pelo cabeçalho de seção + espaço, como no
        # MENU PRINCIPAL / FERRAMENTAS da suíte — sem linha entre elas. A
        # única linha fina fica antes do "Sobre" (igual ao Forensics).
        corpo.addWidget(self._secao(traduzir("an_secao_fonte")))
        self.rotulo_fonte = QLabel(traduzir("an_abra_para_comecar"))
        self.rotulo_fonte.setObjectName("SidebarTexto")
        self.rotulo_fonte.setWordWrap(True)
        corpo.addWidget(self.rotulo_fonte)

        corpo.addWidget(self._secao(traduzir("an_secao_tipo")))
        for chave, rotulo_key, _ in TIPOS:
            linha = _LinhaTipo(EMOJI_TIPO.get(chave, ""), traduzir(rotulo_key))
            linha.alternado.connect(self._repovoar_galeria)
            self._filtros[chave] = linha
            corpo.addWidget(linha)

        self._adicionar_separador(corpo)
        botao_sobre = QPushButton(traduzir("sb_sobre"))
        botao_sobre.setObjectName("SidebarItem")
        botao_sobre.setFlat(True)
        botao_sobre.setCursor(Qt.PointingHandCursor)
        botao_sobre.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        botao_sobre.clicked.connect(self._mostrar_sobre)
        corpo.addWidget(botao_sobre)
        col.addLayout(corpo)

        col.addStretch(1)
        col.addWidget(self._rodape_sessao())
        return barra

    def _cabecalho_logo(self) -> QWidget:
        cabecalho = QWidget()
        cabecalho.setObjectName("SidebarCabecalho")
        layout = QVBoxLayout(cabecalho)
        layout.setContentsMargins(18, 20, 18, 18)
        layout.setSpacing(10)
        pixmap = QPixmap(str(self.marca.caminho_logo)) if self.marca.caminho_logo else QPixmap()
        if not pixmap.isNull():
            logo = QLabel()
            logo.setObjectName("SidebarLogo")
            logo.setPixmap(pixmap.scaled(TAMANHO_MAXIMO_LOGO, Qt.KeepAspectRatio,
                                         Qt.SmoothTransformation))
            layout.addWidget(logo)
        else:
            nome = QLabel(self.marca.nome_exibicao)
            nome.setObjectName("SidebarNomeMarca")
            nome.setWordWrap(True)
            layout.addWidget(nome)
        return cabecalho

    def _secao(self, texto: str) -> QLabel:
        lbl = QLabel(texto)
        lbl.setObjectName("SidebarSecao")
        return lbl

    def _adicionar_separador(self, corpo: QVBoxLayout) -> None:
        """Linha fina de largura cheia, com 10px de folga — idêntica à da suíte.

        Um QFrame (não um QWidget-contêiner, que sob o stylesheet global pinta
        a cor da janela e vira retângulo cinza). O estilo vem do tema
        (`#SidebarSeparador`), sem margem lateral: atravessa a barra inteira,
        como o separador antes do "Sobre" no Forensics."""
        corpo.addSpacing(10)
        linha = QFrame()
        linha.setObjectName("SidebarSeparador")
        linha.setFrameShape(QFrame.HLine)
        linha.setFixedHeight(1)
        corpo.addWidget(linha)
        corpo.addSpacing(10)

    def _rodape_sessao(self) -> QWidget:
        rodape = QFrame()
        rodape.setObjectName("SidebarSessao")
        # Só os rótulos da sessão são estilizados aqui. Os botões "Trocar
        # examinador"/"Sair" (e o "Sobre") são #SidebarItem e herdam o tema
        # global (ui.style) — exatamente como no Forensics (ver
        # ui/widgets/sidebar._montar_sessao). Redefinir #SidebarItem aqui
        # fazia o rodapé divergir do corpo e da suíte.
        rodape.setStyleSheet(
            "#SidebarSessao { border-top: 1px solid #333a42; }"
            "#SessaoAvatar { border-radius: 16px; background: #3f8dfd; color: #0b0d10;"
            " font-weight: 700; font-size: 12px; }"
            "#SessaoNome { font-weight: 600; font-size: 13px; }"
            "#SessaoPapel { color: #9aa4af; font-size: 11.5px; }"
        )
        layout = QVBoxLayout(rodape)
        layout.setContentsMargins(0, 10, 0, 10)
        layout.setSpacing(2)
        linha = QHBoxLayout()
        linha.setContentsMargins(18, 0, 12, 4)
        linha.setSpacing(10)
        self._sessao_avatar = QLabel(_iniciais(self.examinador) if self.examinador else "—")
        self._sessao_avatar.setObjectName("SessaoAvatar")
        self._sessao_avatar.setFixedSize(32, 32)
        self._sessao_avatar.setAlignment(Qt.AlignCenter)
        textos = QVBoxLayout()
        textos.setSpacing(0)
        self._sessao_nome = QLabel(self.examinador or traduzir("acc_sem_sessao"))
        self._sessao_nome.setObjectName("SessaoNome")
        self._sessao_nome.setToolTip(traduzir("an_sessao_tooltip"))
        self._sessao_papel = QLabel()
        self._sessao_papel.setObjectName("SessaoPapel")
        textos.addWidget(self._sessao_nome)
        textos.addWidget(self._sessao_papel)
        linha.addWidget(self._sessao_avatar)
        linha.addLayout(textos, 1)
        layout.addLayout(linha)

        # Ações da sessão, como na suíte: trocar de examinador e sair.
        for chave, rotulo in (("trocar", traduzir("sb_trocar")), ("sair", traduzir("sb_sair"))):
            botao = QPushButton(rotulo)
            botao.setObjectName("SidebarItem")
            botao.setFlat(True)
            botao.setCursor(Qt.PointingHandCursor)
            botao.clicked.connect(self._trocar_examinador if chave == "trocar" else self.close)
            layout.addWidget(botao)

        self._atualizar_rodape_sessao()
        return rodape

    def _atualizar_rodape_sessao(self) -> None:
        self._sessao_avatar.setText(_iniciais(self.examinador) if self.examinador else "—")
        self._sessao_nome.setText(self.examinador or traduzir("acc_sem_sessao"))
        self._sessao_nome.setToolTip(self.examinador or traduzir("an_sessao_tooltip"))
        desde = sessao_service.inicio() if sessao_service.ativa() else ""
        self._sessao_papel.setText(traduzir("an_sessao_desde", valor=desde) if desde
                                   else traduzir("an_sessao_papel"))

    def _mostrar_sobre(self) -> None:
        """Diálogo "Sobre" — mesma forma da suíte, com a identidade do Analytics."""
        from analytics.versao import identificacao_analytics
        caixa = QMessageBox(self)
        caixa.setWindowTitle(traduzir("mw_sobre_titulo", marca=self.marca.nome_exibicao))
        caixa.setIconPixmap(self.windowIcon().pixmap(64, 64))
        caixa.setText(traduzir("an_sobre_corpo", ferramenta=identificacao_analytics()))
        caixa.addButton(traduzir("mw_btn_fechar"), QMessageBox.AcceptRole)
        caixa.exec()

    def _trocar_examinador(self) -> None:
        """Abre a entrada para outro examinador assumir — a sessão é quem assina
        o registro de acesso do caso. Herdado ou autônomo, a troca é a mesma."""
        from analytics.ui.vitrine_analytics import VitrineAnalytics
        from analytics.versao import identificacao_analytics
        from ui.widgets.tela_entrada import TelaEntrada, abrir_entrada
        self.hide()
        resultado = abrir_entrada(
            self.marca, vitrine_factory=VitrineAnalytics,
            identificacao=identificacao_analytics(),
            texto_sair=traduzir("mw_voltar_sessao"),
        )
        if resultado == TelaEntrada.Accepted:
            self.examinador = sessao_service.nome()
            self._atualizar_rodape_sessao()
            # Novo examinador assumiu com um caso aberto: o acesso dele fica
            # registrado também, no nome dele.
            if self.caso:
                registrar_acesso_ao_caso(self.caso.pasta, self.examinador)
            self.show()
        elif not sessao_service.ativa():
            self.close()  # recusou os termos: sem sessão, não se usa a bancada
        else:
            self.show()  # cancelou: volta para a sessão de antes

    def _montar_conteudo(self) -> QWidget:
        conteudo = QWidget()
        v = QVBoxLayout(conteudo)
        v.setContentsMargins(18, 18, 18, 12)
        v.setSpacing(10)

        cabecalho = QHBoxLayout()
        textos = QVBoxLayout()
        textos.setSpacing(2)
        self.rotulo_titulo = QLabel(traduzir("an_indexador"))
        self.rotulo_titulo.setObjectName("TituloConteudo")
        self.rotulo_caso = QLabel(traduzir("an_nenhum_caso"))
        self.rotulo_caso.setObjectName("BreadcrumbConteudo")
        textos.addWidget(self.rotulo_titulo)
        textos.addWidget(self.rotulo_caso)
        cabecalho.addLayout(textos)
        cabecalho.addStretch(1)
        btn_abrir = QPushButton(traduzir("an_abrir_caso"))
        btn_abrir.setObjectName("Primario")
        btn_abrir.setCursor(Qt.PointingHandCursor)
        btn_abrir.clicked.connect(self._escolher_caso)
        cabecalho.addWidget(btn_abrir, 0, Qt.AlignTop)
        v.addLayout(cabecalho)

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
        self.galeria.itemActivated.connect(self._ampliar)
        split.addWidget(self.galeria)

        painel = QWidget()
        pv = QVBoxLayout(painel)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(8)
        self.detalhe = QTextBrowser()
        self.detalhe.setObjectName("DetalheAnalytics")
        self.detalhe.setOpenExternalLinks(False)
        self.detalhe.setMinimumWidth(360)
        self.detalhe.setHtml(self._html_vazio())
        pv.addWidget(self.detalhe, 1)
        pv.addWidget(self._barra_item())
        split.addWidget(painel)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        v.addWidget(split, 1)
        return conteudo

    def _barra_item(self) -> QWidget:
        """Ações sobre o item selecionado: ampliar, exportar e imprimir."""
        barra = QWidget()
        h = QHBoxLayout(barra)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        self.btn_ampliar = QPushButton(traduzir("an_ampliar"))
        self.btn_ampliar.setObjectName("Secundario")
        self.btn_ampliar.clicked.connect(lambda: self._ampliar(self.galeria.currentItem()))
        self.btn_exportar = QPushButton(traduzir("an_exportar"))
        self.btn_exportar.setObjectName("Secundario")
        self.btn_exportar.clicked.connect(self._exportar_atual)
        self.btn_imprimir = QPushButton(traduzir("an_imprimir"))
        self.btn_imprimir.setObjectName("Secundario")
        self.btn_imprimir.clicked.connect(self._imprimir_atual)
        for b in (self.btn_ampliar, self.btn_exportar, self.btn_imprimir):
            b.setCursor(Qt.PointingHandCursor)
            b.setEnabled(False)
            h.addWidget(b)
        h.addStretch(1)
        return barra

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
        self._gerador_thumbs.parar()  # descarta miniaturas pendentes do caso anterior
        caso = abrir_caso(pasta)
        self.caso = caso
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

        # Abrir um caso mostra TODO o conteúdo: reativa todos os tipos (senão,
        # com filtros desmarcados de um caso anterior, a galeria viria vazia) e
        # põe a contagem de cada tipo ao lado do filtro.
        self._marcar_todos_os_tipos()
        self._repovoar_galeria()
        total = len(caso.itens)
        ausentes = sum(1 for ic in caso.itens if not ic.item.presente)
        msg = traduzir("an_status_caso", id=caso.identificador, total=total,
                       n=len(caso.resultados))
        if ausentes:
            msg += "  " + traduzir("an_status_ausentes", n=ausentes)
        self.statusBar().showMessage(msg)

    def _marcar_todos_os_tipos(self) -> None:
        """Liga todos os filtros de tipo e põe a contagem de cada um no rótulo."""
        contagem: Dict[str, int] = {}
        for ic in (self.caso.itens if self.caso else []):
            contagem[ic.item.tipo] = contagem.get(ic.item.tipo, 0) + 1
        for chave, linha in self._filtros.items():
            n = contagem.get(chave, 0)
            linha.blockSignals(True)
            linha.setChecked(True)
            linha.setEnabled(n > 0)  # tipo sem itens fica apagado e não clica
            linha.set_contagem(n)
            linha.blockSignals(False)

    def _tipos_ativos(self) -> set:
        return {chave for chave, linha in self._filtros.items()
                if linha.isChecked() and linha.isEnabled()}

    def _repovoar_galeria(self) -> None:
        self.galeria.clear()
        self.detalhe.setHtml(self._html_vazio())
        self._habilitar_acoes(None)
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
        if item.tipo == VIDEO and item.presente:
            cam = str(item.caminho)
            if cam in self._thumbs_video:
                return self._thumbs_video[cam]
            self._gerador_thumbs.enfileirar(cam)  # chega depois, troca o glifo
        if item.tipo not in self._icones_genericos:
            self._icones_genericos[item.tipo] = _icone_generico(item.tipo)
        return self._icones_genericos[item.tipo]

    def _miniatura_pronta(self, caminho: str, pix: QPixmap) -> None:
        """Quadro de um vídeo ficou pronto: guarda e troca o glifo na galeria."""
        icone = QIcon(pix)
        self._thumbs_video[caminho] = icone
        for i in range(self.galeria.count()):
            widget_item = self.galeria.item(i)
            ic = widget_item.data(Qt.UserRole)
            if ic is not None and str(ic.item.caminho) == caminho:
                widget_item.setIcon(icone)
                break

    def _mostrar_detalhe(self, atual, _anterior) -> None:
        if atual is None:
            self.detalhe.setHtml(self._html_vazio())
            self._habilitar_acoes(None)
            return
        ic: ItemComFonte = atual.data(Qt.UserRole)
        self.detalhe.setHtml(self._html_detalhe(ic))
        self._habilitar_acoes(ic)

    def _habilitar_acoes(self, ic) -> None:
        """Ampliar sempre que há item; exportar/imprimir só com arquivo no disco."""
        if not hasattr(self, "btn_ampliar"):
            return
        tem = ic is not None
        presente = tem and ic.item.presente
        self.btn_ampliar.setEnabled(tem)
        self.btn_exportar.setEnabled(presente)
        self.btn_imprimir.setEnabled(tem)

    def _item_de(self, widget_item) -> ItemComFonte:
        return widget_item.data(Qt.UserRole) if widget_item is not None else None

    def _ampliar(self, widget_item) -> None:
        ic = self._item_de(widget_item)
        if ic is None:
            return
        # Documento sem visualizador interno (txt, planilha, etc.): abre no
        # programa do sistema — o PDF tem visualizador próprio e continua no modal.
        it = ic.item
        if (it.presente and it.tipo == DOCUMENTO
                and it.caminho.suffix.lower() in EXTS_DOC_EXTERNO):
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(it.caminho))):
                QMessageBox.warning(self, traduzir("an_ampliar"),
                                    traduzir("an_abrir_externo_falhou", arquivo=it.nome))
            return
        VisualizadorItem(
            ic, self._cores(), parent=self,
            ao_exportar=(lambda: self._exportar(ic)) if ic.item.presente else None,
            ao_imprimir=lambda: self._imprimir(ic),
        ).exec()

    def _exportar_atual(self) -> None:
        ic = self._item_de(self.galeria.currentItem())
        if ic is not None:
            self._exportar(ic)

    def _imprimir_atual(self) -> None:
        ic = self._item_de(self.galeria.currentItem())
        if ic is not None:
            self._imprimir(ic)

    def _exportar(self, ic: ItemComFonte) -> None:
        if not self.caso:
            return
        try:
            r = exportacao_service.exportar_item(self.caso.pasta, ic, self.examinador)
        except exportacao_service.ErroExportacao as erro:
            QMessageBox.warning(self, traduzir("an_exportar"), str(erro))
            return
        except OSError as erro:
            QMessageBox.critical(self, traduzir("an_exportar"),
                                 traduzir("an_exportar_erro", erro=str(erro)))
            return
        if r.confere:
            corpo = traduzir("an_exportar_ok_confere", arquivo=r.arquivo.name)
            icone = QMessageBox.Information
        elif not r.sha_esperado:
            corpo = traduzir("an_exportar_ok_sem_selo", arquivo=r.arquivo.name)
            icone = QMessageBox.Information
        else:
            corpo = traduzir("an_exportar_divergente", arquivo=r.arquivo.name)
            icone = QMessageBox.Warning
        caixa = QMessageBox(icone, traduzir("an_exportar"),
                            corpo + "\n\n" + traduzir("an_exportar_local", pasta=str(r.arquivo.parent)),
                            QMessageBox.Ok, self)
        abrir = caixa.addButton(traduzir("an_abrir_pasta"), QMessageBox.ActionRole)
        caixa.exec()
        if caixa.clickedButton() is abrir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(r.arquivo.parent)))
        self.statusBar().showMessage(traduzir("an_exportar_feito", arquivo=r.arquivo.name))

    def _imprimir(self, ic: ItemComFonte) -> None:
        if not self.caso:
            return
        try:
            pdf = exportacao_service.gerar_pdf_do_item(self.caso.pasta, ic, self.examinador)
        except Exception as erro:
            QMessageBox.critical(self, traduzir("an_imprimir"),
                                 traduzir("an_imprimir_erro", erro=str(erro)))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(pdf)))
        self.statusBar().showMessage(traduzir("an_imprimir_feito", arquivo=pdf.name))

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
    # Estilo — só o que a sidebar do tema não cobre (cabeçalho do conteúdo,
    # galeria/detalhe, botão primário). A barra lateral usa os object names
    # de `ui.style`, então herda o visual da suíte.
    # ------------------------------------------------------------------
    def _estilo(self) -> str:
        c = self._cores()
        return f"""
        /* A barra inteira em `fundo`, uniforme, como no Forensics. Sem isto a
           janela força `#Sidebar`/`#SidebarCabecalho` a `fundo_alt` (mais
           claro) e o miolo vira um retângulo emoldurado dentro da barra — no
           Forensics o `fundo_alt` do tema nunca chega a pintar e tudo fica
           `fundo`. Mantém-se a borda inferior do cabeçalho (vem do tema). */
        #Sidebar, #SidebarCabecalho {{ background-color: {c.fundo}; }}
        #SidebarTexto {{ color: {c.texto_secundario}; padding: 2px 16px 2px 20px;
            background: transparent; }}
        /* Filtro de tipo = LINHA clicável, igual ao item do Forensics: fundo
           transparente, sem borda, hover em `fundo_entrada`. O recuo/altura vêm
           do layout interno (_LinhaTipo); a cor liga/desliga é pintada lá. */
        #SidebarLinhaTipo {{ background: transparent; border: none; border-radius: 0;
            text-align: left; padding: 0; }}
        #SidebarLinhaTipo:hover {{ background-color: {c.fundo_entrada}; }}
        #TituloConteudo {{ font-size: 20px; font-weight: 700; color: {c.texto}; }}
        #BreadcrumbConteudo {{ color: {c.texto_secundario}; font-size: 12px; }}
        #Primario {{ background-color: {c.destaque}; color: {c.texto_sobre_destaque};
            font-weight: 600; border: none; border-radius: 6px; padding: 8px 18px; }}
        #Primario:hover {{ background-color: #5a9dfd; }}
        #Secundario {{ background-color: #2a303a; color: {c.texto}; border: 1px solid #3a4150;
            border-radius: 6px; padding: 7px 14px; }}
        #Secundario:disabled {{ color: #6f7883; border-color: #2c313b; }}
        #Secundario:hover:enabled {{ background-color: #333b46; }}
        #GaleriaAnalytics, #DetalheAnalytics {{ background-color: {c.fundo}; border: none; }}
        """


def _esc(texto: str) -> str:
    return (str(texto).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
