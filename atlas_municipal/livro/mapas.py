"""Os mapas do atlas. Um mapa novo é uma linha em MAPAS."""
import datetime as dt
import os
import re
from dataclasses import dataclass

from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsLayoutExporter,
                       QgsPrintLayout, QgsRectangle, QgsUnitTypes)

from ..nucleo import ErroAtlas
from ..nucleo.atlas import FONTES, LICENCA, num
from ..nucleo.geo import QUADRO
from .estilo import GRUPO, fundo_responde
from .folha import Folha, enquadrar

SEM_FUNDO = "a imagem de fundo da Esri não respondeu; tente de novo ou escolha o Sentinel-2 em Opções"
BASE = ("localidades", "contorno", "nomes")


@dataclass(frozen=True)
class Mapa:
    chave: str
    secao: str
    titulo: str
    camadas: tuple      # de cima para baixo
    legenda: tuple      # camadas que aparecem na legenda
    essencial: str      # sem esta camada, o mapa não existe (vazio: depende só da imagem da sede)
    fontes: tuple
    area: str = "municipio"
    nota: str = ""


MAPAS = [
    Mapa("situacao_brasil", "Situação", "Localização no Brasil", ("marcador", "estados"), ("marcador", "estados"), "estados",
         ("malhas",), "brasil"),
    Mapa("situacao_estado", "Situação", "Localização no estado", ("estados_contorno", "municipios_estado"),
         ("municipios_estado", "estados_contorno"), "municipios_estado", ("malhas",), "estado"),
    Mapa("vizinhos", "Situação", "Municípios vizinhos", ("localidades", "contorno", "massas_dagua", "vizinhos"),
         ("vizinhos", "localidades", "massas_dagua"), "vizinhos", ("bc250",)),
    Mapa("satelite", "Imagem", "Imagem de satélite", ("localidades", "contorno_imagem", "nomes", "veu", "sentinel2"),
         ("contorno_imagem", "nomes", "localidades"), "sentinel2", ("sentinel2", "bc250")),
    Mapa("sede", "Imagem", "Área urbana da sede", ("contorno_imagem", "areas_urbanas", "sede", "esri"),
         ("contorno_imagem", "areas_urbanas"), "", ("urbanas",), "sede"),
    Mapa("centro", "Imagem", "Centro da sede em alta resolução", ("contorno_imagem", "esri"), (), "", (),
         "centro"),
    Mapa("mdt", "Relevo", "Modelo digital de terreno", (*BASE, "veu", "sombreado:0.45", "mdt"),
         ("mdt", "contorno", "localidades"), "mdt", ("anadem", "bc250")),
    Mapa("altimetria", "Relevo", "Mapa altimétrico", (*BASE, "curvas", "veu", "massas_dagua", "altimetria"),
         ("altimetria", "curvas", "massas_dagua", "contorno"), "altimetria", ("anadem", "bc250")),
    Mapa("declividade", "Relevo", "Declividade", (*BASE, "veu", "sombreado:0.25", "declividade"),
         ("declividade", "contorno", "localidades"), "declividade", ("anadem", "bc250")),
    Mapa("hidrografia", "Águas", "Hidrografia", (*BASE, "veu", "rios", "massas_dagua", "sombreado:0.25", "fundo"),
         ("rios", "massas_dagua", "contorno", "localidades"), "rios", ("bc250", "anadem")),
    Mapa("geologia", "Geografia física", "Geologia", (*BASE, "rios_fundo", "geologia", "fundo"),
         ("geologia",), "geologia", ("bdia", "bc250")),
    Mapa("geomorfologia", "Geografia física", "Unidades de relevo",
         (*BASE, "rios_fundo", "sombreado:0.25", "geomorfologia", "fundo"), ("geomorfologia",),
         "geomorfologia", ("bdia", "bc250", "anadem")),
    Mapa("solos", "Geografia física", "Solos", (*BASE, "rios_fundo", "solos", "fundo"), ("solos",), "solos",
         ("bdia", "bc250")),
    Mapa("vegetacao", "Geografia física", "Vegetação", (*BASE, "rios_fundo", "vegetacao", "fundo"),
         ("vegetacao",), "vegetacao", ("bdia", "bc250")),
    Mapa("bioma", "Geografia física", "Biomas", (*BASE, "bioma", "fundo"), ("bioma",), "bioma",
         ("biomas", "bc250")),
    Mapa("clima", "Geografia física", "Clima", (*BASE, "clima", "fundo"), ("clima",), "clima",
         ("clima", "bc250")),
    Mapa("uso_solo", "Cobertura do solo", "Cobertura vegetal e uso do solo", (*BASE, "veu", "uso_solo"),
         ("uso_solo", "contorno"), "uso_solo", ("bc250",)),
    Mapa("transportes", "Transportes", "Rodovias e ferrovias",
         ("localidades", "contorno", "nomes", "veu", "ferrovias", "rodovias", "massas_dagua", "fundo"),
         ("rodovias", "ferrovias", "localidades", "contorno"), "rodovias", ("bc250",)),
    Mapa("densidade", "População", "População e densidade dos municípios vizinhos", ("contorno", "densidade"),
         ("densidade", "contorno"), "densidade", ("censo", "bc250")),
    Mapa("setores", "População", "Densidade por setor censitário",
         (*BASE, "setores", "rios_fundo", "fundo"), ("setores", "contorno", "localidades"), "setores",
         ("censo", "bc250")),
]


