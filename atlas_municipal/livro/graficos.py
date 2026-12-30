"""Gráficos do livro em SVG. Medidas em milímetros; o valor vai escrito em cada barra."""
import os
from html import escape

from ..nucleo.atlas import num
from .estilo import CINZA, TINTA, familia

COR, COR2 = "#2b7bba", "#d9722b"
LETRA = 2.5


def _texto(x, y, t, ancora="start", cor=TINTA, tam=LETRA):
    f = escape(familia("Segoe UI", "Open Sans", "DejaVu Sans", "Arial"), quote=True)
    return (f'<text x="{x:.2f}" y="{y:.2f}" font-family="{f}" font-size="{tam}" fill="{cor}" '
            f'text-anchor="{ancora}">{escape(t)}</text>')


def _caixa(x, y, w, h, cor):
    return f'<rect x="{x:.2f}" y="{y:.2f}" width="{max(w, 0.15):.2f}" height="{h:.2f}" fill="{cor}"/>'


def _svg(w, h, partes):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" '
            f'viewBox="0 0 {w} {h}">' + "".join(partes) + "</svg>")


def barras(itens, largura, rotulo, formatar, maximo=None, passo=5.6):
    """Barras horizontais. itens: [(nome, valor)]. Devolve (svg, altura)."""
    topo = maximo or max((v for _, v in itens), default=0) or 1
    espaco = largura - rotulo - 24
    p = [f'<path d="M{rotulo} 0 V{passo * len(itens):.2f}" stroke="#b9c0c5" stroke-width="0.2"/>']
    for i, (nome, v) in enumerate(itens):
        y, w = i * passo, espaco * v / topo
        p += [_texto(rotulo - 1.5, y + passo * 0.66, nome, "end"),
              _caixa(rotulo, y + passo * 0.17, w, passo * 0.66, COR),
              _texto(rotulo + w + 1.2, y + passo * 0.66, formatar(v))]
    h = round(passo * len(itens), 2)
    return _svg(largura, h, p), h


def piramide(faixas, largura, passo=4.1):
    """Homens à esquerda, mulheres à direita. faixas: da mais nova para a mais velha."""
    total = sum(f["homens"] + f["mulheres"] for f in faixas) or 1
    topo = max(max(f["homens"], f["mulheres"]) for f in faixas) or 1
    meio, eixo = largura / 2, 11
    espaco = meio - eixo - 11
    p = [_texto(meio - eixo, 3, "Homens", "end"), _caixa(meio - eixo - 14.5, 1, 2.4, 2.4, COR),
         _texto(meio + eixo, 3, "Mulheres"), _caixa(meio + eixo + 12.5, 1, 2.4, 2.4, COR2)]
    for i, f in enumerate(reversed(faixas)):
        y = 5 + i * passo
        a, b = espaco * f["homens"] / topo, espaco * f["mulheres"] / topo
        base = y + passo * 0.7
        p += [_caixa(meio - eixo - a, y + 0.3, a, passo - 0.7, COR),
              _caixa(meio + eixo, y + 0.3, b, passo - 0.7, COR2),
              _texto(meio, base, f["idade"].replace(" anos", "").replace(" ou mais", " ou +"), "middle"),
              _texto(meio - eixo - a - 1, base, num(100 * f["homens"] / total, 1) + "%", "end", CINZA, 2.1),
              _texto(meio + eixo + b + 1, base, num(100 * f["mulheres"] / total, 1) + "%", "start", CINZA, 2.1)]
    h = round(5 + passo * len(faixas), 2)
    return _svg(largura, h, p), h


def gravar(atlas, nome, svg):
    os.makedirs(atlas.caminho("graficos"), exist_ok=True)
    c = atlas.caminho("graficos", nome + ".svg")
    with open(c, "w", encoding="utf-8") as f:
        f.write(svg)
    return c


def pct(v):
    return num(v, 1) + "%"


def _parte(d):
    t = sum(d.values())
    return [(k, 100 * v / t) for k, v in sorted(d.items(), key=lambda i: -i[1])] if t else []


def de_populacao(atlas, largura):
    """[(título, arquivo, altura, fonte)] com os gráficos que têm dados."""
    n, g = atlas["numeros"], []

    def por(nome, titulo, par, fonte="IBGE, Censo Demográfico 2022"):
        g.append((titulo, gravar(atlas, nome, par[0]), par[1], fonte))
    if n.get("piramide"):
        por("piramide", "População por idade e sexo (% do total)", piramide(n["piramide"], largura))
    if _parte(n.get("cor") or {}):
        por("cor", "População por cor ou raça (% do total)", barras(_parte(n["cor"]), largura, 26, pct, 100))
    s = [(t, n[c]) for c, t in (("agua", "Rede geral de água"), ("esgoto", "Rede de esgoto"),
                                ("lixo", "Lixo coletado")) if n.get(c) is not None]
    if s:
        por("saneamento", "Domicílios com saneamento (% dos domicílios)", barras(s, largura, 36, pct, 100))
    return g


def de_economia(atlas, largura):
    n, g = atlas["numeros"], []
    pib = n.get("pib") or {}
    if _parte(pib.get("setores") or {}):
        s = barras(_parte(pib["setores"]), largura, 42, pct, 100)
        g.append((f"Composição do valor adicionado em {pib['ano_setores']} (% do total)",
                  gravar(atlas, "valor_adicionado", s[0]), s[1], "IBGE, PIB dos Municípios"))
    for chave, titulo, fonte in (
            ("lavouras", "Lavouras de maior valor da produção em {} (mil reais)", "IBGE, Produção Agrícola Municipal"),
            ("rebanhos", "Maiores rebanhos em {} (cabeças)", "IBGE, Pesquisa da Pecuária Municipal")):
        d = n.get(chave) or {}
        if d.get("itens"):
            s = barras([(i["nome"][:32], i["valor"]) for i in d["itens"]], largura, 50, num)
            g.append((titulo.format(d["ano"]), gravar(atlas, chave, s[0]), s[1], fonte))
    return g
