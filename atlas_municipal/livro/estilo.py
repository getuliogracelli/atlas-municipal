"""Camadas do atlas já com simbologia. Cada nome de APRESENTACOES é uma camada no projeto."""
import math
import os

from qgis.core import (QgsCategorizedSymbolRenderer, QgsCentroidFillSymbolLayer, QgsColorRampShader,
                       QgsContrastEnhancement, QgsCoordinateReferenceSystem, QgsFillSymbol,
                       QgsGraduatedSymbolRenderer, QgsInvertedPolygonRenderer, QgsLineSymbol,
                       QgsMapRendererParallelJob, QgsMapSettings, QgsMarkerSymbol, QgsMultiBandColorRenderer,
                       QgsPalettedRasterRenderer,
                       QgsPalLayerSettings, QgsRasterLayer, QgsRasterShader, QgsRectangle, QgsRendererCategory,
                       QgsRendererRange, QgsRuleBasedLabeling, QgsSingleBandGrayRenderer,
                       QgsSingleBandPseudoColorRenderer, QgsSingleSymbolRenderer, QgsTextBackgroundSettings,
                       QgsTextBufferSettings, QgsTextFormat, QgsUnitTypes, QgsVectorLayer,
                       QgsVectorLayerSimpleLabeling, QgsWkbTypes)
from qgis.PyQt.QtCore import QSize, QSizeF
from qgis.PyQt.QtGui import QColor, QFont, QFontDatabase

from ..nucleo.atlas import num
from ..nucleo.relevo import DECLIVIDADE
from ..nucleo.satelite import ESRI

AZUL, TINTA, CINZA, DESTAQUE = "#2b7bba", "#22303c", "#6b7680", "#b3372b"
HIPSOMETRICA = ["#4d9a5b", "#a5cd7a", "#f1eaa0", "#e2b96b", "#c0874a", "#93603a", "#e9e4e0"]
SEQUENCIAL = ["#fef0d9", "#fdd49e", "#fdbb84", "#fc8d59", "#d7301f"]


def familia(*opcoes):
    """Primeira fonte instalada entre as opções."""
    instaladas = set(QFontDatabase().families())
    return next((f for f in opcoes if f in instaladas), QFont().family())


def fonte(tamanho, negrito=False, italico=False, serifa=False):
    f = QFont(familia("Georgia", "DejaVu Serif") if serifa else
              familia("Segoe UI", "Open Sans", "DejaVu Sans", "Arial"))
    f.setPointSizeF(tamanho)
    f.setBold(negrito)
    f.setItalic(italico)
    return f


def formato(tamanho, cor=TINTA, negrito=False, italico=False, serifa=False, halo=0.0, entrelinha=0.0):
    t = QgsTextFormat()
    t.setFont(fonte(tamanho, negrito, italico, serifa))
    t.setSize(tamanho)
    t.setSizeUnit(QgsUnitTypes.RenderUnit.RenderPoints)
    t.setColor(QColor(cor))
    if entrelinha:
        t.setLineHeight(entrelinha)
        t.setLineHeightUnit(QgsUnitTypes.RenderUnit.RenderMillimeters)
    if halo:
        b = QgsTextBufferSettings()
        b.setEnabled(True)
        b.setSize(halo)
        b.setColor(QColor("white"))
        t.setBuffer(b)
    return t


