"""Relevo (ANADEM) e cobertura do solo (WorldCover ou MapBiomas), recortados na janela do mapa."""
import math
import os

import numpy as np
from osgeo import gdal, ogr

from . import Cancelado, ErroAtlas
from .geo import PONTO_MM, janela_geo, srs, vetor_em_memoria
from .rede import abrir_raster

ANADEM = "https://metadados.snirh.gov.br/files/anadem_v1_tiles/anadem_v1_{q}.tif"
QUADRICULAS = set(  # quadrículas publicadas que tocam o Brasil
    "18K 18L 18M 18N 19K 19L 19M 19N 20J 20K 20L 20M 20N 21H 21J 21K 21L 21M 21N "
    "22H 22J 22K 22L 22M 22N 23J 23K 23L 23M 24K 24L 24M 25L 25M".split())
WORLDCOVER = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
              "ESA_WorldCover_10m_2021_v200_{q}_Map.tif")
SEM = -9999.0
_MAX = 5000  # células por lado

# classes da Embrapa: limite superior em %, nome, cor
DECLIVIDADE = [(3, "Plano (0 a 3%)", "#38a800"), (8, "Suave ondulado (3 a 8%)", "#a3d65c"),
               (20, "Ondulado (8 a 20%)", "#ffff73"), (45, "Forte ondulado (20 a 45%)", "#ffaa00"),
               (75, "Montanhoso (45 a 75%)", "#e64c00"), (1e9, "Escarpado (acima de 75%)", "#8c1a00")]
CLASSES_WORLDCOVER = {
    10: ("Floresta e outras árvores", "#1f6b2e"), 20: ("Arbustos", "#c9a227"),
    30: ("Campo e pastagem", "#f3ec9b"), 40: ("Lavoura", "#e08bd0"),
    50: ("Área construída", "#d7301f"), 60: ("Solo exposto ou vegetação rala", "#b9b0a2"),
    70: ("Neve e gelo", "#f0f0f0"), 80: ("Água", "#2b7bba"),
    90: ("Área úmida herbácea", "#4fc3b0"), 95: ("Manguezal", "#0b8f6b"),
    100: ("Musgos e líquens", "#e6e0b0")}
CLASSES_MAPBIOMAS = {
    3: ("Formação florestal", "#1f8d49"), 4: ("Formação savânica", "#7dc975"),
    5: ("Mangue", "#04381d"), 6: ("Floresta alagável", "#007785"),
    49: ("Restinga arbórea", "#02d659"), 11: ("Campo alagado", "#519799"),
    12: ("Formação campestre", "#d6bc74"), 32: ("Apicum", "#fc8114"),
    29: ("Afloramento rochoso", "#ffaa5f"), 50: ("Restinga herbácea", "#ad5100"),
    15: ("Pastagem", "#edde8e"), 39: ("Soja", "#f5b3c8"), 20: ("Cana", "#db7093"),
    40: ("Arroz", "#c71585"), 62: ("Algodão", "#ff69b4"),
    41: ("Outras lavouras temporárias", "#f54ca9"), 46: ("Café", "#d68fe2"),
    47: ("Citrus", "#9932cc"), 35: ("Dendê", "#9065d0"),
    48: ("Outras lavouras perenes", "#e6ccff"), 9: ("Silvicultura", "#7a5900"),
    21: ("Mosaico de usos", "#ffefc3"), 23: ("Praia, duna e areal", "#ffa07a"),
    24: ("Área urbanizada", "#d4271e"), 30: ("Mineração", "#9c0027"),
    75: ("Usina fotovoltaica", "#c12100"), 25: ("Outras áreas não vegetadas", "#db4d4f"),
    33: ("Rio, lago e oceano", "#2532e4"), 31: ("Aquicultura", "#091077")}


def celula(janela, escala, minima):
    """Tamanho da célula: o da fonte, ou maior se o papel não mostrar mais detalhe."""
    lado = max(janela[2] - janela[0], janela[3] - janela[1])
    return max(minima, math.ceil(lado / _MAX), int(escala * PONTO_MM / 1000 * 0.6))


