import os

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

from .sobre import abrir_manual, mostrar


class AtlasMunicipal:
    MENU = "Atlas Municipal"

    def __init__(self, iface):
        self.iface = iface
        self.acao = self.painel = None
        self.menu = []

    def initGui(self):
        icone = QIcon(os.path.join(os.path.dirname(__file__), "icone.svg"))
        self.acao = QAction(icone, "Atlas Municipal", self.iface.mainWindow())
        self.acao.setCheckable(True)
        self.acao.triggered.connect(self.alternar)
        self.iface.addToolBarIcon(self.acao)
        self.menu = [self.acao]
        for titulo, abrir in (("Manual de uso", abrir_manual), ("Sobre", self.sobre)):
            a = QAction(titulo, self.iface.mainWindow())
            a.triggered.connect(lambda _=False, abrir=abrir: abrir())
            self.menu.append(a)
        for a in self.menu:
            self.iface.addPluginToMenu(self.MENU, a)

    def sobre(self):
        mostrar(self.iface.mainWindow())

    def alternar(self, visivel):
        if self.painel is None:
            from .painel import Painel
            self.painel = Painel(self.iface)
            self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.painel)
            self.painel.visibilityChanged.connect(self._sincronizar)
        self.painel.setVisible(visivel)
        if visivel:
            self.painel.raise_()

    def _sincronizar(self, _):
        self.acao.setChecked(not self.painel.isHidden())

    def unload(self):
        if self.painel:
            self.painel.encerrar()
            self.iface.removeDockWidget(self.painel)
            self.painel.deleteLater()
            self.painel = None
        self.iface.removeToolBarIcon(self.acao)
        for a in self.menu:
            self.iface.removePluginMenu(self.MENU, a)
            a.deleteLater()
        self.menu = []
