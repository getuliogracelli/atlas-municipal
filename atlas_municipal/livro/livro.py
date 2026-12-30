"""O livro: A4 em pé com 3 mm de sangria, em páginas múltiplas de 4, pronto para a gráfica."""
import datetime as dt
import os
import re

from qgis.core import QgsCoordinateReferenceSystem
from qgis.PyQt.QtCore import QTextBoundaryFinder
from qgis.PyQt.QtGui import QFontMetricsF

from ..nucleo import ErroAtlas
from ..nucleo.atlas import LICENCA, SECOES, nome_arquivo, num, reais
from ..sobre import autoria
from . import graficos
from .estilo import CINZA, DESTAQUE, TINTA, fonte, fundo_responde, tem_arquivo
from .folha import A4, CENTRO, DIR, ESQ, JUST, Folha
from .mapas import SEM_FUNDO, desenhar, disponiveis, exportar_pdf, novo_layout, rodape, titulo_de

SANGRIA = 3.0
NOME = "Atlas: livro"
COLUNA, VAO, TOPO, FIM = 87.0, 6.0, 30.0, 278.0
ENTRELINHA = 4.7
ORDEM = [  # texto ou grupo de mapas, na ordem do livro
    ("mapas", "Situação"), ("texto", "historia"), ("mapas", "Imagem"), ("texto", "geografia"),
    ("mapas", "Relevo"), ("mapas", "Águas"), ("mapas", "Geografia física"),
    ("mapas", "Cobertura do solo"), ("mapas", "Transportes"), ("texto", "populacao"),
    ("mapas", "População"), ("texto", "economia"), ("texto", "personalidades"), ("texto", "curiosidades"), ("fotos", "")]


GRAFICOS = {"populacao": graficos.de_populacao, "economia": graficos.de_economia}


class Medidor:
    """Quebra parágrafos em linhas que cabem na largura."""

    def __init__(self, tamanho, **f):
        fonte_ = fonte(tamanho, **f)
        fonte_.setPixelSize(1000)
        self.m, self.mm, self.cache = QFontMetricsF(fonte_), tamanho * 0.352778 / 1000, {}

    def largura(self, t):
        if t not in self.cache:
            self.cache[t] = self.m.horizontalAdvance(t) * self.mm
        return self.cache[t]

    def linhas(self, texto, maximo):
        saida, atual, ocupado, espaco = [], [], 0.0, self.largura(" ")
        for p in texto.split():
            while self.largura(p) > maximo:  # palavra maior que a coluna, como um endereço
                n = max(1, int(len(p) * maximo / self.largura(p)) - 1)
                if atual:
                    saida.append(" ".join(atual))
                    atual, ocupado = [], 0.0
                saida.append(p[:n])
                p = p[n:]
            w = self.largura(p)
            if atual and ocupado + espaco + w > maximo:
                saida.append(" ".join(atual))
                atual, ocupado = [], 0.0
            ocupado += w + (espaco if atual else 0)
            atual.append(p)
        return saida + ([" ".join(atual)] if atual else [])


def subtitulo(p):
    return len(p) < 60 and not re.search(r"[.;:!?,]$|^https?:", p)


def compor(texto, fonte_texto="", topo=TOPO, fim=FIM):
    """Divide o texto em colunas: [[(y, linhas, estilo)]]. "segue": o parágrafo continua na outra coluna."""
    corpo, titulo, credito = Medidor(9.5, serifa=True), Medidor(10, negrito=True), Medidor(7.5, italico=True)
    blocos = [("titulo" if subtitulo(p) else "corpo", p) for p in map(str.strip, texto.split("\n")) if p]
    if fonte_texto:
        blocos.append(("credito", "Fonte: " + fonte_texto))
    medidor = {"corpo": corpo, "titulo": titulo, "credito": credito}
    colunas, y = [[]], topo
    for estilo, p in blocos:
        linhas = medidor[estilo].linhas(p, COLUNA - 0.7)
        if estilo == "titulo" and colunas[-1]:
            y += 2
        minimo = (len(linhas) + 2 if estilo == "titulo" else min(2, len(linhas))) * ENTRELINHA
        if estilo == "credito":  # desce um pouco mais para não abrir página só para a fonte
            fim += 2 * ENTRELINHA
        while linhas:
            cabem = int((fim - y) / ENTRELINHA + 1e-6)
            if y > topo and (y + minimo > fim or cabem < 1):
                colunas.append([])
                y = topo
                continue
            if len(linhas) - cabem == 1 and cabem > 2:
                cabem -= 1  # não deixa uma linha só no alto da coluna seguinte
            colunas[-1].append((y, linhas[:cabem], "segue" if estilo == "corpo" and len(linhas) > cabem else estilo))
            y += len(linhas[:cabem]) * ENTRELINHA
            linhas, minimo = linhas[cabem:], ENTRELINHA
        y += 1.8 if estilo == "corpo" else 0.6
    return colunas


