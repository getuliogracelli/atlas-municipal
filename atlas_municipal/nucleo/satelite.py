"""Imagens de satélite: mediana mensal do Sentinel-2 e situação do fundo da Esri."""
import calendar
import datetime as dt
import os
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from urllib.parse import urlencode

import numpy as np
from osgeo import gdal

from . import Cancelado, ErroAtlas
from .geo import janela_geo, srs
from .relevo import celula, recorte

BUSCA_S2 = "https://earth-search.aws.element84.com/v1/search"
ESRI = "https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer"
_LIMPO = (2, 4, 5, 6, 11)  # classes SCL sem nuvem nem sombra de nuvem
_NUVEM = (3, 8, 9, 10)
_POR_QUADRICULA = 8  # cenas por quadrícula


def meses_antes(ano, mes, n):
    t = ano * 12 + mes - 1 - n
    return t // 12, t % 12 + 1


def _cenas(rede, jg, inicio, fim, nuvem=80):
    """Cenas Sentinel-2 em ordem de nuvem: [(quadrícula, data, nuvem, url visual, url scl)]."""
    corpo = {"collections": ["sentinel-2-c1-l2a"], "bbox": list(jg), "limit": 200,
             "datetime": f"{inicio}T00:00:00Z/{fim}T23:59:59Z",
             "query": {"eo:cloud_cover": {"lt": nuvem}},
             "fields": {"include": ["id", "properties.datetime", "properties.eo:cloud_cover",
                                    "assets.visual.href", "assets.scl.href"]}}
    cenas = []
    for _ in range(40):
        d = rede.ler_json(BUSCA_S2, corpo, validade=86400)
        for f in d.get("features", []):
            try:
                p, a = f["properties"], f["assets"]
                cenas.append((f["id"].split("_")[1], p["datetime"][:10], float(p["eo:cloud_cover"]),
                              a["visual"]["href"], a["scl"]["href"]))
            except (KeyError, IndexError, TypeError):
                continue
        prox = next((li.get("body", {}).get("next") for li in d.get("links", [])
                     if li.get("rel") == "next"), None)
        if not prox:
            break
        corpo = {**corpo, "next": prox}
    return sorted(cenas, key=lambda c: c[2])


def mes_mais_limpo(cenas):
    """Mês em que a pior quadrícula tem mais cenas quase sem nuvem."""
    quadriculas = {c[0] for c in cenas}
    nota = defaultdict(lambda: defaultdict(float))
    for q, data, nuvem, *_ in cenas:
        nota[data[:7]][q] += max(0, 1 - nuvem / 40)
    if not nota:
        raise ErroAtlas("Não há imagens Sentinel-2 no período.")
    return max(sorted(nota), key=lambda m: min(nota[m].get(q, 0) for q in quadriculas))


def _faixa(anomes, alcance):
    a, m = map(int, anomes.split("-"))
    (a0, m0), (a1, m1) = meses_antes(a, m, alcance), meses_antes(a, m, -alcance)
    hoje = dt.date.today()
    fim = min(dt.date(a1, m1, calendar.monthrange(a1, m1)[1]), hoje)
    return dt.date(a0, m0, 1), fim


def _ler(rede, cena, janela, epsg, res):
    """(imagem 3×n×m em bytes, máscara de ponto limpo) ou None."""
    from scipy.ndimage import binary_dilation
    img = recorte([rede.raster(cena[3])], None, janela, epsg, res, "average", rede.cancelado,
                  dstNodata=0)
    scl = recorte([rede.raster(cena[4])], None, janela, epsg, res, "near", rede.cancelado, dstNodata=0)
    if img is None or scl is None:
        return None
    a, s = img.ReadAsArray(), scl.ReadAsArray()
    margem = max(1, round(100 / res))
    ruim = binary_dilation(np.isin(s, _NUVEM), iterations=margem)
    return a, np.isin(s, _LIMPO) & ~ruim & (a.max(0) > 0)