def rotular(camada, expressao, tamanho, cor=TINTA, linha=False, regra=None, placa=False, **extra):
    s = QgsPalLayerSettings()
    s.fieldName, s.isExpression = expressao, True
    f = formato(tamanho, cor, halo=0 if placa else 0.7, **extra)
    if placa:
        b = QgsTextBackgroundSettings()
        b.setEnabled(True)
        b.setType(QgsTextBackgroundSettings.ShapeType.ShapeRectangle)
        b.setSizeType(QgsTextBackgroundSettings.SizeType.SizeBuffer)
        b.setSize(QSizeF(0.7, 0.3))
        b.setFillColor(QColor("white"))
        b.setStrokeColor(QColor(cor))
        b.setStrokeWidth(0.15)
        f.setBackground(b)
    s.setFormat(f)
    ponto = camada.geometryType() == QgsWkbTypes.GeometryType.PointGeometry
    if camada.geometryType() == QgsWkbTypes.GeometryType.PolygonGeometry:
        s.placement = QgsPalLayerSettings.Placement.Horizontal
    if ponto:
        s.placement, s.dist = QgsPalLayerSettings.Placement.OrderedPositionsAroundPoint, 0.8
        s.predefinedPositionOrder = [getattr(QgsPalLayerSettings.PredefinedPointPosition, p) for p in (
            "TopRight", "BottomRight", "MiddleRight", "TopLeft", "BottomLeft", "MiddleLeft")]
        s.offsetType = QgsPalLayerSettings.OffsetType.FromSymbolBounds
    if linha:
        s.placement = (QgsPalLayerSettings.Placement.Horizontal if placa
                       else QgsPalLayerSettings.Placement.Curved)
        linhas = s.lineSettings()
        linhas.setMergeLines(True)
        s.setLineSettings(linhas)
        s.maxCurvedCharAngleIn, s.maxCurvedCharAngleOut = 60, -60  # rios são sinuosos
        s.repeatDistance, s.repeatDistanceUnit = 70, QgsUnitTypes.RenderUnit.RenderMillimeters
    if regra:
        raiz = QgsRuleBasedLabeling.Rule(None)
        r = QgsRuleBasedLabeling.Rule(s)
        r.setFilterExpression(regra)
        raiz.appendChild(r)
        if ponto:  # os pontos sem nome também afastam os outros rótulos
            mudo = QgsPalLayerSettings(s)
            mudo.drawLabels = False
            r = QgsRuleBasedLabeling.Rule(mudo)
            r.setIsElse(True)
            raiz.appendChild(r)
        camada.setLabeling(QgsRuleBasedLabeling(raiz))
    else:
        camada.setLabeling(QgsVectorLayerSimpleLabeling(s))
    camada.setLabelsEnabled(True)


def area(cor, borda="#9aa3aa", largura=0.15, estilo="solid", alfa=255):
    c = QColor(cor)
    return QgsFillSymbol.createSimple({
        "color": f"{c.red()},{c.green()},{c.blue()},{alfa}", "outline_color": borda,
        "outline_width": str(largura), "outline_style": estilo})


def linha(cor, largura, tracejado=None):
    p = {"color": cor, "width": str(largura), "capstyle": "round", "joinstyle": "round"}
    if tracejado:
        p.update(use_custom_dash="1", customdash=tracejado, capstyle="flat")
    return QgsLineSymbol.createSimple(p)


def categorias(camada, campo, itens):
    """itens: [(valor, símbolo, legenda)]"""
    camada.setRenderer(QgsCategorizedSymbolRenderer(
        campo, [QgsRendererCategory(v, s, t) for v, s, t in itens]))


def existentes(camada, campo):
    return camada.uniqueValues(camada.fields().lookupField(campo))


