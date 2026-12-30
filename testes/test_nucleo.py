"""Núcleo: rede, geografia, relevo, satélite, textos, fotos e coleta, sem internet."""
import json
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from base import COD, RedeFalsa, UF, coletar
from atlas_municipal.nucleo import Cancelado, ErroAtlas, cores, fotos, geo, ibge, relevo, satelite
from atlas_municipal.nucleo.atlas import Atlas, nome_arquivo, num, reais
from atlas_municipal.nucleo.coleta import Coleta
from atlas_municipal.nucleo.rede import conferir


class TesteBasico(unittest.TestCase):
    def test_so_https_e_servidor_conhecido(self):
        for u in ("http://servicodados.ibge.gov.br/a", "https://exemplo.com/a", "file:///c:/a",
                  "https://servicodados.ibge.gov.br:8080/a", "https://servicodados.ibge.gov.br@exemplo.com/a"):
            with self.assertRaises(ErroAtlas, msg=u):
                conferir(u)
        self.assertTrue(conferir("https://servicodados.ibge.gov.br/a"))

    def test_fuso_e_escala(self):
        self.assertEqual(geo.epsg_utm(-43.3, -21.7), 31983)
        self.assertEqual(geo.epsg_utm(-60.7, 2.8), 31974)
        with self.assertRaises(ErroAtlas):
            geo.epsg_utm(10, 50)
        e = geo.escala_para(17000, 10000)
        x0, y0, x1, y1 = geo.janela_mapa(0, 0, e)
        self.assertGreaterEqual(x1 - x0, 17000)
        self.assertGreater(geo.escala_para(17300, 10000), e - 1)

    def test_numeros(self):
        self.assertEqual(num(1234567.891, 2), "1.234.567,89")
        self.assertEqual(num(None), "sem dado")
        self.assertEqual(reais(23271627), "R$ 23,27 bilhões")
        self.assertEqual(reais(25000), "R$ 25,0 milhões")
        self.assertEqual(nome_arquivo("São João d'Aliança/.."), "Sao_Joao_d_Alianca")

    def test_sidra_sem_dado(self):
        self.assertEqual([ibge._valor(v) for v in ("-", "...", "X", "12.5")], [0.0, None, None, 12.5])

    def test_html_vira_texto(self):
        t = ibge.limpar("Um&nbsp;<b>dois</b><script>alert(1)</script><br>tr&ecirc;s &lt;img src=x onerror=a&gt; 5 < 6")
        self.assertNotIn("alert", t)
        self.assertNotIn("img", t)
        self.assertEqual(t.split("\n"), ["Um dois", "três 5 < 6"])

    def test_licencas(self):
        for ok in ("CC BY-SA 4.0", "CC BY 2.0", "Public domain", "CC0"):
            self.assertTrue(fotos.licenca_livre(ok), ok)
        for nao in ("CC BY-NC 4.0", "CC BY-ND 2.0", "Fair use", "", None, "All rights reserved"):
            self.assertFalse(fotos.licenca_livre(nao), nao)

    def test_mediana_ignora_nuvem(self):
        pilha = np.full((5, 3, 4, 4), 50, "u1")
        pilha[0] = 250
        limpo = np.ones((5, 4, 4), bool)
        limpo[0] = False
        limpo[:, 0, 0] = False
        img, sem, ha = satelite.mediana(pilha, limpo)
        self.assertTrue((img == 50).all())
        self.assertEqual((int(sem.sum()), bool(ha.all())), (1, True))

    def test_equidistancia_cresce_com_a_escala(self):
        self.assertLessEqual(relevo.equidistancia(400, 1100, 10, 50000), relevo.equidistancia(400, 1100, 10, 1e6))


class TesteCores(unittest.TestCase):
    def test_cores_oficiais(self):
        for tema, nome, cor in (
                ("geologia", "Proterozoico Neoproterozoica", None), ("solos", "LATOSSOLO AMARELO", "#fecc5c"),
                ("geomorfologia", "1Baixada Maranhense", "#ffff00"), ("vegetacao", "Savana Parque", None),
                ("geomorfologia", "6Corpo d´água continental", None), ("bioma", "Pampa", "#fff0d5"),
                ("clima", "subquente, úmido 1 a 2 meses secos", "#66c87f")):
            c = cores.cor(tema, nome)[1]
            self.assertRegex(c, "^#[0-9a-f]{6}$")
            self.assertNotEqual(c, cores.SEM_COR, nome)
            if cor:
                self.assertEqual(c, cor)

    def test_idade_que_falta_herda_a_do_nivel_acima(self):
        self.assertEqual(cores.cor("geologia", "Fanerozoico Cenozoica Quaternário Inventado"),
                         cores.cor("geologia", "Fanerozoico Cenozoica Quaternário"))
        self.assertEqual(cores.cor("solos", "")[1], cores.SEM_COR)
        self.assertEqual(cores.cor("solos", None)[1], cores.SEM_COR)

    def test_regime_do_clima(self):
        self.assertEqual(cores.regime("Tropical Brasil Central, mesotérmico brando - média entre 10 e 15° C, "
                                      "semi-úmido 4 a 5 meses"), "mesotérmico brando, semi-úmido 4 a 5 meses secos")
        self.assertEqual(cores.regime("Massa d'água"), "Massa d'água")


