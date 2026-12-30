"""Junta todas as fontes. A falha de uma não impede as outras."""
import os
import traceback
from collections.abc import Callable
from dataclasses import dataclass

from osgeo import ogr

from . import Cancelado, ErroAtlas, cores, fotos, ibge, relevo, satelite, textos
from .atlas import Atlas, nome_arquivo
from .geo import (GEO, caixa, epsg_utm, escala_para, gravar, janela_geo, janela_mapa, mancha, partes,
                  recortar, reprojetar)
from .rede import gdal_remoto

ESCALA_CENTRO, ESCALA_MINIMA = 25000, 15000
_DE = {"AC": "do", "AP": "do", "AM": "do", "CE": "do", "ES": "do", "MA": "do", "PA": "do", "PR": "do",
       "PI": "do", "RJ": "do", "RN": "do", "RS": "do", "TO": "do", "BA": "da", "PB": "da"}
MAXIMO = 16  # classes na legenda de um tema
OUTRAS = "Outras unidades"


def _frase(t):
    t = (t or "").strip()
    return t[:1].upper() + t[1:].lower() if t.isupper() else t


def _plural(nome, chave):
    return nome + "s" if chave == "rebanhos" and nome.endswith("o") else nome


def _geologia(a):
    """'NPa - Andrelândia (Neoproterozoica)': a cor é a da idade; a sigla distingue as unidades."""
    nome, sigla, idade = a.get("nm_unidade"), a.get("letra_simb"), (a.get("nm_tempo_g") or "").split()
    return f"{sigla} - {nome} ({idade[-1]})" if nome and sigla and idade else nome


@dataclass(frozen=True)
class Tema:
    camada: str
    fonte: str
    classe: Callable  # atributos -> nome na legenda
    cor: Callable  # atributos -> nome na tabela oficial de cores
    sigla: str = ""  # atributo escrito sobre o mapa


TEMAS = {
    "geologia": Tema("BDIA:geol_area", "bdia", _geologia, lambda a: a.get("nm_tempo_g"), "letra_simb"),
    "geomorfologia": Tema("BDIA:geom_area", "bdia", lambda a: a.get("nm_unidade"), lambda a: a.get("legenda")),
    "solos": Tema("BDIA:pedo_area", "bdia", lambda a: _frase(a.get("legenda_2")), lambda a: a.get("legenda_2")),
    "vegetacao": Tema("BDIA:vege_area", "bdia", lambda a: a.get("legenda_2"), lambda a: a.get("legenda_2")),
    "bioma": Tema("CREN:lm_bioma_250", "biomas", lambda a: a.get("bioma"), lambda a: a.get("bioma")),
    "clima": Tema("CREN:clima_5000", "clima", lambda a: a.get("desc_compl"),
                  lambda a: cores.regime(a.get("desc_compl"))),
}


