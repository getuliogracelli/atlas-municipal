"""Uma folha A4: posiciona textos, figuras e os elementos cartográficos obrigatórios."""
import math
import os
import textwrap

from qgis.core import (QgsCoordinateReferenceSystem, QgsLayoutItemLabel, QgsLayoutItemLegend,
                       QgsLayoutItemMap, QgsLayoutItemMapGrid, QgsLayoutItemPage, QgsLayoutItemPicture,
                       QgsLayoutItemScaleBar, QgsLayoutItemShape, QgsLayoutPoint, QgsLayoutSize,
                       QgsLegendRenderer, QgsLegendStyle, QgsLineSymbol, QgsMapLayerLegendUtils,
                       QgsMapLayerType, QgsRectangle, QgsRenderContext, QgsSimpleLegendNode, QgsUnitTypes)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor

from ..nucleo.geo import QUADRO, escala_para, janela_mapa
from .estilo import CINZA, DESTAQUE, TINTA, area, formato, linha

A4 = (210.0, 297.0)
MM = QgsUnitTypes.LayoutUnit.LayoutMillimeters
ESQ, CENTRO, DIR, JUST = (Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignHCenter,
                          Qt.AlignmentFlag.AlignRight, Qt.AlignmentFlag.AlignJustify)
_GRADES = [d / 3600 for d in (10, 15, 30, 60, 120, 300, 600, 900, 1200, 1800, 3600, 7200, 18000, 36000, 72000)]


def intervalo_grade(graus):
    """Intervalo usual que põe de 3 a 7 linhas no quadro."""
    return next((g for g in _GRADES if graus / g <= 7), _GRADES[-1])


def tamanho_barra(escala, maximo=50):
    """Unidade e tamanho redondo de cada um dos 4 trechos da barra de escala."""
    metros = escala * maximo / 1000 / 4
    e = 10 ** math.floor(math.log10(metros))
    passo = next(p for p in (5, 2.5, 2, 1) if p * e <= metros) * e
    return ("km", passo / 1000) if passo >= 250 else ("m", passo)


