"""Coleta e preparo dos dados. Não depende da interface."""


class ErroAtlas(Exception):
    """Falha com mensagem pronta para o usuário."""


class Cancelado(Exception):
    """O usuário interrompeu."""
