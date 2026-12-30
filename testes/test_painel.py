"""Fluxo pelo painel e pela revisão, com janela invisível e sem internet."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from base import COD, RedeFalsa, app, coletar
from qgis.core import QgsProject
from qgis.gui import QgsMapCanvas, QgsMessageBar
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QImage
from qgis.PyQt.QtWidgets import QMainWindow, QMessageBox

from atlas_municipal import painel, revisao, sobre
from atlas_municipal.plugin import AtlasMunicipal
from atlas_municipal.nucleo import ErroAtlas
from atlas_municipal.nucleo.atlas import SECOES, Atlas


class Iface:
    def __init__(self):
        self.jan, self.can, self.msg = QMainWindow(), QgsMapCanvas(), QgsMessageBar()

    mainWindow = lambda self: self.jan
    mapCanvas = lambda self: self.can
    messageBar = lambda self: self.msg


def esperar(condicao, limite=60):
    t0 = time.time()
    while not condicao() and time.time() - t0 < limite:
        app.processEvents()
        time.sleep(0.01)
    return condicao()


class TesteSobre(unittest.TestCase):
    def test_autoria_versao_e_claude(self):
        with mock.patch.object(QMessageBox, "exec"), mock.patch.object(QMessageBox, "setText") as texto:
            sobre.mostrar()
        for t in (sobre.dados()["version"], "Getúlio Gracelli Júnior", "Claude Code"):
            self.assertIn(t, texto.call_args[0][0])

    def test_manual_existe_e_abre(self):
        with mock.patch.object(sobre.QDesktopServices, "openUrl") as abrir:
            sobre.abrir_manual()
        self.assertTrue(os.path.getsize(abrir.call_args[0][0].toLocalFile()) > 10000)

    def test_menu_entra_e_sai(self):
        itens = []
        i = Iface()
        i.addToolBarIcon = i.removeToolBarIcon = lambda a: None
        i.addPluginToMenu, i.removePluginMenu = lambda _, a: itens.append(a), lambda _, a: itens.remove(a)
        p = AtlasMunicipal(i)
        p.initGui()
        self.assertEqual([a.text() for a in itens], ["Atlas Municipal", "Manual de uso", "Sobre"])
        p.unload()
        self.assertEqual(itens, [])


class TestePainel(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().clear()
        self.dir = tempfile.mkdtemp()
        self.fora = ()
        m = mock.patch.object(painel, "Rede", lambda cache, cancelado: RedeFalsa(self.dir, self.fora))
        m.start()
        self.addCleanup(m.stop)
        self.p = painel.Painel(Iface())
        self.addCleanup(self.p.encerrar)
        self.p.pasta.setFilePath(self.dir)

    def escolher(self):
        self.assertTrue(esperar(lambda: self.p.estado.count() == 2))
        self.p.estado.setCurrentIndex(self.p.estado.findText("Minas Gerais"))
        self.assertTrue(esperar(lambda: self.p.municipio.count() == 3))
        self.p.municipio.setCurrentIndex(self.p.municipio.findData(COD))

    def test_um_clique_gera_os_mapas_e_o_livro(self):
        self.escolher()
        self.assertTrue(self.p.b_mapas.isEnabled())
        self.assertFalse(self.p.b_livro.isEnabled())
        self.p.gerar_mapas()
        self.assertTrue(esperar(lambda: self.p.tarefa is None, 120))
        r = self.p.relatorio.toPlainText()
        self.assertIn("mapas prontos", r)
        self.assertIn("Setores censitários", r)  # diz o que faltou
        self.assertTrue(os.path.exists(os.path.join(self.p.pasta_atlas(), "projeto.qgz")))
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
                mock.patch.object(painel.QDesktopServices, "openUrl") as abrir:
            self.p.gerar_livro()
        self.assertTrue(abrir.called, self.p.relatorio.toPlainText())
        self.assertTrue(self.p.atlas["livro"]["pdf"].endswith("Atlas_Alvo_do_Sul_MG.pdf"))
        # de novo, com as camadas abertas no projeto
        falhas, camadas = self.p.atlas["falhas"], set(self.p.atlas["camadas"])
        self.p.gerar_mapas()
        self.assertTrue(esperar(lambda: self.p.tarefa is None, 120))
        self.assertEqual(self.p.atlas["falhas"], falhas)
        self.assertEqual(set(self.p.atlas["camadas"]), camadas)

    def test_municipio_digitado_que_nao_existe(self):
        self.escolher()
        self.p.municipio.setEditText("Cidade Inventada")
        self.assertIsNone(self.p._codigo())
        self.p.gerar_mapas()
        self.assertIsNone(self.p.tarefa)

    def test_sem_internet_explica(self):
        self.fora = ("municipio_a", "malhas")
        self.escolher()
        self.p.gerar_mapas()
        self.assertTrue(esperar(lambda: self.p.tarefa is None))
        self.assertIn("não respondeu", self.p.relatorio.toPlainText())
        self.assertTrue(self.p.b_mapas.isEnabled())


class TesteRevisao(unittest.TestCase):
    def setUp(self):
        self.a = coletar(tempfile.mkdtemp())
        self.r = revisao.Revisao(self.a, tempfile.mkdtemp())
        self.addCleanup(self.r.reject)

    def foto(self, ext="jpg"):
        c = os.path.join(tempfile.mkdtemp(), "praça [1]." + ext)
        img = QImage(4000, 2000, QImage.Format.Format_RGB32)
        img.fill(Qt.GlobalColor.blue)
        img.setText("Comment", "SEGREDO")
        img.save(c)
        return c

    def test_validar_texto(self):
        corpo, fonte, ok = self.r.textos["historia"]
        corpo.setPlainText("Texto conferido")
        ok.setChecked(True)
        self.r.autor.setText("Alguém")
        self.r.salvar()
        b = Atlas.abrir(self.a.pasta)
        self.assertEqual((b["textos"]["historia"]["texto"], b["textos"]["historia"]["validado"], b["autor"]),
                         ("Texto conferido", True, "Alguém"))
        self.assertTrue(b["textos"]["historia"]["editado"])
        self.assertFalse(b["textos"]["geografia"]["editado"])

    def test_texto_vazio_ou_sem_fonte_nao_valida(self):
        corpo, fonte, ok = self.r.textos["personalidades"]
        ok.setChecked(True)
        self.r.salvar()
        self.assertIn("Personalidades", self.r.aviso.text())
        corpo.setPlainText("Fulana, artista")
        self.r.salvar()
        self.assertIn("fonte", self.r.aviso.text())
        self.assertFalse(Atlas.abrir(self.a.pasta)["textos"]["personalidades"]["validado"])

    def test_foto_propria_exige_credito(self):
        self.r.acrescentar([self.foto()])
        self.r.salvar()
        self.assertIn("legenda", self.r.aviso.text())
        self.r.f_legenda.setText("Praça")
        self.r.f_autor.setText("Fulano")
        self.r.f_fonte.setText("Acervo próprio")
        self.r.f_ano.setValue(1950)
        self.r.salvar()
        f = Atlas.abrir(self.a.pasta)["fotos"][-1]
        self.assertEqual((f["legenda"], f["ano"], f["usar"]), ("Praça", 1950, True))
        with open(self.a.caminho(*f["arquivo"].split("/")), "rb") as g:
            dados = g.read()
        self.assertNotIn(b"SEGREDO", dados)
        self.assertEqual(QImage.fromData(dados).width(), revisao.LADO)

    def com_fotos(self):
        f = {"autor": "A", "ano": 2000, "licenca": "CC0", "licenca_url": "", "fonte": "Wikimedia Commons",
             "pagina": "", "miniatura": "", "tipo": "image/jpeg", "arquivo": "imagens/x.jpg", "usar": False}
        self.a["fotos"] = [{**f, "titulo": "1", "legenda": "The old church"},  # como a versão 1.0.0 gravava
                           {**f, "titulo": "2", "legenda": "Rua Halfeld", "original": "Rua Halfeld", "lingua": ""},
                           {**f, "titulo": "3", "legenda": "Jogo de futebol", "original": "x", "lingua": ""}]
        self.r = revisao.Revisao(self.a, tempfile.mkdtemp())
        self.addCleanup(self.r.reject)
        return self.r

    def visiveis(self):
        return [i for i in range(self.r.lista.count()) if not self.r.lista.item(i).isHidden()]

    def test_legenda_em_outra_lingua_pede_traducao(self):
        r = self.com_fotos()
        r.lista.item(0).setCheckState(Qt.CheckState.Checked)
        self.assertIn("Traduzir (inglês)", r.lista.item(0).text())
        r.salvar()
        self.assertIn("inglês", r.aviso.text())
        self.assertEqual(r.lista.currentRow(), 0)
        with mock.patch.object(revisao.QDesktopServices, "openUrl") as abrir:
            r.traduzir()
        self.assertEqual(abrir.call_args[0][0].host(), "translate.google.com")
        r.f_legenda.setText("A igreja antiga")
        r.salvar()
        f = Atlas.abrir(self.a.pasta)["fotos"][0]
        self.assertEqual((f["legenda"], f["original"], f["usar"]), ("A igreja antiga", "The old church", True))

    def test_manter_legenda_original(self):
        r = self.com_fotos()
        r.lista.item(0).setCheckState(Qt.CheckState.Checked)
        r.lista.setCurrentRow(0)
        r.f_manter.setChecked(True)
        r.salvar()
        self.assertEqual(Atlas.abrir(self.a.pasta)["fotos"][0]["legenda"], "The old church")

    def test_descartar_filtrar_e_buscar(self):
        r = self.com_fotos()
        r.lista.item(2).setCheckState(Qt.CheckState.Checked)
        r.lista.setCurrentRow(2)
        r.descartar()
        self.assertEqual((self.visiveis(), r.lista.currentRow()), ([0, 1], 1))
        r.busca.setText("halfeld")
        self.assertEqual(self.visiveis(), [1])
        r.busca.clear()
        r.filtro.setCurrentText("Legenda a traduzir")
        self.assertEqual(self.visiveis(), [0])
        r.filtro.setCurrentText("Descartadas")
        self.assertEqual(self.visiveis(), [2])
        r.salvar()
        f = Atlas.abrir(self.a.pasta)["fotos"]
        self.assertEqual([(x["usar"], bool(x.get("descartada"))) for x in f],
                         [(False, False), (False, False), (False, True)])
        self.assertEqual([x["legenda"] for x in f], ["The old church", "Rua Halfeld", "Jogo de futebol"])

    def test_arquivo_que_nao_e_imagem(self):
        c = os.path.join(tempfile.mkdtemp(), "x.jpg")
        with open(c, "w") as f:
            f.write("<script>")
        with self.assertRaises(ErroAtlas):
            revisao.importar_foto(self.a, c)

    def test_cancelar_nao_grava(self):
        self.r.textos["historia"][0].setPlainText("não salvar")
        self.r.reject()
        self.assertNotEqual(Atlas.abrir(self.a.pasta)["textos"]["historia"]["texto"], "não salvar")
        self.assertEqual(self.r.abas.count(), len(SECOES) + 1)


if __name__ == "__main__":
    unittest.main()