_ESTILOS = {"corpo": dict(tamanho=9.5, serifa=True), "segue": dict(tamanho=9.5, serifa=True), "titulo": dict(tamanho=10, negrito=True),
            "credito": dict(tamanho=7.5, italico=True, cor=CINZA)}


def equilibrar(texto, fonte_texto=""):
    """Colunas da mesma altura quando o texto cabe em uma página."""
    for fim in range(int(TOPO) + 15, int(FIM), 5):
        colunas = compor(texto, fonte_texto, fim=fim)
        if len(colunas) <= 2:
            return colunas
    return compor(texto, fonte_texto)


def altura_dos_graficos(graficos_):
    return sum(altura + 17 for _, _, altura, _ in graficos_)


def _por_graficos(f, graficos_, y):
    for nome, arquivo, altura, credito in graficos_:
        f.texto(nome, f.x0, y, f.larg, 5, 10, negrito=True)
        f.figura(arquivo, f.x0, y + 6, f.larg, altura)
        f.texto(f"Fonte: {credito}.", f.x0, y + 7 + altura, f.larg, 4, 7, cor=CINZA)
        y += altura + 17


def _palavras(t):
    """Palavras como o QGIS as conta ao justificar: "01-1880" são duas, e um traço solto só conta no começo."""
    b, n = QTextBoundaryFinder(QTextBoundaryFinder.BoundaryType.Word, t), int(not t[:1].isalnum())
    while b.toNextBoundary() != -1:
        n += bool(b.boundaryReasons() & QTextBoundaryFinder.BoundaryReason.EndOfItem)
    return n


def _trechos(linhas, estilo):
    """[(linha inicial, linhas, largura)]. Largura 0: não justificar, como a linha final ou a de um endereço.

    O QGIS reparte a sobra pelas palavras, não pelos espaços. Onde os dois diferem, a largura compensa.
    """
    medidor, trechos = Medidor(9.5, serifa=True), []
    for i, li in enumerate(linhas):
        natural, espacos, largura = medidor.largura(li), li.count(" "), 0
        if estilo == "segue" or estilo == "corpo" and i < len(linhas) - 1:
            if natural > 0.75 * COLUNA and espacos and _palavras(li) > 1:
                largura = round(natural + (COLUNA - natural) * (_palavras(li) - 1) / espacos, 2)
        if trechos and trechos[-1][2] == largura:
            trechos[-1][1].append(li)
        else:
            trechos.append((i, [li], largura))
    # o QGIS não justifica a última linha de um texto: abaixo dela vai outra, invisível
    return [(i, ls + ["\u200b"] if largura else ls, largura) for i, ls, largura in trechos]


def _por_colunas(f, colunas, dy=0):
    """Desenha as colunas de `compor`; o corpo sai justificado, como nos livros."""
    for i, col in enumerate(colunas):
        x = f.x0 + i * (COLUNA + VAO)
        for y, linhas, estilo in col:
            for y0, trecho, largura in _trechos(linhas, estilo):
                f.texto("\n".join(trecho), x, y + dy + y0 * ENTRELINHA, largura or COLUNA + 4,
                        len(trecho) * ENTRELINHA + 1.5, alinhar=JUST if largura else ESQ,
                        entrelinha=ENTRELINHA, **_ESTILOS[estilo])


def _paginas_de_texto(titulo, texto, fonte_texto, secao="Texto", graficos_=()):
    """Páginas do texto; os gráficos vão na mesma página se couberem, ou na seguinte."""
    colunas = equilibrar(texto, fonte_texto) if texto else []
    base = max((y + len(ls) * ENTRELINHA for col in colunas for y, ls, _ in col), default=TOPO - 6) + 7
    junto = graficos_ and len(colunas) <= 2 and base + altura_dos_graficos(graficos_) <= FIM + 4

    def pagina(par):
        def desenhar_(f):
            f.cabecalho(secao, titulo)
            _por_colunas(f, par)
            if junto:
                _por_graficos(f, graficos_, base)
        return desenhar_

    def so_graficos(f):
        f.cabecalho(secao, titulo)
        _por_graficos(f, graficos_, TOPO + 1)
    paginas = [pagina(colunas[i:i + 2]) for i in range(0, len(colunas), 2)]
    return paginas + ([so_graficos] if graficos_ and not (junto and colunas) else [])


