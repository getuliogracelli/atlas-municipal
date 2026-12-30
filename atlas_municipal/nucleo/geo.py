"""Projeção, escala, janela do mapa e gravação de vetores."""
import math
import os
import shutil
import tempfile

from osgeo import gdal, ogr, osr

from . import ErroAtlas

GEO = 4674  # SIRGAS 2000 geográfico
QUADRO = (172.0, 180.0)  # largura e altura do mapa na folha, em mm
PONTO_MM = 25.4 / 300  # um ponto de impressão a 300 dpi
_PASSOS = (1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 7.5, 8)
ESCALAS = [int(p * 10 ** e) for e in range(3, 8) for p in _PASSOS]


def epsg_utm(lon, lat):
    """SIRGAS 2000 / UTM do ponto (Brasil: fusos 18 a 25)."""
    fuso = int((lon + 180) // 6) + 1
    if not 18 <= fuso <= 25:
        raise ErroAtlas("O município está fora da área coberta pelo atlas.")
    return (31954 if lat >= 0 else 31960) + fuso


def srs(epsg):
    s = osr.SpatialReference()
    s.ImportFromEPSG(epsg)
    s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return s


def reprojetar(geom, de, para):
    g = geom.Clone()
    g.Transform(osr.CoordinateTransformation(srs(de), srs(para)))
    return g


def caixa(x0, y0, x1, y1):
    g = ogr.CreateGeometryFromWkt(
        f"POLYGON(({x0} {y0},{x1} {y0},{x1} {y1},{x0} {y1},{x0} {y0}))")
    return g


def escala_para(largura, altura, quadro=QUADRO, folga=1.03):
    """Menor escala usual (denominador) em que a área, em metros, cabe no quadro."""
    minimo = 1000 * folga * max(largura / quadro[0], altura / quadro[1])
    return next((e for e in ESCALAS if e >= minimo), int(math.ceil(minimo / 1e6) * 1e6))


def janela_mapa(cx, cy, escala, quadro=QUADRO):
    dx, dy = quadro[0] * escala / 2000, quadro[1] * escala / 2000
    return cx - dx, cy - dy, cx + dx, cy + dy


def janela_geo(janela, epsg, folga=0.01):
    """Retângulo em graus que contém a janela plana."""
    g = caixa(*janela)
    g.Segmentize((janela[2] - janela[0]) / 20)
    x0, x1, y0, y1 = reprojetar(g, epsg, GEO).GetEnvelope()
    return x0 - folga, y0 - folga, x1 + folga, y1 + folga


def partes(geom, dimensao):
    """Só as partes com a dimensão pedida (0 ponto, 1 linha, 2 área), ou None."""
    tipo = (ogr.wkbMultiPoint, ogr.wkbMultiLineString, ogr.wkbMultiPolygon)[dimensao]
    saida = ogr.Geometry(tipo)

    def juntar(g):
        if g.GetGeometryCount() and ogr.GT_Flatten(g.GetGeometryType()) != ogr.wkbPolygon:
            for i in range(g.GetGeometryCount()):
                juntar(g.GetGeometryRef(i))
        elif not g.IsEmpty() and g.GetDimension() == dimensao:
            saida.AddGeometry(g)

    if geom is not None:
        geom.FlattenTo2D()
        juntar(geom)
    return saida if saida.GetGeometryCount() else None


def mancha(areas, ponto, vao=250):
    """[x0, y0, x1, y1] da mancha que contém o ponto (ou a mais próxima), unindo áreas a menos de `vao` metros."""
    juntas = ogr.Geometry(ogr.wkbMultiPolygon)
    for g in areas:
        b = partes(g.Buffer(vao / 2, 4), 2)
        for i in range(b.GetGeometryCount()):
            juntas.AddGeometry(b.GetGeometryRef(i))
    juntas = partes(juntas.UnionCascaded(), 2)
    x0, x1, y0, y1 = min((juntas.GetGeometryRef(i) for i in range(juntas.GetGeometryCount())),
                         key=ponto.Distance).GetEnvelope()
    return [x0 + vao / 2, y0 + vao / 2, x1 - vao / 2, y1 - vao / 2]


def ler_geojson(dados):
    """Lista de (geometria, atributos) de um GeoJSON em bytes."""
    nome = "/vsimem/atlas_leitura_%d.json" % id(dados)
    gdal.FileFromMemBuffer(nome, dados)
    try:
        ds = ogr.Open(nome)
        if ds is None:
            raise ErroAtlas("Uma camada vetorial chegou em formato inválido.")
        return [(f.GetGeometryRef().Clone(), {k.lower(): v for k, v in f.items().items()})
                for camada in ds for f in camada if f.GetGeometryRef() is not None]
    except RuntimeError as e:
        raise ErroAtlas("Uma camada vetorial chegou em formato inválido.") from e
    finally:
        gdal.Unlink(nome)


def recortar(feicoes, area, dimensao):
    """Feições cortadas pela área (mesmo sistema de coordenadas)."""
    x0, x1, y0, y1 = area.GetEnvelope()
    saida = []
    for g, a in feicoes:
        gx0, gx1, gy0, gy1 = g.GetEnvelope()
        if gx1 < x0 or gx0 > x1 or gy1 < y0 or gy0 > y1:
            continue
        g = g if g.IsValid() else (g.MakeValid() or g)
        c = partes(g.Intersection(area), dimensao)
        if c:
            saida.append((c, a))
    return saida


def gravar(pasta, nome, feicoes, dimensao):
    """Grava SHP (SIRGAS 2000) e GeoJSON (WGS 84); devolve o caminho relativo do SHP."""
    tipo = (ogr.wkbMultiPoint, ogr.wkbMultiLineString, ogr.wkbMultiPolygon)[dimensao]
    with tempfile.TemporaryDirectory() as tmp:
        shp = os.path.join(tmp, nome + ".shp")
        _criar_shp(shp, nome, feicoes, tipo, dimensao)
        gdal.VectorTranslate(os.path.join(tmp, nome + ".geojson"), shp, format="GeoJSON",
                             layerCreationOptions=["RFC7946=YES"])
        # O QGIS pode manter os arquivos antigos abertos: dá para regravar o conteúdo, não para apagar.
        for arquivo in os.listdir(tmp):
            destino = os.path.join(pasta, "dados", "geojson" if arquivo.endswith(".geojson") else "shp", arquivo)
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            try:
                shutil.copyfile(os.path.join(tmp, arquivo), destino)
            except OSError as e:
                raise ErroAtlas(f"Não foi possível gravar {arquivo}. Está aberto em outro programa?") from e
    return f"dados/shp/{nome}.shp"


def _criar_shp(shp, nome, feicoes, tipo, dimensao):
    ds = ogr.GetDriverByName("ESRI Shapefile").CreateDataSource(shp)
    camada = ds.CreateLayer(nome, srs(GEO), tipo, ["ENCODING=UTF-8"])
    for campo, valor in (feicoes[0][1] if feicoes else {}).items():
        t = {int: ogr.OFTInteger64, float: ogr.OFTReal}.get(type(valor), ogr.OFTString)
        d = ogr.FieldDefn(campo, t)
        if t == ogr.OFTString:
            d.SetWidth(200)
        camada.CreateField(d)
    camada.StartTransaction()
    for g, a in feicoes:
        f = ogr.Feature(camada.GetLayerDefn())
        for k, v in a.items():
            f.SetField(k, v)
        f.SetGeometry(g if ogr.GT_IsSubClassOf(g.GetGeometryType(), ogr.wkbGeometryCollection)
                      else partes(g, dimensao))
        camada.CreateFeature(f)
    camada.CommitTransaction()
    camada = ds = None


def vetor_em_memoria():
    """Fonte de dados temporária; o nome do driver mudou no GDAL 3.11."""
    novo = int(gdal.VersionInfo()) >= 3110000
    return ogr.GetDriverByName("MEM" if novo else "Memory").CreateDataSource("m")
