"""O conteúdo do atlas: um único JSON, sem caminhos do computador, pronto para a web."""
import datetime as dt
import json
import os
import re
import unicodedata

LICENCA = {"nome": "CC BY-NC-SA 4.0",
           "url": "https://creativecommons.org/licenses/by-nc-sa/4.0/deed.pt-br"}
TEXTO_LICENCA = """{titulo}

Os mapas, os textos próprios e a montagem deste atlas estão sob a licença
Creative Commons Atribuição-NãoComercial-CompartilhaIgual 4.0 Internacional (CC BY-NC-SA 4.0).
{url}

Você pode usar, copiar e adaptar, desde que cite a autoria, não venda e mantenha a mesma licença.

Os dados, as imagens de satélite, os textos e as fotografias de terceiros mantêm a licença de
origem, indicada no atlas e em atlas.json. Algumas delas permitem outros usos.
"""

# chave: (nome, crédito para o rodapé, licença ou condição, endereço)
FONTES = {
    "malhas": ("IBGE, malhas territoriais", "IBGE, malhas territoriais", "uso com citação da fonte",
               "https://servicodados.ibge.gov.br/api/docs/malhas"),
    "bc250": ("IBGE, Base Cartográfica Contínua do Brasil 1:250.000 (BC250), 2025",
              "IBGE, BC250, 2025 (1:250.000)", "uso com crédito ao IBGE; consultar o IBGE para venda",
              "https://www.ibge.gov.br/geociencias/cartas-e-mapas/bases-cartograficas-continuas/"
              "15759-brasil.html"),
    "bcim": ("IBGE, Base Cartográfica Contínua do Brasil ao Milionésimo (BCIM)",
             "IBGE, BCIM (1:1.000.000)", "uso com crédito ao IBGE; consultar o IBGE para venda",
             "https://www.ibge.gov.br/geociencias/cartas-e-mapas/bases-cartograficas-continuas/"
             "15759-brasil.html"),
    "bdia": ("IBGE, Banco de Dados e Informações Ambientais (BDiA), com a simbologia oficial de 2026",
             "IBGE, BDiA (1:250.000)",
             "uso com citação da fonte", "https://bdiaweb.ibge.gov.br/"),
    "biomas": ("IBGE, Biomas do Brasil 1:250.000", "IBGE, Biomas (1:250.000)",
               "uso com citação da fonte", "https://www.ibge.gov.br/geociencias/"
               "informacoes-ambientais/vegetacao/15842-biomas.html"),
    "clima": ("IBGE, Mapa de Clima do Brasil 1:5.000.000, com as cores da edição de 2002",
              "IBGE, Clima (1:5.000.000)",
              "uso com citação da fonte", "https://www.ibge.gov.br/geociencias/"
              "informacoes-ambientais/climatologia/15817-clima.html"),
    "censo": ("IBGE, Censo Demográfico 2022", "IBGE, Censo Demográfico 2022",
              "uso com citação da fonte", "https://sidra.ibge.gov.br/pesquisa/censo-demografico/"
              "demografico-2022"),
    "economia": ("IBGE: PIB dos Municípios, Cadastro Central de Empresas, Produção Agrícola "
                 "Municipal e Pesquisa da Pecuária Municipal", "IBGE, SIDRA",
                 "uso com citação da fonte", "https://sidra.ibge.gov.br/"),
    "historia": ("IBGE, Biblioteca: histórico dos municípios", "IBGE, Biblioteca",
                 "uso com citação da fonte", "https://cidades.ibge.gov.br/"),
    "anadem": ("ANADEM v1, modelo digital de terreno de 30 m, UFRGS e ANA (Laipelt e outros, 2024)",
               "ANADEM v1, UFRGS/ANA, 30 m (Laipelt e outros, 2024)", "acesso livre, com citação",
               "https://www.ufrgs.br/hge/anadem-modelo-digital-de-terreno-mdt/"),
    "worldcover": ("ESA WorldCover 10 m 2021 v200 (doi:10.5281/zenodo.7254221)",
                   "© ESA WorldCover project / Contains modified Copernicus Sentinel data (2021) "
                   "processed by ESA WorldCover consortium", "CC BY 4.0",
                   "https://worldcover2021.esa.int/"),
    "mapbiomas": ("MapBiomas, mapas anuais de cobertura e uso da terra (arquivo informado)",
                  "Projeto MapBiomas (arquivo informado pelo usuário)", "CC BY 4.0",
                  "https://brasil.mapbiomas.org/"),
    "urbanas": ("IBGE, Áreas Urbanizadas do Brasil, 2022", "IBGE, Áreas Urbanizadas, 2022",
                "uso com citação da fonte", "https://www.ibge.gov.br/geociencias/cartas-e-mapas/"
                "redes-geograficas/15789-areas-urbanizadas.html"),
    "sentinel2": ("Copernicus Sentinel-2, mediana calculada por esta extensão",
                  "Contains modified Copernicus Sentinel data", "uso livre com crédito",
                  "https://sentinels.copernicus.eu/"),
    "esri": ("Esri, World Imagery, usada como imagem de fundo, sem cópia nos dados do atlas",
             "Esri, Vantor, Earthstar Geographics, and the GIS User Community. Map image is the intellectual "
             "property of Esri and is used herein under license. Copyright © {ano} Esri and its licensors. "
             "All rights reserved",
             "todos os direitos reservados; mapa estático com crédito para uso pessoal, interno, acadêmico ou de "
             "governo; outros usos pedem permissão da Esri",
             "https://doc.esri.com/en/arcgis-online/latest/reference/static-maps.html"),
}
SECOES = [  # chave, título
    ("historia", "História"), ("geografia", "Geografia física"), ("populacao", "População"),
    ("economia", "Economia"), ("personalidades", "Personalidades"),
    ("curiosidades", "Fatos curiosos")]