def quebras(valores, n=5):
    """Limites de classe por quantis, arredondados a dois algarismos."""
    v = sorted(x for x in valores if x is not None)
    if not v:
        return []

    def redondo(x):
        if x <= 0:
            return 0
        e = 10 ** max(0, math.floor(math.log10(x)) - 1)
        return round(x / e) * e
    lim = sorted({redondo(v[min(len(v) - 1, len(v) * i // n)]) for i in range(1, n)} - {0})
    lim = [li for li in lim if li < 0.95 * v[-1]]
    return [0, *lim, math.ceil(v[-1])]


def graduar(camada, campo, titulo, borda=0.15):
    """Classes por quantis. borda=0 tira o contorno, que esconderia áreas muito pequenas."""
    camada.setName(titulo)
    i = camada.fields().lookupField(campo)
    q = quebras([f[i] for f in camada.getFeatures()])
    n = max(len(q) - 1, 1)
    faixas = [QgsRendererRange(a, b, area(SEQUENCIAL[round(k * 4 / max(n - 1, 1))], largura=borda, estilo="solid" if borda else "no"),
                               f"{num(a)} a {num(b)}") for k, (a, b) in enumerate(zip(q, q[1:]))]
    camada.setRenderer(QgsGraduatedSymbolRenderer(campo, faixas))


# --- vetores ---------------------------------------------------------------

def _estados(c, a):
    c.setName("Estados")
    categorias(c, "ALVO", [(1, area(DESTAQUE, "#ffffff", 0.2), a["municipio"]["estado"]),
                           (0, area("#e9e5da", "#8c959c", 0.2), "Demais estados")])
    rotular(c, '"UF"', 7)


def _marcador(c, a):
    c.setName(a["municipio"]["nome"])
    centro = QgsCentroidFillSymbolLayer()
    centro.setSubSymbol(QgsMarkerSymbol.createSimple({"name": "star", "color": "#ffd23f", "size": "4",
                                                      "outline_color": TINTA, "outline_width": "0.25"}))
    c.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol([centro])))


def _municipios_estado(c, a):
    c.setName("Municípios")
    categorias(c, "ALVO", [(1, area(DESTAQUE, DESTAQUE, 0.35), a["municipio"]["nome"]),
                           (0, area("#f4f1e8", "#b9c0c5", 0.08), f"Demais municípios de {a['municipio']['uf']}")])


def _estados_contorno(c, a):
    c.setName("Limite estadual")
    c.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"style": "no", "outline_color": "#4a545c", "outline_width": "0.35"})))


def _vizinhos(c, a):
    c.setName("Municípios")
    cor = QgsCategorizedSymbolRenderer('CASE WHEN "ALVO"=1 THEN 2 ELSE "VIZINHO" END', [
        QgsRendererCategory(2, area("#efc7b0", "#1a1a1a", 0.5), a["municipio"]["nome"]),
        QgsRendererCategory(1, area("#f6eccb", "#8c959c", 0.2), "Municípios vizinhos"),
        QgsRendererCategory(0, area("#f3f3f1", "#b9c0c5", 0.15), "Outros municípios")])
    c.setRenderer(cor)
    rotular(c, f"\"NOME\" || if(\"UF\"<>'{a['municipio']['uf']}', ' (' || \"UF\" || ')', '')", 7.5, regra='"ALVO"=0')


def _fundo(c, a):
    c.setName("Limite municipal")
    c.setRenderer(QgsSingleSymbolRenderer(area("#f7f6f2", "#a3abb1", 0.15)))


def _nomes(c, a):
    c.setName("Limite dos municípios vizinhos")
    c.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"style": "no", "outline_color": "#5c666e", "outline_width": "0.15", "outline_style": "dash"})))
    rotular(c, '"NOME"', 6.5, "#4a545c", regra='"ALVO"=0', italico=True)


def _contorno(c, a):
    c.setName(f"Limite de {a['municipio']['nome']}")
    c.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"style": "no", "outline_color": "#1a1a1a", "outline_width": "0.5"})))


def _contorno_imagem(c, a):
    """Cinza claro e largo por baixo, linha e dois pontos pretos por cima: aparece sobre mata, água e cidade."""
    c.setName(f"Limite de {a['municipio']['nome']}")
    c.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol([
        linha("#e6e6e6", 1.3).takeSymbolLayer(0),
        linha("#111111", 0.45, "4;1.1;0.7;1.1;0.7;1.1").takeSymbolLayer(0)])))


def _areas_urbanas(c, a):
    c.setName("Área urbanizada em 2022 (IBGE)")
    c.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"style": "no", "outline_color": "#ffe14d", "outline_width": "0.25"})))


def _veu(c, a):
    c.setName("Fora do município")
    c.setRenderer(QgsInvertedPolygonRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "255,255,255,150", "outline_style": "no"}))))


def _densidade(c, a):
    graduar(c, "DENS", "Densidade demográfica (hab./km²)")
    rotular(c, '"NOME" || \'\\n\' || format_number("POP", 0, \'pt\') || \' hab.\'', 6.5)


def _setores(c, a):
    graduar(c, "DENS", "Densidade por setor censitário (hab./km²)", 0)


