# Atlas Municipal: desenho

Situação: **aprovado pelo usuário e construído** (versão atual: 1.2.0).

## Para que serve

Gerar no QGIS um livro (atlas) de um município brasileiro, em PDF pronto para impressão,
com mapas, dados, textos e fotos, sempre com fonte. O mesmo material servirá depois a uma
página web, que não será feita agora.

## Decidido pelo usuário

- O livro não será vendido, por enquanto.
- Página A4 em pé.
- Um volume por município.
- Textos só de fontes oficiais, como rascunho: a pessoa valida e complementa antes do livro.
- Seção sobre a geografia física do município.
- Escolha do município por listas de estado e município.
- Programação elegante e enxuta.
- Os mapas saem prontos assim que o município é escolhido, sem esperar a revisão do livro.
- Atlas com licença que permita a todos usar, mas nunca vender.

## Propostas aceitas

- **Fotos do Wikimedia Commons.** "Só fontes oficiais" foi a resposta sobre os textos. Mantive o
  Commons nas fotos porque é onde há imagens antigas e atuais com licença clara. O acervo do IBGE
  exige pedido prévio por e-mail. A alternativa é usar só fotos do usuário.
- **Personalidades e curiosidades** ficam em branco para o usuário escrever e citar a fonte: não
  há fonte oficial nacional para elas. Em branco, a seção não entra no livro.
- **Economia** é redigida pela extensão a partir dos números do IBGE, em frases simples e revisáveis.
- **"Municípios vizinhos"** aparece duas vezes no pedido: um mapa de situação e um mapa que compara
  população e densidade.
- **Licença CC BY-NC-SA 4.0** para o atlas (ver adiante).
- **Duas imagens de satélite**: Sentinel-2 (10 m) para o município inteiro e Esri World Imagery como
  fundo dos mapas da sede. O CBERS-4A saiu na 1.1.0, a pedido. A Esri reserva todos os direitos: a
  imagem é só referenciada, nunca copiada para os dados, e o atlas a declara fora da licença aberta.
  Quem precisa de tudo aberto escolhe o Sentinel-2 também para a sede.
- **Dados** em SHP, para uso no QGIS, e em GeoJSON, para a futura página web.

## Caminhos considerados

| Caminho | A favor | Contra |
|---|---|---|
| **Layouts do QGIS (proposto)** | mapas vetoriais em escala exata; páginas editáveis; nada a instalar | diagramação de texto simples |
| HTML convertido em PDF | texto mais bonito | mapas viram imagem; perde a edição |
| Scribus ou LaTeX | melhor acabamento | exige instalar outro programa |

## Uso

1. O usuário escolhe estado, município e pasta, e clica em **Gerar mapas**. Todos os mapas saem
   prontos nesse clique: abertos no QGIS como layouts e gravados em PDF e PNG. Nada depende da
   revisão de textos e fotos.
2. Para o livro, a tela de revisão mostra cada texto como rascunho, com a fonte ao lado. Ele corrige,
   complementa e marca **Validado**. Texto não validado não entra no livro. Ele também escreve personalidades e curiosidades,
   escolhe a data da imagem da sede e as fotos, e acrescenta as suas (arquivo, legenda, autor, data, fonte e licença, obrigatórios).
3. Clica em **Gerar livro**, que reúne os mapas já prontos, os textos e as fotos.

Refazer o livro não baixa tudo de novo nem apaga textos e fotos já revisados.

## Imagem de satélite sem nuvens

- Mediana mensal do Sentinel-2 (satélites 2A, 2B e 2C) calculada pela própria extensão, sem conta nem
  chave: lê as cenas do mês, descarta nuvem e sombra pela classificação que acompanha a imagem (com
  margem ao redor) e tira a mediana de cada ponto.
- A extensão sugere o mês mais limpo dos últimos 12; a pessoa pode escolher outro mês e ano.
- Se o mês não bastar, junta os meses vizinhos até cobrir a área. O mapa informa o período usado e o
  número de cenas. Sobra de nuvem é medida e avisada, nunca escondida.
- Google Earth Engine: possível, mas não entra. Exige de cada pessoa conta Google, projeto no Google
  Cloud, cadastro de uso não comercial e cota mensal, para usar as mesmas imagens Sentinel-2.
- Planet mensal: não entra. O acesso gratuito (NICFI) terminou em 2025; o substituto é pago.

## Livro

| Seção | Fonte |
|---|---|
| Capa, ficha, sumário | brasão e foto escolhida, se houver |
| Situação: Brasil, estado, vizinhos | IBGE, malhas |
| Imagem de satélite do município | Copernicus Sentinel-2, mediana mensal sem nuvens, 10 m |
| Área urbana da sede inteira e, se for grande, o centro em 1:25.000 | Esri World Imagery (fundo) ou Sentinel-2, 10 m; IBGE, Áreas Urbanizadas 2022 |
| MDT; altimétrico com curvas; declividade | ANADEM (UFRGS/ANA) |
| Hidrografia | IBGE, BC250 2025 |
| Geografia física: geologia, geomorfologia, solos, vegetação, bioma, clima (mapas e texto) | IBGE, BDiA e mapas temáticos; médias de altitude e declividade do ANADEM |
| Cobertura vegetal e uso do solo, com tabela de áreas | ESA WorldCover 2021, ou arquivo do MapBiomas informado pelo usuário |
| Rodovias e ferrovias | IBGE, BC250 2025 |
| Vizinhos: população e densidade | IBGE, Censo 2022 |
| Censo: mapa por setor, pirâmide etária, cor ou raça, domicílios, saneamento | IBGE, Censo 2022 |
| História | IBGE, biblioteca |
| Economia: PIB, empresas, lavouras, rebanhos | IBGE, tabelas 5938, 9509, 5457, 3939 |
| Personalidades; curiosidades | texto do usuário |
| Fotografias antigas e atuais | Commons e usuário |
| Fontes e licenças | geradas do que de fato foi usado |

