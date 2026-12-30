"""Autoria, versão e manual. Tudo vem do metadata.txt, para não haver duas versões da mesma informação."""
import configparser
import os
from html import escape

from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QIcon
from qgis.PyQt.QtWidgets import QMessageBox

PASTA = os.path.dirname(__file__)
FERRAMENTA = "Claude Code, da Anthropic"


def dados():
    c = configparser.ConfigParser(interpolation=None)
    c.read(os.path.join(PASTA, "metadata.txt"), encoding="utf-8")
    return c["general"]


def autoria():
    return f"Extensão criada por {dados()['author']}, com o {FERRAMENTA}."


def abrir_manual():
    QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.join(PASTA, "manual.pdf")))


def mostrar(pai=None):
    d = {k: escape(v) for k, v in dados().items()}
    m = QMessageBox(pai)
    m.setWindowTitle("Sobre o Atlas Municipal")
    m.setIconPixmap(QIcon(os.path.join(PASTA, "icone.svg")).pixmap(64, 64))
    m.setTextFormat(Qt.TextFormat.RichText)
    m.setText(f"<h3>Atlas Municipal {d['version']}</h3><p>Criada por <b>{d['author']}</b>,<br>com o {FERRAMENTA}.</p>")
    m.setInformativeText(
        "<p>Extensão gratuita, de código aberto (GPL, versão 2 ou posterior). Os atlas gerados usam a licença "
        "CC BY-NC-SA 4.0: uso livre com crédito, sem venda.</p>"
        "<p>Projeto independente, sem vínculo com a Anthropic, o IBGE ou as outras fontes de dados. "
        "Confira os textos e os mapas antes de publicar.</p>"
        f"<p><a href=\"{d['homepage']}\">Página da extensão</a></p>")
    m.exec()
