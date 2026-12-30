# Atlas Municipal para QGIS

Gera o atlas de qualquer município brasileiro: mapas prontos e um livro A4 em PDF para impressão.
Usa dados oficiais e abertos. Não precisa de conta, chave nem serviço pago.

**Criada por Getúlio Gracelli Júnior, com o Claude Code, da Anthropic.** Gratuita e de código aberto.
Projeto independente, sem vínculo com a Anthropic, o IBGE ou as outras fontes de dados.

![QGIS com o atlas de Juiz de Fora](docs/manual/img/qgis.png)

*English:* QGIS plugin that generates a print-ready atlas of any Brazilian municipality: about 20 maps from official
and open data, draft texts for you to review, and an A4 book in PDF. The interface is in Portuguese.
Created by Getúlio Gracelli Júnior with Claude Code, by Anthropic.

O passo a passo completo, com telas, está no [manual de uso](atlas_municipal/manual.pdf).

## Instalar

1. No QGIS (3.28 ou mais novo, da série 3), abra **Complementos > Gerenciar e instalar complementos > Instalar a partir do ZIP**.
2. Escolha o arquivo `atlas_municipal-1.2.1.zip`, da página de versões (Releases), e clique em **Instalar complemento**.
3. O botão **Atlas Municipal** aparece na barra de ferramentas. Ele abre o painel à direita.

## Usar

1. Escolha o **estado**, o **município** e a **pasta**. Dá para digitar parte do nome.
2. Clique em **1. Gerar mapas**. Todos os mapas saem em PDF e PNG, sem mais perguntas.
   Um município comum leva de 3 a 6 minutos, conforme a internet. Um muito grande, como Altamira (PA), levou 14 minutos no teste.
   Você pode continuar usando o QGIS enquanto os dados são baixados.
3. Clique em **2. Revisar textos e fotos**. Os textos são rascunhos com dados oficiais: confira, complete e marque
   **Conferi este texto**. Personalidades e fatos curiosos vêm em branco, para você escrever com a fonte.
   Na aba **Fotografias**:
   - marque as que entram no livro. A foto selecionada aparece ampliada ao lado;
   - use **Descartar foto** nas que não têm a ver com o município. Elas saem da lista e podem ser recuperadas no filtro **Descartadas**;
   - edite a legenda e o ano. Se a legenda veio em outra língua, a foto traz o aviso **Traduzir** e só entra no livro depois
     que você escrever a legenda em português ou marcar **Manter a legenda como está**. O botão **Abrir no Google Tradutor**
     abre o navegador com o texto original;
   - acrescente as suas, com legenda, autoria e fonte.
4. Clique em **3. Gerar livro**. Só entram os textos que você conferiu e as fotos que você marcou.

Você pode fechar e continuar outro dia: ao escolher o mesmo município e a mesma pasta, tudo volta.
Se gerar os mapas de novo, os textos editados e as fotos escolhidas continuam.

### Opções

- **Imagem do município**: Sentinel-2, mediana das cenas do mês, sem nuvens. No automático, usa o mês com menos nuvens
  do último ano. Se um mês não basta, inclui os vizinhos, e o mapa informa o período usado.
- **Imagem da sede**: o mapa mostra toda a mancha urbana ligada à sede, segundo o IBGE. Escolha o fundo:
  - **Esri** (padrão): muito nítida. Se a cidade for grande, um segundo mapa mostra o centro em 1:25.000. A Esri reserva
    todos os direitos: aceita o mapa impresso ou em PDF, com o crédito que já sai na página, para uso pessoal, interno,
    acadêmico ou de governo. Para outros usos, peça permissão a ela. A imagem não é copiada para a pasta de dados.
  - **Sentinel-2**: célula de 10 m, licença aberta. Use este se o atlas for circular sem restrição.
- **Arquivo do MapBiomas**: opcional. Baixe o GeoTIFF no site do MapBiomas e indique aqui para usá-lo no mapa de uso do
  solo. Sem ele, o mapa usa o ESA WorldCover de 2021, 10 m.