def _paginas_de_fotos(atlas):
    ano = dt.date.today().year
    fotos = [f for f in atlas["fotos"] if f.get("usar") and tem_arquivo(atlas, f.get("arquivo"))]
    grupos = [("Fotografias antigas", [f for f in fotos if f["ano"] and ano - f["ano"] >= 40]),
              ("Fotografias atuais", [f for f in fotos if f["ano"] and ano - f["ano"] < 40]),
              ("Fotografias sem data", [f for f in fotos if not f["ano"]])]
    m = Medidor(8.5)

    def pagina(titulo, par):
        def desenhar_(f):
            f.cabecalho("Imagens", titulo)
            for i, foto in enumerate(par):
                y = 30 + i * 127
                f.figura(atlas.caminho(*foto["arquivo"].split("/")), f.x0, y, f.larg, 105)
                leg = m.linhas(foto["legenda"], f.larg - 4)
                if len(leg) > 2:
                    leg = [leg[0], leg[1].rstrip(".,; ") + "..."]
                f.texto("\n".join(leg), f.x0, y + 107, f.larg, 9, 8.5)
                credito = "  ·  ".join(str(c) for c in (
                    f"Foto: {foto['autor']}", foto["ano"], foto["fonte"], foto["licenca"]) if c)
                f.texto("\n".join(Medidor(7).linhas(credito, f.larg - 4)[:2]), f.x0, y + 116, f.larg, 7.5, 7,
                        cor=CINZA)
        return desenhar_
    return [(t, [pagina(t, g[i:i + 2]) for i in range(0, len(g), 2)]) for t, g in grupos if g]


def _pintar(f):
    """Cor de borda a borda, com 1 mm além da página para não sobrar um filete branco."""
    f.retangulo(-SANGRIA - 1, -SANGRIA - 1, A4[0] + 2 * SANGRIA + 2, A4[1] + 2 * SANGRIA + 2, TINTA)


def _capa(atlas, camadas):
    m = atlas["municipio"]

    def desenhar_(f):
        _pintar(f)
        fundo = next((c for c in ("sentinel2", "altimetria") if c in camadas), None)
        if fundo:
            w, h = A4[0] + 2 * SANGRIA, 208 + SANGRIA
            x0, y0, x1, y1 = atlas["folha"]["janela"]
            corte = ((y1 - y0) - (x1 - x0) * h / w) / 2
            janela = [x0, y0 + corte, x1, y1 - corte]
            if corte < 0:
                lado = ((x1 - x0) - (y1 - y0) * w / h) / 2
                janela = [x0 + lado, y0, x1 - lado, y1]
            f.mapa("Capa", [camadas["contorno_imagem"], camadas[fundo]],
                   QgsCoordinateReferenceSystem.fromEpsgId(atlas["folha"]["epsg"]), janela,
                   -SANGRIA, -SANGRIA, w, h, grade=False, moldura=False)
        f.retangulo(20, 219, 30, 1.2, DESTAQUE)
        f.texto("ATLAS MUNICIPAL", 20, 223, 170, 6, 11, cor="#c9d1d6", negrito=True)
        nome = m["nome"]
        tam = min(38, 38 * 168 / Medidor(38, serifa=True, negrito=True).largura(nome))
        f.texto(nome, 20, 231, 172, 18, tam, cor="#ffffff", serifa=True, negrito=True)
        f.texto(m["estado"], 20, 250, 170, 8, 15, cor="#c9d1d6", serifa=True)
        f.texto(" · ".join(filter(None, (atlas["autor"], str(dt.date.today().year)))), 20, 274, 170, 6, 10,
                cor="#c9d1d6")
    return desenhar_