class Folha:
    """Desenha na página `n` (de 0) do layout. Coordenadas em mm a partir do canto do A4 cortado."""

    def __init__(self, layout, n=0, sangria=0.0, cor=None):
        self.layout, self.n, self.sangria = layout, n, sangria
        col = layout.pageCollection()
        while col.pageCount() <= n:
            col.addPage(QgsLayoutItemPage(layout))
        pagina = col.page(n)
        pagina.setPageSize(QgsLayoutSize(A4[0] + 2 * sangria, A4[1] + 2 * sangria, MM))
        self.impar = n % 2 == 0
        self.x0 = 20.0 if self.impar else 10.0  # margem interna maior, para a encadernação
        self.larg = 180.0
        if cor:
            self.retangulo(-sangria, -sangria, A4[0] + 2 * sangria, A4[1] + 2 * sangria, cor)

    def por(self, item, x, y, w, h):
        self.layout.addLayoutItem(item)
        item.attemptResize(QgsLayoutSize(w, h, MM))
        item.attemptMove(QgsLayoutPoint(x + self.sangria, y + self.sangria, MM), True, False, self.n)
        return item

    def texto(self, t, x, y, w, h, tamanho=9, alinhar=ESQ, meio=False, **fmt):
        i = QgsLayoutItemLabel(self.layout)
        i.setMode(QgsLayoutItemLabel.Mode.ModeFont)
        i.setText(t.replace("[%", "[ %"))  # texto alheio não vira expressão
        i.setTextFormat(formato(tamanho, **fmt))
        i.setMarginX(0)
        i.setMarginY(0)
        i.setHAlign(alinhar)
        i.setVAlign(Qt.AlignmentFlag.AlignVCenter if meio else Qt.AlignmentFlag.AlignTop)
        return self.por(i, x, y, w, h)

    def retangulo(self, x, y, w, h, cor, alfa=255, borda=None):
        i = QgsLayoutItemShape(self.layout)
        i.setShapeType(QgsLayoutItemShape.Shape.Rectangle)
        s = area(cor, borda or cor, 0.15, "solid" if borda else "no", alfa)
        i.setSymbol(s)
        return self.por(i, x, y, w, h)

    def figura(self, caminho, x, y, w, h, preencher=False):
        i = QgsLayoutItemPicture(self.layout)
        i.setPicturePath(caminho)
        i.setResizeMode(QgsLayoutItemPicture.ResizeMode.Clip if preencher
                        else QgsLayoutItemPicture.ResizeMode.Zoom)
        i.setPictureAnchor(QgsLayoutItemPicture.ReferencePoint.Middle)
        return self.por(i, x, y, w, h)

    def cabecalho(self, secao, titulo):
        self.texto(secao.upper(), self.x0, 11, self.larg, 4, 7.5, cor=DESTAQUE, negrito=True)
        self.texto(titulo, self.x0, 14.5, self.larg, 9, 17, serifa=True, negrito=True)
        self.retangulo(self.x0, 24.3, self.larg, 0.35, TINTA)

    def rodape(self, texto, numero=None):
        self.retangulo(self.x0, 284, self.larg, 0.15, "#b9c0c5")
        lado = DIR if self.impar else ESQ
        if numero:
            self.texto(str(numero), self.x0, 285.5, self.larg, 5, 9, lado, negrito=True)
        self.texto(texto, self.x0, 285.8, self.larg, 4, 6.5, ESQ if self.impar else DIR, cor=CINZA)

    # --- mapa ---------------------------------------------------------------

    def mapa(self, id_, camadas, crs, janela, x, y, w, h, grade=True, moldura=True):
        m = QgsLayoutItemMap(self.layout)
        m.setId(id_)
        self.por(m, x, y, w, h)
        m.setCrs(crs)
        m.setExtent(QgsRectangle(*janela))
        m.setLayers(camadas)
        m.setKeepLayerSet(True)
        m.setBackgroundColor(QColor("#ffffff"))
        m.setFrameEnabled(moldura)
        if grade:
            self._grade(m, janela, crs)
        return m

    def _grade(self, m, janela, crs):
        from qgis.core import QgsCoordinateTransform, QgsProject
        geo = QgsCoordinateReferenceSystem.fromEpsgId(4674)
        r = QgsCoordinateTransform(crs, geo, QgsProject.instance()).transformBoundingBox(QgsRectangle(*janela))
        passo = intervalo_grade(max(r.width(), r.height()))
        g = QgsLayoutItemMapGrid("Coordenadas geográficas", m)
        m.grids().addGrid(g)
        g.setCrs(geo)
        g.setIntervalX(passo)
        g.setIntervalY(passo)
        g.setStyle(QgsLayoutItemMapGrid.GridStyle.Solid)
        g.setLineSymbol(QgsLineSymbol.createSimple({"color": "70,80,88,110", "width": "0.08"}))
        g.setFrameStyle(QgsLayoutItemMapGrid.FrameStyle.ExteriorTicks)
        g.setFrameWidth(1.0)
        g.setAnnotationEnabled(True)
        g.setAnnotationFormat(QgsLayoutItemMapGrid.AnnotationFormat.DegreeMinuteSecond if passo < 1 / 60
                              else QgsLayoutItemMapGrid.AnnotationFormat.DegreeMinute)
        g.setAnnotationPrecision(0)
        g.setAnnotationTextFormat(formato(6, cor="#4a545c"))
        g.setAnnotationFrameDistance(0.5)
        for lado in ("Left", "Right", "Top", "Bottom"):
            g.setAnnotationDisplay(QgsLayoutItemMapGrid.DisplayMode.LatitudeOnly if lado in ("Left", "Right")
                                   else QgsLayoutItemMapGrid.DisplayMode.LongitudeOnly,
                                   getattr(QgsLayoutItemMapGrid.BorderSide, lado))
        for lado in ("Left", "Right"):
            g.setAnnotationDirection(QgsLayoutItemMapGrid.AnnotationDirection.Vertical
                                     if lado == "Left" else
                                     QgsLayoutItemMapGrid.AnnotationDirection.VerticalDescending,
                                     getattr(QgsLayoutItemMapGrid.BorderSide, lado))

    def norte(self, mapa, x, y, w=9, h=13):
        i = self.figura(os.path.join(os.path.dirname(__file__), "norte.svg"), x, y, w, h)
        i.setLinkedMap(mapa)
        i.setNorthMode(QgsLayoutItemPicture.NorthMode.TrueNorth)
        i.setId("Norte")
        return i

    def barra(self, mapa, escala, x, y):
        unidade, passo = tamanho_barra(escala)
        b = QgsLayoutItemScaleBar(self.layout)
        b.setId("Escala gráfica")
        self.layout.addLayoutItem(b)
        b.setStyle("Single Box")
        b.setLinkedMap(mapa)
        b.setUnits(QgsUnitTypes.DistanceUnit.DistanceKilometers if unidade == "km"
                   else QgsUnitTypes.DistanceUnit.DistanceMeters)
        b.setUnitLabel(unidade)
        b.setMapUnitsPerScaleBarUnit(1)
        b.setNumberOfSegmentsLeft(0)
        b.setNumberOfSegments(4)
        b.setUnitsPerSegment(passo)
        b.setHeight(1.8)
        b.setTextFormat(formato(6.5))
        b.setFillSymbol(area(TINTA, estilo="no"))
        b.setLineSymbol(linha(TINTA, 0.15))
        b.setBoxContentSpace(0)
        b.update()
        b.attemptMove(QgsLayoutPoint(x + self.sangria, y + self.sangria, MM), True, False, self.n)
        return b

    def legenda(self, camadas, x, y, w, h):
        """Legenda só das camadas pedidas; reduz a letra e usa colunas até caber em w × h."""
        leg = QgsLayoutItemLegend(self.layout)
        leg.setId("Legenda")
        self.layout.addLayoutItem(leg)
        leg.setAutoUpdateModel(False)
        raiz = leg.model().rootGroup()
        raiz.clear()
        for c in camadas:
            no = raiz.addLayer(c)
            if c.type() == QgsMapLayerType.RasterLayer:  # tira o item com o nome da banda
                nos = leg.model().layerOriginalLegendNodes(no)
                QgsMapLayerLegendUtils.setLegendNodeOrder(
                    no, [i for i, n in enumerate(nos) if not isinstance(n, QgsSimpleLegendNode)])
                leg.model().refreshLayerLegend(no)
        leg.setTitle("Legenda")
        leg.setWrapString("|")
        leg.setBoxSpace(0)
        leg.setColumnSpace(3)
        modelo = leg.model()
        nomes = {no: [n.data(Qt.ItemDataRole.DisplayRole) for n in modelo.layerLegendNodes(no)]
                 for no in raiz.findLayers()}
        for tam in (8, 7.5, 7, 6.5, 6, 5.5, 5):
            for colunas, dividir in ((1, False), (2, False), (2, True), (3, False), (3, True)):
                largura = int((w / colunas - 9) / (tam * 0.205))
                for no, originais in nomes.items():
                    self._quebrar(no, modelo, originais, largura)
                leg.setColumnCount(colunas)
                leg.setSplitLayer(dividir)
                self._estilo_legenda(leg, tam)
                s = QgsLegendRenderer(modelo, leg.legendSettings()).minimumSize(QgsRenderContext())
                if s.width() <= w and s.height() <= h:
                    break
            else:
                continue
            break
        leg.setResizeToContents(True)
        leg.attemptMove(QgsLayoutPoint(x + self.sangria, y + self.sangria, MM), True, False, self.n)
        leg.adjustBoxSize()
        return leg

    @staticmethod
    def _quebrar(no, modelo, nomes, largura):
        """Quebra sempre a partir do nome original: quebrar o já quebrado só o estreitaria."""
        # o rótulo é gravado pela posição de antes de tirar ou reordenar itens
        posicoes = QgsMapLayerLegendUtils.legendNodeOrder(no) or range(len(nomes))
        for i, t in zip(posicoes, nomes):
            if isinstance(t, str) and t:
                QgsMapLayerLegendUtils.setLegendNodeUserLabel(no, i, "|".join(textwrap.wrap(t, largura)))
        modelo.refreshLayerLegend(no)

    @staticmethod
    def _estilo_legenda(leg, tam):
        for parte, extra, espaco in ((QgsLegendStyle.Style.Title, 1.5, 1.5), (QgsLegendStyle.Style.Subgroup, 0.5, 1.8),
                                     (QgsLegendStyle.Style.SymbolLabel, 0, 0.7)):
            s = leg.style(parte)
            s.setTextFormat(formato(tam + extra, negrito=parte != QgsLegendStyle.Style.SymbolLabel))
            s.setMargin(QgsLegendStyle.Side.Top, espaco if parte != QgsLegendStyle.Style.Title else 0)
            leg.setStyle(parte, s)
        r = leg.style(QgsLegendStyle.Style.Symbol)
        r.setMargin(QgsLegendStyle.Side.Top, 1.3)
        leg.setStyle(QgsLegendStyle.Style.Symbol, r)
        leg.setSymbolWidth(tam * 0.7)
        leg.setSymbolHeight(tam * 0.36)


def enquadrar(ret, crs, quadro=QUADRO):
    """(escala usual, janela) que mostra o retângulo inteiro, em um sistema métrico."""
    escala = escala_para(ret.width(), ret.height(), quadro)
    c = ret.center()
    return escala, janela_mapa(c.x(), c.y(), escala, quadro)