def _rios(c, a):
    c.setName("Cursos d'água")
    itens = [(1, linha(AZUL, 0.45), "Rio"), (0, linha(AZUL, 0.18), "Ribeirão, córrego ou sem nome")]
    ha = existentes(c, "PRINCIPAL")
    categorias(c, "PRINCIPAL", [i for i in itens if i[0] in ha])
    rotular(c, '"NOME"', 6.5, "#1b5e93", linha=True, italico=True, regra='"NOME" <> \'\'')


def _rios_fundo(c, a):
    c.setName("Cursos d'água")
    c.setRenderer(QgsSingleSymbolRenderer(linha("#8fbcdc", 0.12)))


def _massas(c, a):
    c.setName("Lagos, represas e rios largos")
    c.setRenderer(QgsSingleSymbolRenderer(area("#a9d0ea", AZUL, 0.12)))


_VIAS = [("Federal", "#b3372b", 0.75), ("Estadual", "#d9822b", 0.55), ("Municipal", "#8a6d3b", 0.3),
         ("Outra", "#8c959c", 0.25)]


def _rodovias(c, a):
    c.setName("Rodovias")
    ha = existentes(c, "TIPO")
    itens = []
    for nome, cor, larg in _VIAS:
        for piso, tr in (("pavimentada", None), ("sem pavimento ou sem informação", "1.6;1")):
            v = f"{nome}, {piso}"
            if v in ha:
                itens.append((v, linha(cor, larg, tr), v))
    categorias(c, "TIPO", itens)
    rotular(c, '"SIGLA"', 6, TINTA, linha=True, placa=True, regra='"SIGLA" <> \'\'', negrito=True)


def _ferrovias(c, a):
    c.setName("Ferrovia")
    s = linha("#1a1a1a", 0.7)
    s.appendSymbolLayer(linha("#ffffff", 0.4, "1.5;1.5").takeSymbolLayer(0))
    c.setRenderer(QgsSingleSymbolRenderer(s))


def _localidades(c, a):
    c.setName("Localidades")
    ha = existentes(c, "TIPO")
    itens = [("Cidade", QgsMarkerSymbol.createSimple({"name": "circle", "color": "white", "size": "2.2",
              "outline_color": "#1a1a1a", "outline_width": "0.4"}), "Cidade (sede municipal)"),
             ("Vila", QgsMarkerSymbol.createSimple({"name": "circle", "color": "#1a1a1a", "size": "1.1"}),
              "Vila (sede de distrito)")]
    categorias(c, "TIPO", [i for i in itens if i[0] in ha])
    # o nome dos vizinhos já vem no limite municipal
    rotular(c, '"NOME"', 7, "#111111", regra='"ALVO"=1 OR "TIPO"=\'Vila\'')


def _curvas(c, a):
    c.setName(f"Curvas de nível (a cada {a['relevo']['equidistancia']} m)")
    categorias(c, "MESTRA", [(1, linha("#6b4a2b", 0.25), "Mestra"), (0, linha("#8a6642", 0.1), "Intermediária")])
    rotular(c, '"COTA"', 5.5, "#5a3c20", linha=True, regra='"MESTRA"=1')


def pct(v):
    return "menos de 0,1%" if v < 0.1 else num(v, 1) + "%"


def _tema(chave, titulo):
    def aplicar(c, a):
        c.setName(titulo)
        categorias(c, "CLASSE", [(t["classe"], area(t["cor"], "#6b7680", 0.12),
                                  f"{t['classe']} ({pct(t['pct'])})") for t in a["temas"][chave]])
        if any(existentes(c, "SIGLA")):
            rotular(c, '"SIGLA"', 6, regra='"SIGLA" <> \'\'')
    return aplicar


# --- rasters ---------------------------------------------------------------

def _cinza(c, a):
    c.setName("Sombreado do relevo")
    r = QgsSingleBandGrayRenderer(c.dataProvider(), 1)
    e = QgsContrastEnhancement(c.dataProvider().dataType(1))
    e.setMinimumValue(60)
    e.setMaximumValue(255)
    e.setContrastEnhancementAlgorithm(
        QgsContrastEnhancement.ContrastEnhancementAlgorithm.StretchToMinimumMaximum)
    r.setContrastEnhancement(e)
    c.setRenderer(r)


