# -*- coding: utf-8 -*-
import os
from contextlib import suppress

from qgis.core import QgsApplication
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

MENU = "&Layout Scaler"
ICONE = os.path.join(os.path.dirname(__file__), "icon.png")


class LayoutScalerPlugin:

    def __init__(self, iface):
        self.iface = iface
        self.dlg = None
        self.acao = None
        self.provedor = None
        self._acoes_designer = {}

    # ---------------------------------------------------------------- ciclo
    def initProcessing(self):
        from .processamento.algoritmos import Provedor
        self.provedor = Provedor()
        QgsApplication.processingRegistry().addProvider(self.provedor)

    def initGui(self):
        self.initProcessing()
        self.acao = QAction(QIcon(ICONE), "Redimensionar e plotar layouts…", self.iface.mainWindow())
        self.acao.triggered.connect(self.abre)
        self.iface.addToolBarIcon(self.acao)
        self.iface.addPluginToMenu(MENU, self.acao)
        self.iface.layoutDesignerOpened.connect(self._designer_aberto)
        self.iface.layoutDesignerWillBeClosed.connect(self._designer_fechando)
        for d in self.iface.openLayoutDesigners():
            self._designer_aberto(d)

    def unload(self):
        with suppress(Exception):  # sinais podem já estar desconectados
            self.iface.layoutDesignerOpened.disconnect(self._designer_aberto)
            self.iface.layoutDesignerWillBeClosed.disconnect(self._designer_fechando)
        for d, a in list(self._acoes_designer.items()):
            with suppress(Exception):  # o designer pode já ter sido fechado
                d.layoutMenu().removeAction(a)
        self._acoes_designer.clear()
        self.iface.removePluginMenu(MENU, self.acao)
        self.iface.removeToolBarIcon(self.acao)
        if self.provedor is not None:
            QgsApplication.processingRegistry().removeProvider(self.provedor)
        if self.dlg is not None:
            self.dlg.close()
            self.dlg.deleteLater()
            self.dlg = None

    # ---------------------------------------------------------------- janela
    def _janela(self):
        if self.dlg is None:
            from .gui.dialog import LayoutScalerDialog
            self.dlg = LayoutScalerDialog(self.iface)
        return self.dlg

    def abre(self, layout_nome=None):
        dlg = self._janela()
        if isinstance(layout_nome, str):
            dlg.seleciona_layout(layout_nome)
        else:
            dlg.atualiza_listas()
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    # ---------------------------------------------------------------- designer
    def _designer_aberto(self, designer):
        try:
            menu = designer.layoutMenu()
        except Exception:
            return
        a = QAction(QIcon(ICONE), "Redimensionar este layout (Layout Scaler)…", menu)
        a.triggered.connect(lambda: self.abre(designer.masterLayout().name()))
        menu.addSeparator()
        menu.addAction(a)
        self._acoes_designer[designer] = a

    def _designer_fechando(self, designer):
        self._acoes_designer.pop(designer, None)