class TesteLegendas(unittest.TestCase):
    def test_lingua(self):
        for t, c in (("View of the church in Juiz de Fora", "en"), ("Vista da igreja matriz", "pt"),
                     ("Estação ferroviária", "pt"), ("Vista de la iglesia", "es"), ("Juiz de Fora", ""), ("", "")):
            self.assertEqual(fotos.lingua(t), c, t)

    def test_prefere_o_portugues(self):
        self.assertEqual(fotos._legenda({"_type": "lang", "en": "The church", "pt": "A igreja"}), ("A igreja", ""))
        self.assertEqual(fotos._legenda({"_type": "lang", "en": "The <b>church</b>"}), ("The church", "inglês"))
        self.assertEqual(fotos._legenda({"_type": "lang", "en": "Vista da igreja"}), ("Vista da igreja", ""))
        self.assertEqual(fotos._legenda({"_type": "lang", "ja": "教会"})[1], "outra língua")
        self.assertEqual(fotos._legenda("Igreja"), ("Igreja", ""))

    def test_falta_traduzir(self):
        x = {"legenda": "The church", "original": "The church", "lingua": "inglês"}
        self.assertTrue(fotos.falta_traduzir(x))
        self.assertFalse(fotos.falta_traduzir({**x, "legenda": "A igreja"}))
        self.assertFalse(fotos.falta_traduzir({**x, "manter": True}))
        self.assertFalse(fotos.falta_traduzir({"legenda": "Praça", "propria": True}))


class TesteEsri(unittest.TestCase):
    def rede(self, resposta):
        r = RedeFalsa(tempfile.mkdtemp())
        r.ler_json = lambda url, **_: conferir(url) and resposta
        return r

    def test_data_e_resolucao(self):
        a = {"DATE (YYYYMMDD)": "20250521", "RESOLUTION (M)": "0.34"}
        self.assertEqual(satelite.esri(self.rede({"results": [{"attributes": a}]}), -43, -21),
                         {"data": "2025-05-21", "celula_m": 0.34})

    def test_sem_data_ou_com_lixo(self):
        for r in ({"results": []}, {"results": [{"attributes": {"DATE (YYYYMMDD)": "Null<b>", "RESOLUTION (M)": "x"}}]}):
            self.assertEqual(satelite.esri(self.rede(r), -43, -21), {"data": "", "celula_m": None})
        with self.assertRaises(ErroAtlas):
            satelite.esri(self.rede({"error": {"code": 500}}), -43, -21)


