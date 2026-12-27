# Dataset — Carta de Serviços da Justiça do Trabalho de 1º e 2º Graus (TRT11)

Fonte: https://portal.trt11.jus.br/index.php/sociedades/carta-de-servicos-da-justica-do-trabalho-de-1-e-2-graus
(página índice com 18 serviços; cada serviço tem uma subpágina com uma tabela de 13 campos).

## Como reproduzir
```bash
pip install requests beautifulsoup4 lxml
python3 scrape_carta.py            # usa cache em raw/; --refresh baixa de novo
python3 validate_dataset.py        # confere campos, duplicatas, links, resíduos
```

## Arquivos em `data/`
| Arquivo | Para quê |
|---|---|
| `chunks.jsonl` | **Indexação/busca/RAG.** 234 chunks (18 serviços × 13 campos), um por campo, autocontidos. Use `texto_para_embedding`. |
| `servicos.jsonl` | Um registro por serviço, com campos, links e diagnóstico de linguagem. |
| `carta_servicos.json` | Tudo junto + metadados da coleta. |
| `carta_servicos.md` | Documento único em Markdown, para colar em contexto de LLM (~68 KB). |
| `servicos.csv` / `links.csv` | Visão tabular; 45 links com serviço e campo de origem. |
| `raw/` | HTML original de cada página (rastreabilidade). |

## Campos de cada serviço
Cada campo recebeu um nome estável e uma **pergunta em linguagem simples** (`pergunta_cidadao`), útil para casar com a consulta de quem busca:

| campo | pergunta_cidadao | rótulo original na página |
|---|---|---|
| o_que_e | O que é este serviço? | O que é? |
| unidade_responsavel | Quem é responsável pelo serviço? | Unidade Responsável |
| formas_de_atendimento | Como posso ser atendido? | Quais são as formas de atendimento? |
| requisitos | O que preciso fazer para usar o serviço? | O que eu preciso fazer para obter o serviço? |
| etapas | Quais são as etapas do serviço? | Quais são as principais etapas… |
| como_opinar | Como posso dar minha opinião sobre o serviço? | Quais são os locais e as formas para dar minha opinião… |
| link_servico | Onde acesso o serviço? | Link para o serviço |
| tempo_de_espera | Quanto tempo vou esperar pelo atendimento? | Previsão de tempo de espera… |
| prazo_maximo | Qual é o prazo para o serviço ser concluído? | Prazo máximo para a conclusão… |
| formas_de_comunicacao | Como o tribunal vai falar comigo? | Formas de comunicação com a pessoa interessada |
| prioridades_de_atendimento | Quem tem prioridade no atendimento? | Prioridades de atendimento |
| tratamento_de_manifestacoes | Como o tribunal trata minhas manifestações? | Procedimentos para receber e responder… |
| consulta_andamento | Como acompanho o andamento do meu pedido? | Formas de consulta sobre o andamento… |

`diagnostico_linguagem` (por campo): palavras, palavras por sentença, Flesch adaptado ao português
(aproximado, heurístico), sentenças com mais de 25 palavras, jargões, siglas, links com texto genérico,
links sem texto e links cujo texto é uma URL crua.

## Tratamentos aplicados na coleta
- **E-mails protegidos (cloaking do Joomla)** são montados por JavaScript; foram decodificados lendo o script (sem executá-lo).
- **Links do Google Docs** (`google.com/url?q=…&usg=…`) foram trocados pelo destino real.
- Numeração herdada no título (ex.: "11 - Acessar o PJe") foi removida; o original fica em `titulo_original_pagina`.
- Botões de compartilhamento e CSS do índice foram descartados. A verificação de cobertura não achou nenhuma palavra de conteúdo perdida.
- Seção "Compromissos e Padrões de Qualidade de Atendimento" aparece só como cabeçalho, sem conteúdo, em todas as páginas.

## Defeitos da fonte (preservados, não corrigidos)
- `pedir-acesso-a-informacao`: o rótulo "Prioridades de atendimento" traz um trecho solto (`Resolução CNJ nº 425/2021).`, parêntese sem abertura). Foi anexado ao campo com a marcação "Trecho solto no rótulo…".
- `Unidade Responsável` do Balcão Virtual: "cada unidade é responsável pelas suas informações" (não identifica a unidade).
- Um e-mail aparece com espaço indevido no texto da página (`sec.judiciaria@trt11 .jus.br`); o dataset usa o endereço do `href`.
- Na página "Pedir acesso à informação", o campo "O que é?" termina com ".." (ponto duplicado na origem).
- Muitos links usam a URL crua como texto (32 ocorrências): problema de acessibilidade para leitores de tela.