def disponiveis(atlas, camadas):
    """Mapas que têm dados. Bioma e clima só valem um mapa se houver mais de uma classe."""
    return [m for m in MAPAS if (m.essencial in camadas if m.essencial else atlas[m.area]) and not (
        m.chave in ("bioma", "clima") and len(atlas["temas"].get(m.chave, [])) < 2)]


def _enquadramento(m, atlas, camadas, projeto):
    """(crs, escala, janela)"""
    f = atlas["folha"]
    utm = QgsCoordinateReferenceSystem.fromEpsgId(f["epsg"])
    if m.area == "municipio":
        return utm, f["escala"], f["janela"]
    if m.area in ("sede", "centro"):
        return utm, atlas[m.area]["escala"], atlas[m.area]["janela"]
    crs = QgsCoordinateReferenceSystem.fromEpsgId(5880)
    c = camadas["estados" if m.area == "brasil" else "municipios_estado"]
    t = QgsCoordinateTransform(c.crs(), crs, projeto)
    continente = QgsGeometry.fromRect(QgsRectangle(-75, -35, -34.5, 6))  # sem as ilhas oceânicas
    ret = QgsRectangle()
    for f in c.getFeatures():
        g = f.geometry().intersection(continente)
        if not g.isEmpty():
            g.transform(t)
            ret.combineExtentWith(g.boundingBox())
    return crs, *enquadrar(ret, crs)


def _fontes(m, atlas):
    chaves = list(m.fontes)
    if m.chave == "uso_solo":
        chaves.insert(0, atlas.d.get("fonte_uso", "worldcover"))
    if m.area in ("sede", "centro"):
        chaves = [atlas[m.area]["fonte"], *(c for c in chaves if c in atlas["fontes"])]
    if atlas["folha"]["escala"] >= 1_000_000 and m.essencial in ("rios", "rodovias"):
        chaves = ["bcim", *chaves]
    return chaves


def _credito(chave, atlas):
    t = FONTES[chave][1].format(ano=dt.date.today().year)
    if chave == "sentinel2":
        s = atlas["satelite"] or atlas["sede"]
        t += f" {s['inicio'][:4]}" if s.get("inicio") else ""
    return t


def _mes(iso):
    return f"{iso[5:7]}/{iso[:4]}"


def _dia(iso):
    return "/".join(reversed(iso.split("-")))


def _celula(s):
    return "célula de 10 m" + (f", generalizada para {s['celula_m']} m nesta escala" if s["celula_m"] > 10 else "")


