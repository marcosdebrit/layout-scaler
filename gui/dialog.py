# -*- coding: utf-8 -*-
"""Janela principal: abas Redimensionar e Plotar, com relatório embaixo."""
import os
import html

from qgis.core import QgsProject, QgsSettings, QgsPrintLayout, QgsLayoutMeasurementConverter, \
    QgsUnitTypes
from qgis.gui import QgsFileWidget
from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QFont
from qgis.PyQt.QtWidgets import (
    QDialog, QTabWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFormLayout, QWidget,
    QListWidget, QListWidgetItem, QAbstractItemView, QPushButton, QLabel, QComboBox,
    QDoubleSpinBox, QSpinBox, QCheckBox, QGroupBox, QLineEdit, QTextEdit, QSplitter,
    QProgressDialog, QApplication, QMessageBox, QToolButton, QScrollArea, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView,
)

from ..core.papers import PAPEIS, identifica_papel, calcula_transformacao
from ..core.scaler import (Opcoes, RedimensionadorLayout, Relatorio, escala_redonda, fmt_escala,
                           ARREDONDAR_EXATA, ARREDONDAR_PROXIMO, ARREDONDAR_CIMA)
from ..core import exporter
from ..core import textos
from . import tema

CHAVE = "layout_scaler/"
PERSONALIZADO = "Personalizado"


def _layouts():
    return [l for l in QgsProject.instance().layoutManager().layouts()
            if isinstance(l, QgsPrintLayout)]


def _tamanho_mm(layout):
    pg = layout.pageCollection().page(0)
    t = QgsLayoutMeasurementConverter().convert(pg.pageSize(), QgsUnitTypes.LayoutMillimeters)
    return t.width(), t.height()


def _descricao(layout):
    w, h = _tamanho_mm(layout)
    papel = identifica_papel(w, h) or f"{w:.0f}x{h:.0f}"
    return papel


# ====================================================== listas arrastáveis
class ListaProjeto(QListWidget):
    """Layouts do projeto: arrasta para a fila; soltar aqui itens da fila os remove de lá."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.fila = None
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)

    def dropEvent(self, ev):
        if ev.source() is self.fila and self.fila is not None:
            self.fila.remove_selecionados()
            ev.setDropAction(Qt.DropAction.CopyAction)
            ev.accept()
        else:
            ev.ignore()


class FilaPlotagem(QListWidget):
    """Fila de plotagem: recebe itens arrastados da lista do projeto e reordena internamente."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.origem = None
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def nomes(self):
        return [self.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.count())]

    def adiciona(self, nome, texto=None, linha=-1):
        if nome in self.nomes():
            return
        it = QListWidgetItem(texto or nome)
        it.setData(Qt.ItemDataRole.UserRole, nome)
        if linha < 0:
            self.addItem(it)
        else:
            self.insertItem(linha, it)

    def remove_selecionados(self):
        for it in self.selectedItems():
            self.takeItem(self.row(it))

    def dropEvent(self, ev):
        if ev.source() is self.origem and self.origem is not None:
            destino = self.indexAt(ev.pos()).row()
            for it in self.origem.selectedItems():
                self.adiciona(it.data(Qt.ItemDataRole.UserRole), it.text(), destino)
                if destino >= 0:
                    destino += 1
            ev.setDropAction(Qt.DropAction.CopyAction)
            ev.accept()
        elif ev.source() is self:
            super().dropEvent(ev)
        else:
            ev.ignore()

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.remove_selecionados()
        else:
            super().keyPressEvent(ev)


