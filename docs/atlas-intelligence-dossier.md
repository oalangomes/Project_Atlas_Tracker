# Dossiê de Inteligência Individual

O dossiê orienta a comissão técnica a decidir onde observar um atleta, o que aproveitar no curto prazo e qual hipótese acompanhar no próximo corte. A primeira entrega é um relatório Markdown de consulta, com fatos rastreáveis e análise editorial. O piloto é [Alex Robertson no ARGILA H/179](dossie-alex-robertson-h179.md).

## Perguntas e estrutura editorial

| Seção | Pergunta que precisa responder | Evidência mínima |
| --- | --- | --- |
| Identidade e síntese | Quem é o atleta e qual decisão o relatório pode apoiar? | Identidade temporal, carreira, clube, temporada, data, corte e escopo das competições. |
| Capacidade e posição | Quais recursos o cadastro sugere? Onde ele está registrado e onde atuou? | Overall, potencial e atributos pertinentes. Posições primárias e alternativas, slot salvo com sua semântica e posição observada por partida, cada qual com origem. |
| Avaliação funcional | Que contribuições os indicadores sustentam? Qual função ainda precisa ser observada? | Métricas relevantes para a família posicional, com contraste entre capacidade, contribuição medida e evidência direta de instrução ou função. |
| Desempenho e utilização | Quanto jogou nas fontes disponíveis e o que produziu? | Nota de jogo, minutos, partidas e métricas da posição. Preservar histórico importado, MatchStats completo, união, divergências e cobertura do clube. Informar a distribuição posicional quando verificável. |
| Evolução e comparações | O que mudou no mesmo atleta? Como ele se compara com alternativas plausíveis? | Cortes da mesma identidade, janelas e denominadores explícitos. Pares do mesmo universo, com posição, amostra e exposição, ou abstenção justificada. |
| Diagnóstico e recomendações | O que manter, testar ou revisar? Que observação mudaria a leitura? | Cada diagnóstico central liga evidências a uma interpretação. Cada ação informa condição, indicador de acompanhamento e limite. |
| Evidências e limitações | O que pode ser conferido e até onde se pode concluir? | Referências verificadas, unidade, origem, cobertura e amostra. Registrar ausência, dado parcial, fonte conflitante e posição ou função indeterminada. |

