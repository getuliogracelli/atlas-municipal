"""Fotografias do Wikimedia Commons: só com licença livre reconhecida e autoria citada."""
import os
import re
import time
from urllib.parse import quote, unquote, urlencode

from . import ErroAtlas
from .atlas import nome_arquivo
from .ibge import limpar

COMMONS = "https://commons.wikimedia.org/w/api.php"
SPARQL = "https://query.wikidata.org/sparql"
_LIVRE = re.compile(r"^(public domain|pd\b|cc0|cc[ -]by([ -]sa)?[ -]\d)", re.I)
_PROIBIDA = re.compile(r"\b(nc|nd)\b", re.I)
_TIPOS = {"image/jpeg": ".jpg", "image/png": ".png"}


LINGUAS = {"en": "inglês", "es": "espanhol", "fr": "francês", "de": "alemão", "it": "italiano"}
_PALAVRAS = {  # palavras comuns que quase só aparecem em cada língua
    "pt": "do da dos das no na nos nas em ao à às pelo pela com uma um os as é são não igreja rua praça "
          "vista cidade prédio município estação antiga antigo".split(),
    "en": "the of in and at from on with by is was this that view church street building city town river "
          "near old station square airport university".split(),
    "es": "el la los las del en y una con por iglesia calle ciudad edificio vista desde estación".split(),
    "fr": "le la les des du et dans sur une avec vue église rue ville gare".split(),
    "de": "der die das und im von mit am ein eine blick kirche straße stadt bahnhof".split(),
    "it": "il lo gli della del di nel nella e con una chiesa via città veduta stazione".split()}


def lingua(texto):
    """Código da língua provável de uma legenda, ou '' se as palavras não bastarem para dizer."""
    palavras = re.findall(r"[^\W\d_]+", texto.lower())
    pontos = {k: sum(p in v for p in palavras) for k, v in _PALAVRAS.items()}
    pontos["pt"] += sum(bool(re.search("ão$|ões$|ç[aãoõ]|lh|nh", p)) for p in palavras)
    melhor = max(pontos.values())
    donas = [k for k, v in pontos.items() if v == melhor]
    return "" if not melhor else "pt" if "pt" in donas else donas[0]


def falta_traduzir(x):
    """A legenda está em outra língua e a pessoa ainda não a mudou nem decidiu mantê-la."""
    return bool(x.get("lingua")) and x["legenda"] == x.get("original") and not x.get("manter")


def _legenda(valor):
    """(texto, nome da língua se não for português), preferindo a versão em português do Commons."""
    declarada = ""
    if isinstance(valor, dict):
        opcoes = {k: v for k, v in valor.items() if k != "_type" and isinstance(v, str)}
        declarada = next((k for k in ("pt-br", "pt", "en", *opcoes) if k in opcoes), "")
        valor = opcoes.get(declarada, "")
    texto = re.sub(r"\s+([.,;:)])", r"\1", limpar(valor).replace("\n", " "))
    codigo = "pt" if declarada[:2] == "pt" else lingua(texto) or declarada[:2]
    return texto, "" if codigo in ("", "pt") else LINGUAS.get(codigo, "outra língua")


def licenca_livre(nome):
    return bool(_LIVRE.search(nome or "")) and not _PROIBIDA.search(nome or "")


def _api(rede, **q):
    return rede.ler_json(COMMONS + "?" + urlencode({"action": "query", "format": "json", **q}))


def item_wikidata(rede, codigo):
    """Categoria no Commons, brasão, bandeira e imagem do município."""
    q = (f'SELECT ?cat ?brasao ?bandeira WHERE {{ ?m wdt:P1585 "{int(codigo)}". '
         "OPTIONAL{?m wdt:P373 ?cat} OPTIONAL{?m wdt:P94 ?brasao} OPTIONAL{?m wdt:P41 ?bandeira} } LIMIT 1")
    d = rede.ler_json(f"{SPARQL}?query={quote(q)}", aceitar="application/sparql-results+json")
    linhas = d.get("results", {}).get("bindings", [])
    r = {k: v["value"] for k, v in linhas[0].items()} if linhas else {}
    return {k: "File:" + unquote(v.rsplit("/", 1)[-1]) if k != "cat" else v for k, v in r.items()}


