"""Mapas e livro: elementos obrigatórios, sangria, múltiplo de 4, sumário e o que fica de fora."""
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from base import coletar
from osgeo import gdal
from qgis.core import (QgsRasterLayer, QgsLayoutItemLabel, QgsLayoutItemLegend, QgsLayoutItemMap, QgsLayoutItemPicture,
                       QgsLayoutExporter, QgsLayoutItemScaleBar, QgsProject)
from qgis.PyQt.QtGui import QImage

from atlas_municipal.livro import estilo, folha, livro, mapas


def itens(layout, tipo):
    return [i for i in layout.items() if isinstance(i, tipo)]


def textos(layout, pagina=None):
    return " ".join(i.currentText() for i in itens(layout, QgsLayoutItemLabel)
                    if pagina is None or i.page() == pagina)


class TesteMapas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = QgsProject.instance()
        cls.p.clear()
        cls.a = coletar(tempfile.mkdtemp())
        cls.camadas = estilo.carregar(cls.p, cls.a)
        cls.feitos = mapas.gerar_mapas(cls.p, cls.a, cls.camadas)

    def test_todos_os_pedidos(self):
        chaves = {m["chave"] for m in self.feitos}
        self.assertLessEqual({"situacao_brasil", "situacao_estado", "vizinhos", "satelite", "mdt", "altimetria",
                              "declividade", "hidrografia", "uso_solo", "transportes", "densidade", "geologia",
                              "geomorfologia", "solos", "vegetacao", "sede"}, chaves)

    def test_elementos_obrigatorios(self):
        for m in mapas.disponiveis(self.a, self.camadas):
            la = self.p.layoutManager().layoutByName(f"Atlas: {m.titulo}")
            with self.subTest(m.chave):
                mapa = itens(la, QgsLayoutItemMap)[0]
                self.assertTrue(mapa.grid().enabled() and mapa.grid().annotationEnabled())
                self.assertEqual(len(itens(la, QgsLayoutItemScaleBar)), 1)
                self.assertEqual(len(itens(la, QgsLayoutItemLegend)), 0 if m.chave == "centro" else 1)
                self.assertTrue([i for i in itens(la, QgsLayoutItemPicture) if i.id() == "Norte"])
                t = textos(la)
                for trecho in ("Escala 1:", "Projeção", "SIRGAS 2000", "Fontes: ", "CC BY-NC-SA"):
                    self.assertIn(trecho, t)
                escala = int(re.search(r"Escala 1:([\d.]+)", t)[1].replace(".", ""))
                real = mapa.extent().width() / (mapa.rect().width() / 1000)
                self.assertAlmostEqual(real / escala, 1, delta=0.01)

    def test_legenda_cabe(self):
        for la in self.p.layoutManager().printLayouts():
            for leg in itens(la, QgsLayoutItemLegend):
                f = leg.sceneBoundingRect()
                self.assertLess(f.right(), 137, la.name())
                self.assertLess(f.bottom(), 284, la.name())

    def test_fundo_fora_do_ar_e_percebido(self):
        a = {"sede": {"janela": [660000, 7580000, 670000, 7590000]}, "folha": {"epsg": 31983}}
        for url, certo in ((estilo.MOSAICO_ESRI, True), ("type=xyz&url=file:///nao/existe.png", False)):
            c = QgsRasterLayer(url, "esri", "wms")
            self.assertEqual(estilo.fundo_responde(a, {"esri": c}), certo)
        self.assertTrue(estilo.fundo_responde(a, {}))

    def test_mapa_antigo_sai_e_arquivo_da_pessoa_fica(self):
        pasta = tempfile.mkdtemp()
        for n in ("01_solos.pdf", "07_solos.pdf", "07_solos.txt", "meu_mapa.pdf", "07_meu.pdf"):
            open(os.path.join(pasta, n), "w").close()
        mapas._limpar(pasta, {"07_solos.pdf"})
        self.assertEqual(sorted(os.listdir(pasta)), ["07_meu.pdf", "07_solos.pdf", "07_solos.txt", "meu_mapa.pdf"])

    def test_arquivos(self):
        for m in self.feitos:
            self.assertGreater(os.path.getsize(self.a.caminho(m["pdf"])), 5000)
            img = QImage(self.a.caminho(m["png"]))
            self.assertAlmostEqual(img.width() / img.height(), 210 / 297, delta=0.01)
            r = QImage(img.copy(img.width() // 4, img.height() // 4, img.width() // 2, img.height() // 4))
            cores = {r.pixel(x, y) for x in range(0, r.width(), 9) for y in range(0, r.height(), 9)}
            if m["chave"] == "sede":
                self.assertIn("All rights reserved", textos(self.p.layoutManager().layoutByName(
                    "Atlas: Área urbana da sede")))
            self.assertGreater(len(cores), 1, m["chave"] + " saiu vazio")

    def test_sem_ferrovia_nao_ha_legenda_dela(self):
        a = coletar(tempfile.mkdtemp(), ferrovia=False)
        p = QgsProject()
        c = estilo.carregar(p, a)
        self.assertNotIn("ferrovias", c)
        m = next(m for m in mapas.MAPAS if m.chave == "transportes")
        la = mapas.novo_layout(p, "t")
        mapas.desenhar(folha.Folha(la), m, a, c, p)
        raiz = itens(la, QgsLayoutItemLegend)[0].model().rootGroup()
        self.assertNotIn("Ferrovia", [n.name() for n in raiz.findLayers()])

    def test_barra_e_grade_redondas(self):
        self.assertEqual(folha.tamanho_barra(400000), ("km", 5))
        self.assertEqual(folha.tamanho_barra(25000), ("km", 0.25))
        self.assertEqual(folha.tamanho_barra(5000)[0], "m")
        for g in (0.05, 0.4, 3, 40):
            n = g / folha.intervalo_grade(g)
            self.assertTrue(2 <= n <= 7, (g, n))


class TesteLegenda(unittest.TestCase):
    def test_muitas_classes_de_nome_longo_cabem(self):
        from qgis.core import (QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsProject, QgsRendererCategory,
                               QgsVectorLayer)
        from atlas_municipal.livro.folha import Folha
        from atlas_municipal.livro.mapas import novo_layout
        c = QgsVectorLayer("Polygon?crs=EPSG:4674&field=n:string", "Vegetação", "memory")
        c.setRenderer(QgsCategorizedSymbolRenderer("n", [
            QgsRendererCategory(str(i), QgsFillSymbol(), f"Floresta Ombrófila Densa Submontana {i} (área de uso humano)")
            for i in range(16)]))
        QgsProject.instance().addMapLayer(c, False)
        try:
            leg = Folha(novo_layout(QgsProject.instance(), "t")).legenda([c], 20, 212, 110, 68)
            r = leg.rect()
            self.assertLessEqual(r.width(), 110.5)
            self.assertLessEqual(r.height(), 68.5)
        finally:
            QgsProject.instance().removeMapLayer(c.id())


class TesteLegendaRaster(unittest.TestCase):
    def test_cada_nome_fica_na_sua_cor(self):
        """O item com o nome da banda é retirado; os nomes não podem andar uma posição."""
        import numpy as np
        from osgeo import gdal
        from qgis.core import (QgsPalettedRasterRenderer, QgsProject, QgsRasterLayer, QgsRasterSymbolLegendNode)
        from qgis.PyQt.QtCore import Qt
        from qgis.PyQt.QtGui import QColor
        from atlas_municipal.livro.folha import Folha
        from atlas_municipal.livro.mapas import novo_layout
        caminho = "/vsimem/legenda.tif"
        ds = gdal.GetDriverByName("GTiff").Create(caminho, 4, 4)
        ds.SetGeoTransform((0, 1, 0, 0, 0, -1))
        ds.GetRasterBand(1).WriteArray(np.arange(16).reshape(4, 4) % 4)
        ds = None
        c = QgsRasterLayer(caminho, "Uso")
        classes = {f"Classe {i} com um nome comprido o bastante para ser quebrado em linhas": f"#0000{i}0"
                   for i in range(1, 5)}
        c.setRenderer(QgsPalettedRasterRenderer(c.dataProvider(), 1, [
            QgsPalettedRasterRenderer.Class(i, QColor(cor), nome) for i, (nome, cor) in enumerate(classes.items())]))
        QgsProject.instance().addMapLayer(c, False)
        try:
            for h in (70, 22):
                leg = Folha(novo_layout(QgsProject.instance(), "t")).legenda([c], 20, 212, 110, h)
                nos = leg.model().layerLegendNodes(leg.model().rootGroup().findLayers()[0])
                self.assertTrue(all(isinstance(n, QgsRasterSymbolLegendNode) for n in nos))
                visto = {}
                for n in nos:
                    quadro = n.data(Qt.ItemDataRole.DecorationRole).pixmap(16, 16).toImage()
                    nome = n.data(Qt.ItemDataRole.DisplayRole)
                    visto[" ".join(nome.replace("|", " ").split())] = quadro.pixelColor(
                        quadro.width() // 2, quadro.height() // 2).name()
                self.assertEqual(visto, classes)
        finally:
            QgsProject.instance().removeMapLayer(c.id())


class TesteCredito(unittest.TestCase):
    def test_fonte_nao_abre_pagina_sozinha(self):
        from atlas_municipal.livro.livro import compor
        for n in range(20, 140):
            colunas = compor("\n".join(["Texto de uma linha."] * n), "IBGE")
            self.assertFalse(any([e for *_, e in col] == ["credito"] for col in colunas), n)


class TesteLivro(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = QgsProject.instance()
        cls.p.clear()
        cls.a = coletar(tempfile.mkdtemp())
        cls.camadas = estilo.carregar(cls.p, cls.a)

    def montar(self):
        self.pdf = livro.gerar_livro(self.p, self.a, self.camadas)
        return self.p.layoutManager().layoutByName(livro.NOME)

    def test_livro(self):
        t = self.a["textos"]
        t["historia"]["validado"] = True
        t["geografia"]["validado"] = False
        t["geografia"]["texto"] = "SEGREDO NAO VALIDADO"
        la = self.montar()
        n = la.pageCollection().pageCount()
        self.assertEqual(n % 4, 0)
        tam = la.pageCollection().page(0).pageSize()
        self.assertEqual((tam.width(), tam.height()), (216, 303))
        with open(self.pdf, "rb") as f:
            self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", f.read())), n)
        tudo = textos(la)
        self.assertNotIn("SEGREDO", tudo)
        self.assertNotIn("Personalidades", tudo)
        self.assertNotIn("Fotografias", tudo)
        self.assertIn("[ % 1+1 %]", tudo)  # texto alheio não é calculado como expressão
        _, entradas = livro.montar(self.a, self.camadas, self.p)
        for titulo, pagina in entradas:
            self.assertIn(titulo, textos(la, pagina - 1), (titulo, pagina))

    def test_colunas_nao_perdem_texto(self):
        texto = "\n".join(f"Parágrafo {i} " + "palavra comprida " * (i % 40) + "fim." for i in range(120))
        texto += "\n" + "x" * 400
        col = livro.compor(texto, "Fonte")
        junto = " ".join(li for c in col for _, ls, _ in c for li in ls)
        self.assertEqual(re.sub(r"\s", "", junto), re.sub(r"\s", "", texto + "Fonte: Fonte"))
        trechos = " ".join(li for c in col for _, ls, e in c for _, t, _ in livro._trechos(ls, e) for li in t
                           if li != "\u200b")
        self.assertEqual(trechos.split(), junto.split())
        for c in col:
            for y, ls, _ in c:
                self.assertLessEqual(y + len(ls) * livro.ENTRELINHA, livro.FIM + 0.01)

    def test_justificado(self):
        cheia, curta = ("palavra " * 9).strip(), "Veja"
        t = livro._trechos([cheia, cheia, curta, cheia, "fim."], "corpo")
        self.assertEqual([(i, len(ls), larg) for i, ls, larg in t],
                         [(0, 3, livro.COLUNA), (2, 1, 0), (3, 2, livro.COLUNA), (4, 1, 0)])
        self.assertEqual(livro._trechos([cheia, cheia], "segue")[0][2], livro.COLUNA)  # continua na outra coluna

    def test_ficha_credita_a_ferramenta(self):
        layout = self.montar()  # o parágrafo sai em várias caixas: junta na ordem da página
        caixas = sorted((i for i in itens(layout, QgsLayoutItemLabel) if i.page() == 1), key=lambda i: i.pagePos().y())
        pagina = " ".join(" ".join(i.currentText() for i in caixas).replace("\u200b", " ").split())
        self.assertIn("Extensão criada por Getúlio Gracelli Júnior, com o Claude Code, da Anthropic.", pagina)

    def test_margem_direita_alinhada(self):
        """Mede no desenho: datas, "n.º" e traços soltos enganam a conta de palavras do QGIS."""
        linhas = ["Pela Lei Provincial n.º 2.627, de 07-01-1880, e a Lei",
                  "Central, subquente - média entre 15 e 18 ° C em um", "era um magistrado do tempo colonial nomeado aqui",
                  "(77%), Alinhamentos de Cristas da Depressão do Rio", "- média entre 15 e 18 graus em pelo menos um mês",
                  "\"Casa\" de d'Uvas, denominar-se (ex-Vargem), 49,2% e"]
        la = mapas.novo_layout(self.p, "Margem")
        f = folha.Folha(la)
        livro._por_colunas(f, [[(20 + 10 * i, [li], "segue") for i, li in enumerate(linhas)]])
        s = QgsLayoutExporter.ImageExportSettings()
        s.dpi = 200
        c = os.path.join(tempfile.mkdtemp(), "m.png")
        QgsLayoutExporter(la).exportToImage(c, s)
        a, mm = gdal.Open(c).ReadAsArray()[:3].min(0), 200 / 25.4
        for i in range(len(linhas)):
            tinta = np.flatnonzero((a[int((20 + 10 * i) * mm):int((26 + 10 * i) * mm)] < 128).any(0))
            self.assertAlmostEqual(tinta[-1] / mm - f.x0, livro.COLUNA, delta=0.6)

    def test_limite_visivel_na_capa_e_na_imagem(self):
        s = self.camadas["contorno_imagem"].renderer().symbol()
        self.assertEqual(s.symbolLayerCount(), 2)
        baixo, cima = s.symbolLayer(0), s.symbolLayer(1)
        self.assertGreater(baixo.color().lightness(), 200)
        self.assertGreater(baixo.width(), 2 * cima.width())
        self.assertEqual((cima.color().lightness() < 40, cima.useCustomDashPattern(), len(cima.customDashVector())),
                         (True, True, 6))
        self.assertIn("contorno_imagem", next(m for m in mapas.MAPAS if m.chave == "satelite").camadas)
        capa = [i for i in itens(self.montar(), QgsLayoutItemMap) if i.page() == 0][0]
        self.assertIn(self.camadas["contorno_imagem"], capa.layers())

    def test_nada_validado(self):
        for t in self.a["textos"].values():
            t["validado"] = False
        self.assertEqual(len(livro.fora_do_livro(self.a)), 7)
        self.assertEqual(self.montar().pageCollection().pageCount() % 4, 0)

    def test_cancelar(self):
        self.assertIsNone(livro.gerar_livro(self.p, self.a, self.camadas, cancelado=lambda: True))


if __name__ == "__main__":
    unittest.main()
