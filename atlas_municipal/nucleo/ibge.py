"""IBGE: municípios, malhas, bases cartográficas e estatísticas."""
import csv
import io
import re
import zipfile
from urllib.parse import quote, urlencode

from osgeo import ogr

from . import ErroAtlas
from .geo import ler_geojson

API = "https://servicodados.ibge.gov.br/api"
WFS = "https://geoservicos.ibge.gov.br/geoserver/ows"
SETORES = ("https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/"
           "malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/setores/shp/UF/"
           "{uf}_setores_CD2022.zip")
BASICO = ("https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/"
          "Agregados_por_Setores_Censitarios/Agregados_por_Setor_csv/"
          "Agregados_por_setores_basico_BR_20260520.zip")
_PAGINA = 10000


def estados(rede):
    """[(código, sigla, nome)] em ordem alfabética."""
    d = rede.ler_json(f"{API}/v1/localidades/estados?orderBy=nome")
    return [(int(e["id"]), str(e["sigla"]), str(e["nome"])) for e in d]


def municipios(rede, uf):
    """[(código, nome)] dos municípios do estado."""
    d = rede.ler_json(f"{API}/v1/localidades/estados/{int(uf)}/municipios?orderBy=nome")
    return [(int(m["id"]), str(m["nome"])) for m in d]


def malha(rede, local, divisao, qualidade="intermediaria"):
    """Malha territorial: `local` como 'paises/BR' ou 'estados/31'."""
    q = urlencode({"formato": "application/vnd.geo+json", "qualidade": qualidade,
                   "intrarregiao": divisao})
    return ler_geojson(rede.baixar(f"{API}/v3/malhas/{local}?{q}"))


def wfs(rede, camada, janela):
    """Feições de uma camada na janela (graus, SIRGAS 2000)."""
    x0, y0, x1, y1 = janela
    feicoes, inicio = [], 0
    while True:
        q = urlencode({
            "service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": camada,
            "outputFormat": "application/json", "srsName": "EPSG:4674", "count": _PAGINA,
            "startIndex": inicio,
            "bbox": f"{y0:.5f},{x0:.5f},{y1:.5f},{x1:.5f},urn:ogc:def:crs:EPSG::4674"})
        novas = ler_geojson(rede.baixar(f"{WFS}?{q}"))
        feicoes += novas
        inicio += _PAGINA
        if len(novas) < _PAGINA:
            return feicoes


def _valor(v):
    """Número do SIDRA; '-' é zero e '..', '...' e 'X' são ausência de dado."""
    if v == "-":
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def tabela(rede, numero, variavel, locais, classes="", periodo="-1"):
    """[(código do local, categoria, período, valor)] de uma tabela do SIDRA."""
    q = f"localidades={quote(f'N6[{locais}]')}"
    if classes:
        q += "&classificacao=" + quote(classes)
    d = rede.ler_json(f"{API}/v3/agregados/{numero}/periodos/{periodo}/variaveis/{variavel}?{q}")
    linhas = []
    try:
        for r in d[0]["resultados"] if d else []:
            nomes = tuple(n for c in r["classificacoes"] for n in c["categoria"].values())
            for s in r["series"]:
                for p, v in s["serie"].items():
                    linhas.append((int(s["localidade"]["id"]), nomes, p, _valor(v)))
    except (KeyError, TypeError, ValueError) as e:
        raise ErroAtlas(f"A tabela {numero} do IBGE veio em formato inesperado.") from e
    return linhas


def historia(rede, codigo):
    """Histórico, formação administrativa e gentílico, em texto simples."""
    d = rede.ler_json(f"{API}/v1/biblioteca?aspas=3&codmun={str(codigo)[:6]}")
    r = next(iter(d.values()), {}) if isinstance(d, dict) else {}
    return {k: limpar(r.get(c)) for k, c in (("historico", "HISTORICO"),
            ("formacao", "FORMACAO_ADMINISTRATIVA"), ("gentilico", "GENTILICO"))}


def limpar(texto):
    """Texto simples a partir de conteúdo da web: sem marcação nem controles."""
    from html import unescape
    t = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", " ", str(texto or ""))
    t = re.sub(r"(?i)<br\s*/?>|</p>", "\n", t)
    t = unescape(re.sub(r"<[^>]*>", " ", t)).replace("\r", "\n")
    t = re.sub(r"</?[a-zA-Z][^>]*>", " ", t)  # marcação que veio escondida como texto
    t = "".join(c for c in t if c == "\n" or c.isprintable())
    return "\n".join(li for li in (re.sub(r"\s+", " ", x).strip() for x in t.split("\n")) if li)


def setores(rede, uf, codigo):
    """Setores censitários do município, com população do Censo 2022."""
    zip_remoto = "/vsizip/" + rede.raster(SETORES.format(uf=uf))
    try:
        ds = ogr.Open(f"{zip_remoto}/{uf}_setores_CD2022.shp")
        camada = ds.GetLayer()
        camada.SetAttributeFilter(f"CD_MUN='{int(codigo)}'")
        geos = {re.sub(r"\D", "", f["CD_SETOR"]): (f.GetGeometryRef().Clone(), f["SITUACAO"] or "",
                                                 float(f["AREA_KM2"] or 0))
                for f in camada if f.GetGeometryRef()}
    except (RuntimeError, AttributeError, KeyError) as e:
        raise ErroAtlas("Os setores censitários do IBGE não puderam ser lidos.") from e
    pop = {}
    with zipfile.ZipFile(io.BytesIO(rede.baixar(BASICO))) as z:
        nome = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(nome) as f:
            linhas = csv.reader(io.TextIOWrapper(f, "latin-1"), delimiter=";")
            i = next(linhas).index("v0001")
            alvo = str(int(codigo))
            for li in linhas:
                if li[0].startswith(alvo):
                    pop[re.sub(r"\D", "", li[0])] = _valor(li[i])
    return [(g, {"SETOR": k, "SITUACAO": s, "POP": int(pop.get(k) or 0),
                 "DENS": round((pop.get(k) or 0) / a, 1) if a else 0.0})
            for k, (g, s, a) in geos.items()]


def malha_municipio(rede, codigo):
    """Contorno simplificado, só para achar a posição e o tamanho."""
    q = urlencode({"formato": "application/vnd.geo+json", "qualidade": "minima"})
    f = ler_geojson(rede.baixar(f"{API}/v3/malhas/municipios/{int(codigo)}?{q}"))
    if not f:
        raise ErroAtlas("O IBGE não devolveu o contorno deste município.")
    return f[0][0]