def mediana(pilha, limpo):
    """Mediana dos pontos limpos; onde não há nenhum, o quartil inferior de todas as cenas.

    Devolve (imagem, fração sem nenhuma observação limpa, onde há imagem).
    """
    n, _, linhas, colunas = pilha.shape
    saida = np.zeros((3, linhas, colunas), "f4")
    sem = np.zeros((linhas, colunas), bool)
    ha = np.zeros((linhas, colunas), bool)
    for i in range(0, linhas, 128):
        p, ok = pilha[:, :, i:i + 128], limpo[:, i:i + 128]
        visto = p.max(1) > 0
        conta, vistos = ok.sum(0), visto.sum(0)
        for b in range(3):
            v = np.sort(np.where(ok, p[:, b], 256).astype("u2"), axis=0)
            m1 = np.take_along_axis(v, (np.maximum(conta - 1, 0) // 2)[None], 0)[0]
            m2 = np.take_along_axis(v, np.minimum(conta // 2, n - 1)[None], 0)[0]
            w = np.sort(np.where(visto, p[:, b], 256).astype("u2"), axis=0)
            q = np.take_along_axis(w, (np.maximum(vistos - 1, 0) // 4)[None], 0)[0]
            saida[b, i:i + 128] = np.where(conta > 0, (m1.astype("f4") + m2) / 2,
                                           np.where(vistos > 0, q, 0))
        sem[i:i + 128], ha[i:i + 128] = conta == 0, vistos > 0
    return saida, sem, ha


def realcar(img, dentro):
    """Clareia pelo miolo do histograma dentro da área; preto continua sem dado.

    O ganho é o mesmo nas três faixas, para não mudar a cor da paisagem.
    """
    saida = np.zeros(img.shape, "u1")
    ha = img.max(0) > 0
    ref = dentro & ha if (dentro & ha).any() else ha
    faixas = [np.percentile(img[b][ref], (0.5, 99)) if ref.any() else (0, 255) for b in range(3)]
    ganho = max(max(a1 - a0 for a0, a1 in faixas), 1)
    for b, (a0, _) in enumerate(faixas):
        v = np.clip((img[b] - a0 * 0.7) / ganho, 0, 1) ** 0.72
        saida[b] = np.where(ha, 1 + v * 254, 0)
    return saida


def gravar_rgb(caminho, img, janela, epsg, res):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    ds = gdal.GetDriverByName("GTiff").Create(
        caminho, img.shape[2], img.shape[1], 3, gdal.GDT_Byte,
        ["COMPRESS=DEFLATE", "TILED=YES", "PHOTOMETRIC=RGB"])
    if ds is None:
        raise ErroAtlas(f"Não foi possível gravar {caminho}. Está aberto em outro programa?")
    ds.SetGeoTransform((janela[0], res, 0, janela[3], 0, -res))
    ds.SetProjection(srs(epsg).ExportToWkt())
    for i in range(3):
        ds.GetRasterBand(i + 1).WriteArray(img[i])
        ds.GetRasterBand(i + 1).SetNoDataValue(0)
    ds = None


def _janela_quadricula(rede, cena, janela, epsg, res):
    """Parte da janela coberta pela quadrícula, alinhada às células: (janela, linha, coluna)."""
    from .geo import caixa, reprojetar
    from .rede import abrir_raster
    ds = abrir_raster(rede.raster(cena[4]))
    if ds is None:
        return None
    gt = ds.GetGeoTransform()
    zona = int(cena[0][1:3]) if cena[0].startswith("T") else int(cena[0][:2])
    sul = "N" > cena[0].lstrip("T")[2]
    g = reprojetar(caixa(gt[0], gt[3] + gt[5] * ds.RasterYSize, gt[0] + gt[1] * ds.RasterXSize, gt[3]),
                   (32700 if sul else 32600) + zona, epsg)
    x0, x1, y0, y1 = g.GetEnvelope()
    nc, nl = round((janela[2] - janela[0]) / res), round((janela[3] - janela[1]) / res)
    c0, c1 = max(0, int((x0 - janela[0]) // res)), min(nc, int((x1 - janela[0]) // res) + 1)
    l0, l1 = max(0, int((janela[3] - y1) // res)), min(nl, int((janela[3] - y0) // res) + 1)
    if c0 >= c1 or l0 >= l1:
        return None
    return ((janela[0] + c0 * res, janela[3] - l1 * res, janela[0] + c1 * res, janela[3] - l0 * res),
            l0, c0)


def _quadricula(rede, janela, epsg, res, maximo, cenas):
    """Mediana de uma quadrícula: (linha, coluna, imagem, sem limpa, há imagem, cenas), ou None."""
    if rede.cancelado():
        raise Cancelado()
    parte = _janela_quadricula(rede, cenas[0], janela, epsg, res)
    if parte is None:
        return None
    jq, l0, c0 = parte
    with ThreadPoolExecutor(4) as grupo:
        lidas = list(grupo.map(lambda c: (c, _ler(rede, c, jq, epsg, res)), cenas[:maximo]))
    if rede.cancelado():
        raise Cancelado()
    lidas = [(c, r) for c, r in lidas if r is not None and r[0].any()]
    if not lidas:
        return None
    return (l0, c0, *mediana(np.stack([r[0] for _, r in lidas]), np.stack([r[1] for _, r in lidas])),
            [c[1] for c, _ in lidas])


def sentinel(rede, pasta, janela, epsg, escala, dentro_de, mes=None, avisar=lambda _: None,
             nome="sentinel2"):
    """Mosaico mediano do município. `mes` 'AAAA-MM' ou None para o mais limpo dos últimos 12."""
    from .relevo import mascara
    res = celula(janela, escala, 10)
    nc, nl = int(round((janela[2] - janela[0]) / res)), int(round((janela[3] - janela[1]) / res))
    janela = (janela[0], janela[3] - nl * res, janela[0] + nc * res, janela[3])
    jg = janela_geo(janela, epsg, 0)
    if not mes:
        hoje = dt.date.today()
        a, m = meses_antes(hoje.year, hoje.month, 12)
        mes = mes_mais_limpo(_cenas(rede, jg, dt.date(a, m, 1), hoje, 40))
    modelo = gdal.GetDriverByName("MEM").Create("", nc, nl, 1, gdal.GDT_Byte)
    modelo.SetGeoTransform((janela[0], res, 0, janela[3], 0, -res))
    dentro = mascara(dentro_de, modelo)
    for alcance in (0, 1, 2, 3):
        inicio, fim = _faixa(mes, alcance)
        por_q = defaultdict(list)
        for c in _cenas(rede, jg, inicio, fim):
            por_q[c[0]].append(c)
        soma, peso = np.zeros((3, nl, nc), "f4"), np.zeros((nl, nc), "f4")
        reserva, usadas = np.zeros((3, nl, nc), "f4"), []
        ler = partial(_quadricula, rede, janela, epsg, res, _POR_QUADRICULA + 4 * alcance)
        with ThreadPoolExecutor(3) as grupo:
            for i, lida in enumerate(grupo.map(ler, [por_q[q] for q in sorted(por_q)])):
                avisar(f"Sentinel-2, {inicio:%m/%Y}: quadrícula {i + 1} de {len(por_q)}...")
                if lida is None:
                    continue
                l0, c0, img, sem, ha, cenas = lida
                usadas += cenas
                fatia = np.s_[l0:l0 + img.shape[1], c0:c0 + img.shape[2]]
                bom = ha & ~sem
                soma[(slice(None), *fatia)] += img * bom
                peso[fatia] += bom
                r = reserva[(slice(None), *fatia)]
                r[:] = np.where(ha & (r.max(0) == 0), img, r)
        falta = float((dentro & (peso == 0)).sum() / max(dentro.sum(), 1))
        if falta <= 0.02 and usadas:
            break
    if not usadas:
        raise ErroAtlas("Nenhuma imagem Sentinel-2 pôde ser lida no período.")
    img = np.where(peso > 0, soma / np.maximum(peso, 1), reserva)
    gravar_rgb(os.path.join(pasta, "dados", "raster", nome + ".tif"), realcar(img, dentro),
               janela, epsg, res)
    return {"mes": mes, "inicio": str(inicio), "fim": str(fim), "cenas": len(usadas),
            "celula_m": res, "sem_observacao_limpa_pct": round(100 * falta, 2)}


def esri(rede, lon, lat):
    """Data e resolução da imagem da Esri no ponto, e a prova de que o serviço responde.

    A imagem não é baixada: o QGIS a lê ao vivo, como fundo (os termos da Esri não preveem cópia do mosaico).
    """
    d = 0.01
    q = urlencode({"f": "json", "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "sr": 4326,
                   "layers": "all:0", "tolerance": 1, "imageDisplay": "400,400,96", "returnGeometry": "false",
                   "mapExtent": f"{lon - d},{lat - d},{lon + d},{lat + d}"})
    r = {"data": "", "celula_m": None}
    achados = rede.ler_json(f"{ESRI}/identify?{q}", validade=86400).get("results")
    if achados is None:
        raise ErroAtlas("O serviço de imagens da Esri não respondeu como esperado.")
    for a in (x.get("attributes", {}) for x in achados[:1]):
        data = str(a.get("DATE (YYYYMMDD)") or "")
        if re.fullmatch(r"\d{8}", data):
            r["data"] = f"{data[:4]}-{data[4:6]}-{data[6:]}"
        try:
            r["celula_m"] = float(a.get("RESOLUTION (M)"))
        except (TypeError, ValueError):
            pass
    return r