class Coleta:
    def __init__(self, rede, pasta_base, estado, codigo, mes=None, imagem="esri", mapbiomas=None,
                 avisar=lambda _: None):
        self.rede, self.avisar = rede, avisar
        self.uf, self.sigla, self.estado = estado
        self.codigo, self.mes, self.imagem, self.mapbiomas = codigo, mes, imagem, mapbiomas
        self.base = pasta_base

    def executar(self):
        with gdal_remoto():
            self.limites()
            for titulo, passo in (
                    ("Situação no Brasil e no estado", self.situacao), ("Sede e vilas", self.sedes),
                    ("Relevo", self.relevo), ("Hidrografia", self.hidrografia),
                    ("Rodovias e ferrovias", self.vias), ("Uso do solo", self.uso),
                    *((f"Tema: {t}", lambda t=t: self.tema(t)) for t in TEMAS),
                    ("População", self.populacao), ("Censo: idade e cor", self.censo),
                    ("Censo: domicílios", self.domicilios), ("Setores censitários", self.setores),
                    ("Economia", self.economia), ("Imagem do município", self.sentinel),
                    ("Área urbana", self.area_urbana), ("Imagem da sede", self.imagem_sede),
                    ("Brasão e fotografias", self.fotografias),
                    ("Textos", self.textos)):
                self.tentar(titulo, passo)
            self.a.salvar()
        return self.a

    def tentar(self, titulo, passo):
        if self.rede.cancelado():
            raise Cancelado()
        self.avisar(f"{titulo}...")
        try:
            passo()
        except Cancelado:
            raise
        except ErroAtlas as e:
            self.a["falhas"].append({"item": titulo, "motivo": str(e)})
        except Exception as e:  # noqa: BLE001 - uma fonte com defeito não derruba o atlas
            traceback.print_exc()
            self.a["falhas"].append({"item": titulo, "motivo": f"resposta inesperada ({type(e).__name__})"})

    def camada(self, nome, feicoes, dimensao, fonte):
        """Grava e registra a camada; sem feições, ela não existe para o atlas."""
        if nome in self.a["camadas"]:
            self.a["camadas"].remove(nome)
        if feicoes:
            gravar(self.pasta, nome, feicoes, dimensao)
            self.a["camadas"].append(nome)
            self.a.citar(fonte)

    def limites(self):
        """Limite, escala e janela. Sem isso não há atlas: a falha aqui interrompe."""
        self.avisar("Limites do município...")
        siglas = {u: s for u, s, _ in ibge.estados(self.rede)}
        # o contorno simplificado localiza o município; a folha é ajustada ao limite detalhado
        todos = self._enquadrar(ibge.malha_municipio(self.rede, self.codigo))
        todos = self._enquadrar(todos[self.codigo][0])
        self.alvo, nome = todos[self.codigo]
        self.alvo_utm = reprojetar(self.alvo, GEO, self.epsg)
        self.pasta = os.path.join(self.base, f"{nome_arquivo(nome)}_{self.sigla}")
        os.makedirs(self.pasta, exist_ok=True)
        self.a = Atlas.abrir(self.pasta) or Atlas(self.pasta)
        self.a["falhas"], self.a["mapas"], self.a["fontes"] = [], [], {}
        self.a["camadas"], self.a["temas"], self.a["numeros"] = [], {}, {}
        perto = self.alvo.Buffer(0.0008)
        self.vizinhos = sorted((c for c, (g, _) in todos.items()
                                if c != self.codigo and g.Intersects(perto)), key=lambda c: todos[c][1])
        self.todos = {c: (g, n, siglas.get(c // 100000, "")) for c, (g, n) in todos.items()}
        self.a["municipio"] = {
            "codigo": self.codigo, "nome": nome, "uf": self.sigla, "estado": self.estado,
            "de_estado": f"{_DE.get(self.sigla, 'de')} {self.estado}" if self.sigla != "DF" else "do DF",
            "area_km2": round(self.alvo_utm.GetArea() / 1e6, 2),
            "vizinhos": [{"codigo": c, "nome": self.todos[c][1], "uf": self.todos[c][2]}
                         for c in self.vizinhos]}
        self.a["folha"] = {"epsg": self.epsg, "escala": self.escala, "janela": self.janela}
        self.gravar_municipios({})
        self.camada("municipio", [(self.alvo, {"COD": self.codigo, "NOME": nome, "UF": self.sigla})],
                    2, "bc250")

    def _enquadrar(self, contorno):
        """Define fuso, escala e janela pelo contorno e lê os municípios dela: {código: (área, nome)}."""
        c = contorno.Centroid()
        self.epsg = epsg_utm(c.GetX(), c.GetY())
        x0, x1, y0, y1 = reprojetar(contorno, GEO, self.epsg).GetEnvelope()
        self.escala = escala_para(x1 - x0, y1 - y0)
        self.janela = janela_mapa((x0 + x1) / 2, (y0 + y1) / 2, self.escala)
        self.jg = janela_geo(self.janela, self.epsg)
        todos = {}
        for g, a in ibge.wfs(self.rede, "CCAR:BC250_2025_lml_municipio_a", self.jg):
            cod = str(a.get("geocodigo") or "")
            if cod.isdigit() and len(cod) == 7:
                p = partes(g if g.IsValid() else g.MakeValid(), 2)
                if p:
                    todos[int(cod)] = p, a.get("nome") or ""
        if self.codigo not in todos:
            raise ErroAtlas("O IBGE não devolveu o limite deste município.")
        return todos

    def gravar_municipios(self, pop):
        area = caixa(*self.jg)
        fs = []
        for c, (g, n, uf) in self.todos.items():
            km2 = reprojetar(g, GEO, self.epsg).GetArea() / 1e6
            fs.append((g, {"COD": c, "NOME": n, "UF": uf, "POP": int(pop.get(c) or 0),
                           "DENS": round((pop.get(c) or 0) / km2, 1) if km2 else 0.0,
                           "VIZINHO": int(c in self.vizinhos), "ALVO": int(c == self.codigo)}))
        fs = [(r, a) for g, a in fs for r, _ in recortar([(g, None)], area, 2)]
        self.camada("municipios", fs, 2, "bc250")

    def situacao(self):
        ufs = ibge.estados(self.rede)
        nomes = {u: (s, n) for u, s, n in ufs}
        fs = [(g, {"COD": int(a["codarea"]), "UF": nomes[int(a["codarea"])][0],
                   "NOME": nomes[int(a["codarea"])][1], "ALVO": int(int(a["codarea"]) == self.uf)})
              for g, a in ibge.malha(self.rede, "paises/BR", "UF")]
        self.camada("estados", fs, 2, "malhas")
        fs = [(g, {"COD": int(a["codarea"]), "ALVO": int(int(a["codarea"]) == self.codigo)})
              for g, a in ibge.malha(self.rede, f"estados/{self.uf}", "municipio")]
        self.camada("municipios_estado", fs, 2, "malhas")

    def sedes(self):
        cidades = [(g, a) for g, a in ibge.wfs(self.rede, "CCAR:BC250_2025_lml_cidade_p", self.jg)]
        vilas = [(g, a) for g, a in ibge.wfs(self.rede, "CCAR:BC250_2025_lml_vila_p", self.jg)
                 if str(a.get("geocodigo") or "").startswith(str(self.codigo))]
        alvo = str(self.codigo)
        fs = [(partes(g, 0), {"NOME": a.get("nome") or "", "TIPO": t,
                              "ALVO": int(str(a.get("geocodigo") or "") == alvo)})
              for t, grupo in (("Cidade", cidades), ("Vila", vilas)) for g, a in grupo]
        self.camada("localidades", [f for f in fs if f[0]], 0, "bc250")
        ponto = next((g for g, a in fs if g and a["ALVO"]), None)
        if ponto:
            p = ponto.GetGeometryRef(0)
            self.a["municipio"]["sede"] = [round(p.GetX(), 6), round(p.GetY(), 6)]

    def relevo(self):
        self.a["relevo"] = {}
        self.a["relevo"] = relevo.relevo(self.rede, self.pasta, self.janela, self.epsg, self.escala,
                                         self.alvo_utm)
        self.a["camadas"] += [c for c in ("mdt", "sombreado", "declividade") if c not in self.a["camadas"]]
        if self.a["relevo"]["curvas"]:
            self.a["camadas"].append("curvas_nivel")
        self.a.citar("anadem")

    @property
    def base_carto(self):
        """Base compatível com a escala: BC250, ou BCIM para municípios muito grandes."""
        return "bcim" if self.escala >= 1_000_000 else "bc250"

    def _base(self, nome):
        novo, antigo = {"rio": ("hid_trecho_drenagem_l", "Trecho_Drenagem_L"),
                        "massa": ("hid_massa_dagua_a", "Massa_Dagua_A"),
                        "rodovia": ("rod_trecho_rodoviario_l", "Trecho_Rodoviario_L"),
                        "ferrovia": ("fer_trecho_ferroviario_l", "Trecho_Ferroviario_L")}[nome]
        camada = f"CCAR:BC250_2025_{novo}" if self.base_carto == "bc250" else f"CCAR:BCIM_{antigo}"
        return ibge.wfs(self.rede, camada, self.jg)

    def hidrografia(self):
        area = caixa(*self.jg)
        rios = recortar(self._base("rio"), area, 1)
        extensao = {}
        for g, a in recortar([f for f in rios if f[1].get("nome")], self.alvo, 1):
            extensao[a["nome"]] = extensao.get(a["nome"], 0) + reprojetar(g, GEO, self.epsg).Length()
        self.a["municipio"]["rios"] = sorted(extensao, key=lambda r: -extensao[r])[:20]
        self.camada("rios", [(g, {"NOME": a.get("nome") or "", "REGIME": a.get("regime") or "",
                                  "PRINCIPAL": int((a.get("nome") or "").startswith("Rio "))})
                             for g, a in rios], 1, self.base_carto)
        self.camada("massas_dagua", [(g, {"NOME": a.get("nome") or ""})
                                     for g, a in recortar(self._base("massa"), area, 2)], 2, self.base_carto)

    def vias(self):
        area = caixa(*self.jg)

        def classe(a):
            j = " ".join(str(a.get(c) or "") for c in ("jurisdicao", "administracao"))
            return next((n for n in ("Federal", "Estadual", "Municipal") if n in j), "Outra")

        def piso(a):
            r = a.get("revestimento") or a.get("tipopavimentacao") or ""
            return "pavimentada" if r.startswith("Pavimentado") else "sem pavimento ou sem informação"

        self.camada("rodovias", [(g, {"CLASSE": classe(a), "PISO": piso(a),
                                      "TIPO": f"{classe(a)}, {piso(a)}",
                                      "SIGLA": (a.get("sigla") or a.get("codtrechorodov") or "").strip()})
                                 for g, a in recortar(self._base("rodovia"), area, 1)], 1, self.base_carto)
        self.camada("ferrovias", [(g, {"NOME": a.get("nome") or "", "BITOLA": a.get("bitola") or ""})
                                  for g, a in recortar(self._base("ferrovia"), area, 1)], 1, self.base_carto)

    def uso(self):
        self.a["uso_solo"] = []
        self.a["uso_solo"] = relevo.uso_solo(self.rede, self.pasta, self.janela, self.epsg, self.escala,
                                             self.alvo_utm, self.mapbiomas)
        self.a["camadas"].append("uso_solo")
        fonte = "mapbiomas" if self.mapbiomas else "worldcover"
        self.a["fonte_uso"] = fonte
        self.a.citar(fonte)

    def tema(self, chave):
        """Classes de um tema, com as cores oficiais do IBGE e na ordem da legenda oficial."""
        t = TEMAS[chave]
        fs = recortar(ibge.wfs(self.rede, t.camada, self.jg), self.alvo, 2)
        area, cor, original = {}, {}, {}
        for i, (g, a) in enumerate(fs):
            c = (t.classe(a) or "Sem informação").strip()[:200]
            km2 = reprojetar(g, GEO, self.epsg).GetArea() / 1e6
            area[c] = area.get(c, 0) + km2
            cor.setdefault(c, cores.cor(chave, t.cor(a)))
            if a.get("nm_pretet"):  # vegetação antes do uso humano
                original[a["nm_pretet"]] = original.get(a["nm_pretet"], 0) + km2
            fs[i] = g, {"CLASSE": c, "SIGLA": a.get(t.sigla) or ""}
        if not fs:
            return
        total = sum(area.values())
        ordem = sorted(area, key=lambda c: -area[c])
        mantidas = ordem if len(ordem) <= MAXIMO else ordem[:MAXIMO - 1]
        resumo = [{"classe": c, "cor": cor[c][1], "pct": round(100 * area[c] / total, 1)}
                  for c in sorted(mantidas, key=lambda c: (cor[c][0], c))]
        if len(mantidas) < len(ordem):
            resumo.append({"classe": OUTRAS, "cor": cores.SEM_COR,
                           "pct": round(100 * sum(area[c] for c in ordem[len(mantidas):]) / total, 1)})
        self.a["temas"][chave] = resumo
        if chave == "vegetacao":
            self.a["vegetacao_original"] = [{"classe": c, "pct": round(100 * v / total, 1)}
                                            for c, v in sorted(original.items(), key=lambda x: -x[1])]
        for _, a in fs:
            if a["CLASSE"] not in mantidas:
                a["CLASSE"] = OUTRAS
        self.camada(chave, fs, 2, t.fonte)

    def _um(self, numero, variavel, classes="", periodo="-1"):
        """[(categoria, período, valor)] só do município."""
        return [(n, p, v) for _, n, p, v in
                ibge.tabela(self.rede, numero, variavel, self.codigo, classes, periodo)]

    def populacao(self):
        n = self.a["numeros"]
        linhas = ibge.tabela(self.rede, 4714, 93, ",".join(map(str, sorted(self.todos))), periodo="2022")
        pop = {c: v for c, _, _, v in linhas if v}
        self.gravar_municipios(pop)
        self.a.citar("censo")
        if pop.get(self.codigo):
            n["populacao"] = int(pop[self.codigo])
            n["densidade"] = round(pop[self.codigo] / self.a["municipio"]["area_km2"], 2)
        for v in self.a["municipio"]["vizinhos"]:
            v["populacao"] = int(pop.get(v["codigo"]) or 0)
        for _, ano, v in self._um(6579, 9324):
            if v:
                n["estimativa"] = {"ano": ano, "valor": int(v)}
        n["situacao"] = {c[0]: v for c, _, v in self._um(9923, 93, "1[1,2]", "2022")}

    def censo(self):
        n = self.a["numeros"]
        idades = "93070,93084,93085,93086,93087,93088,93089,93090,93091,93092,93093,93094,93095,93096,93097,93098,49108,49109,60040,60041,6653"
        piramide = {}
        for (sexo, idade, *_), _, v in self._um(9514, 93, f"2[4,5]|287[{idades}]|286[113635]", "2022"):
            piramide.setdefault(idade, {})[sexo] = v or 0
        n["piramide"] = [{"idade": i, "homens": s.get("Homens", 0), "mulheres": s.get("Mulheres", 0)}
                         for i, s in piramide.items()]
        n["cor"] = {c[0]: v or 0 for c, _, v in self._um(9605, 93, "86[2776,2777,2778,2779,2780]", "2022")}
        for _, _, v in self._um(9543, 2513, "2[6794]|86[95251]|287[100362]", "2022"):
            n["alfabetizacao"] = v
        self.a.citar("censo")

    def domicilios(self):
        n = self.a["numeros"]
        for chave, var in (("domicilios", 381), ("moradores", 5930)):
            for _, _, v in self._um(4712, var, periodo="2022"):
                n[chave] = v
        for chave, tab, classe in (("agua", 6803, "1821[72144]"), ("esgoto", 6805, "11558[46290]"),
                                   ("lixo", 6892, "67[2520]")):
            for _, _, v in self._um(tab, 1000381, classe, "2022"):
                n[chave] = v
        self.a.citar("censo")

    def setores(self):
        self.camada("setores", ibge.setores(self.rede, self.sigla, self.codigo), 2, "censo")

    def economia(self):
        n = self.a["numeros"]
        def ultimo(variavel):
            """(ano, valor) mais recente publicado: os setores saem depois do total."""
            v = [(p, x) for _, p, x in self._um(5938, variavel, periodo="-6") if x]
            return max(v) if v else (None, None)

        ano, total = ultimo(37)
        if total:
            setores = {nome: ultimo(var) for nome, var in (
                ("Serviços", 6575), ("Indústria", 517), ("Administração pública", 525), ("Agropecuária", 513))}
            ano_setores = max((a for a, _ in setores.values() if a), default=None)
            pop = [v for _, _, v in self._um(6579, 9324, periodo=ano) if v] or [n.get("populacao")]
            n["pib"] = {"ano": ano, "total": total, "ano_setores": ano_setores,
                        "setores": {k: v for k, (a, v) in setores.items() if a == ano_setores and v},
                        "per_capita": round(total * 1000 / pop[0]) if pop[0] else None}
        emp = {}
        for k, var in (("unidades", 706), ("ocupados", 707), ("salario", 1606)):
            for _, ano, v in self._um(9509, var):
                emp.update({k: v, "ano": ano})
        n["empresas"] = emp
        for chave, tab, var, classes in (("lavouras", 5457, 215, "782[all]"),
                                         ("rebanhos", 3939, 105,
                                          "79[2670,2675,2672,32794,2681,2677,32796,2680]")):
            linhas = [(c[0], ano, v) for c, ano, v in self._um(tab, var, classes) if c[0] != "Total" and v]
            linhas.sort(key=lambda x: -x[2])
            n[chave] = {"ano": linhas[0][1] if linhas else None,
                        "itens": [{"nome": _plural(c.replace("*", "").replace(" - total", ""), chave), "valor": v}
                                  for c, _, v in linhas[:8]]}
        self.a.citar("economia")

    def sentinel(self):
        self.a["satelite"] = satelite.sentinel(self.rede, self.pasta, self.janela, self.epsg, self.escala,
                                               self.alvo_utm, self.mes, self.avisar)
        self.a["camadas"].append("sentinel2")
        self.a.citar("sentinel2")

    def area_urbana(self):
        """Áreas urbanizadas do município e a mancha contínua onde fica a sede."""
        x0, x1, y0, y1 = self.alvo.GetEnvelope()
        fs = recortar(ibge.wfs(self.rede, "CGEO:AU_2026_AreasUrbanizadas2022_Brasil", (x0, y0, x1, y1)),
                      self.alvo, 2)
        self.camada("areas_urbanas", [(g, {"TIPO": a.get("tipo") or "", "DENSIDADE": a.get("densidade") or ""})
                                      for g, a in fs], 2, "urbanas")
        self.a["folha"]["mancha"] = None
        if fs and self.a["municipio"].get("sede"):
            self.a["folha"]["mancha"] = mancha([reprojetar(g, GEO, self.epsg) for g, _ in fs], self._sede())

    def _sede(self):
        lonlat = self.a["municipio"].get("sede")
        if not lonlat:
            raise ErroAtlas("O IBGE não informou a posição da sede.")
        return reprojetar(ogr.CreateGeometryFromWkt("POINT ({} {})".format(*lonlat)), GEO, self.epsg)

    def imagem_sede(self):
        """Toda a mancha urbana da sede; se ela for grande, também o centro em escala maior."""
        self.a["sede"], self.a["centro"] = {}, {}
        p = self._sede()
        x0, y0, x1, y1 = self.a["folha"].get("mancha") or [p.GetX(), p.GetY()] * 2
        escala = max(ESCALA_MINIMA, escala_para(x1 - x0, y1 - y0))
        janela = janela_mapa((x0 + x1) / 2, (y0 + y1) / 2, escala)
        fonte = self.imagem
        if fonte == "esri":
            try:
                r = satelite.esri(self.rede, *self.a["municipio"]["sede"])
            except ErroAtlas:
                fonte = "sentinel2"
        if fonte == "sentinel2":
            r = satelite.sentinel(self.rede, self.pasta, janela, self.epsg, escala, caixa(*janela), self.mes,
                                  self.avisar, "sede")
        self.a["camadas"].append("esri" if fonte == "esri" else "sede")
        self.a["sede"] = {**r, "escala": escala, "janela": janela, "fonte": fonte}
        if fonte == "esri" and escala > 1.5 * ESCALA_CENTRO:  # o Sentinel-2 não teria mais detalhe a mostrar
            self.a["centro"] = {**self.a["sede"], "escala": ESCALA_CENTRO,
                                "janela": janela_mapa(p.GetX(), p.GetY(), ESCALA_CENTRO)}
        self.a.citar(fonte)

    def fotografias(self):
        w = fotos.item_wikidata(self.rede, self.codigo)
        for k in ("brasao", "bandeira"):
            if w.get(k) and not self.a["simbolos"].get(k):
                f = fotos.baixar(self.rede, self.pasta, w[k], 500, k)
                if f:
                    self.a["simbolos"][k] = f
        if w.get("cat"):
            ja = {f["titulo"] for f in self.a["fotos"]}
            self.a["fotos"] += [f for f in fotos.buscar(self.rede, w["cat"]) if f["titulo"] not in ja]

    def textos(self):
        a = self.a
        a.rascunho("geografia", textos.geografia(a),
                   "Elaborado com dados do IBGE (BC250, BDiA, biomas e clima), ANADEM e da cobertura do solo")
        a.rascunho("populacao", textos.populacao(a), "Elaborado com dados do IBGE, Censo Demográfico 2022")
        a.rascunho("economia", textos.economia(a), "Elaborado com dados do IBGE, SIDRA")
        a.rascunho("personalidades", "", "")
        a.rascunho("curiosidades", "", "")
        h = ibge.historia(self.rede, self.codigo)
        a["municipio"]["gentilico"] = h["gentilico"]
        a.rascunho("historia", textos.historia(a, h), "IBGE, Biblioteca, histórico dos municípios")
        if h["historico"]:
            a.citar("historia")
