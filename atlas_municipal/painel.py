"""Painel: escolha do município e os três passos (mapas, revisão, livro)."""
import datetime as dt
import os
import traceback

from qgis.core import (Qgis, QgsApplication, QgsCoordinateReferenceSystem, QgsMessageLog, QgsProject,
                       QgsRectangle)
from qgis.gui import QgsCollapsibleGroupBox, QgsDockWidget, QgsFileWidget
from qgis.PyQt.QtCore import QSettings, QStandardPaths, Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (QApplication, QComboBox, QCompleter, QFormLayout, QHBoxLayout, QLabel,
                                 QMessageBox, QPlainTextEdit, QProgressBar, QProgressDialog, QPushButton,
                                 QVBoxLayout, QWidget)

from . import sobre
from .livro import estilo, livro, mapas
from .nucleo import ErroAtlas, ibge
from .nucleo.atlas import Atlas, nome_arquivo
from .nucleo.coleta import Coleta
from .nucleo.rede import Rede
from .tarefa import LOG, iniciar

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
PASTA = "atlas_municipal/pasta"


def pasta_cache():
    return os.path.join(QgsApplication.qgisSettingsDirPath(), "cache", "atlas_municipal")


def lista_pesquisavel():
    c = QComboBox()
    c.setEditable(True)
    c.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    c.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
    c.completer().setFilterMode(Qt.MatchFlag.MatchContains)
    return c


