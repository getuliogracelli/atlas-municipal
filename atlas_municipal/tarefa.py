"""Trabalho em segundo plano: roda uma função e devolve o resultado na thread da tela."""
import traceback

from qgis.core import Qgis, QgsApplication, QgsMessageLog, QgsTask
from qgis.PyQt.QtCore import pyqtSignal

from .nucleo import Cancelado, ErroAtlas

LOG = "Atlas Municipal"


class Tarefa(QgsTask):
    mensagem = pyqtSignal(str)
    terminou = pyqtSignal(object)  # a própria tarefa

    def __init__(self, titulo, funcao):
        """funcao(tarefa) roda fora da thread da tela; o retorno fica em `resultado`."""
        super().__init__(titulo, QgsTask.Flag.CanCancel)
        self.funcao = funcao
        self.resultado = self.erro = None

    def run(self):
        try:
            self.resultado = self.funcao(self)
            return not self.isCanceled()
        except Cancelado:
            return False
        except ErroAtlas as e:
            self.erro = str(e)
        except MemoryError:
            self.erro = "Memória insuficiente. Feche outros programas e tente de novo."
        except Exception as e:  # noqa: BLE001 - nada pode escapar da thread
            QgsMessageLog.logMessage(traceback.format_exc(), LOG, Qgis.MessageLevel.Critical)
            self.erro = f"Erro inesperado: {e}. Detalhes no painel de mensagens de log, aba {LOG}."
        return False

    def finished(self, ok):
        self.terminou.emit(self)


def iniciar(titulo, funcao, ao_terminar, ao_avisar=None):
    t = Tarefa(titulo, funcao)
    t.terminou.connect(ao_terminar)
    if ao_avisar:
        t.mensagem.connect(ao_avisar)
    QgsApplication.taskManager().addTask(t)
    return t