def _ficha(p, largura_minima=0):
    """Metadados de uma imagem, ou None se não servir para o livro."""
    i = (p.get("imageinfo") or [{}])[0]
    bruto = {k: v.get("value") for k, v in (i.get("extmetadata") or {}).items() if isinstance(v, dict)}
    m = {k: _legenda(v)[0] if isinstance(v, dict) else limpar(v) for k, v in bruto.items()}
    licenca = m.get("LicenseShortName", "")
    if not licenca_livre(licenca) or i.get("width", 0) < largura_minima or not i.get("thumburl"):
        return None
    ano = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", m.get("DateTimeOriginal") or m.get("DateTime") or "")
    legenda, outra = _legenda(bruto.get("ImageDescription") or bruto.get("ObjectName") or "")
    autor = (m.get("Artist") or "").replace("\n", " ")
    if not autor or re.match(r"(unknown|not stated|not provided|anonymous|an[oô]nimo|desconhecido)", autor, re.I):
        autor = "Autoria desconhecida"
    if re.match(r"(public domain|pd\b)", licenca, re.I):
        licenca = "Domínio público"
    if not legenda:
        legenda, outra = _legenda(p["title"].split(":", 1)[-1].rsplit(".", 1)[0])
    return {"titulo": p["title"], "legenda": legenda[:300], "original": legenda[:300], "lingua": outra,
            "autor": autor[:120],
            "ano": int(ano[1]) if ano else None, "licenca": licenca,
            "licenca_url": m.get("LicenseUrl", ""), "fonte": "Wikimedia Commons",
            "pagina": i.get("descriptionurl", ""), "miniatura": i["thumburl"],
            "tipo": i.get("mime", ""), "arquivo": "", "usar": False}


_INFO = {"prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iilimit": 1, "iiextmetadatamultilang": 1,
         "iiextmetadatafilter": "LicenseShortName|LicenseUrl|Artist|DateTimeOriginal|DateTime|"
                                "ImageDescription|ObjectName"}


def buscar(rede, categoria, maximo=80):
    """Imagens da categoria do município e das subcategorias diretas, antigas primeiro."""
    subs = [c["title"] for c in _api(rede, list="categorymembers", cmtitle=f"Category:{categoria}",
                                     cmtype="subcat", cmlimit=60)["query"]["categorymembers"]]
    # história e paisagem primeiro; pessoas e eventos no fim
    peso = re.compile(r"hist|geograph|architect|building|church|park|view|tourism|landscape", re.I)
    subs.sort(key=lambda s: 0 if peso.search(s) else 1)
    fichas = {}
    for cat in [f"Category:{categoria}", *subs[:7]]:
        if len(fichas) >= maximo:
            break
        time.sleep(1)  # o Commons limita pedidos seguidos
        try:
            d = _api(rede, generator="categorymembers", gcmtitle=cat, gcmtype="file", gcmlimit=30,
                     iiurlwidth=500, **_INFO)
        except ErroAtlas:
            if fichas:
                break
            raise
        for p in (d.get("query") or {}).get("pages", {}).values():
            f = _ficha(p, 900)
            if f and f["tipo"] in _TIPOS:
                fichas[f["titulo"]] = f
    return sorted(fichas.values(), key=lambda f: (f["ano"] or 9999, f["titulo"]))[:maximo]


def baixar(rede, pasta, titulo, largura=1600, nome=None):
    """Baixa a imagem para imagens/ e devolve a ficha com o caminho relativo, ou None."""
    d = _api(rede, titles=titulo, iiurlwidth=largura, **_INFO)
    p = next(iter((d.get("query") or {}).get("pages", {}).values()), {})
    f = _ficha(p) if p.get("title") else None
    if not f:
        return None
    dados = rede.baixar(f["miniatura"], limite=40_000_000)
    ext = ".jpg" if dados[:3] == b"\xff\xd8\xff" else ".png" if dados[:4] == b"\x89PNG" else None
    if ext is None:
        raise ErroAtlas(f"A imagem {titulo} chegou em formato inesperado.")
    rel = "imagens/" + (nome or nome_arquivo(titulo.split(":", 1)[-1].rsplit(".", 1)[0])[:60]) + ext
    os.makedirs(os.path.join(pasta, "imagens"), exist_ok=True)
    with open(os.path.join(pasta, rel), "wb") as a:
        a.write(dados)
    return {**f, "arquivo": rel}
