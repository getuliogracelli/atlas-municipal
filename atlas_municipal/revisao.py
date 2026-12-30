"""Revisão: a pessoa valida e complementa os textos e escolhe as fotos do livro."""
import datetime as dt
import os
from urllib.parse import urlencode

from qgis.PyQt.QtCore import QSize, Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QIcon, QImage, QImageReader, QPixmap
from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                                 QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                                 QPlainTextEdit, QPushButton, QSpinBox, QSplitter, QTabWidget, QVBoxLayout,
                                 QWidget)

from .nucleo import ErroAtlas, fotos
from .nucleo.atlas import SECOES, nome_arquivo
from .nucleo.rede import Rede
from .tarefa import iniciar

LICENCAS = ["CC BY-NC-SA 4.0", "CC BY-SA 4.0", "CC BY 4.0", "Domínio público",
            "Uso autorizado pelo titular neste atlas"]
LADO = 3000
FILTROS = {  # nome: (foto, está marcada?) -> aparece na lista?
    "Disponíveis": lambda x, usar: not x.get("descartada"),
    "No livro": lambda x, usar: usar,
    "Legenda a traduzir": lambda x, usar: fotos.falta_traduzir(x) and not x.get("descartada"),
    "Descartadas": lambda x, usar: bool(x.get("descartada"))}
DICAS = {
    "personalidades": "Escreva sobre pessoas ligadas ao município: nome, o que fez e a fonte da informação.",
    "curiosidades": "Escreva os fatos curiosos e diga a fonte de cada um."}


