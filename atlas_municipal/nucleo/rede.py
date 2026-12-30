"""Único ponto de saída para a internet: https e só servidores conhecidos."""
import hashlib
import json
import os
import time
from contextlib import contextmanager
from urllib.parse import urlsplit

from osgeo import gdal
from qgis.core import QgsBlockingNetworkRequest, QgsFeedback
from qgis.PyQt.QtCore import QByteArray, QUrl
from qgis.PyQt.QtNetwork import QNetworkRequest

from . import Cancelado, ErroAtlas

AGENTE = b"AtlasMunicipal-QGIS/1.0"
SERVIDORES = {
    "servicodados.ibge.gov.br", "geoservicos.ibge.gov.br", "geoftp.ibge.gov.br",
    "ftp.ibge.gov.br", "metadados.snirh.gov.br", "earth-search.aws.element84.com",
    "e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com",
    "esa-worldcover.s3.eu-central-1.amazonaws.com", "services.arcgisonline.com",
    "query.wikidata.org", "commons.wikimedia.org", "upload.wikimedia.org",
    "thumb.wikimedia.org",
}
_DIA = 86400


def conferir(url):
    p = urlsplit(url)
    if p.scheme != "https" or p.hostname not in SERVIDORES or p.port not in (None, 443):
        raise ErroAtlas(f"Endereço não permitido: {p.scheme}://{p.hostname}")
    return url


class Rede:
    """Downloads com cache em disco, novas tentativas e limite de tamanho."""

    def __init__(self, cache, cancelado=lambda: False):
        self.cache, self.cancelado = cache, cancelado
        os.makedirs(cache, exist_ok=True)

    def baixar(self, url, corpo=None, aceitar=None, validade=30 * _DIA, limite=200_000_000):
        """Conteúdo da URL em bytes. `corpo` (dict) faz um POST em JSON."""
        conferir(url)
        corpo = json.dumps(corpo, sort_keys=True).encode() if corpo is not None else None
        arquivo = os.path.join(self.cache, hashlib.sha256(url.encode() + (corpo or b"")).hexdigest())
        if os.path.isfile(arquivo) and time.time() - os.path.getmtime(arquivo) < validade:
            with open(arquivo, "rb") as f:
                return f.read()
        dados = self._pedir(url, corpo, aceitar, limite)
        with open(arquivo + ".part", "wb") as f:
            f.write(dados)
        os.replace(arquivo + ".part", arquivo)
        return dados

    def _pedir(self, url, corpo, aceitar, limite):
        host = urlsplit(url).hostname
        for espera in (3, 15, None):
            retorno = QgsFeedback()
            req = QgsBlockingNetworkRequest()

            def progresso(recebido, _total, retorno=retorno):
                if self.cancelado() or recebido > limite:
                    retorno.cancel()

            req.downloadProgress.connect(progresso)
            pedido = QNetworkRequest(QUrl(url))
            pedido.setRawHeader(b"User-Agent", AGENTE)
            if aceitar:
                pedido.setRawHeader(b"Accept", aceitar.encode())
            if corpo is None:
                erro = req.get(pedido, True, retorno)
            else:
                pedido.setRawHeader(b"Content-Type", b"application/json")
                erro = req.post(pedido, QByteArray(corpo), True, retorno)
            if self.cancelado():
                raise Cancelado()
            if retorno.isCanceled():
                raise ErroAtlas(f"A resposta de {host} passou do tamanho esperado.")
            if erro == QgsBlockingNetworkRequest.ErrorCode.NoError:
                return bytes(req.reply().content())
            status = req.reply().attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if espera is None or (status and 400 <= status < 500 and status != 429):
                raise ErroAtlas(f"{host} não respondeu ({status or req.errorMessage()}).")
            time.sleep(espera)

    def ler_json(self, url, corpo=None, **extra):
        dados = self.baixar(url, corpo, **extra)
        try:
            return json.loads(dados.decode("utf-8", "replace"), strict=False)
        except ValueError as e:
            raise ErroAtlas(f"{urlsplit(url).hostname} devolveu uma resposta inválida.") from e

    def raster(self, url):
        """Caminho GDAL que lê só o trecho necessário de um arquivo remoto."""
        return "/vsicurl/" + conferir(url)


@contextmanager
def gdal_remoto():
    """Ajustes do GDAL para leitura remota, desfeitos ao sair."""
    opcoes = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_TIMEOUT": "60",
              "GDAL_HTTP_MAX_RETRY": "4", "GDAL_HTTP_RETRY_DELAY": "2",
              "GDAL_HTTP_USERAGENT": AGENTE.decode()}
    antes = {k: gdal.GetConfigOption(k) for k in opcoes}
    for k, v in opcoes.items():
        gdal.SetConfigOption(k, v)
    try:
        yield
    finally:
        for k, v in antes.items():
            gdal.SetConfigOption(k, v)


def abrir_raster(caminho):
    """Dataset ou None, com ou sem exceções do GDAL ligadas."""
    try:
        return gdal.Open(caminho)
    except RuntimeError:
        return None