def notas(m, atlas):
    """Avisos que o leitor precisa para não ler demais no mapa."""
    n, f, r = [], atlas["folha"], atlas["relevo"]
    if m.chave == "satelite":
        s = atlas["satelite"]
        periodo = _mes(s["inicio"]) if s["inicio"][:7] == s["fim"][:7] else f"{_mes(s['inicio'])} a {_mes(s['fim'])}"
        n.append(f"Sentinel-2, {_celula(s)}. Mediana de {s['cenas']} cenas de {periodo}, sem nuvens.")
        if s["sem_observacao_limpa_pct"] >= 0.5:
            n.append(f"Em {num(s['sem_observacao_limpa_pct'], 1)}% da área não houve observação limpa: "
                     "pode restar nuvem ou sombra.")
    if m.area in ("sede", "centro"):
        s = atlas[m.area]
        if s["fonte"] == "esri":
            if s["data"]:
                n.append(f"Na sede, a imagem é de {_dia(s['data'])}"
                         + (f", com célula de {num(s['celula_m'], 2)} m." if s["celula_m"] else "."))
            n.append("A imagem de fundo não está na licença aberta deste atlas.")
        else:
            n.append(f"Sentinel-2, {_celula(s)}. Mediana de {_mes(s['inicio'])} a {_mes(s['fim'])}.")
    if m.essencial in ("mdt", "altimetria", "declividade") and r:
        n.append(f"Célula de {r['celula_m']} m."
                 + (" Nesta generalização, encostas curtas aparecem com declividade menor que a real."
                    if m.essencial == "declividade" and r["celula_m"] > 60 else ""))
    if m.chave == "transportes" and "ferrovias" not in atlas["camadas"]:
        n.append("A base do IBGE não tem ferrovia nesta área.")
    if m.chave == "setores":
        n.append("Setores e limite vêm de bases diferentes e podem não coincidir nas bordas.")
    if m.chave == "geologia":
        n.append("A cor indica a idade da rocha; a sigla, a unidade.")
    if m.chave in ("geologia", "geomorfologia", "solos", "vegetacao", "bioma", "clima"):
        n.append("Cores oficiais do IBGE.")
    if m.chave == "vegetacao" and atlas.d.get("vegetacao_original"):
        n.append("Vegetação original: "
                 + ", ".join(v["classe"] for v in atlas["vegetacao_original"][:3] if v["pct"] >= 1) + ".")
    if m.chave == "clima":
        n.append("Mapa regional: a posição dos limites é aproximada.")
    if f["escala"] < 250_000 and m.area == "municipio" and m.essencial in (
            "rios", "rodovias", "geologia", "geomorfologia", "solos", "vegetacao"):
        n.append("Dados levantados em 1:250.000, menos detalhados que a escala deste mapa.")
    return n


def titulo_de(m, atlas):
    return m.titulo if m.area != "estado" else "Localização " + no_estado(atlas["municipio"]["de_estado"])


def desenhar(folha, m, atlas, camadas, projeto):
    """Mapa completo na folha: quadro, grade, legenda, escala, norte, projeção, fontes e data."""
    crs, escala, janela = _enquadramento(m, atlas, camadas, projeto)
    x, y = folha.x0, 28.0
    titulo = titulo_de(m, atlas)
    folha.cabecalho(m.secao, titulo)
    usadas = []
    for nome in m.camadas:
        nome, _, opacidade = nome.partition(":")
        if nome in camadas:
            c = camadas[nome]
            usadas.append(_translucida(projeto, c, nome, float(opacidade)) if opacidade else c)
    mapa = folha.mapa(f"Mapa: {m.titulo}", usadas, crs, janela, x + 4, y, *QUADRO)
    py = y + QUADRO[1] + 7
    legenda = [camadas[n] for n in m.legenda if n in camadas]
    if legenda:
        folha.legenda(legenda, x, py, 110, 280 - py)
    cx, cw = x + 116, 64
    folha.norte(mapa, cx + cw - 9, py)
    folha.texto(f"Escala 1:{num(escala)}", cx, py, cw - 12, 4.5, 8.5, negrito=True)
    folha.barra(mapa, escala, cx, py + 5)
    if crs.postgisSrid() == 5880:
        proj = "Projeção Policônica. Datum SIRGAS 2000."
    else:
        proj = "Projeção UTM, fuso {}{}. Datum SIRGAS 2000.".format(*f_fuso(atlas["folha"]["epsg"]))
    fontes = _fontes(m, atlas)
    linhas = [proj + " Grade em coordenadas geográficas.", *notas(m, atlas),
              "Fontes: " + "; ".join(_credito(c, atlas) for c in fontes) + ".",
              f"Elaboração: {atlas['autor'] or 'Atlas Municipal para QGIS'}, {dt.date.today():%m/%Y}."]
    t = folha.texto("\n".join(linhas), cx, py + 16, cw, 280 - py - 16, 6.3, cor="#3b464e")
    t.setId("Créditos do mapa")
    return {"chave": m.chave, "secao": m.secao, "titulo": titulo, "escala": escala,
            "epsg": crs.postgisSrid(), "fontes": fontes, "notas": notas(m, atlas)}