def _ficha(atlas):
    m = atlas["municipio"]
    linhas = [
        f"Atlas de {m['nome']} ({m['uf']})", f"Código do município no IBGE: {m['codigo']}.",
        f"Elaboração: {atlas['autor'] or 'não informada'}. Produzido com QGIS e a extensão Atlas Municipal, "
        f"em {dt.date.today():%d/%m/%Y}.", autoria(),
        "Licença", f"Mapas, textos próprios e montagem: {LICENCA['nome']} "
        "(Atribuição, Não Comercial, Compartilha Igual).",
        "Você pode usar, copiar e adaptar, desde que cite a autoria, não venda e mantenha a mesma licença.",
        LICENCA["url"],
        "Os dados, as imagens de satélite, os textos e as fotografias de terceiros mantêm a licença de "
        "origem, indicada em cada página e na lista de fontes.",
        *(["A imagem de fundo dos mapas da sede é da Esri, com todos os direitos reservados, e fica fora desta "
           "licença. A Esri aceita o mapa com crédito em uso pessoal, interno, acadêmico ou de governo. Para outros "
           "usos, é preciso pedir permissão a ela."] if atlas["sede"].get("fonte") == "esri" else []),
        "Sobre os mapas", "Os mapas do município usam a projeção UTM. Os do Brasil e do estado usam a "
        "projeção Policônica. O datum é o SIRGAS 2000 em todos, e a grade mostra latitude e longitude.",
        "Este atlas é informativo. Os limites e as medidas não substituem documentos oficiais nem "
        "levantamentos de campo."]

    def desenhar_(f):
        colunas = compor("\n".join(linhas))
        y, ultimas, _ = colunas[0][-1]
        _por_colunas(f, colunas, FIM - y - len(ultimas) * ENTRELINHA)  # encostada no pé da página
    return desenhar_


def _sumario(entradas):
    def desenhar_(f):
        f.cabecalho("Atlas municipal", "Sumário")
        passo = min(6.6, 245 / max(len(entradas), 1))
        for i, (titulo, pagina) in enumerate(entradas):
            y = 31 + i * passo
            f.texto(titulo, f.x0, y, f.larg - 15, passo, 10)
            f.texto(str(pagina), f.x0 + f.larg - 15, y, 15, passo, 10, DIR, negrito=True)
            f.retangulo(f.x0, y + passo - 1.1, f.larg, 0.1, "#d5dadd")
    return desenhar_