def recorte(fontes, destino, janela, epsg, res, metodo, cancelado=lambda: False, **extra):
    """Mosaico de rasters recortado e reprojetado para a janela."""
    abertos = [d for d in (abrir_raster(f) for f in fontes) if d is not None]
    if not abertos:
        return None
    opcoes = dict(format="GTiff" if destino else "MEM", outputBounds=janela, xRes=res, yRes=res,
                  dstSRS=srs(epsg).ExportToWkt(), resampleAlg=metodo, multithread=True,
                  callback=lambda *_: 0 if cancelado() else 1, **extra)
    if destino:
        opcoes["creationOptions"] = ["COMPRESS=DEFLATE", "TILED=YES"]
    try:
        ds = gdal.Warp(destino or "", abertos, **opcoes)
    except RuntimeError:
        ds = None
    if cancelado():
        raise Cancelado()
    if ds is None:
        raise ErroAtlas("Falha ao recortar uma imagem ou modelo de relevo.")
    ds.FlushCache()
    return ds


def mascara(area, ds):
    """True dentro da área (geometria no mesmo sistema do raster)."""
    mem = vetor_em_memoria()
    camada = mem.CreateLayer("a", None, ogr.wkbUnknown)
    f = ogr.Feature(camada.GetLayerDefn())
    f.SetGeometry(area)
    camada.CreateFeature(f)
    r = gdal.GetDriverByName("MEM").Create("", ds.RasterXSize, ds.RasterYSize, 1, gdal.GDT_Byte)
    r.SetGeoTransform(ds.GetGeoTransform())
    gdal.RasterizeLayer(r, [1], camada, burn_values=[1])
    return r.ReadAsArray() == 1


def _gravar(caminho, a, modelo, tipo, nodata):
    ds = gdal.GetDriverByName("GTiff").Create(caminho, a.shape[1], a.shape[0], 1, tipo,
                                              ["COMPRESS=DEFLATE", "TILED=YES"])
    if ds is None:
        raise ErroAtlas(f"Não foi possível gravar {caminho}. Está aberto em outro programa?")
    ds.SetGeoTransform(modelo.GetGeoTransform())
    ds.SetProjection(modelo.GetProjection())
    b = ds.GetRasterBand(1)
    b.SetNoDataValue(nodata)
    b.WriteArray(a)
    ds = None


