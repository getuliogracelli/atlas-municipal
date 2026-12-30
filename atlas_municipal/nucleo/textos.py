"""Rascunhos em português a partir dos números oficiais. A pessoa valida e complementa."""
import re

from .atlas import num, reais


def lista(itens):
    itens = [i for i in itens if i]
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1] if itens else ""


def _temas(classes, n=3):
    """'A (62%), B (30%) e C (5%)' com as maiores classes de um mapa temático."""
    t = [c for c in sorted(classes, key=lambda c: -c["pct"]) if c["pct"] >= 1
         and not re.match("área urbana|corpo d.água|outras unidades", c["classe"], re.I)][:n]
    nomes = [re.sub(r"^\S+ - ", "", c["classe"]) for c in t]  # sem a sigla das unidades geológicas
    if len(classes) == 1:
        return nomes[0] if nomes else ""
    return lista([f"{nome} ({num(c['pct'])}%)".replace(") (", ", ") for nome, c in zip(nomes, t)])


def historia(atlas, h):
    m = atlas["municipio"]
    lugar = f"{m['estado']} - {m['uf']}"
    titulos = {t.lower() for t in ("histórico", m["nome"], lugar, f"{m['nome']} {lugar}")}
    corpo = [p for p in h["historico"].split("\n") if p.strip().lower() not in titulos]
    if h["formacao"]:
        corpo += ["Formação administrativa", *h["formacao"].split("\n")]
    return "\n".join(corpo)


def geografia(atlas):
    m, r, p = atlas["municipio"], atlas["relevo"], []
    viz = [v["nome"] + ("" if v["uf"] == m["uf"] else f" ({v['uf']})") for v in m.get("vizinhos", [])]
    p.append(f"{m['nome']} ocupa {num(m['area_km2'], 1)} km² no estado {m['de_estado']}"
             + (f" e faz divisa com {num(len(viz))} municípios: {lista(viz)}." if len(viz) > 1 else
                f" e faz divisa com {viz[0]}." if viz else "."))
    if r:
        p.append(f"As altitudes vão de {num(r['altitude_min'])} m a {num(r['altitude_max'])} m, com média "
                 f"de {num(r['altitude_media'])} m. A declividade média é de "
                 f"{num(r['declividade_media'], 1)}%. Predomina o relevo "
                 + lista([f"{c['classe'].split(' (')[0].lower()} ({num(c['pct'])}% da área)"
                          for c in sorted(r["declividade"], key=lambda c: -c["pct"])[:2]]) + ".")
    for chave, frase in (("geomorfologia", "Unidades de relevo mapeadas: {}."),
                         ("geologia", "Principais unidades geológicas: {}."),
                         ("solos", "Principais classes de solo: {}."),
                         ("bioma", "O município está no bioma {}."),
                         ("vegetacao", "A vegetação original, segundo o IBGE, era de {}."),
                         ("clima", "O clima, em escala regional, é classificado como {}.")):
        t = _temas(atlas.d.get("vegetacao_original", []) if chave == "vegetacao" else atlas["temas"].get(chave, []))
        if t:
            p.append(frase.format(t))
    rios = m.get("rios", [])
    if rios:
        p.append(f"Os cursos d'água de maior extensão no município são {lista(rios[:6])}.")
    uso = atlas["uso_solo"][:3]
    if uso:
        p.append("Na cobertura do solo predominam " + lista(
            [f"{u['classe'].lower()} ({num(u['pct'], 1)}%)" for u in uso]) + ".")
    return "\n".join(p)


def populacao(atlas):
    m, n = atlas["municipio"], atlas["numeros"]
    p = []
    if n.get("populacao"):
        p.append(f"O Censo de 2022 contou {num(n['populacao'])} habitantes em {m['nome']}, com densidade de "
                 f"{num(n['densidade'], 1)} habitantes por km².")
    if n.get("estimativa"):
        p.append(f"A estimativa do IBGE para {n['estimativa']['ano']} é de "
                 f"{num(n['estimativa']['valor'])} habitantes.")
    s = n.get("situacao") or {}
    if s.get("Urbana") is not None and n.get("populacao"):
        p.append(f"Vivem na área urbana {num(100 * s['Urbana'] / n['populacao'], 1)}% dos moradores.")
    if n.get("alfabetizacao"):
        p.append(f"A taxa de alfabetização das pessoas de 15 anos ou mais é de "
                 f"{num(n['alfabetizacao'], 1)}%.")
    if n.get("domicilios"):
        p.append(f"São {num(n['domicilios'])} domicílios particulares permanentes ocupados, com média de "
                 f"{num(n['moradores'], 1)} moradores.")
    san = [f"{num(n[c], 1)}% {t}" for c, t in (
        ("agua", "usam principalmente a rede geral de água"),
        ("esgoto", "têm esgoto ligado à rede geral, à rede pluvial ou a fossa ligada à rede"),
        ("lixo", "têm o lixo coletado")) if n.get(c) is not None]
    if san:
        p.append(f"Desses domicílios, {lista(san)}.")
    return " ".join(p[:3]) + ("\n" + " ".join(p[3:]) if p[3:] else "")


def economia(atlas):
    m, n, p = atlas["municipio"], atlas["numeros"], []
    pib = n.get("pib")
    if pib:
        t = f"O Produto Interno Bruto de {m['nome']} foi de {reais(pib['total'])} em {pib['ano']}"
        if pib.get("per_capita"):
            t += f", ou cerca de R$ {num(pib['per_capita'])} por habitante"
        p.append(t + ".")
        setores = sorted(pib["setores"].items(), key=lambda s: -s[1])
        tot = sum(pib["setores"].values())
        if tot > 0:
            p.append(f"Na composição do valor adicionado de {pib['ano_setores']}, a ordem é " + lista(
                [f"{k.lower()} ({num(100 * v / tot, 1)}%)" for k, v in setores]) + ".")
    e = n.get("empresas")
    if e and e.get("unidades"):
        t = f"Em {e['ano']} havia {num(e['unidades'])} unidades locais de empresas e outras organizações"
        if e.get("ocupados"):
            t += f", com {num(e['ocupados'])} pessoas ocupadas"
        if e.get("salario"):
            t += f" e salário médio mensal de {num(e['salario'], 1)} salários mínimos"
        p.append(t + ".")
    lav = n.get("lavouras")
    if lav and lav["itens"]:
        p.append(f"Na agricultura, os produtos de maior valor em {lav['ano']} foram " + lista(
            [f"{i['nome'].lower()} (R$ {num(i['valor'])} mil)" for i in lav["itens"][:4]]) + ".")
    reb = n.get("rebanhos")
    if reb and reb["itens"]:
        p.append(f"Na pecuária, os maiores rebanhos em {reb['ano']} eram " + lista(
            [f"{i['nome'].lower()} ({num(i['valor'])} cabeças)" for i in reb["itens"][:3]]) + ".")
    return "\n".join(p)