def importar_foto(atlas, caminho):
    """Copia a foto para o atlas como JPEG, sem os metadados (que podem ter a localização de quem fotografou)."""
    leitor = QImageReader(caminho)
    leitor.setAutoTransform(True)
    leitor.setDecideFormatFromContent(True)
    if not leitor.canRead():
        raise ErroAtlas("O arquivo não é uma imagem que o QGIS consiga ler.")
    img = leitor.read()
    if img.isNull():
        raise ErroAtlas("Não foi possível abrir a imagem.")
    if max(img.width(), img.height()) > LADO:
        img = img.scaled(LADO, LADO, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    img = img.convertToFormat(QImage.Format.Format_RGB32)
    for k in img.textKeys():
        img.setText(k, "")
    os.makedirs(atlas.caminho("imagens"), exist_ok=True)
    base, n = "foto_" + nome_arquivo(os.path.splitext(os.path.basename(caminho))[0])[:40], 1
    while os.path.exists(atlas.caminho("imagens", f"{base}_{n}.jpg")):
        n += 1
    rel = f"imagens/{base}_{n}.jpg"
    if not img.save(atlas.caminho(*rel.split("/")), "JPG", 92):
        raise ErroAtlas("Não foi possível gravar a imagem na pasta do atlas.")
    return rel


class Revisao(QDialog):
    def __init__(self, atlas, cache, pai=None):
        super().__init__(pai)
        self.atlas, self.cache = atlas, cache
        self.fotos = [dict(f) for f in atlas["fotos"]]
        self.tarefa, self.atual = None, -1
        self.setWindowTitle(f"Revisão: {atlas['municipio']['nome']}")
        self.resize(980, 720)
        v = QVBoxLayout(self)
        f = QFormLayout()
        self.autor = QLineEdit(atlas["autor"])
        self.autor.setPlaceholderText("Nome que assina o atlas (aparece na capa e nos mapas)")
        f.addRow("Elaboração", self.autor)
        v.addLayout(f)
        self.abas = QTabWidget()
        v.addWidget(self.abas, 1)
        self.textos = {chave: self._aba_texto(chave, titulo) for chave, titulo in SECOES}
        self._aba_fotos()
        self.aviso = QLabel()
        self.aviso.setTextFormat(Qt.TextFormat.PlainText)
        self.aviso.setWordWrap(True)
        v.addWidget(self.aviso)
        self.botoes = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                       | QDialogButtonBox.StandardButton.Cancel)
        self.botoes.button(QDialogButtonBox.StandardButton.Save).setText("Salvar")
        self.botoes.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        self.botoes.accepted.connect(self.salvar)
        self.botoes.rejected.connect(self.reject)
        v.addWidget(self.botoes)
        self._buscar_miniaturas()

    # --- textos -------------------------------------------------------------

    def _aba_texto(self, chave, titulo):
        t = self.atlas["textos"].get(chave) or {"texto": "", "fonte": "", "validado": False}
        w = QWidget()
        v = QVBoxLayout(w)
        dica = QLabel(DICAS.get(chave, "Rascunho feito com dados oficiais. Confira, corrija e complemente."))
        dica.setWordWrap(True)
        corpo = QPlainTextEdit(t["texto"])
        fonte = QLineEdit(t["fonte"])
        ok = QCheckBox("Conferi este texto. Pode entrar no livro.")
        ok.setChecked(t["validado"])
        f = QFormLayout()
        f.addRow("Fonte", fonte)
        for x in (dica, corpo):
            v.addWidget(x)
        v.addLayout(f)
        v.addWidget(ok)
        self.abas.addTab(w, titulo)
        return corpo, fonte, ok

    def _problema_nos_textos(self):
        for i, (chave, titulo) in enumerate(SECOES):
            corpo, fonte, ok = self.textos[chave]
            if ok.isChecked() and not (corpo.toPlainText().strip() and fonte.text().strip()):
                self.abas.setCurrentIndex(i)
                return f"{titulo}: para validar, o texto e a fonte precisam estar preenchidos."
        return None

    # --- fotos --------------------------------------------------------------

    def _aba_fotos(self):
        w = QWidget()
        v = QVBoxLayout(w)
        dica = QLabel("Só entram no livro as fotos marcadas. Confira se mostram mesmo o município, descarte as que "
                      "não interessam e escreva a legenda em português. Autoria e licença já vêm preenchidas.")
        dica.setWordWrap(True)
        v.addWidget(dica)
        topo = QHBoxLayout()
        self.filtro, self.busca = QComboBox(), QLineEdit()
        for nome in FILTROS:
            self.filtro.addItem(nome)
        self.busca.setPlaceholderText("Buscar na legenda ou na autoria")
        self.busca.setClearButtonEnabled(True)
        self.conta = QLabel()
        for x, peso in ((self.filtro, 0), (self.busca, 1), (self.conta, 0)):
            topo.addWidget(x, peso)
        v.addLayout(topo)

        self.lista = QListWidget()
        self.lista.setIconSize(QSize(120, 90))
        self.lista.setWordWrap(True)
        self.ampliada = QLabel()
        self.ampliada.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ampliada.setMinimumSize(360, 270)
        lado = QWidget()
        d = QVBoxLayout(lado)
        d.setContentsMargins(0, 0, 0, 0)
        d.addWidget(self.ampliada, 1)
        self.f_original = QLabel()
        self.f_original.setTextFormat(Qt.TextFormat.PlainText)
        self.f_original.setWordWrap(True)
        self.b_traduzir = QPushButton("Abrir no Google Tradutor")
        self.b_traduzir.setToolTip("Abre o navegador com a legenda original. Confira a tradução antes de copiar.")
        self.b_traduzir.clicked.connect(lambda _=False: self.traduzir())
        self.f_manter = QCheckBox("Manter a legenda como está")
        f = QFormLayout()
        self.f_legenda, self.f_autor, self.f_fonte = QLineEdit(), QLineEdit(), QLineEdit()
        self.f_legenda.setMaxLength(300)
        self.f_ano = QSpinBox()
        self.f_ano.setRange(1799, dt.date.today().year)
        self.f_ano.setSpecialValueText("sem data")
        self.f_licenca = QComboBox()
        self.f_licenca.addItems(LICENCAS)
        for nome, c in (("Original", self.f_original), ("Legenda", self.f_legenda), ("", self.b_traduzir),
                        ("", self.f_manter), ("Autoria", self.f_autor), ("Ano", self.f_ano),
                        ("Fonte ou acervo", self.f_fonte), ("Licença", self.f_licenca)):
            f.addRow(nome, c)
        d.addLayout(f)
        divisor = QSplitter()
        divisor.addWidget(self.lista)
        divisor.addWidget(lado)
        divisor.setSizes([480, 440])
        v.addWidget(divisor, 1)

        base = QHBoxLayout()
        self.b_descartar = QPushButton("Descartar foto")
        self.b_descartar.clicked.connect(lambda _=False: self.descartar())
        b = QPushButton("Acrescentar foto minha...")
        b.clicked.connect(lambda _=False: self.acrescentar())
        base.addWidget(self.b_descartar)
        base.addStretch(1)
        base.addWidget(b)
        v.addLayout(base)
        self.abas.addTab(w, "Fotografias")
        self.imagens = {}  # linha: imagem ampliada
        for x in self.fotos:
            if "lingua" not in x and not x.get("propria"):  # atlas feito na versão anterior
                x["original"] = x["legenda"]
                x["lingua"] = fotos.LINGUAS.get(fotos.lingua(x["legenda"]), "")
            self._incluir_item(x)
        self.lista.currentRowChanged.connect(self._mostrar)
        self.lista.itemChanged.connect(lambda _: self._contar())
        self.filtro.currentIndexChanged.connect(lambda _: self.filtrar())
        self.busca.textChanged.connect(lambda _: self.filtrar())
        self._mostrar(-1)
        self.filtrar()

    def _rotulo(self, x):
        aviso = f"Traduzir ({x['lingua']}): " if fotos.falta_traduzir(x) else ""
        return f"{aviso}{x['legenda'][:110]}\n{x['ano'] or 'sem data'} · {x['autor']} · {x['licenca']}"

    def _incluir_item(self, x):
        i = QListWidgetItem(self._rotulo(x))
        i.setFlags(i.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        i.setCheckState(Qt.CheckState.Checked if x.get("usar") else Qt.CheckState.Unchecked)
        self.lista.addItem(i)
        if x.get("arquivo"):
            leitor = QImageReader(self.atlas.caminho(*x["arquivo"].split("/")))
            tam = leitor.size()
            if tam.isValid():
                leitor.setScaledSize(tam.scaled(700, 525, Qt.AspectRatioMode.KeepAspectRatio))
            self._por_imagem(self.lista.count() - 1, leitor.read())

    def _por_imagem(self, i, img):
        if img.isNull() or i >= self.lista.count():
            return
        self.imagens[i] = img
        self.lista.item(i).setIcon(QIcon(QPixmap.fromImage(img.scaled(
            240, 180, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))))
        if i == self.atual:
            self._ampliar()

    def _ampliar(self):
        img = self.imagens.get(self.atual)
        if img is None:
            self.ampliada.setText("" if self.atual < 0 else "Carregando a foto...")
            return
        self.ampliada.setPixmap(QPixmap.fromImage(img.scaled(
            self.ampliada.contentsRect().size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)))

    def _marcada(self, i):
        return self.lista.item(i).checkState() == Qt.CheckState.Checked

    def filtrar(self):
        """Mostra só as fotos do filtro e da busca; a ordem e a escolha não mudam."""
        self._guardar_campos()
        serve, busca = FILTROS[self.filtro.currentText()], self.busca.text().strip().lower()
        for i, x in enumerate(self.fotos):
            self.lista.item(i).setHidden(not (serve(x, self._marcada(i))
                                              and busca in f"{x['legenda']} {x['autor']}".lower()))
        self._contar()

    def _contar(self):
        n = sum(self._marcada(i) for i in range(self.lista.count()))
        self.conta.setText(f"{n} no livro, de {len(self.fotos)}")

    def descartar(self):
        """Descarta a foto selecionada, ou a traz de volta. A foto continua no filtro Descartadas."""
        i = self.atual
        if not 0 <= i < len(self.fotos):
            return
        self.fotos[i]["descartada"] = not self.fotos[i].get("descartada")
        if self.fotos[i]["descartada"]:
            self.lista.item(i).setCheckState(Qt.CheckState.Unchecked)
        self.filtrar()
        n = self.lista.count()
        visivel = next((k for k in (*range(i, n), *range(i - 1, -1, -1)) if not self.lista.item(k).isHidden()), -1)
        self.lista.setCurrentRow(visivel)
        self._mostrar(visivel)

    def traduzir(self):
        """Só com o clique da pessoa: leva a legenda pública do Commons ao tradutor, no navegador."""
        if 0 <= self.atual < len(self.fotos):
            q = urlencode({"sl": "auto", "tl": "pt", "op": "translate", "text": self.fotos[self.atual]["original"]})
            QDesktopServices.openUrl(QUrl("https://translate.google.com/?" + q))

    def _guardar_campos(self):
        """Leva o que foi digitado para a foto que estava selecionada."""
        if not 0 <= self.atual < len(self.fotos):
            return
        x = self.fotos[self.atual]
        x["legenda"] = self.f_legenda.text().strip()
        x["ano"] = self.f_ano.value() if self.f_ano.value() > self.f_ano.minimum() else None
        x["manter"] = self.f_manter.isChecked()
        if x.get("propria"):
            x.update(autor=self.f_autor.text().strip(), fonte=self.f_fonte.text().strip(),
                     licenca=self.f_licenca.currentText())
        self.lista.item(self.atual).setText(self._rotulo(x))

    def _mostrar(self, i):
        self._guardar_campos()
        self.atual = i
        x = self.fotos[i] if 0 <= i < len(self.fotos) else None
        propria, estrangeira = bool(x and x.get("propria")), bool(x and x.get("lingua"))
        for c in (self.f_legenda, self.f_ano, self.b_descartar):
            c.setEnabled(x is not None)
        for c in (self.f_autor, self.f_fonte, self.f_licenca):
            c.setEnabled(propria)  # crédito do Commons não se altera
        for c in (self.b_traduzir, self.f_manter):
            c.setVisible(estrangeira)
        x = x or {"legenda": "", "autor": "", "fonte": "", "ano": None, "licenca": ""}
        self.b_descartar.setText("Recuperar foto" if x.get("descartada") else "Descartar foto")
        self.f_original.setText(f"({x['lingua']}) {x['original']}" if estrangeira else x.get("original", ""))
        self.f_manter.setChecked(bool(x.get("manter")))
        self.f_legenda.setText(x["legenda"])
        self.f_legenda.setCursorPosition(0)
        self.f_autor.setText(x["autor"])
        self.f_fonte.setText(x["fonte"])
        self.f_ano.setValue(x["ano"] or self.f_ano.minimum())
        if x["licenca"] and self.f_licenca.findText(x["licenca"]) < 0:
            self.f_licenca.addItem(x["licenca"])
        self.f_licenca.setCurrentIndex(self.f_licenca.findText(x["licenca"]))
        self._ampliar()

    def acrescentar(self, caminhos=None):
        if caminhos is None:
            caminhos, _ = QFileDialog.getOpenFileNames(self, "Escolher fotos", "",
                                                       "Imagens (*.jpg *.jpeg *.png *.tif *.tiff *.webp)")
        for c in caminhos:
            try:
                rel = importar_foto(self.atlas, c)
            except ErroAtlas as e:
                self.aviso.setText(f"{os.path.basename(c)}: {e}")
                continue
            x = {"titulo": rel, "legenda": "", "autor": "", "ano": None, "licenca": LICENCAS[0],
                 "licenca_url": "", "fonte": "", "pagina": "", "miniatura": "", "tipo": "image/jpeg",
                 "arquivo": rel, "usar": True, "propria": True}
            self.filtro.setCurrentIndex(0)
            self.busca.clear()
            self.fotos.append(x)
            self._incluir_item(x)
            self._contar()
            self.lista.setCurrentRow(len(self.fotos) - 1)

    def _problema_nas_fotos(self):
        for i, x in enumerate(self.fotos):
            if not x["usar"]:
                continue
            problema = ("Toda foto do livro precisa de legenda, autoria e fonte. Complete a foto selecionada."
                        if not (x["legenda"] and x["autor"] and x["fonte"]) else
                        f"A legenda desta foto está em {x['lingua']}. Escreva em português, ou marque "
                        "\"Manter a legenda como está\"." if fotos.falta_traduzir(x) else None)
            if problema:
                self.abas.setCurrentIndex(len(SECOES))
                self.lista.item(i).setHidden(False)
                self.lista.setCurrentRow(i)
                return problema
        return None

    def _buscar_miniaturas(self):
        faltam = [(i, x["miniatura"]) for i, x in enumerate(self.fotos) if x["miniatura"] and not x["arquivo"]]
        if not faltam:
            return
        achadas = self.miniaturas = {}

        def baixar(t):
            rede = Rede(self.cache, t.isCanceled)
            for i, url in faltam:
                achadas[i] = rede.baixar(url, limite=5_000_000)
                t.mensagem.emit(str(i))
        self.aviso.setText("Carregando as miniaturas...")
        self.tarefa = iniciar("Atlas: miniaturas", baixar, self._miniaturas_prontas, self._por_miniatura)

    def _por_miniatura(self, i):
        self._por_imagem(int(i), QImage.fromData(self.miniaturas.get(int(i), b"")))

    def _miniaturas_prontas(self, t):
        self.tarefa = None
        self.aviso.setText("Algumas miniaturas não chegaram: " + t.erro if t.erro else "")

    # --- salvar -------------------------------------------------------------

    def salvar(self):
        self._guardar_campos()
        for i, x in enumerate(self.fotos):
            x["usar"] = self.lista.item(i).checkState() == Qt.CheckState.Checked
        problema = self._problema_nos_textos() or self._problema_nas_fotos()
        if problema:
            self.aviso.setText(problema)
            return
        self._parar()
        faltam = [x for x in self.fotos if x["usar"] and not x["arquivo"]]
        if not faltam:
            return self._gravar()
        self.botoes.setEnabled(False)

        def baixar(t):
            rede = Rede(self.cache, t.isCanceled)
            for n, x in enumerate(faltam):
                t.mensagem.emit(f"Baixando foto {n + 1} de {len(faltam)}...")
                f = fotos.baixar(rede, self.atlas.pasta, x["titulo"])
                if f:
                    x["arquivo"] = f["arquivo"]
        self.tarefa = iniciar("Atlas: fotos", baixar, self._baixou, self.aviso.setText)

    def _baixou(self, t):
        self.tarefa = None
        self.botoes.setEnabled(True)
        falta = [x for x in self.fotos if x["usar"] and not x["arquivo"]]
        if falta:
            QMessageBox.warning(self, "Fotografias", f"{len(falta)} foto(s) não puderam ser baixadas e ficaram "
                                "desmarcadas. O restante foi salvo.\n\n" + (t.erro or ""))
            for x in falta:
                x["usar"] = False
        self._gravar()

    def _gravar(self):
        self.atlas["autor"] = self.autor.text().strip()
        for chave, (corpo, fonte, ok) in self.textos.items():
            antes = self.atlas["textos"].get(chave) or {"texto": "", "editado": False}
            texto = corpo.toPlainText().strip()
            self.atlas["textos"][chave] = {
                "texto": texto, "fonte": fonte.text().strip(), "validado": ok.isChecked(),
                "editado": antes["editado"] or texto != antes["texto"].strip()}
        self.atlas["fotos"] = self.fotos
        try:
            self.atlas.salvar()
        except OSError:
            self.aviso.setText("Não foi possível gravar na pasta do atlas.")
            return
        self.accept()

    def _parar(self):
        if self.tarefa:
            try:
                self.tarefa.terminou.disconnect()
                self.tarefa.mensagem.disconnect()
                self.tarefa.cancel()
            except (RuntimeError, TypeError):
                pass
            self.tarefa = None

    def reject(self):
        self._parar()
        super().reject()
