"""Cores oficiais do IBGE para geologia, relevo, solos, vegetação, biomas e clima (cores_ibge.json)."""
import json
import os
import re
from functools import lru_cache

SEM_COR = "#d9d9d9"


@lru_cache(None)
def _tabela():
    with open(os.path.join(os.path.dirname(__file__), "cores_ibge.json"), encoding="utf-8") as f:
        return {k: {_chave(n): (i, cor) for i, (n, cor) in enumerate(v.items())}
                for k, v in json.load(f).items() if isinstance(v, dict)}


def _chave(t):
    return " ".join((t or "").replace("´", "'").replace("’", "'").lower().split())


def cor(tema, nome):
    """(posição na legenda oficial, cor). Uma classe que falta herda a cor do nível acima dela."""
    t, partes = _tabela()[tema], _chave(nome).split()
    while partes:
        if " ".join(partes) in t:
            return t[" ".join(partes)]
        if "água" in partes[-1]:
            break
        partes.pop()
    return len(t), SEM_COR


def regime(descricao):
    """'Tropical..., quente - média > 18° C..., úmido 3 meses secos' -> 'quente, úmido 3 meses secos'."""
    p = [x.strip() for x in (descricao or "").split(",")]
    if len(p) < 3:
        return descricao or ""
    return p[1].split(" - ")[0] + ", " + re.sub(r"meses$", "meses secos", p[-1])
