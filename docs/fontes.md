# Fontes verificadas

Testes de 29/12/2026, na área de Juiz de Fora (MG, código 3136702), sem cadastro e sem chave.
"Recorte" significa que se lê só a área do município, sem baixar o arquivo nacional.

| Tema | Fonte | Resultado do teste | Licença ou condição |
|---|---|---|---|
| Lista de estados e municípios | IBGE, API de localidades | responde (MG em 0,5 s) | citar o IBGE |
| Limites: Brasil, estado, municípios | IBGE, API de malhas v3 | responde (MG inteiro: 2,2 MB) | citar o IBGE |
| População, área, densidade, idade, sexo, cor ou raça | IBGE, Censo 2022, API de agregados | responde | citar o IBGE |
| PIB municipal | IBGE, tabela 5938 | responde, até 2023 | citar o IBGE |
| Setores censitários | IBGE, geometria do Censo 2022, por estado | responde; abre dentro do ZIP remoto (MG: 51.387 setores) | citar o IBGE |
| População por setor | IBGE, agregados por setor (básico) | baixa em 7,9 s (15 MB, Brasil) e traz a população por setor | citar o IBGE |
| Rios, massas d'água, rodovias, ferrovias | IBGE, BC250 2025, WFS | responde (688 trechos de rio na área) | ver "Uso comercial" |
| Rodovias federais | DNIT, SNV, WFS | responde; versão mais nova vista: 202610A | termos **não verificados** |
| Rios e vias, mais detalhe | OpenStreetMap, Overpass | responde (199 cursos d'água, 64 trechos de ferrovia, 2.536 vias) | ODbL: citar os colaboradores do OSM |
| Relevo (terreno) | ANADEM v1, UFRGS/ANA, 30 m | recorte em 4,8 s | ANA: "O acesso ao dado é livre"; não há licença nomeada |
| Relevo (superfície) | Copernicus GLO-30 | recorte em 13,4 s | não conferida |
| Satélite | Sentinel-2 L2A, 10 m (AWS) | recorte em 12,4 s | Aviso legal do Copernicus |
| Satélite, mais detalhe | Esri World Imagery | responde; usada só como fundo da sede | mapa estático com crédito; ver abaixo |
| Uso do solo | ESA WorldCover 2021, 10 m | recorte em 2,5 s | CC BY 4.0 |
| Uso do solo | MapBiomas Coleção 11, 30 m | **bloqueado (403)** para acesso anônimo no endereço direto; a página oficial aponta para o Google Drive | CC BY 4.0 |
| História do município | IBGE, API da biblioteca | responde, inclusive em municípios pequenos | citar o IBGE |
| Resumo, economia, curiosidades | Wikipédia em português | responde | CC BY-SA 4.0 |
| Personalidades | Wikidata | responde | CC0 |
| Fotos atuais e antigas, brasão, bandeira | Wikimedia Commons | responde, com autor, data e licença por imagem | varia por imagem |
| Fotos antigas do acervo | IBGE, biblioteca | **não automatizar** | uso gratuito, mas com pedido prévio por e-mail |

## Uso comercial

O termo da BC250 **2019** proíbe comercializar os dados sem autorização por escrito do IBGE.
A documentação técnica da versão 2025 não traz termo de uso nem trata de venda (busca por
palavras no PDF). Isso não prova que a venda seja livre: para um livro vendido, peça autorização
ao IBGE ou use rios e vias do OpenStreetMap, que permite uso comercial.

O aviso legal do Copernicus permite reproduzir, distribuir e adaptar, com o crédito "Contains modified Copernicus Sentinel data [ano]".

## Municípios pequenos

| Município | História no IBGE (caracteres) | Artigo na Wikipédia | Nascidos ali no Wikidata |
|---|---|---|---|
| Serra da Saudade (MG) | cerca de 5.100 | sim | 1 |
| Borá (SP) | cerca de 2.400 | sim | 0 |
| Lima Duarte (MG) | cerca de 5.700 | sim | 10 |
| Coxixola (PB) | cerca de 4.100 | sim | 0 |

Conclusão: o texto histórico existe em geral, mas personalidades, curiosidades e fotos antigas
podem faltar. O livro precisa aceitar conteúdo próprio e omitir a seção vazia, sem inventar nada.

## Tabelas do IBGE com dados por município

5938 (PIB, até 2023), 9509 (empresas, até 2024), 5457 (lavouras, até 2025), 3939 (rebanhos, até 2025),
6579 (população estimada, até 2026) e, do Censo 2022: 9514, 9923, 9543, 4712, 6803, 6805 e 6892.

## Imagens de alta resolução

| Fonte | Resolução | Resultado | Licença |
|---|---|---|---|
| INPE, CBERS-4A WPM fusionado | 2 m | **não usada** desde a 1.1.0, a pedido | CC BY 4.0 |
| Esri World Imagery | 0,34 m em Juiz de Fora (21/05/2025) | responde; **usada** como fundo | mapas estáticos em certos usos, "All rights reserved" |

Termos da Esri para mapas estáticos (https://doc.esri.com/en/arcgis-online/latest/reference/static-maps.html,
lidos em 29/12/2026): mapa impresso ou em PDF, com crédito junto dele, vale para uso pessoal, uso interno, relatório a
cliente, divulgação da própria organização, publicação acadêmica e obra de governo. Qualquer outro uso pede permissão;
venda direta é o exemplo citado. A página não diz se vale só para quem tem conta ArcGIS. O serviço não se destina a
exportar blocos para uso sem internet, por isso a extensão não salva a imagem.

## Geografia física (IBGE, WFS)

Respondem na área de teste: BDIA geol_area, geom_area, pedo_area e vege_area; CREN lm_bioma_250 e
clima_5000. O INMET publica as normais climatológicas em planilhas por estação; o conteúdo delas
não foi verificado.

## Mediana mensal do Sentinel-2 (AWS, sem conta)

Teste com células de 20 m, máscara de nuvem SCL com margem de 100 m. "Sem dado" é o que ficou vazio.

| Área e mês | Cenas | Tempo | Sem dado | Olhando a imagem |
|---|---|---|---|---|
| Juiz de Fora, julho de 2026 | 14 | 64 s | 0,11% | limpa |
| Juiz de Fora, janeiro de 2026 | 5 | 30 s | 0,09% | restos de nuvem |
| Belém, fevereiro de 2026 | 6 | 23 s | 53,49% | não examinada |

O INPE também publica mosaicos prontos do Sentinel-2 para o Brasil (`mosaic-s2-brazil-3m-1`), mas
são trimestrais, vão até junho de 2026 e a licença consta como "proprietary".

Planet: programa gratuito NICFI encerrado em 2025. Earth Engine: gratuito para uso não comercial,
com conta Google, projeto no Google Cloud, cadastro e cota mensal.

## Cores dos mapas temáticos (versão 1.1.0)

| Tema | O que define a cor | Origem |
|---|---|---|
| Geologia | idade da unidade (`nm_tempo_g`), 100 classes | IBGE, `simbologia_geol_area.zip`, BDiA 2026 |
| Relevo | unidade de relevo (`legenda`), 563 classes | IBGE, `simbologia_geom_area.zip`, BDiA 2026 |
| Solos | subordem do SiBCS (`legenda_2`), 46 classes | IBGE, `simbologia_pedo_area.zip`, BDiA 2026 |
| Vegetação | formação ou uso (`legenda_2`), 54 classes | IBGE, `simbologia_vege_area.zip`, BDiA 2026 |
| Biomas | bioma, 6 classes | estilo `lm_bioma_250` do geosserviço do IBGE |
| Clima | temperatura e meses secos, 23 classes | legenda impressa do Mapa de Clima do Brasil, IBGE, 2002 |

Os pacotes estão em `https://geoftp.ibge.gov.br/informacoes_ambientais/`, nas pastas `vetores/escala_250_mil/versao_2026/simbologia_*`
de cada tema. O mapa de clima está em `climatologia/mapas/brasil/Map_BR_clima_2002.pdf`; suas cores foram lidas dos quadros
da legenda. Tudo foi reunido em `atlas_municipal/nucleo/cores_ibge.json`. Uma idade geológica sem cor própria usa a do nível acima.

A mancha urbana vem da camada `CGEO:AU_2026_AreasUrbanizadas2022_Brasil` (IBGE, Áreas Urbanizadas do Brasil, 2022).
Áreas a menos de 250 m umas das outras contam como uma mancha só.