class Painel(QgsDockWidget):
    def __init__(self, iface):
        super().__init__("Atlas Municipal", iface.mainWindow())
        self.setObjectName("AtlasMunicipal")
        self.iface = iface
        self.tarefa = self.lista_tarefa = self.atlas = None
        self._montar()
        self._carregar_estados()

    # --- tela ---------------------------------------------------------------

    def _montar(self):
        corpo = QWidget()
        v = QVBoxLayout(corpo)
        f = QFormLayout()
        self.estado, self.municipio = lista_pesquisavel(), lista_pesquisavel()
        self.pasta = QgsFileWidget()
        self.pasta.setStorageMode(QgsFileWidget.StorageMode.GetDirectory)
        padrao = os.path.join(QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation), "Atlas Municipal")
        self.pasta.setFilePath(QSettings().value(PASTA, padrao) or padrao)
        f.addRow("Estado", self.estado)
        f.addRow("Município", self.municipio)
        f.addRow("Pasta", self.pasta)
        v.addLayout(f)

        op = QgsCollapsibleGroupBox("Opções")
        fo = QFormLayout(op)
        self.mes, self.imagem = QComboBox(), QComboBox()
        self.mes.addItem("Mês com menos nuvens no último ano", None)
        a, m = dt.date.today().year, dt.date.today().month
        for _ in range(36):
            m -= 1
            if m == 0:
                a, m = a - 1, 12
            self.mes.addItem(f"{MESES[m - 1]} de {a}", f"{a}-{m:02d}")
        self.mes.setToolTip("Imagem do município: Sentinel-2, mediana das cenas do mês, sem nuvens.")
        self.imagem.addItem("Esri, mais nítida (direitos reservados)", "esri")
        self.imagem.addItem("Sentinel-2, 10 m (licença aberta)", "sentinel2")
        self.imagem.setToolTip("A Esri permite o mapa impresso ou em PDF para uso pessoal, interno, acadêmico ou de "
                               "governo, com o crédito que já sai no mapa. Para outros usos, peça permissão a ela "
                               "ou escolha o Sentinel-2.")
        self.mapbiomas = QgsFileWidget()
        self.mapbiomas.setFilter("GeoTIFF (*.tif *.tiff)")
        self.mapbiomas.setToolTip("Opcional. Mapa de cobertura do MapBiomas (códigos da coleção) que cubra o "
                                  "município. Sem ele, usa o ESA WorldCover de 10 m.")
        fo.addRow("Imagem do município", self.mes)
        fo.addRow("Imagem da sede", self.imagem)
        fo.addRow("Arquivo do MapBiomas", self.mapbiomas)
        op.setCollapsed(True)
        v.addWidget(op)

        self.b_mapas = QPushButton("1. Gerar mapas")
        self.b_revisar = QPushButton("2. Revisar textos e fotos")
        self.b_livro = QPushButton("3. Gerar livro")
        self.b_pasta = QPushButton("Abrir pasta")
        self.b_cancelar = QPushButton("Cancelar")
        for b, acao in ((self.b_mapas, self.gerar_mapas), (self.b_revisar, self.revisar),
                        (self.b_livro, self.gerar_livro)):
            b.clicked.connect(lambda _=False, acao=acao: acao())
            v.addWidget(b)
        self.barra = QProgressBar()
        self.barra.setRange(0, 0)
        self.andamento = QLabel()
        self.andamento.setTextFormat(Qt.TextFormat.PlainText)
        self.andamento.setWordWrap(True)
        v.addWidget(self.andamento)
        v.addWidget(self.barra)
        h = QHBoxLayout()
        h.addWidget(self.b_pasta)
        h.addWidget(self.b_cancelar)
        v.addLayout(h)
        self.relatorio = QPlainTextEdit()
        self.relatorio.setReadOnly(True)
        v.addWidget(self.relatorio, 1)
        h = QHBoxLayout()
        self.b_manual, self.b_sobre = QPushButton("Manual"), QPushButton("Sobre")
        h.addWidget(self.b_manual)
        h.addWidget(self.b_sobre)
        v.addLayout(h)
        self.b_manual.clicked.connect(lambda _=False: sobre.abrir_manual())
        self.b_sobre.clicked.connect(lambda _=False: sobre.mostrar(self))
        self.setWidget(corpo)
        self.b_pasta.clicked.connect(self.abrir_pasta)
        self.b_cancelar.clicked.connect(self.cancelar)
        self.estado.currentIndexChanged.connect(self._carregar_municipios)
        self.municipio.currentIndexChanged.connect(self._abrir_existente)
        self.pasta.fileChanged.connect(self._abrir_existente)
        self._atualizar()

    def _atualizar(self):
        livre = self.tarefa is None
        for w in (self.estado, self.municipio, self.pasta, self.mes, self.imagem, self.mapbiomas):
            w.setEnabled(livre)
        self.b_mapas.setEnabled(livre and self._codigo() is not None)
        self.b_revisar.setEnabled(livre and self.atlas is not None)
        self.b_livro.setEnabled(livre and self.atlas is not None)
        self.b_pasta.setEnabled(self.atlas is not None)
        self.barra.setVisible(not livre)
        self.b_cancelar.setVisible(not livre)

    def _codigo(self):
        """Município da lista; texto digitado que não está nela não vale."""
        i = self.municipio.currentIndex()
        return self.municipio.itemData(i) if i >= 0 and \
            self.municipio.itemText(i) == self.municipio.currentText() else None

    def avisar(self, texto):
        self.andamento.setText(texto)

    def erro(self, texto):
        self.avisar("")
        self.relatorio.setPlainText(texto)
        self.iface.messageBar().pushMessage("Atlas Municipal", texto, Qgis.MessageLevel.Critical, 10)

    # --- listas -------------------------------------------------------------

    def _carregar_estados(self):
        self.avisar("Carregando a lista de estados...")
        self.lista_tarefa = iniciar(
            "Atlas: estados", lambda t: ibge.estados(Rede(pasta_cache(), t.isCanceled)), self._por_estados)

    def _por_estados(self, t):
        self.lista_tarefa = None
        if t.erro:
            return self.erro(t.erro + " A lista de estados precisa de internet: feche e abra o painel.")
        self.avisar("")
        self.estado.blockSignals(True)
        for u, s, n in sorted(t.resultado or [], key=lambda e: e[2]):
            self.estado.addItem(n, (u, s, n))
        self.estado.setCurrentIndex(-1)
        self.estado.blockSignals(False)

    def _carregar_municipios(self, *_):
        self.municipio.clear()
        e = self.estado.currentData()
        if e:
            self.lista_tarefa = iniciar(
                "Atlas: municípios", lambda t: (e, ibge.municipios(Rede(pasta_cache(), t.isCanceled), e[0])),
                self._por_municipios)

    def _por_municipios(self, t):
        if t.erro:
            return self.erro(t.erro)
        if not t.resultado or t.resultado[0] != self.estado.currentData():
            return  # a pessoa já trocou de estado
        self.municipio.blockSignals(True)
        self.municipio.clear()
        for cod, nome in t.resultado[1]:
            self.municipio.addItem(nome, cod)
        self.municipio.setCurrentIndex(-1)
        self.municipio.blockSignals(False)
        self._abrir_existente()

    def pasta_atlas(self):
        e = self.estado.currentData()
        return os.path.join(self.pasta.filePath(), f"{nome_arquivo(self.municipio.currentText())}_{e[1]}")

    def _abrir_existente(self, *_):
        """Se este município já foi feito nesta pasta, retoma de onde parou."""
        self.atlas = None
        if self._codigo():
            a = Atlas.abrir(self.pasta_atlas())
            if a and a["municipio"]["codigo"] == self._codigo():
                self.atlas = a
                self.relatorio.setPlainText(self.resumo())
        self._atualizar()

    # --- 1. mapas -----------------------------------------------------------

    def gerar_mapas(self):
        cod, e, pasta = self._codigo(), self.estado.currentData(), self.pasta.filePath().strip()
        if not cod or not e:
            return self.erro("Escolha o estado e o município na lista.")
        mb = self.mapbiomas.filePath().strip()
        if mb and not os.path.isfile(mb):
            return self.erro("O arquivo do MapBiomas não foi encontrado.")
        try:
            os.makedirs(pasta, exist_ok=True)
        except OSError:
            return self.erro("Não foi possível usar a pasta escolhida. Escolha outra.")
        QSettings().setValue(PASTA, pasta)
        estilo.descarregar(QgsProject.instance())  # solta os arquivos que serão regravados
        mes, imagem = self.mes.currentData(), self.imagem.currentData()
        self.relatorio.setPlainText("")
        self.tarefa = iniciar(
            "Atlas Municipal: dados", lambda t: Coleta(
                Rede(pasta_cache(), t.isCanceled), pasta, e, cod, mes, imagem, mb or None,
                t.mensagem.emit).executar(), self._coletou, self.avisar)
        self._atualizar()

    def _coletou(self, t):
        self.tarefa = None
        if t.resultado is None:
            self.erro(t.erro) if t.erro else self.avisar("Cancelado.")
            self._abrir_existente()
            return
        self.atlas = t.resultado
        self._na_tela("Gerando os mapas", self._desenhar_mapas)
        self._atualizar()

    def _desenhar_mapas(self, avisar, cancelado):
        p = QgsProject.instance()
        novo = not p.fileName() and not p.mapLayers()
        f = self.atlas["folha"]
        camadas = estilo.carregar(p, self.atlas)
        feitos = mapas.gerar_mapas(p, self.atlas, camadas, avisar, cancelado)
        if novo:  # depois das camadas: a primeira delas mudaria o sistema de coordenadas do projeto
            p.setCrs(QgsCoordinateReferenceSystem.fromEpsgId(f["epsg"]))
            c = self.iface.mapCanvas()
            c.setDestinationCrs(p.crs())
            c.setExtent(QgsRectangle(*f["janela"]))
            c.refresh()
            p.write(self.atlas.caminho("projeto.qgz"))
        self.relatorio.setPlainText(self.resumo())
        self.iface.messageBar().pushMessage(
            "Atlas Municipal", f"{len(feitos)} mapas prontos em PDF e PNG. Próximo passo: revisar os textos.",
            Qgis.MessageLevel.Success, 10)

    def _na_tela(self, titulo, funcao):
        """Etapas de layout só rodam na thread da tela: mostra progresso e aceita cancelar."""
        d = QProgressDialog(titulo + "...", "Cancelar", 0, 0, self.iface.mainWindow())
        d.setWindowTitle("Atlas Municipal")
        d.setWindowModality(Qt.WindowModality.WindowModal)
        d.setMinimumDuration(0)

        def avisar(texto, i=0, n=0):
            d.setMaximum(n)
            d.setLabelText(texto)
            d.setValue(i)
            QApplication.processEvents()
        avisar(titulo + "...")
        try:
            return funcao(avisar, d.wasCanceled)
        except ErroAtlas as e:
            self.erro(str(e))
        except Exception as e:  # noqa: BLE001 - mostra o erro em vez de derrubar o painel
            QgsMessageLog.logMessage(traceback.format_exc(), LOG, Qgis.MessageLevel.Critical)
            self.erro(f"Erro inesperado: {e}. Detalhes no painel de mensagens de log, aba {LOG}.")
        finally:
            d.close()
            d.deleteLater()
            self.avisar("")

    def resumo(self):
        a = self.atlas
        r = [f"Atlas de {a['municipio']['nome']} ({a['municipio']['uf']})", f"{len(a['mapas'])} mapas prontos."]
        if a["falhas"]:
            r += ["", "Não foi possível obter:", *(f"- {f['item']}: {f['motivo']}" for f in a["falhas"]),
                  "Clique de novo em Gerar mapas para tentar outra vez. O que já chegou fica guardado."]
        r += ["", "Validados: " + str(sum(t["validado"] for t in a["textos"].values()))
              + f" de {len(a['textos'])} textos. Fotos no livro: {sum(bool(f.get('usar')) for f in a['fotos'])}."]
        if a.d.get("livro"):
            r.append(f"Livro: {a['livro']['paginas']} páginas, em {a['livro']['pdf']}.")
        return "\n".join(r)

    # --- 2. revisão e 3. livro ----------------------------------------------

    def revisar(self):
        from .revisao import Revisao
        Revisao(self.atlas, pasta_cache(), self.iface.mainWindow()).exec()
        self.relatorio.setPlainText(self.resumo())

    def gerar_livro(self):
        fora = livro.fora_do_livro(self.atlas)
        if fora and QMessageBox.question(
                self, "Gerar livro", "Estas partes ainda não entram no livro:\n\n- " + "\n- ".join(fora)
                + "\n\nGerar assim mesmo?") != QMessageBox.StandardButton.Yes:
            return
        caminho = self._na_tela("Montando o livro", lambda avisar, cancelado: livro.gerar_livro(
            QgsProject.instance(), self.atlas, estilo.carregar(QgsProject.instance(), self.atlas),
            avisar, cancelado))
        if caminho:
            self.relatorio.setPlainText(self.resumo())
            QDesktopServices.openUrl(QUrl.fromLocalFile(caminho))

    # --- outros -------------------------------------------------------------

    def abrir_pasta(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.atlas.pasta))

    def cancelar(self):
        if self.tarefa:
            self.avisar("Cancelando...")
            self.tarefa.cancel()

    def encerrar(self):
        for t in (self.tarefa, self.lista_tarefa):
            if t:
                try:
                    t.terminou.disconnect()
                    t.cancel()
                except (RuntimeError, TypeError):
                    pass
        self.tarefa = self.lista_tarefa = None