## O que sai na pasta

| Pasta ou arquivo | Conteúdo |
|---|---|
| `livro/` | O livro em PDF |
| `mapas/` | Cada mapa em PDF e PNG |
| `dados/shp`, `dados/geojson`, `dados/raster` | As camadas usadas |
| `imagens/`, `graficos/` | Fotos, brasão, bandeira e gráficos |
| `atlas.json` | Números, textos, fontes e licenças, prontos para uma futura página na internet |
| `projeto.qgz` | Projeto do QGIS, criado quando você começa com um projeto vazio |
| `LICENCA.txt` | A licença do atlas |

Cada mapa também fica no QGIS como um layout, em **Projeto > Layouts**, para você ajustar.

## Mandar para a gráfica

- O livro tem 216 × 303 mm: A4 em pé com 3 mm de sangria em cada lado. Não há marcas de corte.
- O número de páginas é múltiplo de 4, e a margem interna é maior, para a encadernação.
- As cores estão em RGB. Se a gráfica pedir CMYK, ela converte. Peça uma prova antes da tiragem.

## Fontes

| Tema | Fonte |
|---|---|
| Limites, rios, estradas, ferrovias, localidades | IBGE, BC250 2025 (BCIM nos municípios muito grandes) |
| Geologia, relevo, solos, vegetação, biomas, clima | IBGE, BDiA, Biomas e Mapa de Clima |
| Cores dos mapas temáticos | IBGE: simbologia oficial do BDiA (2026), estilo da camada de biomas e legenda do Mapa de Clima (2002) |
| Área urbana | IBGE, Áreas Urbanizadas do Brasil, 2022 |
| Altitude, declividade e curvas de nível | ANADEM, 30 m (UFRGS e ANA) |
| Uso do solo | ESA WorldCover 2021, ou o arquivo do MapBiomas |
| População, domicílios, setores | IBGE, Censo 2022 e estimativas |
| Economia | IBGE: PIB, empresas, lavouras e rebanhos |
| História | IBGE, Biblioteca |
| Imagens | Copernicus Sentinel-2, 10 m; Esri World Imagery como fundo dos mapas da sede |
| Fotos, brasão e bandeira | Wikimedia Commons, só com licença livre |

## Licença

- **Atlas gerado**: CC BY-NC-SA 4.0. Todos podem usar, copiar e adaptar, com crédito e sem vender.
- **Dados, imagens e fotos de terceiros**: mantêm a licença de origem, que vem escrita no atlas. Alguns permitem venda,
  e a licença do atlas não muda isso. A imagem da Esri não entra na licença aberta.
- **Código da extensão**: GPL versão 2 ou posterior, a mesma do QGIS.

## Limites que vale conhecer

- Rios, estradas, geologia e solos foram levantados em 1:250.000. Em municípios pequenos, o mapa avisa que a escala é
  maior que a dos dados.
- O clima do IBGE é de 1:5.000.000: serve para a região, não para detalhes do município.
- No mapa de geologia, a cor indica a idade da rocha, como nos mapas do IBGE. Unidades da mesma idade têm a mesma cor;
  a sigla escrita no mapa e na legenda as distingue.
- O aviso de legenda em outra língua é automático e pode errar em textos muito curtos.
- O brasão e as fotos vêm do Wikimedia Commons, que é colaborativo. Confira antes de imprimir.
- Se uma fonte estiver fora do ar, os outros mapas saem, e o painel diz o que faltou. Clique de novo para tentar.
- O fundo da Esri é lido pela internet na hora de gerar mapas e livro. Se ele não responder, a extensão avisa. A data
  escrita no mapa vale para o centro da sede; as bordas podem ser de outro dia.

## Para quem desenvolve

```powershell
.\testar.bat
```

```powershell
python docs/manual/gerar.py
```

```powershell
python empacotar.py
```

O primeiro roda os testes sem internet; o segundo refaz o manual, com o Edge ou o Chrome; o terceiro cria o ZIP em `dist/`. O desenho está em `docs/desenho.md`.