def quadriculas_mgrs(jg):
    letras = "CDEFGHJKLMNPQRSTUVWX"
    return [f"{fuso}{letras[int((lat + 80) // 8)]}"
            for lat in range(int(jg[1] // 8) * 8, int(jg[3] // 8) * 8 + 1, 8)
            for fuso in range(int((jg[0] + 180) // 6) + 1, int((jg[2] + 180) // 6) + 2)]


def relevo(rede, pasta, janela, epsg, escala, municipio):
    """MDT, sombreado, declividade e curvas. `municipio` em UTM. Devolve os números do relevo."""
    dir_r = os.path.join(pasta, "dados", "raster")
    os.makedirs(dir_r, exist_ok=True)
    jg = janela_geo(janela, epsg)
    urls = [rede.raster(ANADEM.format(q=q)) for q in quadriculas_mgrs(jg) if q in QUADRICULAS]
    res = celula(janela, escala, 30)
    ds = recorte(urls, os.path.join(dir_r, "mdt.tif"), janela, epsg, res, "bilinear",
                 rede.cancelado, srcNodata=SEM, dstNodata=SEM, outputType=gdal.GDT_Float32)
    if ds is None:
        raise ErroAtlas("O modelo de relevo ANADEM não respondeu.")
    dentro = mascara(municipio, ds)
    z = ds.ReadAsArray()
    ok = dentro & (z != SEM) & np.isfinite(z)
    if not ok.any():
        raise ErroAtlas("O modelo de relevo não cobre o município.")
    dem = dict(computeEdges=True, creationOptions=["COMPRESS=DEFLATE"])
    gdal.DEMProcessing(os.path.join(dir_r, "sombreado.tif"), ds, "hillshade", zFactor=1.5,
                       multiDirectional=True, **dem)
    incl = gdal.DEMProcessing("", ds, "slope", format="MEM", slopeFormat="percent",
                              computeEdges=True).ReadAsArray()
    classe = (np.searchsorted([c[0] for c in DECLIVIDADE], incl, side="left") + 1).astype("u1")
    classe[(incl == SEM) | (z == SEM)] = 0
    _gravar(os.path.join(dir_r, "declividade.tif"), classe, ds, gdal.GDT_Byte, 0)
    cont = np.bincount(classe[ok], minlength=7)[1:]
    media = float(incl[ok & (incl != SEM)].mean())
    zmin, zmax = float(z[ok].min()), float(z[ok].max())
    eq = equidistancia(zmin, zmax, media, escala)
    n = curvas(z, ds, eq, municipio, epsg, pasta, res)
    return {"celula_m": res, "altitude_min": round(zmin), "altitude_max": round(zmax),
            "altitude_media": round(float(z[ok].mean())), "declividade_media": round(media, 1),
            "equidistancia": eq, "curvas": n,
            "declividade": [{"classe": c[1], "cor": c[2], "pct": round(100 * v / cont.sum(), 1)}
                            for c, v in zip(DECLIVIDADE, cont.tolist())]}


def equidistancia(zmin, zmax, declividade_media, escala):
    """Equidistância usual que deixa cerca de 0,8 mm entre curvas no papel."""
    minimo = declividade_media / 100 * escala * 0.0008
    cabe = [e for e in (5, 10, 20, 50, 100, 200, 500) if e >= minimo and (zmax - zmin) / e >= 3]
    return cabe[0] if cabe else max(5, next((e for e in (200, 100, 50, 20, 10, 5)
                                             if (zmax - zmin) / e >= 3), 5))


def curvas(z, modelo, eq, municipio, epsg, pasta, res):
    from scipy.ndimage import gaussian_filter

    from .geo import GEO, gravar, partes, reprojetar
    valido = z != SEM
    peso = gaussian_filter(valido.astype("f4"), 1.5)
    suave = np.where(valido, gaussian_filter(np.where(valido, z, 0), 1.5) / np.maximum(peso, 1e-6), SEM)
    mem = gdal.GetDriverByName("MEM").Create("", z.shape[1], z.shape[0], 1, gdal.GDT_Float32)
    mem.SetGeoTransform(modelo.GetGeoTransform())
    mem.GetRasterBand(1).SetNoDataValue(SEM)
    mem.GetRasterBand(1).WriteArray(suave.astype("f4"))
    vet = vetor_em_memoria()
    cam = vet.CreateLayer("c", None, ogr.wkbLineString)
    cam.CreateField(ogr.FieldDefn("cota", ogr.OFTReal))
    gdal.ContourGenerate(mem.GetRasterBand(1), eq, 0, [], 1, SEM, cam, -1, 0)
    saida = []
    for f in cam:
        g = f.GetGeometryRef()
        if g.Length() < 12 * res:
            continue
        p = partes(g.Intersection(municipio), 1)
        if p:
            cota = int(round(f.GetField(0)))
            saida.append((reprojetar(p, epsg, GEO),
                          {"COTA": cota, "MESTRA": int(round(cota / eq) % 5 == 0)}))
    gravar(pasta, "curvas_nivel", saida, 1)
    return len(saida)


def quadriculas_worldcover(jg):
    return [f"{'N' if la >= 0 else 'S'}{abs(la):02d}{'E' if lo >= 0 else 'W'}{abs(lo):03d}"
            for la in range(int(jg[1] // 3) * 3, int(jg[3] // 3) * 3 + 1, 3)
            for lo in range(int(jg[0] // 3) * 3, int(jg[2] // 3) * 3 + 1, 3)]


def uso_solo(rede, pasta, janela, epsg, escala, municipio, mapbiomas=None):
    """Raster de classes e a área de cada classe no município."""
    dir_r = os.path.join(pasta, "dados", "raster")
    os.makedirs(dir_r, exist_ok=True)
    if mapbiomas:
        fontes, classes, minima = [mapbiomas], CLASSES_MAPBIOMAS, 30
    else:
        fontes = [rede.raster(WORLDCOVER.format(q=q))
                  for q in quadriculas_worldcover(janela_geo(janela, epsg))]
        classes, minima = CLASSES_WORLDCOVER, 10
    ds = recorte(fontes, os.path.join(dir_r, "uso_solo.tif"), janela, epsg,
                 celula(janela, escala, minima), "near", rede.cancelado, dstNodata=0,
                 outputType=gdal.GDT_Byte)
    if ds is None or ds.RasterCount != 1:
        raise ErroAtlas("O mapa de uso do solo não pôde ser lido.")
    a = ds.ReadAsArray()
    a = a[mascara(municipio, ds) & (a > 0)]
    if not a.size or not set(np.unique(a)) & set(classes):
        raise ErroAtlas("O mapa de uso do solo não cobre o município ou usa outra legenda.")
    cont = np.bincount(a, minlength=256)
    total = municipio.GetArea() / 1e6
    linhas = [{"codigo": c, "classe": n, "cor": cor, "pct": round(100 * cont[c] / a.size, 2),
               "km2": round(total * cont[c] / a.size, 2)}
              for c, (n, cor) in classes.items() if cont[c]]
    return sorted(linhas, key=lambda li: -li["pct"])