## Regras cartográficas

- Todo mapa traz título, escala numérica e gráfica, norte, grade de coordenadas, legenda,
  projeção e datum, fonte com data, e data de elaboração.
- SIRGAS 2000 / UTM no fuso do município; SIRGAS 2000 / Brasil Policônica (EPSG:5880) nos mapas do
  Brasil e do estado.
- Escala arredondada para valor usual (1:50.000, 1:100.000, 1:250.000...).
- Declividade nas classes da Embrapa: 0–3, 3–8, 8–20, 20–45, 45–75 e acima de 75%.
- Curvas de nível com equidistância conforme o relevo e a escala.
- Cores legíveis para daltônicos onde não houver convenção; azul só para água.
- Se a escala do mapa for maior que a da fonte (rios e vias em 1:250.000), a página avisa.
- Fundo da Esri: lido ao vivo por blocos. Antes de exportar, um teste confirma que ele responde. A data
  e a resolução vêm da consulta "identify" do serviço, no ponto da sede.
- Bioma e clima só viram mapa quando o município tem mais de uma classe; com uma só, o texto informa.
- Clima do IBGE é em 1:5.000.000 e geologia, relevo, solos e vegetação em cerca de 1:250.000: o mapa informa a escala da fonte.

## Impressão

- A4 com sangria de 3 mm (216 × 303 mm), 300 dpi, letras em curvas (não dependem de fonte instalada).
- Total de páginas múltiplo de 4, margem interna maior e numeração.
- Limite: o QGIS exporta em RGB, não em CMYK. A gráfica faz a conversão; o README avisa.

## Partes

- `nucleo/rede.py`: downloads, cache, limite de tamanho e lista de servidores permitidos.
- `nucleo/ibge.py`: localidades, malhas, censo, economia, história.
- `nucleo/geo.py`, `nucleo/relevo.py`, `nucleo/satelite.py`: recortes, reprojeção, relevo, uso do solo e imagens.
- `nucleo/textos.py`, `nucleo/coleta.py`: rascunhos; junção de todas as fontes.
- `nucleo/fotos.py`: Commons, só com licença livre reconhecida.
- `nucleo/atlas.py`: grava e lê `atlas.json`, o conteúdo completo do livro.
- `livro/mapas.py`: tabela que descreve cada mapa (camadas, estilo, legenda, fonte).
- `livro/estilo.py`, `livro/folha.py`, `livro/graficos.py`: simbologia, folha A4 e gráficos.
- `livro/livro.py`: monta as páginas e exporta o PDF.
- `painel.py`, `revisao.py`, `tarefa.py`, `plugin.py`: interface e execução em segundo plano.

Um mapa novo é uma linha na tabela, não um arquivo novo.
Downloads e cálculos rodam em `QgsTask`; os layouts, na thread principal.

## Pasta gerada, já pensando na página web

```
Juiz_de_Fora_MG/
  atlas.json      textos, números, fotos, fontes e licenças
  livro/          o livro em PDF
  projeto.qgz
  LICENCA.txt
  mapas/          um PDF e um PNG por mapa
  dados/shp/      dados/geojson/      dados/raster/
  imagens/
```

`atlas.json` não contém caminhos do computador nem HTML: a página web só precisará lê-lo.

## Licença do atlas

- Obra (mapas, textos próprios e montagem): **CC BY-NC-SA 4.0**. Todos podem usar, copiar e adaptar,
  com crédito e a mesma licença, sem uso comercial.
- Aparece nos mapas exportados, na página de créditos do livro, em `atlas.json` e em `LICENCA.txt`.
- Ela não alcança dados e fotos de terceiros, que mantêm a licença de origem. Algumas permitem
  venda, e o atlas não pode proibi-la. A página de créditos separa os dois casos.
- O código da extensão é outro assunto: extensões do QGIS seguem a GPL, que não permite proibir venda.

## Falhas e segurança

- Fonte fora do ar: a extensão avisa e permite tentar de novo. O mapa que faltar não entra no livro
  e aparece no relatório final; nunca sai página em branco sem aviso.
- Texto e nomes vindos da web são dados não confiáveis: validados, limitados e escapados.
- Nenhuma chave, senha ou serviço pago.

## Pronto significa

- Testes automáticos do núcleo e do livro, sem depender da internet.
- ZIP instalado no QGIS 3.40 real, com um município de verdade, e cada página examinada.
- Teste extra com um município pequeno, sem fotos nem personalidades, e com um muito grande.
- README em português, com resumo em inglês, e manual em PDF.

## Fora do escopo

Página web, venda do livro, vários municípios em um volume e conversão para CMYK.