def nome_arquivo(texto):
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "_", t).strip("_") or "municipio"


def num(v, casas=0):
    """Número no padrão brasileiro."""
    if v is None:
        return "sem dado"
    return f"{v:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def reais(milhares):
    """Valor em mil reais, por extenso: 'R$ 23,27 bilhões'."""
    v, nome = (milhares / 1e6, "bilhões") if milhares >= 1e6 else (milhares / 1e3, "milhões")
    return f"R$ {num(v, 2 if nome == 'bilhões' else 1)} {nome}"


class Atlas:
    """Conteúdo de um atlas. `d` é o dicionário gravado em atlas.json."""

    def __init__(self, pasta, dados=None):
        self.pasta = pasta
        self.d = {"formato": 1, "municipio": {}, "licenca": LICENCA, "folha": {}, "autor": "",
                  "numeros": {}, "relevo": {}, "uso_solo": [], "temas": {}, "satelite": {},
                  "sede": {}, "centro": {}, "textos": {}, "fotos": [], "simbolos": {}, "camadas": [], "mapas": [],
                  "fontes": {}, "falhas": [], **(dados or {})}

    def __getitem__(self, k):
        return self.d[k]

    def __setitem__(self, k, v):
        self.d[k] = v

    def caminho(self, *p):
        return os.path.join(self.pasta, *p)

    @classmethod
    def abrir(cls, pasta):
        """Atlas já gravado na pasta, ou None."""
        try:
            with open(os.path.join(pasta, "atlas.json"), encoding="utf-8") as f:
                d = json.load(f)
            if (d.get("sede") or {}).get("fonte") == "cbers":  # imagem que só a versão 1.0.0 usava
                d["sede"] = {}
                d["fontes"].pop("cbers", None)
            return cls(pasta, d) if d.get("formato") == 1 and d["municipio"].get("codigo") else None
        except (OSError, ValueError, KeyError, AttributeError):
            return None

    def citar(self, *chaves):
        """Registra as fontes de fato usadas."""
        for c in chaves:
            nome, credito, licenca, url = FONTES[c]
            self["fontes"][c] = {"nome": nome, "credito": credito.format(ano=dt.date.today().year), "licenca": licenca, "url": url,
                                 "acesso": dt.date.today().isoformat()}

    def rascunho(self, chave, texto, fonte):
        """Texto sugerido. Nunca substitui o que a pessoa já editou ou validou."""
        t = self["textos"].get(chave)
        if t and (t["validado"] or t["editado"]):
            return
        self["textos"][chave] = {"texto": texto, "fonte": fonte, "validado": False, "editado": False}

    def salvar(self):
        os.makedirs(self.pasta, exist_ok=True)
        self["atualizado_em"] = dt.datetime.now().isoformat(timespec="seconds")
        alvo = self.caminho("atlas.json")
        with open(alvo + ".part", "w", encoding="utf-8") as f:
            json.dump(self.d, f, ensure_ascii=False, indent=1)
        os.replace(alvo + ".part", alvo)
        m = self["municipio"]
        with open(self.caminho("LICENCA.txt"), "w", encoding="utf-8") as f:
            f.write(TEXTO_LICENCA.format(titulo=f"Atlas de {m['nome']} ({m['uf']})", url=LICENCA["url"]))