def no_estado(de_estado):
    """'do Paraná' -> 'no Paraná'; 'de Goiás' -> 'em Goiás'."""
    de, nome = de_estado.split(" ", 1)
    return {"do": "no", "da": "na"}.get(de, "em") + " " + nome


def f_fuso(epsg):
    return (epsg - 31954, "N") if epsg <= 31976 else (epsg - 31960, "S")


def _translucida(projeto, camada, nome, opacidade):
    """Cópia da camada raster com transparência própria, sem afetar os outros mapas."""
    nome = f"{nome}_{round(opacidade * 100)}"
    for c in projeto.mapLayersByName(nome):
        return c
    c = camada.clone()
    c.setName(nome)
    c.renderer().setOpacity(opacidade)
    projeto.addMapLayer(c, False)
    projeto.layerTreeRoot().findGroup(GRUPO).addLayer(c).setItemVisibilityChecked(False)
    return c


def rodape(atlas):
    m = atlas["municipio"]
    return f"Atlas de {m['nome']} ({m['uf']})  ·  {LICENCA['nome']}: uso livre com crédito, venda não permitida"


def novo_layout(projeto, nome):
    """Layout vazio com o nome dado, no lugar do anterior."""
    g = projeto.layoutManager()
    antigo = g.layoutByName(nome)
    if antigo:
        g.removeLayout(antigo)
    la = QgsPrintLayout(projeto)
    la.setName(nome)
    la.setUnits(QgsUnitTypes.LayoutUnit.LayoutMillimeters)
    la.renderContext().setDpi(300)
    g.addLayout(la)
    return la


def exportar_pdf(layout, caminho, titulo):
    s = QgsLayoutExporter.PdfExportSettings()
    s.dpi = 300
    s.appendGeoreference = False
    s.rasterizeWholeImage = False
    s.simplifyGeometries = True
    if QgsLayoutExporter(layout).exportToPdf(caminho, s) != QgsLayoutExporter.ExportResult.Success:
        raise ErroAtlas(f"Não foi possível gravar {titulo}: {os.path.basename(caminho)} está aberto "
                        "em outro programa?")


def _limpar(pasta, atuais):
    """Apaga os mapas de uma geração anterior que mudaram de número; outros arquivos ficam."""
    chaves = "|".join(m.chave for m in MAPAS)
    for nome in os.listdir(pasta):
        if nome not in atuais and re.fullmatch(rf"\d\d_({chaves})\.(pdf|png)", nome):
            try:
                os.remove(os.path.join(pasta, nome))
            except OSError:  # aberto em outro programa
                pass


def gerar_mapas(projeto, atlas, camadas, avisar=lambda *_: None, cancelado=lambda: False):
    """Um layout por mapa, com PDF e PNG em mapas/. Devolve a lista gravada no atlas."""
    os.makedirs(atlas.caminho("mapas"), exist_ok=True)
    lista, feitos = disponiveis(atlas, camadas), []
    if not fundo_responde(atlas, camadas):
        lista = [m for m in lista if "esri" not in m.camadas]
        atlas["falhas"].append({"item": "Imagem da sede", "motivo": SEM_FUNDO})
    for i, m in enumerate(lista):
        if cancelado():
            break
        avisar(f"Mapa {i + 1} de {len(lista)}: {m.titulo}...", i, len(lista))
        la = novo_layout(projeto, f"Atlas: {m.titulo}")
        folha = Folha(la)
        d = desenhar(folha, m, atlas, camadas, projeto)
        folha.rodape(rodape(atlas))
        nome = f"{len(feitos) + 1:02d}_{m.chave}"
        exportar_pdf(la, atlas.caminho("mapas", nome + ".pdf"), m.titulo)
        s = QgsLayoutExporter.ImageExportSettings()
        s.dpi = 200
        if QgsLayoutExporter(la).exportToImage(atlas.caminho("mapas", nome + ".png"), s) != \
                QgsLayoutExporter.ExportResult.Success:
            raise ErroAtlas(f"Não foi possível gravar a imagem do mapa {m.titulo}.")
        feitos.append({**d, "pdf": f"mapas/{nome}.pdf", "png": f"mapas/{nome}.png"})
    _limpar(atlas.caminho("mapas"), {os.path.basename(f[k]) for f in feitos for k in ("pdf", "png")})
    atlas["mapas"] = feitos
    atlas.salvar()
    return feitos