def _rampa(c, itens, tipo, zmin, zmax, opacidade=1.0):
    f = QgsColorRampShader(zmin, zmax)
    f.setColorRampType(tipo)
    f.setColorRampItemList([QgsColorRampShader.ColorRampItem(v, QColor(cor), t) for v, cor, t in itens])
    s = QgsRasterShader()
    s.setRasterShaderFunction(f)
    r = QgsSingleBandPseudoColorRenderer(c.dataProvider(), 1, s)
    r.setClassificationMin(zmin)
    r.setClassificationMax(zmax)
    r.setOpacity(opacidade)
    c.setRenderer(r)


def faixas_altitude(zmin, zmax, n=7):
    """Limites redondos que dividem as altitudes em até n classes."""
    bruto = max(zmax - zmin, 1) / n
    passo = next(p for p in (5, 10, 20, 25, 50, 100, 200, 250, 500, 1000) if p >= bruto)
    ini = math.floor(zmin / passo) * passo
    lim = [ini]
    while lim[-1] < zmax:
        lim.append(lim[-1] + passo)
    return lim


def tom(i, n):
    """Cor i de n ao longo da rampa hipsométrica, sem repetir."""
    p = i * (len(HIPSOMETRICA) - 1) / max(n - 1, 1)
    k = min(int(p), len(HIPSOMETRICA) - 2)
    a, b = QColor(HIPSOMETRICA[k]), QColor(HIPSOMETRICA[k + 1])
    f = p - k
    return QColor(*(round(x + (y - x) * f) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3]))).name()


def _mdt(c, a):
    c.setName("Altitude (m)")
    z0, z1 = a["relevo"]["altitude_min"], max(a["relevo"]["altitude_max"], a["relevo"]["altitude_min"] + 1)
    n = len(HIPSOMETRICA) - 1
    itens = [(z0 + (z1 - z0) * i / n, cor, num(z0 + (z1 - z0) * i / n)) for i, cor in enumerate(HIPSOMETRICA)]
    _rampa(c, itens, QgsColorRampShader.Type.Interpolated, z0, z1, 0.72)


def _altimetria(c, a):
    c.setName("Altitude (m)")
    lim = faixas_altitude(a["relevo"]["altitude_min"], a["relevo"]["altitude_max"])
    n = len(lim) - 1
    itens = [(lim[i + 1] if i < n - 1 else float("inf"),
              tom(i, n), f"{num(lim[i])} a {num(lim[i + 1])}") for i in range(n)]
    _rampa(c, itens, QgsColorRampShader.Type.Discrete, lim[0], lim[-1])


def _classes(c, itens, titulo):
    c.setName(titulo)
    c.setRenderer(QgsPalettedRasterRenderer(c.dataProvider(), 1, [
        QgsPalettedRasterRenderer.Class(v, QColor(cor), t) for v, cor, t in itens]))


def _declividade(c, a):
    partes = {d["classe"]: d["pct"] for d in a["relevo"]["declividade"]}
    _classes(c, [(i + 1, cor, f"{n}: {pct(partes[n])} da área") for i, (_, n, cor) in enumerate(DECLIVIDADE)
                 if partes.get(n)], "Classes de declividade (Embrapa)")


def _uso(c, a):
    _classes(c, [(u["codigo"], u["cor"], f"{u['classe']}: {num(u['km2'], 1) if u['km2'] >= 0.05 else 'menos de 0,1'} km² ({pct(u['pct'])})")
                 for u in a["uso_solo"]], "Cobertura vegetal e uso do solo")


def _imagem(titulo):
    def aplicar(c, a):
        c.setName(titulo)
        c.setRenderer(QgsMultiBandColorRenderer(c.dataProvider(), 1, 2, 3))
    return aplicar


