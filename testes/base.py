"""Apoio aos testes: QGIS sem janela, rede falsa e um município inventado na divisa de estado e de fuso."""
import json
import os
import re
import sys
import tempfile
from urllib.parse import parse_qs, unquote, urlsplit

import numpy as np
from osgeo import gdal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
gdal.UseExceptions()
# perfil próprio, para não tocar no perfil do usuário
os.environ["QGIS_CUSTOM_CONFIG_PATH"] = os.path.join(tempfile.gettempdir(), f"perfil_atlas_{os.getpid()}")
from qgis.core import QgsApplication  # noqa: E402

app = QgsApplication.instance() or QgsApplication([], True)
app.initQgis()

from atlas_municipal.nucleo import ErroAtlas  # noqa: E402
from atlas_municipal.nucleo.coleta import Coleta  # noqa: E402
from atlas_municipal.nucleo.geo import caixa, janela_geo, srs  # noqa: E402
from atlas_municipal.nucleo.satelite import gravar_rgb  # noqa: E402
from atlas_municipal.livro import estilo  # noqa: E402



def _fundo_local():
    """Sem internet nos testes: o mosaico da Esri vira um quadrado listrado no disco."""
    from qgis.PyQt.QtCore import QUrl
    c = os.path.join(tempfile.mkdtemp(), "q.png")
    m = gdal.GetDriverByName("MEM").Create("", 256, 256, 3)
    m.WriteArray(np.tile((np.arange(256) // 16 % 2 * 120 + 60).astype("u1"), (3, 256, 1)))
    gdal.GetDriverByName("PNG").CreateCopy(c, m)
    return "type=xyz&zmin=0&zmax=19&url=" + QUrl.fromLocalFile(c).toString()


estilo.MOSAICO_ESRI = _fundo_local()

COD, UF = 3100001, (31, "MG", "Minas Gerais")
X, Y = -42.0, -21.0  # limite entre os fusos 23 e 24
CAIXAS = {  # o alvo atravessa a linha entre os fusos; há vizinho em outro estado
    COD: ("Alvo do Sul", (X - 0.12, Y - 0.1, X + 0.08, Y + 0.1)),
    3100002: ("Vizinha Mineira", (X - 0.4, Y - 0.1, X - 0.12, Y + 0.1)),
    3300003: ("Vizinha Fluminense", (X - 0.4, Y - 0.4, X + 0.4, Y - 0.1)),
    3100004: ("Distante", (X + 0.2, Y + 0.12, X + 0.4, Y + 0.4))}


def quadrado(x0, y0, x1, y1):
    return {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}


def linha(*p):
    return {"type": "LineString", "coordinates": [list(c) for c in p]}


def colecao(itens):
    return json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": g, "properties": a} for g, a in itens]}).encode()


def _tema(campo, *nomes):
    n = len(nomes)
    return [(quadrado(X - 0.4 + 0.8 * i / n, Y - 0.4, X - 0.4 + 0.8 * (i + 1) / n, Y + 0.4), {campo: v})
            for i, v in enumerate(nomes)]


IDADES = [f"{i} a {i + 4} anos" for i in range(0, 100, 5)] + ["100 anos ou mais"]
TABELAS = {
    "4714": [((), 1200)], "6579": [((), 1300)], "9923": [(("Urbana",), 700), (("Rural",), 500)],
    "9514": [((s, i, "Total"), 30) for s in ("Homens", "Mulheres") for i in IDADES],
    "9605": [(("Branca",), 600), (("Parda",), 600)], "9543": [((), 91.5)], "4712": [((), 400)],
    "6803": [((), 80.1)], "6805": [((), 50.2)], "6892": [((), 70.3)], "5938": [((), 25000)],
    "9509": [((), 12)], "5457": [(("Café (em grão) Total",), 900), (("Total",), 900)],
    "3939": [(("Bovino",), 5000), (("Galináceos - total",), 100)]}


class RedeFalsa:
    """Responde como os serviços reais. `fora`: trechos de endereço que não respondem."""

    def __init__(self, pasta, fora=(), ferrovia=True):
        self.fora, self.ferrovia, self.pasta, self.pedidos = fora, ferrovia, pasta, []
        self.cancelado = lambda: False

    def baixar(self, url, corpo=None, **_):
        self.pedidos.append(url)
        if any(f in unquote(url) for f in self.fora):
            raise ErroAtlas("servidor de teste não respondeu (503).")
        r = self._responder(urlsplit(url), parse_qs(urlsplit(url).query))
        if r is None:
            raise ErroAtlas("servidor de teste não respondeu (404).")
        return r if isinstance(r, bytes) else json.dumps(r).encode()

    def ler_json(self, url, corpo=None, **_):
        return json.loads(self.baixar(url, corpo))

    def _responder(self, u, q):
        c = u.path
        if c.endswith("/estados"):
            return [{"id": 31, "sigla": "MG", "nome": "Minas Gerais"},
                    {"id": 33, "sigla": "RJ", "nome": "Rio de Janeiro"}]
        if c.endswith("/municipios") and "localidades" in c:
            return [{"id": k, "nome": n} for k, (n, _) in CAIXAS.items() if k // 100000 == 31]
        if c.endswith("World_Imagery/MapServer/identify"):
            return {"results": [{"attributes": {"DATE (YYYYMMDD)": "20250521", "RESOLUTION (M)": "0.34"}}]}
        if "malhas/municipios" in c:
            x0, y0, x1, y1 = CAIXAS[COD][1]  # o contorno simplificado é menor que o limite detalhado
            return colecao([(quadrado(x0 + 0.03, y0 + 0.02, x1, y1), {"codarea": str(COD)})])
        if "malhas/paises" in c:
            return colecao([(quadrado(-51, -23, -40, -14), {"codarea": "31"}),
                            (quadrado(-45, -25, -40, -23), {"codarea": "33"})])
        if "malhas/estados" in c:
            return colecao([(quadrado(*cx), {"codarea": str(k)}) for k, (_, cx) in CAIXAS.items()])
        if "biblioteca" in c:
            return {"310000": {"HISTORICO": "Fundada em 1800.<script>alert('x')</script> <b>Bela</b> [% 1+1 %] vila.",
                               "FORMACAO_ADMINISTRATIVA": "Elevada a município em 1900.",
                               "GENTILICO": "alvense"}}
        if "agregados" in c:
            tabela = re.search(r"agregados/(\d+)", c)[1]
            locais = re.findall(r"\d{7}", unquote(u.query))
            return [{"resultados": [
                {"classificacoes": [{"categoria": {str(i): n}} for i, n in enumerate(cat)],
                 "series": [{"localidade": {"id": lo}, "serie": {"2022": str(v)}} for lo in locais]}
                for cat, v in TABELAS[tabela]]}]
        if "ows" in c or "wfs" in c.lower():
            return colecao(self._camada(q["typeNames"][0]))
        return None

    def _camada(self, nome):
        n = nome.lower()
        if "municipio_a" in n:
            return [(quadrado(*cx), {"geocodigo": str(k), "nome": nm}) for k, (nm, cx) in CAIXAS.items()]
        if "cidade_p" in n:
            return [({"type": "Point", "coordinates": [(cx[0] + cx[2]) / 2, (cx[1] + cx[3]) / 2]},
                     {"geocodigo": str(k), "nome": nm}) for k, (nm, cx) in CAIXAS.items()]
        if "vila_p" in n:
            return []
        if "drenagem" in n:
            return [(linha((X - 0.3, Y), (X, Y + 0.02), (X + 0.3, Y)), {"nome": "Rio Alvo", "regime": "Permanente"}),
                    (linha((X, Y + 0.02), (X, Y + 0.3)), {"nome": None, "regime": "Temporário"})]
        if "massa_dagua" in n:
            return [(quadrado(X - 0.02, Y - 0.02, X, Y), {"nome": "Lagoa"})]
        if "rodoviario" in n:
            return [(linha((X - 0.3, Y + 0.05), (X + 0.3, Y + 0.05)), {
                "sigla": "BR-999", "jurisdicao": "Federal", "revestimento": "Pavimentado"})]
        if "ferroviario" in n:
            return [(linha((X - 0.3, Y - 0.05), (X + 0.3, Y - 0.05)), {"nome": "EF", "bitola": "Métrica"})] \
                if self.ferrovia else []
        if "geol_area" in n:
            return [(g, {**a, "letra_simb": s, "nm_tempo_g": t}) for (g, a), s, t in zip(
                _tema("nm_unidade", "Andrelândia", "Depósitos Aluvionares"), ("NPa", "Q2a"),
                ("Proterozoico Neoproterozoica", "Fanerozoico Cenozoica Quaternário Holoceno"))]
        if "pedo_area" in n:
            return _tema("legenda_2", "LATOSSOLO VERMELHO-AMARELO", "CAMBISSOLO HÁPLICO")
        if "areasurbanizadas" in n:  # duas partes vizinhas em volta da sede e um bairro distante
            return [(quadrado(X - 0.03, Y - 0.01, X, Y + 0.01), {"tipo": "Área urbanizada", "densidade": "Densa"}),
                    (quadrado(X + 0.001, Y - 0.01, X + 0.02, Y + 0.01), {"tipo": "Área urbanizada"}),
                    (quadrado(X + 0.06, Y + 0.08, X + 0.07, Y + 0.09), {"tipo": "Área urbanizada"})]
        return _tema("legenda", "Classe A", "Classe B") if n else None

    def raster(self, url):
        if any(f in url for f in self.fora) or not ("anadem" in url or "worldcover" in url):
            raise ErroAtlas("servidor de teste não respondeu (503).")
        c = os.path.join(self.pasta, "mdt.tif" if "anadem" in url else "uso.tif")
        if not os.path.exists(c):
            _raster(c, "anadem" in url)
        return c


def _raster(caminho, mdt):
    n, lado = 900, 1.0
    g = np.linspace(0, 1, n)
    a = (400 + 600 * g[None, :] * (1 + 0.3 * np.sin(20 * g[:, None]))).astype("f4") if mdt else \
        np.where(g[None, :] > 0.5, 10, 30).repeat(n, 0).astype("u1")
    ds = gdal.GetDriverByName("GTiff").Create(caminho, n, n, 1, gdal.GDT_Float32 if mdt else gdal.GDT_Byte)
    ds.SetGeoTransform((X - lado / 2, lado / n, 0, Y + lado / 2, 0, -lado / n))
    ds.SetProjection(srs(4326).ExportToWkt())
    ds.GetRasterBand(1).WriteArray(a)
    ds = None


def coletar(pasta, **k):
    """Coleta completa com a rede falsa; as imagens de satélite, que não existem nela, são inventadas."""
    a = Coleta(RedeFalsa(pasta, **k), pasta, UF, COD).executar()
    res = a["folha"]["escala"] * 0.0008
    x0, y0, x1, y1 = a["folha"]["janela"]
    img = np.full((3, int((y1 - y0) / res), int((x1 - x0) / res)), 120, "u1")
    gravar_rgb(a.caminho("dados", "raster", "sentinel2.tif"), img, a["folha"]["janela"], a["folha"]["epsg"], res)
    a["camadas"].append("sentinel2")
    a["satelite"] = {"mes": "2026-07", "inicio": "2026-07-01", "fim": "2026-07-31", "cenas": 9, "celula_m": 20,
                     "sem_observacao_limpa_pct": 0.0}
    a.citar("sentinel2")
    a.salvar()
    return a


__all__ = ["app", "caixa", "janela_geo"]