# ====================================================== janela
class LayoutScalerDialog(QDialog):

    def __init__(self, iface, parent=None):
        super().__init__(parent or iface.mainWindow())
        self.iface = iface
        self.setWindowTitle("Layout Scaler — Redimensionar e Plotar Layouts")
        self.setMinimumSize(760, 600)
        self.resize(960, 860)
        self.s = QgsSettings()
        self._entradas = []
        self._tema = self.s.value(CHAVE + "tema", "") or tema.tema_padrao()

        # barra do topo: título + botão de tema
        topo = QFrame()
        topo.setObjectName("topo")
        ht = QHBoxLayout(topo)
        ht.setContentsMargins(14, 8, 10, 8)
        vt = QVBoxLayout()
        vt.setSpacing(0)
        t1 = QLabel("Layout Scaler")
        t1.setObjectName("appTitulo")
        t2 = QLabel("Redimensionar e plotar layouts de impressão")
        t2.setObjectName("appSub")
        vt.addWidget(t1)
        vt.addWidget(t2)
        ht.addLayout(vt)
        ht.addStretch()
        self.bt_tema = QPushButton()
        self.bt_tema.setObjectName("tema")
        self.bt_tema.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bt_tema.setToolTip("Alternar entre tema claro e escuro")
        self.bt_tema.clicked.connect(self._alterna_tema)
        ht.addWidget(self.bt_tema)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._aba_redimensionar(), "Redimensionar")
        self.tabs.addTab(self._aba_plotar(), "Plotar (PDF / PNG)")
        self.tabs.addTab(self._aba_substituir(), "Substituir texto")

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(QFont("Consolas", 9))
        self.log.setMinimumHeight(70)
        caixa_log = QGroupBox("Relatório")
        lv = QVBoxLayout(caixa_log)
        lv.addWidget(self.log)
        bl = QHBoxLayout()
        b_copia = QPushButton("Copiar relatório")
        b_copia.clicked.connect(lambda: QApplication.clipboard().setText(self.log.toPlainText()))
        b_limpa = QPushButton("Limpar")
        b_limpa.clicked.connect(self._limpa_log)
        bl.addStretch()
        bl.addWidget(b_copia)
        bl.addWidget(b_limpa)
        lv.addLayout(bl)

        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.tabs)
        split.addWidget(caixa_log)
        split.setStretchFactor(0, 4)
        split.setStretchFactor(1, 1)
        split.setSizes([680, 150])

        fechar = QHBoxLayout()
        fechar.addStretch()
        bt_fechar = QPushButton("Fechar")
        bt_fechar.clicked.connect(self.close)
        fechar.addWidget(bt_fechar)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)
        lay.addWidget(topo)
        lay.addWidget(split)
        lay.addLayout(fechar)

        self._aplica_tema()
        self._carrega_config()
        self.atualiza_listas()
        ger = QgsProject.instance().layoutManager()
        for sig in (ger.layoutAdded, ger.layoutRemoved, ger.layoutRenamed):
            sig.connect(lambda *a: self.atualiza_listas())
        QgsProject.instance().cleared.connect(self.atualiza_listas)
        QgsProject.instance().readProject.connect(lambda *a: self.atualiza_listas())

    # ------------------------------------------------------------ aba 1
    def _aba_redimensionar(self):
        w = QWidget()
        g = QHBoxLayout(w)

        # lista de layouts
        g.setContentsMargins(0, 10, 0, 0)
        g.setSpacing(12)
        esq = QVBoxLayout()
        lb = QLabel("Layouts a redimensionar")
        lb.setObjectName("secao")
        esq.addWidget(lb)
        self.filtro_r = QLineEdit()
        self.filtro_r.setPlaceholderText("Filtrar…")
        self.filtro_r.textChanged.connect(lambda t: self._filtra(self.lista_r, t))
        esq.addWidget(self.filtro_r)
        self.lista_r = QListWidget()
        self.lista_r.itemChanged.connect(self._atualiza_previa)
        self.lista_r.currentItemChanged.connect(self._atualiza_previa)
        esq.addWidget(self.lista_r)
        bt = QHBoxLayout()
        for txt, val in (("Marcar todos", Qt.CheckState.Checked), ("Desmarcar", Qt.CheckState.Unchecked)):
            b = QPushButton(txt)
            b.clicked.connect(lambda _, v=val: self._marca_todos(v))
            bt.addWidget(b)
        esq.addLayout(bt)
        g.addLayout(esq, 1)

        # opções
        dir_ = QVBoxLayout()
        dir_.setContentsMargins(0, 0, 6, 0)
        dir_.setSpacing(10)
        cx_papel = QGroupBox("Papel de destino")
        f = QFormLayout(cx_papel)
        self.cb_papel = QComboBox()
        self.cb_papel.addItems(list(PAPEIS.keys()) + [PERSONALIZADO])
        self.cb_papel.currentTextChanged.connect(self._papel_mudou)
        f.addRow("Tamanho:", self.cb_papel)
        hl = QHBoxLayout()
        self.sp_larg = QDoubleSpinBox()
        self.sp_alt = QDoubleSpinBox()
        for sp in (self.sp_larg, self.sp_alt):
            sp.setRange(10, 10000)
            sp.setDecimals(1)
            sp.setSuffix(" mm")
            sp.valueChanged.connect(self._atualiza_previa)
        hl.addWidget(self.sp_larg)
        hl.addWidget(QLabel("x"))
        hl.addWidget(self.sp_alt)
        f.addRow("Personalizado:", hl)
        self.lb_previa = QLabel()
        self.lb_previa.setWordWrap(True)
        self.lb_previa.setObjectName("banner")
        self.lb_previa.setMinimumHeight(48)
        f.addRow(self.lb_previa)
        dir_.addWidget(cx_papel)

        cx_esc = QGroupBox("Escala dos mapas")
        f2 = QFormLayout(cx_esc)
        self.cb_arred = QComboBox()
        self.cb_arred.addItem("Redonda — mais próxima", ARREDONDAR_PROXIMO)
        self.cb_arred.addItem("Redonda — para cima (não corta borda)", ARREDONDAR_CIMA)
        self.cb_arred.addItem("Exata (só inteiro)", ARREDONDAR_EXATA)
        self.cb_arred.currentIndexChanged.connect(self._atualiza_previa)
        f2.addRow("Arredondar:", self.cb_arred)
        self.sp_alg = QSpinBox()
        self.sp_alg.setRange(1, 4)
        self.sp_alg.setValue(2)
        self.sp_alg.setToolTip("Algarismos significativos: 2 → 1:14.000 | 3 → 1:14.100")
        self.sp_alg.valueChanged.connect(self._atualiza_previa)
        f2.addRow("Algarismos significativos:", self.sp_alg)
        dir_.addWidget(cx_esc)

        cx_aj = QGroupBox("Ajustes")
        v = QVBoxLayout(cx_aj)
        self.ck_simb = QCheckBox("Ampliar a simbologia das camadas nos mapas")
        self.ck_simb.setToolTip("Liga 'Travar estilos para as camadas' no mapa do novo layout e "
                                "amplia espessuras, tamanhos e rótulos só nele.")
        self.ck_papel_txt = QCheckBox("Trocar o nome do papel nos textos ('A3' → 'A0')")
        self.ck_esc_txt = QCheckBox("Corrigir escalas escritas em texto ('1:40.000')")
        self.ck_sobres = QCheckBox("Substituir o layout de destino se já existir")
        for c in (self.ck_simb, self.ck_papel_txt, self.ck_esc_txt, self.ck_sobres):
            c.setChecked(True)
            v.addWidget(c)
        dir_.addWidget(cx_aj)

        cx_said = QGroupBox("Saída")
        f3 = QFormLayout(cx_said)
        self.ck_criar = QCheckBox("Criar o layout no Gerenciador de Layout")
        self.ck_criar.setChecked(True)
        f3.addRow(self.ck_criar)
        self.ck_pdf_r = QCheckBox("Gerar PDF")
        self.ck_pdf_r.setChecked(True)
        f3.addRow(self.ck_pdf_r)
        self.cb_modo = QComboBox()
        self.cb_modo.addItem("Exportar o layout criado", "layout")
        self.cb_modo.addItem("Ampliar a página original", "ampliado")
        f3.addRow("Modo do PDF:", self.cb_modo)
        self.sp_dpi_r = QSpinBox()
        self.sp_dpi_r.setRange(72, 2400)
        self.sp_dpi_r.setValue(300)
        self.sp_dpi_r.setSuffix(" dpi")
        f3.addRow("Resolução final:", self.sp_dpi_r)
        self.pasta_r = QgsFileWidget()
        self.pasta_r.setStorageMode(QgsFileWidget.GetDirectory)
        f3.addRow("Pasta:", self.pasta_r)
        self.ck_criar.toggled.connect(self._modo_coerente)
        self.ck_pdf_r.toggled.connect(self._modo_coerente)
        dir_.addWidget(cx_said)

        dir_.addStretch()
        self.bt_redim = QPushButton("Redimensionar")
        self.bt_redim.setObjectName("primario")
        self.bt_redim.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bt_redim.clicked.connect(self.executa_redimensionar)
        dir_.addWidget(self.bt_redim)
        painel = QWidget()
        painel.setLayout(dir_)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setFrameShape(QScrollArea.Shape.NoFrame)
        rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rolagem.setWidget(painel)
        g.addWidget(rolagem, 2)
        return w

    # ------------------------------------------------------------ aba 2
    def _aba_plotar(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 10, 0, 0)
        v.setSpacing(10)
        dica = QLabel("Arraste os layouts para a fila (ou dê dois cliques). A ordem da fila é a "
                      "ordem de plotagem e de páginas no PDF único. Del remove da fila.")
        dica.setWordWrap(True)
        dica.setObjectName("appSub")
        v.addWidget(dica)

        h = QHBoxLayout()
        col1 = QVBoxLayout()
        lb1 = QLabel("Layouts do projeto")
        lb1.setObjectName("secao")
        col1.addWidget(lb1)
        self.filtro_p = QLineEdit()
        self.filtro_p.setPlaceholderText("Filtrar…")
        self.filtro_p.textChanged.connect(lambda t: self._filtra(self.lista_p, t))
        col1.addWidget(self.filtro_p)
        self.lista_p = ListaProjeto()
        col1.addWidget(self.lista_p)
        h.addLayout(col1)

        meio = QVBoxLayout()
        meio.addStretch()
        for txt, fn, dica in ((">", self._add_sel, "Adicionar selecionados"),
                              (">>", self._add_todos, "Adicionar todos (visíveis)"),
                              ("<", lambda: self.fila.remove_selecionados(), "Remover selecionados"),
                              ("<<", lambda: self.fila.clear(), "Limpar fila")):
            b = QToolButton()
            b.setText(txt)
            b.setToolTip(dica)
            b.setMinimumWidth(36)
            b.clicked.connect(fn)
            meio.addWidget(b)
        meio.addStretch()
        h.addLayout(meio)

        col2 = QVBoxLayout()
        lb2 = QLabel("Fila de plotagem")
        lb2.setObjectName("secao")
        col2.addWidget(lb2)
        self.fila = FilaPlotagem()
        col2.addWidget(self.fila)
        bo = QHBoxLayout()
        for txt, d in (("▲ Subir", -1), ("▼ Descer", 1)):
            b = QPushButton(txt)
            b.clicked.connect(lambda _, dd=d: self._move(dd))
            bo.addWidget(b)
        col2.addLayout(bo)
        h.addLayout(col2)
        v.addLayout(h, 1)

        self.lista_p.fila = self.fila
        self.fila.origem = self.lista_p
        self.lista_p.itemDoubleClicked.connect(lambda it: self.fila.adiciona(it.data(Qt.ItemDataRole.UserRole), it.text()))
        self.fila.itemDoubleClicked.connect(lambda it: self.fila.takeItem(self.fila.row(it)))

        cx = QGroupBox("Opções de exportação")
        gl = QGridLayout(cx)
        self.ck_pdf_p = QCheckBox("PDF")
        self.ck_pdf_p.setChecked(True)
        self.ck_png_p = QCheckBox("PNG")
        gl.addWidget(self.ck_pdf_p, 0, 0)
        gl.addWidget(self.ck_png_p, 0, 1)
        self.ck_dpi_lay = QCheckBox("Usar a resolução de cada layout")
        self.ck_dpi_lay.setChecked(True)
        self.sp_dpi_p = QSpinBox()
        self.sp_dpi_p.setRange(50, 2400)
        self.sp_dpi_p.setValue(300)
        self.sp_dpi_p.setSuffix(" dpi")
        self.sp_dpi_p.setEnabled(False)
        self.ck_dpi_lay.toggled.connect(lambda c: self.sp_dpi_p.setEnabled(not c))
        gl.addWidget(self.ck_dpi_lay, 1, 0)
        gl.addWidget(self.sp_dpi_p, 1, 1)
        self.ck_recorta = QCheckBox("PNG: recortar ao conteúdo")
        gl.addWidget(self.ck_recorta, 0, 2)
        self.ck_unico = QCheckBox("Juntar tudo em um único PDF:")
        self.ed_unico = QLineEdit("Mapas.pdf")
        self.ed_unico.setEnabled(False)
        self.ck_unico.toggled.connect(self.ed_unico.setEnabled)
        gl.addWidget(self.ck_unico, 2, 0)
        gl.addWidget(self.ed_unico, 2, 1, 1, 2)
        gl.addWidget(QLabel("Pasta:"), 3, 0)
        self.pasta_p = QgsFileWidget()
        self.pasta_p.setStorageMode(QgsFileWidget.GetDirectory)
        gl.addWidget(self.pasta_p, 3, 1, 1, 2)
        self.ck_abrir = QCheckBox("Abrir a pasta ao terminar")
        self.ck_abrir.setChecked(True)
        gl.addWidget(self.ck_abrir, 4, 0, 1, 2)
        v.addWidget(cx)

        self.bt_plot = QPushButton("Plotar")
        self.bt_plot.setObjectName("primario")
        self.bt_plot.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bt_plot.clicked.connect(self.executa_plotar)
        v.addWidget(self.bt_plot)
        return w

    # ------------------------------------------------------------ aba 3
    def _aba_substituir(self):
        w = QWidget()
        g = QHBoxLayout(w)
        g.setContentsMargins(0, 10, 0, 0)
        g.setSpacing(12)

        esq = QVBoxLayout()
        lb = QLabel("Procurar nos layouts")
        lb.setObjectName("secao")
        esq.addWidget(lb)
        self.filtro_t = QLineEdit()
        self.filtro_t.setPlaceholderText("Filtrar…")
        self.filtro_t.textChanged.connect(lambda t: self._filtra(self.lista_t, t))
        esq.addWidget(self.filtro_t)
        self.lista_t = QListWidget()
        self.lista_t.itemChanged.connect(self._invalida_busca)
        esq.addWidget(self.lista_t)
        bt = QHBoxLayout()
        for txt, val in (("Marcar todos", Qt.CheckState.Checked), ("Desmarcar", Qt.CheckState.Unchecked)):
            b = QPushButton(txt)
            b.clicked.connect(lambda _, v=val: self._marca_todos(v, self.lista_t))
            bt.addWidget(b)
        esq.addLayout(bt)
        g.addLayout(esq, 1)

        dir_ = QVBoxLayout()
        dir_.setSpacing(10)
        cx = QGroupBox("Procurar e substituir")
        f = QFormLayout(cx)
        self.ed_procura = QLineEdit()
        self.ed_procura.setPlaceholderText("ex.: 24/09/2026")
        self.ed_novo = QLineEdit()
        self.ed_novo.setPlaceholderText("deixe vazio para apagar o trecho")
        f.addRow("Procurar:", self.ed_procura)
        f.addRow("Substituir por:", self.ed_novo)
        self.cb_modo_t = QComboBox()
        self.cb_modo_t.addItem("Só o trecho encontrado", textos.TRECHO)
        self.cb_modo_t.addItem("O rótulo inteiro", textos.ROTULO)
        self.cb_modo_t.setToolTip("Rótulo inteiro: todo o texto do rótulo que contém a busca "
                                  "vira o novo valor.")
        f.addRow("Trocar:", self.cb_modo_t)
        self.ck_maiusc = QCheckBox("Diferenciar maiúsculas e minúsculas")
        self.ck_palavra = QCheckBox("Só palavra inteira")
        f.addRow(self.ck_maiusc)
        f.addRow(self.ck_palavra)
        for sinal in (self.ed_procura.textChanged, self.ed_novo.textChanged,
                      self.cb_modo_t.currentIndexChanged, self.ck_maiusc.toggled,
                      self.ck_palavra.toggled):
            sinal.connect(self._invalida_busca)
        self.ed_procura.returnPressed.connect(self.executa_localizar)
        self.bt_localiza = QPushButton("Localizar")
        self.bt_localiza.clicked.connect(self.executa_localizar)
        f.addRow(self.bt_localiza)
        dir_.addWidget(cx)

        cx2 = QGroupBox("Ocorrências")
        v2 = QVBoxLayout(cx2)
        self.lb_ocorr = QLabel("Digite o texto e clique em Localizar.")
        self.lb_ocorr.setObjectName("appSub")
        v2.addWidget(self.lb_ocorr)
        self.tab_ocorr = QTableWidget(0, 3)
        self.tab_ocorr.setHorizontalHeaderLabels(["Layout / rótulo", "Texto atual", "Texto novo"])
        self.tab_ocorr.verticalHeader().setVisible(False)
        self.tab_ocorr.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tab_ocorr.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tab_ocorr.setWordWrap(False)
        cab = self.tab_ocorr.horizontalHeader()
        cab.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.tab_ocorr.setColumnWidth(0, 190)
        self.tab_ocorr.setTextElideMode(Qt.TextElideMode.ElideRight)
        cab.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        cab.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        v2.addWidget(self.tab_ocorr)
        dir_.addWidget(cx2, 1)

        self.bt_subst = QPushButton("Substituir")
        self.bt_subst.setObjectName("primario")
        self.bt_subst.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bt_subst.setEnabled(False)
        self.bt_subst.clicked.connect(self.executa_substituir)
        dir_.addWidget(self.bt_subst)
        g.addLayout(dir_, 3)
        self._ocorrencias = []
        return w

    # ------------------------------------------------------------ listas
    def atualiza_listas(self):
        marcados = {self.lista_r.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.lista_r.count())
                    if self.lista_r.item(i).checkState() == Qt.CheckState.Checked}
        marcados_t = {self.lista_t.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.lista_t.count())
                      if self.lista_t.item(i).checkState() == Qt.CheckState.Checked}
        primeira = self.lista_t.count() == 0
        self.lista_r.blockSignals(True)
        self.lista_t.blockSignals(True)
        self.lista_r.clear()
        self.lista_t.clear()
        self.lista_p.clear()
        nomes = []
        for lay in sorted(_layouts(), key=lambda l: l.name().lower()):
            nome = lay.name()
            nomes.append(nome)
            texto = f"{nome}   [{_descricao(lay)}]"
            a = QListWidgetItem(texto)
            a.setData(Qt.ItemDataRole.UserRole, nome)
            a.setFlags(a.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            a.setCheckState(Qt.CheckState.Checked if nome in marcados else Qt.CheckState.Unchecked)
            self.lista_r.addItem(a)
            t = QListWidgetItem(texto)
            t.setData(Qt.ItemDataRole.UserRole, nome)
            t.setFlags(t.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            t.setCheckState(Qt.CheckState.Checked if (primeira or nome in marcados_t) else Qt.CheckState.Unchecked)
            self.lista_t.addItem(t)
            b = QListWidgetItem(texto)
            b.setData(Qt.ItemDataRole.UserRole, nome)
            self.lista_p.addItem(b)
        self.lista_r.blockSignals(False)
        self.lista_t.blockSignals(False)
        for i in reversed(range(self.fila.count())):
            if self.fila.item(i).data(Qt.ItemDataRole.UserRole) not in nomes:
                self.fila.takeItem(i)
        self._filtra(self.lista_r, self.filtro_r.text())
        self._filtra(self.lista_p, self.filtro_p.text())
        self._filtra(self.lista_t, self.filtro_t.text())
        self._invalida_busca()
        self._atualiza_previa()

    @staticmethod
    def _filtra(lista, texto):
        t = texto.lower().strip()
        for i in range(lista.count()):
            it = lista.item(i)
            it.setHidden(bool(t) and t not in it.text().lower())

    def _marca_todos(self, estado, lista=None):
        lista = lista or self.lista_r
        for i in range(lista.count()):
            it = lista.item(i)
            if not it.isHidden():
                it.setCheckState(estado)

    def seleciona_layout(self, nome):
        """Usado pelo designer: marca só este layout e abre a aba Redimensionar."""
        self.atualiza_listas()
        for i in range(self.lista_r.count()):
            it = self.lista_r.item(i)
            it.setCheckState(Qt.CheckState.Checked if it.data(Qt.ItemDataRole.UserRole) == nome else Qt.CheckState.Unchecked)
            if it.data(Qt.ItemDataRole.UserRole) == nome:
                self.lista_r.setCurrentItem(it)
        self.tabs.setCurrentIndex(0)

    def _add_sel(self):
        for it in self.lista_p.selectedItems():
            self.fila.adiciona(it.data(Qt.ItemDataRole.UserRole), it.text())

    def _add_todos(self):
        for i in range(self.lista_p.count()):
            it = self.lista_p.item(i)
            if not it.isHidden():
                self.fila.adiciona(it.data(Qt.ItemDataRole.UserRole), it.text())

    def _move(self, d):
        r = self.fila.currentRow()
        n = r + d
        if r < 0 or n < 0 or n >= self.fila.count():
            return
        it = self.fila.takeItem(r)
        self.fila.insertItem(n, it)
        self.fila.setCurrentRow(n)

    # ------------------------------------------------------------ opções
    def _papel_mudou(self, txt):
        custom = txt == PERSONALIZADO
        self.sp_larg.setEnabled(custom)
        self.sp_alt.setEnabled(custom)
        if not custom:
            w, h = PAPEIS[txt]
            self.sp_larg.blockSignals(True)
            self.sp_alt.blockSignals(True)
            self.sp_larg.setValue(w)
            self.sp_alt.setValue(h)
            self.sp_larg.blockSignals(False)
            self.sp_alt.blockSignals(False)
        self._atualiza_previa()

    def _modo_coerente(self):
        self.cb_modo.setEnabled(self.ck_pdf_r.isChecked())
        if not self.ck_criar.isChecked():
            self.cb_modo.setCurrentIndex(self.cb_modo.findData("ampliado"))

    def _opcoes(self):
        return Opcoes(
            papel=self.cb_papel.currentText(),
            largura=self.sp_larg.value(), altura=self.sp_alt.value(),
            arredondar=self.cb_arred.currentData(), algarismos=self.sp_alg.value(),
            trocar_nome_papel=self.ck_papel_txt.isChecked(),
            corrigir_escala_texto=self.ck_esc_txt.isChecked(),
            sobrescrever=self.ck_sobres.isChecked(),
            ajustar_simbologia=self.ck_simb.isChecked())

    def _marcados(self):
        ger = QgsProject.instance().layoutManager()
        out = []
        for i in range(self.lista_r.count()):
            it = self.lista_r.item(i)
            if it.checkState() == Qt.CheckState.Checked:
                lay = ger.layoutByName(it.data(Qt.ItemDataRole.UserRole))
                if lay is not None:
                    out.append(lay)
        return out

    def _atualiza_previa(self, *a):
        it = self.lista_r.currentItem()
        lay = None
        if it is not None:
            lay = QgsProject.instance().layoutManager().layoutByName(it.data(Qt.ItemDataRole.UserRole))
        if lay is None:
            sel = self._marcados()
            lay = sel[0] if sel else None
        if lay is None:
            self.lb_previa.setText("Marque um layout para ver o fator.")
            return
        try:
            op = self._opcoes()
            w, h = _tamanho_mm(lay)
            dl, da = op.dimensoes()
            f, dx, dy, tw, th, mesma = calcula_transformacao(w, h, dl, da)
            orig = identifica_papel(w, h) or f"{w:.0f}x{h:.0f} mm"
            ex = 40000 / f
            txt = (f"{lay.name()}: {orig} → {op.rotulo_papel()} — fator {f:.3f}".replace(".", ",") +
                   f"\nEx.: 1:40.000 → 1:{fmt_escala(ex)} → 1:"
                   f"{fmt_escala(escala_redonda(ex, op.arredondar, op.algarismos))}")
            if not mesma:
                txt += "\n⚠ Proporção diferente: conteúdo centralizado com margens."
            self.lb_previa.setText(txt)
        except Exception as e:
            self.lb_previa.setText(str(e))

    # ------------------------------------------------------------ relatório
    def _escreve(self, nivel, msg):
        self._entradas.append((nivel, msg))
        self.log.append(self._html_log(nivel, msg))
        QApplication.processEvents()

    def _html_log(self, nivel, msg):
        c = tema.TEMAS[self._tema]
        cores = {"titulo": c["rel_titulo"], "info": c["rel_info"], "aviso": c["rel_aviso"],
                 "erro": c["rel_erro"]}
        pref = {"titulo": "", "info": "&nbsp;&nbsp;&nbsp;", "aviso": "&nbsp;&nbsp;&nbsp;⚠ ",
                "erro": "&nbsp;&nbsp;&nbsp;✖ "}
        peso = "bold" if nivel == "titulo" else "normal"
        return (f'<span style="color:{cores[nivel]};font-weight:{peso}">'
                f'{pref[nivel]}{html.escape(msg)}</span>')

    def _limpa_log(self):
        self._entradas.clear()
        self.log.clear()

    # ------------------------------------------------------------ tema
    def _aplica_tema(self):
        self.setStyleSheet(tema.folha(self._tema))
        self.bt_tema.setText("Tema claro" if self._tema == "escuro" else "Tema escuro")
        self.log.clear()
        for nivel, msg in self._entradas:
            self.log.append(self._html_log(nivel, msg))

    def _alterna_tema(self):
        self._tema = "claro" if self._tema == "escuro" else "escuro"
        self.s.setValue(CHAVE + "tema", self._tema)
        self._aplica_tema()

    def _progresso(self, titulo, total):
        p = QProgressDialog(titulo, "Cancelar", 0, total, self)
        p.setWindowModality(Qt.WindowModality.WindowModal)
        p.setMinimumDuration(0)
        p.setValue(0)
        return p

    # ------------------------------------------------------------ ações
    def executa_redimensionar(self):
        layouts = self._marcados()
        if not layouts:
            QMessageBox.information(self, "Layout Scaler", "Marque pelo menos um layout.")
            return
        criar, pdf = self.ck_criar.isChecked(), self.ck_pdf_r.isChecked()
        if not criar and not pdf:
            QMessageBox.information(self, "Layout Scaler", "Escolha criar o layout e/ou gerar o PDF.")
            return
        pasta = self.pasta_r.filePath()
        if pdf and not pasta:
            QMessageBox.information(self, "Layout Scaler", "Escolha a pasta para os PDFs.")
            return
        modo = self.cb_modo.currentData()
        self._salva_config()
        rel = Relatorio(self._escreve)
        prog = self._progresso("Redimensionando layouts…", len(layouts))
        ok = 0
        for n, lay in enumerate(layouts):
            if prog.wasCanceled():
                rel.aviso("Cancelado pelo usuário.")
                break
            prog.setLabelText(f"{lay.name()} ({n + 1}/{len(layouts)})")
            QApplication.processEvents()
            try:
                motor = RedimensionadorLayout(self._opcoes(), rel)
                novo = motor.redimensiona(lay) if criar else None
                if pdf:
                    if novo is None:
                        rel.titulo(f"[{lay.name()}]")
                        motor._prepara(lay)
                    nome = motor.nome_destino(lay.name()) if novo is None else novo.name()
                    caminho = os.path.join(pasta, exporter.nome_arquivo(nome) + ".pdf")
                    if modo == "layout" and novo is not None:
                        exporter.exporta_layout(novo, pasta, pdf=True, dpi=self.sp_dpi_r.value(),
                                                aviso=rel.aviso)
                    else:
                        motor.pdf_ampliado(lay, caminho, preparar=False,
                                           dpi=max(72, self.sp_dpi_r.value() * motor.fator))
                    rel.info(f"PDF: {caminho}")
                ok += 1
            except Exception as e:
                rel.erro(f"{lay.name()}: {e}")
            prog.setValue(n + 1)
        prog.close()
        self.atualiza_listas()
        self._escreve("titulo", f"Concluído: {ok}/{len(layouts)} layout(s), {rel.avisos} aviso(s), "
                                f"{rel.erros} erro(s).")
        if criar and ok:
            self.iface.messageBar().pushSuccess(
                "Layout Scaler", f"{ok} layout(s) criado(s). Salve o projeto para mantê-los.")

    def executa_plotar(self):
        ger = QgsProject.instance().layoutManager()
        nomes = self.fila.nomes()
        layouts = [ger.layoutByName(n) for n in nomes if ger.layoutByName(n) is not None]
        if not layouts:
            QMessageBox.information(self, "Layout Scaler", "A fila de plotagem está vazia.")
            return
        pdf, png, unico = self.ck_pdf_p.isChecked(), self.ck_png_p.isChecked(), self.ck_unico.isChecked()
        if not (pdf or png or unico):
            QMessageBox.information(self, "Layout Scaler", "Escolha PDF e/ou PNG.")
            return
        pasta = self.pasta_p.filePath()
        if not pasta:
            QMessageBox.information(self, "Layout Scaler", "Escolha a pasta de saída.")
            return
        self._salva_config()
        dpi = None if self.ck_dpi_lay.isChecked() else self.sp_dpi_p.value()
        rel = Relatorio(self._escreve)
        rel.titulo(f"Plotagem de {len(layouts)} layout(s) → {pasta}")
        prog = self._progresso("Plotando…", len(layouts) + (1 if unico else 0))
        ok = 0
        for n, lay in enumerate(layouts):
            if prog.wasCanceled():
                rel.aviso("Cancelado pelo usuário.")
                break
            prog.setLabelText(f"{lay.name()} ({n + 1}/{len(layouts)})")
            QApplication.processEvents()
            try:
                arquivos = exporter.exporta_layout(lay, pasta, pdf=pdf and not unico, png=png, dpi=dpi,
                                                   recortar_png=self.ck_recorta.isChecked(),
                                                   aviso=rel.aviso)
                for a in arquivos:
                    rel.info(os.path.basename(a))
                ok += 1
            except Exception as e:
                rel.erro(f"{lay.name()}: {e}")
            prog.setValue(n + 1)
        if unico and not prog.wasCanceled():
            nome = self.ed_unico.text().strip() or "Mapas.pdf"
            if not nome.lower().endswith(".pdf"):
                nome += ".pdf"
            caminho = os.path.join(pasta, exporter.nome_arquivo(nome[:-4]) + ".pdf")
            try:
                pags = exporter.exporta_pdf_unico(layouts, caminho, dpi or 300, aviso=rel.aviso)
                rel.info(f"PDF único: {os.path.basename(caminho)} ({pags} página(s))")
                if any(l.atlas().enabled() for l in layouts):
                    rel.aviso("No PDF único, layouts com atlas entram só com a página atual.")
            except Exception as e:
                rel.erro(f"PDF único: {e}")
            prog.setValue(prog.maximum())
        prog.close()
        self._escreve("titulo", f"Concluído: {ok}/{len(layouts)} layout(s), {rel.erros} erro(s).")
        if self.ck_abrir.isChecked() and ok:
            QDesktopServices.openUrl(QUrl.fromLocalFile(pasta))

    def _marcados_t(self):
        ger = QgsProject.instance().layoutManager()
        out = []
        for i in range(self.lista_t.count()):
            it = self.lista_t.item(i)
            if it.checkState() == Qt.CheckState.Checked:
                lay = ger.layoutByName(it.data(Qt.ItemDataRole.UserRole))
                if lay is not None:
                    out.append(lay)
        return out

    def _invalida_busca(self, *a):
        if not hasattr(self, "tab_ocorr"):
            return
        self._ocorrencias = []
        self.tab_ocorr.setRowCount(0)
        self.bt_subst.setEnabled(False)
        self.bt_subst.setText("Substituir")
        self.lb_ocorr.setText("Digite o texto e clique em Localizar.")

    @staticmethod
    def _uma_linha(t):
        t = " ↵ ".join(l.strip() for l in t.splitlines() if l.strip())
        return t if len(t) <= 160 else t[:160] + "…"

    def executa_localizar(self):
        layouts = self._marcados_t()
        if not layouts:
            QMessageBox.information(self, "Layout Scaler", "Marque pelo menos um layout.")
            return
        try:
            oc = textos.localiza(layouts, self.ed_procura.text(), self.ed_novo.text(),
                                 self.cb_modo_t.currentData(), self.ck_maiusc.isChecked(),
                                 self.ck_palavra.isChecked())
        except ValueError as e:
            QMessageBox.information(self, "Layout Scaler", str(e))
            return
        self._invalida_busca()
        self._ocorrencias = oc
        self.tab_ocorr.setRowCount(len(oc))
        for r, o in enumerate(oc):
            a = QTableWidgetItem(f"{o.layout.name()} / {o.nome_item}")
            a.setToolTip(f"Layout: {o.layout.name()} — rótulo: {o.nome_item}")
            a.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            a.setCheckState(Qt.CheckState.Checked)
            self.tab_ocorr.setItem(r, 0, a)
            for c, t in ((1, o.atual), (2, o.novo)):
                it = QTableWidgetItem(self._uma_linha(t))
                it.setToolTip(t)
                it.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self.tab_ocorr.setItem(r, c, it)
        n_lay = len({o.layout.name() for o in oc})
        if oc:
            total = sum(o.achados for o in oc)
            self.lb_ocorr.setText(f"{total} ocorrência(s) em {len(oc)} rótulo(s) de {n_lay} "
                                  f"layout(s). Desmarque o que não deve mudar.")
            self.bt_subst.setEnabled(True)
            self.bt_subst.setText(f"Substituir em {len(oc)} rótulo(s)")
        else:
            self.lb_ocorr.setText("Nenhum rótulo contém esse texto nos layouts marcados.")

    def executa_substituir(self):
        escolhidas = [o for r, o in enumerate(self._ocorrencias)
                      if self.tab_ocorr.item(r, 0).checkState() == Qt.CheckState.Checked]
        if not escolhidas:
            QMessageBox.information(self, "Layout Scaler", "Nenhuma ocorrência marcada.")
            return
        rel = Relatorio(self._escreve)
        rel.titulo(f"Substituir \"{self.ed_procura.text()}\" por \"{self.ed_novo.text()}\"")
        feitas = textos.aplica(escolhidas, rel.aviso)
        for o in feitas:
            rel.info(f"{o.layout.name()} / {o.nome_item}: {self._uma_linha(o.atual)} → "
                     f"{self._uma_linha(o.novo)}")
        self._escreve("titulo", f"Concluído: {len(feitas)} rótulo(s) alterado(s). "
                                f"Salve o projeto para manter; Ctrl+Z desfaz no editor de layout.")
        self.iface.messageBar().pushSuccess("Layout Scaler", f"{len(feitas)} rótulo(s) alterado(s).")
        self._invalida_busca()

    # ------------------------------------------------------------ config
    def _carrega_config(self):
        s = self.s
        self.cb_papel.setCurrentText(s.value(CHAVE + "papel", "A0"))
        self._papel_mudou(self.cb_papel.currentText())
        if self.cb_papel.currentText() == PERSONALIZADO:
            self.sp_larg.setValue(float(s.value(CHAVE + "larg", 900)))
            self.sp_alt.setValue(float(s.value(CHAVE + "alt", 600)))
        self.cb_arred.setCurrentIndex(max(0, self.cb_arred.findData(s.value(CHAVE + "arred", ARREDONDAR_PROXIMO))))
        self.sp_alg.setValue(int(s.value(CHAVE + "alg", 2)))
        self.cb_modo.setCurrentIndex(max(0, self.cb_modo.findData(s.value(CHAVE + "modo", "layout"))))
        self.sp_dpi_r.setValue(int(s.value(CHAVE + "dpi_r", 300)))
        self.pasta_r.setFilePath(s.value(CHAVE + "pasta_r", ""))
        self.pasta_p.setFilePath(s.value(CHAVE + "pasta_p", ""))
        self.ck_png_p.setChecked(s.value(CHAVE + "png", False, type=bool))
        self.ck_pdf_p.setChecked(s.value(CHAVE + "pdf", True, type=bool))

    def _salva_config(self):
        s = self.s
        s.setValue(CHAVE + "papel", self.cb_papel.currentText())
        s.setValue(CHAVE + "larg", self.sp_larg.value())
        s.setValue(CHAVE + "alt", self.sp_alt.value())
        s.setValue(CHAVE + "arred", self.cb_arred.currentData())
        s.setValue(CHAVE + "alg", self.sp_alg.value())
        s.setValue(CHAVE + "modo", self.cb_modo.currentData())
        s.setValue(CHAVE + "dpi_r", self.sp_dpi_r.value())
        s.setValue(CHAVE + "pasta_r", self.pasta_r.filePath())
        s.setValue(CHAVE + "pasta_p", self.pasta_p.filePath())
        s.setValue(CHAVE + "png", self.ck_png_p.isChecked())
        s.setValue(CHAVE + "pdf", self.ck_pdf_p.isChecked())