def _em_numeros(atlas):
    m, n, r = atlas["municipio"], atlas["numeros"], atlas["relevo"]
    pib, est = n.get("pib") or {}, n.get("estimativa") or {}
    itens = [(num(m["area_km2"], 1) + " km²", "de área"),
             (n.get("populacao") and num(n["populacao"]), "habitantes no Censo de 2022"),
             (est and num(est["valor"]), f"habitantes estimados em {est.get('ano')}"),
             (n.get("densidade") and num(n["densidade"], 1), "habitantes por km²"),
             (r and f"{num(r['altitude_min'])} a {num(r['altitude_max'])} m", "de altitude"),
             (n.get("alfabetizacao") and num(n["alfabetizacao"], 1) + "%", "de alfabetização (15 anos ou mais)"),
             (pib and reais(pib["total"]), f"de PIB em {pib.get('ano')}"),
             (pib.get("per_capita") and f"R$ {num(pib['per_capita'])}", f"de PIB por habitante em {pib.get('ano')}"),
             (str(len(m["vizinhos"])), "municípios vizinhos" if len(m["vizinhos"]) != 1 else "município vizinho")]
    itens = [i for i in itens if i[0]]
    simbolos = [(k, t, atlas["simbolos"][k]) for k, t in (("brasao", "Brasão"), ("bandeira", "Bandeira"))
                if tem_arquivo(atlas, (atlas["simbolos"].get(k) or {}).get("arquivo"))]

    def desenhar_(f):
        f.cabecalho("Apresentação", f"{m['nome']} em números")
        for i, (valor, rotulo) in enumerate(itens):
            x, y = f.x0 + (i % 2) * 93, 34 + (i // 2) * 24
            f.retangulo(x, y, 0.8, 15, DESTAQUE)
            f.texto(valor, x + 4, y - 0.5, 84, 9, 19, serifa=True, negrito=True)
            f.texto(rotulo, x + 4, y + 9.5, 84, 5, 9, cor=CINZA)
        y = 34 + (len(itens) + 1) // 2 * 24 + 6
        for i, (_, titulo, s) in enumerate(simbolos):
            x = f.x0 + i * 93
            f.figura(atlas.caminho(*s["arquivo"].split("/")), x, y, 84, 58)
            f.texto(titulo, x, y + 60, 84, 5, 9, CENTRO, negrito=True)
            f.texto("\n".join(Medidor(6.5).linhas(f"{s['autor']}. {s['fonte']}, {s['licenca']}", 82)[:3]),
                    x, y + 65, 84, 9, 6.5, CENTRO, cor=CINZA)
        chaves = ["malhas", *(["censo", "economia"] if n else []), *(["anadem"] if r else [])]
        f.texto("Fontes: " + "; ".join(atlas["fontes"][c]["credito"] for c in chaves if c in atlas["fontes"])
                + ".", f.x0, 276, f.larg, 7, 7, cor=CINZA)
    return desenhar_


def _paginas_de_fontes(atlas):
    linhas = []
    for f in atlas["fontes"].values():
        data = "/".join(reversed(f["acesso"].split("-")))
        linhas.append(f"{f['nome']}. Condições: {f['licenca']}. Acesso em {data}. {f['url']}")
    linhas.append("Tipos de dado")
    linhas.append("Os mapas de altitude e declividade foram calculados do modelo digital de terreno. A imagem do "
                  "município é a mediana das observações sem nuvem do período indicado no mapa.")
    if atlas["mapas"]:
        linhas.append("As camadas usadas estão em SHP e em GeoJSON na pasta de dados que acompanha este atlas.")
    return _paginas_de_texto("Fontes", "\n".join(linhas), "", "Referências")


def _anotacoes(f):
    f.cabecalho("Espaço livre", "Anotações")
    for i in range(27):
        f.retangulo(f.x0, 38 + i * 9, f.larg, 0.1, "#b9c0c5")


def _contracapa(atlas):
    def desenhar_(f):
        _pintar(f)
        f.texto(f"{LICENCA['nome']}\nUso livre com citação da autoria. Venda não permitida.", 20, 262, 170, 14, 9,
                cor="#c9d1d6")
    return desenhar_


def fora_do_livro(atlas):
    """Seções que não entram e o motivo, para avisar antes de gerar."""
    r = []
    for chave, titulo in SECOES:
        t = atlas["textos"].get(chave) or {}
        if not (t.get("texto") or "").strip():
            r.append(f"{titulo} (sem texto)")
        elif not t["validado"]:
            r.append(f"{titulo} (texto não validado)")
    if not any(f.get("usar") for f in atlas["fotos"]):
        r.append("Fotografias (nenhuma escolhida)")
    return r


def montar(atlas, camadas, projeto):
    """[(função que desenha a página, número visível?)] e as entradas do sumário."""
    mapas, titulos = disponiveis(atlas, camadas), dict(SECOES)
    miolo, entradas = [], [(f"{atlas['municipio']['nome']} em números", 4)]

    def incluir(titulo, paginas):
        if paginas:
            entradas.append((titulo, 5 + len(miolo)))
            miolo.extend(paginas)
    for tipo, chave in ORDEM:
        if tipo == "mapas":
            for m in mapas:
                if m.secao == chave:
                    incluir(titulo_de(m, atlas),
                            [lambda f, m=m: desenhar(f, m, atlas, camadas, projeto)])
        elif tipo == "texto":
            t = atlas["textos"].get(chave) or {}
            texto = (t.get("texto") or "").strip() if t.get("validado") else ""
            g = GRAFICOS[chave](atlas, 180) if chave in GRAFICOS else ()
            incluir(titulos[chave], _paginas_de_texto(titulos[chave], texto, t.get("fonte", ""), graficos_=g))
        else:
            for titulo, paginas in _paginas_de_fotos(atlas):
                incluir(titulo, paginas)
    incluir("Fontes", _paginas_de_fontes(atlas))
    livres = -(4 + len(miolo) + 1) % 4
    paginas = [(_capa(atlas, camadas), False), (_ficha(atlas), False), (_sumario(entradas), True),
               (_em_numeros(atlas), True), *((p, True) for p in miolo),
               *([(_anotacoes, True)] * livres), (_contracapa(atlas), False)]
    return paginas, entradas


def gerar_livro(projeto, atlas, camadas, avisar=lambda *_: None, cancelado=lambda: False):
    """Monta o layout do livro e exporta o PDF. Devolve o caminho, ou None se cancelado."""
    if not fundo_responde(atlas, camadas):
        raise ErroAtlas(f"O livro não foi gerado: {SEM_FUNDO}.")
    paginas, _ = montar(atlas, camadas, projeto)
    layout = novo_layout(projeto, NOME)
    for i, (desenhar_, numerada) in enumerate(paginas):
        if cancelado():
            return None
        avisar(f"Página {i + 1} de {len(paginas)}...", i, len(paginas) + 1)
        f = Folha(layout, i, SANGRIA)
        desenhar_(f)
        if numerada:
            f.rodape(rodape(atlas), i + 1)
    avisar("Gravando o PDF...", len(paginas), len(paginas) + 1)
    m = atlas["municipio"]
    os.makedirs(atlas.caminho("livro"), exist_ok=True)
    caminho = atlas.caminho("livro", f"Atlas_{nome_arquivo(m['nome'])}_{m['uf']}.pdf")
    exportar_pdf(layout, caminho, "o livro")
    atlas["livro"] = {"pdf": "livro/" + os.path.basename(caminho), "paginas": len(paginas)}
    atlas.salvar()
    return caminho