APRESENTACOES = {  # nome: (camada de dados, função de estilo)
    "contorno": ("municipio", _contorno), "contorno_imagem": ("municipio", _contorno_imagem),
    "areas_urbanas": ("areas_urbanas", _areas_urbanas), "marcador": ("municipio", _marcador), "veu": ("municipio", _veu),
    "localidades": ("localidades", _localidades), "estados": ("estados", _estados),
    "estados_contorno": ("estados", _estados_contorno),
    "municipios_estado": ("municipios_estado", _municipios_estado),
    "vizinhos": ("municipios", _vizinhos), "densidade": ("municipios", _densidade),
    "nomes": ("municipios", _nomes), "rodovias": ("rodovias", _rodovias),
    "ferrovias": ("ferrovias", _ferrovias), "rios": ("rios", _rios), "rios_fundo": ("rios", _rios_fundo),
    "massas_dagua": ("massas_dagua", _massas), "curvas": ("curvas_nivel", _curvas),
    "setores": ("setores", _setores),
    **{k: (k, _tema(k, t)) for k, t in (
        ("geologia", "Unidades geológicas"), ("geomorfologia", "Unidades de relevo"),
        ("solos", "Classes de solo"), ("vegetacao", "Vegetação"), ("bioma", "Bioma"), ("clima", "Clima"))},
    "mdt": ("mdt", _mdt), "altimetria": ("mdt", _altimetria), "declividade": ("declividade", _declividade),
    "uso_solo": ("uso_solo", _uso), "sombreado": ("sombreado", _cinza),
    "sentinel2": ("sentinel2", _imagem("Sentinel-2")), "sede": ("sede", _imagem("Sentinel-2 da sede")),
    "fundo": ("municipios", _fundo), "esri": ("esri", lambda c, a: c.setName("Esri World Imagery")),
}
RASTERS = {"mdt", "declividade", "uso_solo", "sombreado", "sentinel2", "sede"}
VISIVEIS = {"contorno_imagem", "nomes", "localidades", "sentinel2", "esri"}
MOSAICO_ESRI = "type=xyz&zmin=0&zmax=19&url=" + ESRI + "/tile/{z}/{y}/{x}"
GRUPO = "Atlas municipal"


def descarregar(projeto):
    """Tira do projeto as camadas do atlas e solta os arquivos."""
    raiz = projeto.layerTreeRoot()
    antigo = raiz.findGroup(GRUPO)
    if antigo:
        projeto.removeMapLayers(antigo.findLayerIds())
        raiz.removeChildNode(antigo)


def carregar(projeto, atlas):
    """Põe no projeto, em um grupo próprio, todas as camadas disponíveis. Devolve {nome: camada}."""
    descarregar(projeto)
    grupo = projeto.layerTreeRoot().insertGroup(0, GRUPO)
    grupo.setExpanded(False)
    camadas = {}
    for nome, (dados, estilo) in APRESENTACOES.items():
        if dados not in atlas["camadas"]:
            continue
        if dados == "esri":  # lida ao vivo, sem cópia
            c = QgsRasterLayer(MOSAICO_ESRI, nome, "wms")
        elif dados in RASTERS:
            c = QgsRasterLayer(atlas.caminho("dados", "raster", dados + ".tif"), nome)
        else:
            c = QgsVectorLayer(atlas.caminho("dados", "shp", dados + ".shp"), nome, "ogr")
        if not c.isValid():
            continue
        estilo(c, atlas)
        projeto.addMapLayer(c, False)
        grupo.addLayer(c).setItemVisibilityChecked(nome in VISIVEIS)
        camadas[nome] = c
    return camadas


def fundo_responde(atlas, camadas):
    """Desenha um pedaço pequeno do fundo da Esri: sem internet, o QGIS deixaria o mapa em branco sem avisar."""
    if "esri" not in camadas:
        return True
    x0, y0, x1, y1 = atlas["sede"]["janela"]
    s = QgsMapSettings()
    s.setLayers([camadas["esri"]])
    s.setDestinationCrs(QgsCoordinateReferenceSystem.fromEpsgId(atlas["folha"]["epsg"]))
    s.setExtent(QgsRectangle(x0, y0, x1, y1))
    s.setOutputSize(QSize(200, 200))
    s.setBackgroundColor(QColor(0, 0, 0, 0))
    j = QgsMapRendererParallelJob(s)
    j.start()
    j.waitForFinished()
    return j.renderedImage().pixelColor(100, 100).alpha() > 0


def tem_arquivo(atlas, rel):
    return bool(rel) and os.path.isfile(atlas.caminho(*rel.split("/")))