## Limites
- Coleta de um único instante (`coletado_em`); o conteúdo muda sem aviso. Rode com `--refresh` periodicamente.
- Telefones, horários e endereços estão em texto livre, sem normalização estruturada.
- O índice de Flesch é só uma referência; valide com leitores reais.

## Site de consulta (GitHub Pages)
Pasta `docs/`: site estático (HTML, CSS e JS puros, sem dependências nem rastreadores), no formato de buscador.
Visual da Justiça do Trabalho (Manual de Identidade Visual v1.1); busca, textos e recursos seguem
`linguagem-simples.md` e as práticas de acessibilidade do gov.br.

**Atualizar o conteúdo**
```bash
python3 scrape_carta.py --refresh   # baixa a Carta de novo
python3 validate_dataset.py
python3 build_site.py               # regenera docs/dados.js
git add -A && git commit -m "Atualiza a Carta" && git push   # o Pages republica sozinho
```
- Temas, palavras-chave da busca e atalhos: editar no topo de `build_site.py`.
- Visual: `docs/css/estilo.css`. Comportamento: `docs/js/app.js`. Estrutura: `docs/index.html`.
- O texto dos serviços **não é reescrito**: aparece como está na Carta oficial, organizado por pergunta.

**Atalhos, assuntos e "Mais acessados"**
- Atalhos (uma linha, com emoji), assuntos (emoji e cor azul/verde/amarelo) e palavras-chave: no topo de `build_site.py`.
- O bloco da página inicial lê `data/mais_acessados.json`. O título é sempre **"Serviços mais acessados"**. Sem números
  de acesso, o site mostra a seleção editorial (na ordem do arquivo), sem nota na tela. Com números, ordena
  por acessos e mostra período e fonte. Nenhum número é inventado.
- Para atualizar com dados reais, exporte um CSV de qualquer estatística (página + acessos) e rode:
  ```bash
  python3 importar_acessos.py exportacao.csv --periodo "jan a mar/2027" --fonte "GoatCounter"
  python3 build_site.py && git add -A && git commit -m "Atualiza mais acessados" && git push
  ```
- Contagem automática (opcional, desligada): crie uma conta gratuita em goatcounter.com e escreva o código do site em
  `docs/config.js` (`contador`). Conta só o caminho da página, sem cookies e sem o texto das buscas.
  Depois, exporte o CSV no painel do GoatCounter e use o comando acima. A ligação com o GoatCounter ainda não foi testada.

**Incorporar no Google Sites:** Inserir > Incorporar > Por URL, colar o endereço do site, tamanho "Página inteira".
Teste local: `cd docs && python3 -m http.server 8000`.

**Acessibilidade:** link "Ir para o conteúdo", marcos (header/main/footer), foco visível, navegação por teclado,
aumento de letra, alto contraste, links que abrem em outra aba avisam leitores de tela, `prefers-reduced-motion`.
Inclui o widget VLibras (tradutor de Libras do gov.br, carregado de vlibras.gov.br). Falta: teste com leitor de tela e com pessoas do público.

## Textos em linguagem simples (página de cada serviço)

Cada serviço tem uma versão simples em `data/simplificado.json`: para que serve, o que ter em mãos, passos numerados,
botões de ação (ligar, WhatsApp, e-mail, abrir link) e informações extras recolhidas. O texto completo da Carta
continua na página, em "Texto completo da Carta de Serviços".

- **Conferir fidelidade:** `python3 validar_simplificado.py`. Todo telefone, e-mail, endereço, prazo, horário e número
  da versão simples precisa existir no texto original (erro = algo inventado). Avisa também o que o original tem e a versão simples não cita.
- **Revisão pela unidade:** preencha `revisado_por` e `revisado_em` (AAAA-MM-DD) no serviço. Enquanto estiver vazio, a página
  avisa que o texto ainda não foi revisado pela unidade responsável.
- Depois de editar: `python3 build_site.py`, `git commit` e `git push`.

## Página inicial (dados e ícones)
- "Carta de Serviços em números" (fim da página): total de serviços, categorias e data da conferência vêm dos dados.
  O número de acessos só aparece com o GoatCounter ligado em `docs/config.js` e a opção de contagem pública marcada.
- Ícones das categorias: os do portal do TRT11, em `docs/img/icones/<id da categoria>.png`.
- "Mais acessados" mostra 3 serviços.