class TesteColeta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.a = coletar(cls.dir)

    def test_dados_principais(self):
        a = self.a
        m = a["municipio"]
        self.assertEqual((m["nome"], m["uf"], a["numeros"]["populacao"]), ("Alvo do Sul", "MG", 1200))
        # as imagens e o Commons não existem na rede falsa
        self.assertEqual({f["item"] for f in a["falhas"]},
                         {"Setores censitários", "Imagem do município", "Brasão e fotografias"})
        for c in ("municipio", "municipios", "mdt", "declividade", "uso_solo", "rios", "rodovias", "ferrovias",
                  "geologia", "solos"):
            self.assertIn(c, a["camadas"])
        self.assertAlmostEqual(sum(d["pct"] for d in a["relevo"]["declividade"]), 100, delta=0.5)
        self.assertAlmostEqual(sum(u["km2"] for u in a["uso_solo"]), m["area_km2"], delta=m["area_km2"] * 0.01)

    def test_divisa_de_estado_e_de_fuso(self):
        self.assertEqual([(v["nome"], v["uf"]) for v in self.a["municipio"]["vizinhos"]],
                         [("Vizinha Fluminense", "RJ"), ("Vizinha Mineira", "MG")])
        self.assertEqual(self.a["folha"]["epsg"], 31983)
        self.assertIn("Vizinha Fluminense (RJ)", self.a["textos"]["geografia"]["texto"])

    def test_mancha_urbana_da_sede(self):
        """Une as partes vizinhas, deixa de fora o bairro distante e cabe inteira no quadro."""
        x0, x1, y0, y1 = geo.reprojetar(geo.caixa(-42.03, -21.01, -41.98, -20.99), geo.GEO,
                                        self.a["folha"]["epsg"]).GetEnvelope()
        for a, b in zip(self.a["folha"]["mancha"], (x0, y0, x1, y1)):
            self.assertAlmostEqual(a, b, delta=15)
        self.assertIn("areas_urbanas", self.a["camadas"])

    def test_fundo_da_esri_so_referenciado(self):
        a = self.a
        self.assertEqual((a["sede"]["fonte"], a["sede"]["data"]), ("esri", "2025-05-21"))
        self.assertIn("All rights reserved", a["fontes"]["esri"]["credito"])
        self.assertNotIn("{ano}", a["fontes"]["esri"]["credito"])
        self.assertFalse(os.path.exists(a.caminho("dados", "raster", "sede.tif")))
        m, j = a["folha"]["mancha"], a["sede"]["janela"]
        self.assertTrue(j[0] < m[0] and j[1] < m[1] and j[2] > m[2] and j[3] > m[3])

    def test_sem_esri_tenta_o_sentinel(self):
        a = coletar(tempfile.mkdtemp(), fora=("World_Imagery",))
        self.assertNotIn("esri", a["camadas"])
        self.assertIn("Imagem da sede", {f["item"] for f in a["falhas"]})  # a rede falsa também não tem o Sentinel-2

    def test_atlas_da_versao_1_0_0_com_cbers(self):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "atlas.json"), "w") as f:
            json.dump({"formato": 1, "municipio": {"codigo": 1}, "sede": {"fonte": "cbers"},
                       "fontes": {"cbers": {}}, "camadas": ["sede"]}, f)
        a = Atlas.abrir(d)
        self.assertEqual((a["sede"], a["fontes"], a["centro"]), ({}, {}, {}))

    def test_cor_e_legenda_da_geologia(self):
        t = self.a["temas"]["geologia"]
        self.assertEqual([c["classe"] for c in t], ["Q2a - Depósitos Aluvionares (Holoceno)",
                                                    "NPa - Andrelândia (Neoproterozoica)"])
        self.assertEqual(t[0]["cor"], "#fef2e0")
        self.assertIn("Andrelândia (Neoproterozoica, ", self.a["textos"]["geografia"]["texto"])

    def test_municipio_inteiro_na_folha(self):
        from base import CAIXAS
        f = self.a["folha"]
        x0, x1, y0, y1 = geo.reprojetar(geo.caixa(*CAIXAS[COD][1]), geo.GEO, f["epsg"]).GetEnvelope()
        jx0, jy0, jx1, jy1 = f["janela"]
        self.assertTrue(jx0 < x0 and x1 < jx1 and jy0 < y0 and y1 < jy1)

    def test_texto_da_web_limpo(self):
        t = self.a["textos"]["historia"]["texto"]
        self.assertNotIn("alert", t)
        self.assertNotIn("<", t)
        self.assertIn("Bela", t)

    def test_json_sem_caminho_do_computador(self):
        with open(self.a.caminho("atlas.json"), encoding="utf-8") as f:
            t = f.read()
        self.assertNotIn(os.path.basename(self.dir), t)
        self.assertEqual(json.loads(t)["licenca"]["nome"], "CC BY-NC-SA 4.0")
        self.assertTrue(os.path.exists(self.a.caminho("LICENCA.txt")))

    def test_vetores_nos_dois_formatos(self):
        for c in ("municipio", "rios", "geologia"):
            self.assertTrue(os.path.exists(self.a.caminho("dados", "shp", c + ".shp")))
            self.assertTrue(os.path.exists(self.a.caminho("dados", "geojson", c + ".geojson")))

    def test_gerar_de_novo_guarda_o_trabalho(self):
        d = tempfile.mkdtemp()
        a = coletar(d)
        a["textos"]["historia"] = {"texto": "Meu texto", "fonte": "Arquivo", "validado": True, "editado": True}
        a["fotos"] = [{"titulo": "x", "usar": True, "arquivo": "imagens/x.jpg"}]
        a["autor"] = "Alguém"
        a.salvar()
        b = coletar(d)
        self.assertEqual(b["textos"]["historia"]["texto"], "Meu texto")
        self.assertTrue(b["textos"]["historia"]["validado"])
        self.assertEqual((b["fotos"][0]["titulo"], b["autor"]), ("x", "Alguém"))
        self.assertEqual(len(b["camadas"]), len(set(b["camadas"])))

    def test_fonte_fora_do_ar_nao_derruba(self):
        a = coletar(tempfile.mkdtemp(), fora=("anadem", "agregados", "geol"))
        itens = {f["item"] for f in a["falhas"]}
        self.assertLessEqual({"Relevo", "População", "Economia", "Tema: geologia"}, itens)
        self.assertIn("rios", a["camadas"])
        self.assertNotIn("mdt", a["camadas"])
        self.assertIn("Alvo do Sul", a["textos"]["geografia"]["texto"])

    def test_sem_limite_nao_ha_atlas(self):
        d = tempfile.mkdtemp()
        with self.assertRaises(ErroAtlas):
            coletar(d, fora=("municipio_a",))
        self.assertIsNone(Atlas.abrir(os.path.join(d, "Alvo_do_Sul_MG")))

    def test_cancelar(self):
        d = tempfile.mkdtemp()
        r = RedeFalsa(d)
        r.cancelado = lambda: len(r.pedidos) > 6
        with self.assertRaises(Cancelado):
            Coleta(r, d, UF, COD).executar()

    def test_arquivo_estragado(self):
        d = tempfile.mkdtemp()
        for t in ("", "{", "[]", '{"formato": 1}', '{"formato": 9, "municipio": {"codigo": 1}}'):
            with open(os.path.join(d, "atlas.json"), "w") as f:
                f.write(t)
            self.assertIsNone(Atlas.abrir(d), t)


if __name__ == "__main__":
    unittest.main()