A [metodologia de leitura por posição](sports-methodology-library.md#aplicação-no-dossiê-individual) determina quais indicadores entram. O relatório preserva a precisão do leitor e a usa antes do arredondamento. Comparações de percentuais mostram diferenças em pontos percentuais quando reportadas. O perfil cita atributos pertinentes, enquanto os cortes por posição ou competição exigem denominadores próprios.

## Responsabilidades e contrato proposto

1. **Atlas hospeda a sessão e fixa o recorte.** Usa o adaptador OpenCode existente, a configuração local isolada e uma lista mínima de operações já existentes no Sports MCP. Restringe workspace, carreira, temporada, corte e atleta. Anexa uma síntese do método obrigatório ao sistema do agente. As skills existentes ficam acessíveis para investigação complementar.
2. **Sports MCP entrega fatos, computações e referências.** O host registra os itens estruturados realmente consultados e seus recibos inteiros. O agente escolhe quais evidências sustentam sua leitura. O host pode fornecer o contexto, a ficha, o resumo e a cobertura inicial como itens do mesmo registro, permitindo que o agente use seus passos para investigar posições observadas, períodos, pares ou contradições.
3. **OpenCode entrega escolhas e interpretação.** O agente devolve seletores `{evidence_id, field}` de um conjunto fechado por seção, observações qualitativas, hipóteses e ações condicionais. `evidence_id` é um identificador do registro da sessão. `field` aponta para um campo aprovado do item, por exemplo `value.snapshot_history.minutes`. O modelo seleciona a evidência sem repetir o valor ou reconstruir os parâmetros de verificação. Prosa analítica aponta para os mesmos seletores.
4. **Atlas resolve os seletores e publica os valores.** Recupera valor, unidade, amostra, origem e cobertura da resposta estruturada e reexecuta a verificação dos recibos centrais com os argumentos originais. Usa o parser estrito, schema e guardas de afirmações tipadas já existentes como ponto de partida. Renderiza as tabelas e citações em Markdown, com estados explícitos para dados ausentes. Uma afirmação com número publicado precisa vir de um campo resolvido. Juízos esportivos seguem para revisão editorial.
5. **ai-memory guarda hipóteses longitudinais pelo host atual.** O registro usa identidade temporal, carreira e corte, com referência à evidência e uma condição para revisão. Uma hipótese recuperada precisa de revalidação no recorte aplicável. O benchmark inicial desabilita leitura e escrita de memória nos dois braços.

### Recibo autocontido por sessão

O catálogo Evolution já devolve `reference_id`, `item_id`, fonte, revisão e parâmetros normalizados. O adaptador conhece o nome do leitor pelo evento de ferramenta. A opção inicial é guardar o recibo completo no Atlas, indexado pelo identificador curto apresentado ao agente. O guarda chama `get_data_provenance` com o objeto original. Em H/179, a verificação determinística confirmou o item `summary` de `get_player_performance`. Na requalificação, o agente tentou usar um nome de métrica ou item como nome da ferramenta. [Ocorrência e controle](player-analyst-methodology.md#nova-homologação-h179-com-rubrica-estrita--19122026)

Para um consumidor externo que precise revalidar referências sem o adaptador, a extensão mínima candidata é tornar o recibo inteiro copiável na resposta v2. Só entra se o protótipo demonstrar que o evento do OpenCode omite dados necessários ou que um consumidor autorizado precisa dessa portabilidade. Primeiro conferir, com a sonda determinística existente, se o evento contém a resposta completa e se o parser existente já pode capturá-la. O contrato v1 segue disponível. [Envelope Evolution](sports-mcp/response-contract.md#contrato-evolution-20) · [Adaptador existente](../atlas/player_analyst.py) · [Afirmações tipadas](../atlas/player_analyst_claims.py)

## Validação em bancada · Robertson H/179

O [consumidor experimental do Atlas](../atlas/individual_dossier.py) recebe a resposta Evolution, fixa o escopo e confere cada item e origem com uma releitura independente da consulta normalizada, na mesma revisão. A releitura parte sem cursor e usa a paginação da sessão de verificação. O Atlas guarda o recibo completo, autoriza o campo para cada seção e chama `get_data_provenance` antes de devolver o valor, a origem, a unidade e a cobertura. A releitura é necessária porque uma resposta `verified: true` comprova o recibo canônico. Um recibo válido pode acompanhar um valor alterado no transporte.

Em H/179, o cliente stdio em leitura imutável resolveu **43 campos e blocos factuais**, verificou **38 recibos distintos** e rejeitou os **13 controles negativos**. A Comissão reproduziu o histórico importado de Robertson com 15 atuações, 980 minutos e nota ponderada 7,85. O dossiê preservou a união com 24 atuações, 1.602 minutos e nota média 7,75 e o MatchStats com 23 atuações e 1.512 minutos. A bancada também confirmou que posição indeterminada permanece ausente e que zero gols de pênalti é um valor observado. O SHA-256 da cópia foi o mesmo antes e depois.

A releitura de **três eventos reais arquivados** do OpenCode recuperou e verificou a ficha e duas observações de histórico. Rejeitou o evento antigo de comparação de períodos porque os dois itens provinham de uma versão anterior da projeção. A revisão do checkpoint era a mesma, mas os recibos e o conteúdo divergiam depois da inclusão de métricas e taxas no leitor. O dossiê usa a comparação lida na execução atual. O envelope forneceu os argumentos suficientes para montar o recibo no Atlas. Esses resultados sustentam o reaproveitamento pelo host sem extensão do Sports MCP. Não houve nova inferência nem aceite autônomo.

Para reproduzir, use a cópia congelada no workspace. O argumento de eventos é opcional e depende do arquivo de evidência já arquivado.

```powershell
& ./.venv/Scripts/python.exe -B -m tests.qualify_individual_dossier `
  --database artifacts/atlas-intelligence-m2/argila-checkpoint.sqlite3 `
  --output artifacts/atlas-intelligence-dossier `
  --opencode-events artifacts/sports-mcp-evolution/opencode-3wylne83/stdout
```

O dossiê factual e o recibo da execução ficam no workspace local em `artifacts/atlas-intelligence-dossier/`. A [edição para revisão](dossie-alex-robertson-sessao-experimental.md) reúne os resultados das sessões com autoria identificada. A [entrada de bancada](../tests/qualify_individual_dossier.py) usa escolhas determinísticas de campos do piloto. O fluxo HTTP e a configuração do Player Analyst v1 continuam usando o contrato existente.

### Sessão experimental no OpenCode

A [entrada da sessão única](../tests/qualify_individual_dossier_opencode.py) parte dos fatos verificados pelo Atlas, passa ao OpenCode um conjunto pequeno de opções editoriais e autoriza `get_player_performance` no MCP restrito a Robertson e ao corte. O modelo escolhe opções pelos nomes curtos e devolve diagnóstico e acompanhamento sem números no texto. O Atlas expande essas opções em seletores, confere a leitura recebida no evento da CLI e a vincula ao mesmo recibo do resumo factual. Os valores do dossiê saem do registro original de evidências. A interpretação do modelo conserva sua identificação e segue para revisão esportiva humana.

A entrada exige o OpenCode 2.4.6, a cópia imutável H/179 e o Ollama local com o mesmo digest do `qwen3.5:9b` da rodada anterior. A porta informada é do processo no loopback. Use uma pasta de saída nova. O programa executa um único `opencode run` e guarda os eventos e o resultado. Se faltar a leitura MCP obrigatória, o arquivo factual fica marcado como parcial e a interpretação candidata é guardada no JSON. A memória fica desligada nesse fluxo.

```powershell
& ./.venv/Scripts/python.exe -B -m tests.qualify_individual_dossier_opencode `
  --database artifacts/atlas-intelligence-m2/argila-checkpoint.sqlite3 `
  --opencode .tools/windows/opencode-2.4.6/opencode.exe `
  --ollama-port $ollamaPort `
  --output artifacts/atlas-intelligence-dossier/live-h179
```

**Sessão experimental inicial.** A primeira sessão real encerrou em 42,9 s com OpenCode 2.4.6 e Ollama 0.40.8. O modelo escolheu `historico` e `matchstats`, devolveu o diagnóstico e o acompanhamento em um bloco JSON e concluiu com 1.124 tokens de saída registrados. Faltou a chamada ao resumo `get_player_performance` durante a sessão. A revisão dos mesmos eventos, sem nova inferência, confirmou as escolhas, expandiu os seletores e devolveu **43 campos e blocos factuais com 38 recibos distintos verificados**. O histórico importado manteve **15 atuações, 980 minutos e nota ponderada 7,85**. O SHA-256 da cópia permaneceu igual. O aceite factual do Atlas ficou comprovado e o procedimento da sessão ficou incompleto. [Dossiê factual parcial para revisão](dossie-alex-robertson-sessao-experimental.md)

Para reavaliar a saída arquivada, use `--replay artifacts/atlas-intelligence-dossier/live-h179` com `--database` e uma nova pasta `--output`. O modo de replay dispensa `--opencode` e `--ollama-port`. Ele sai com código 1 quando o procedimento permaneceu incompleto, mesmo que tenha gravado o resultado factual parcial. A interpretação fica disponível no registro para revisão esportiva. No ensaio focalizado seguinte, retirar do briefing os valores que a ferramenta deveria buscar resultou em uma chamada concluída ao MCP, com o mesmo recibo verificado pelo Atlas. O diagnóstico do agente ainda excedeu a evidência sobre a atuação como volante. O Player Analyst permanece experimental e o benchmark entre modelos fica adiado. [Resultados e parecer](atlas-dossie-robertson-review.md#investigação-mcp-e-evidências)

## Aceite e recuperação

| Cenário | Resultado exigido |
| --- | --- |
| Referências de perfil, histórico, MatchStats e cobertura levam ao corte correto | O Atlas publica os objetos de cada fonte com seus denominadores. Uma nota ponderada do histórico nunca é formada com a nota média ou minutos da união. |
| Recibo trocado, referência desconhecida, campo incompatível ou revisão diferente | O guarda rejeita a afirmação afetada. Se ela for central, o candidato fica bloqueado. Revisão alterada requer obter os itens novamente sob uma mesma revisão. |
| Posição ou dados de função ausentes | O dossiê preserva o dado nominal, descreve a cobertura observada e registra qual leitura funcional exige evidência adicional. |
| Campo parcial, erro transitório ou prazo esgotado | Mostrar o estado do leitor e manter as evidências já aceitas. Repetir uma leitura somente se `retryable`, dentro do mesmo orçamento. Se faltar evidência central, guardar diagnóstico da sessão e exibir, quando útil, apenas uma ficha factual explicitamente parcial. |
| Contrato passa e recomendação excede a evidência | O revisor esportivo devolve o trecho para revisão ou o suprime. O resultado factual continua rastreável. |

**Aceite factual** exige escopo íntegro, estrutura tipada, valores recuperados do item correto e verificação de todas as referências centrais e das evidências efetivamente exibidas. **Aceite editorial** exige explicação coerente, comparação justa, limitações materiais e ação proporcional. Uma revisão editorial favorável também exige o aceite factual. A autoria fica visível em cada entrega, distinguindo referência elaborada com leituras determinísticas, candidato autônomo e revisão humana registrada. O exemplar H/179 estabelece referência editorial e factual. O aceite do Player Analyst continua experimental.
