# Parecer de integração do Sports MCP Evolution

**Pronto com ressalvas para integração.** O catálogo v2 passou na bancada como camada factual em Layout H. A consolidação confirmou a distinção entre participação individual e cobertura de exportação do clube. A requalificação autônoma local do Player Analyst separou esses totais, mas a saída esportiva completa ficou abaixo do aceite por divergências no histórico e nas referências. O modo v1 permanece o contrato da execução do Player Analyst pelo Atlas. [Contrato](response-contract.md#participação-do-jogador-e-cobertura-do-clube) · [Homologação anterior](evolution-qualification.md)

## Estado e dependências

| Frente | Estado conferido |
| --- | --- |
| `master` | `42e999c170041e98518730b1be54f6cc47c05f6d` nas referências local, `origin/master` e base do PR #27. |
| Auditoria do Sports MCP | PR #25 já integrado em `42e999c`. O commit de conteúdo é `0b900e8`. |
| Marcos 1 e 2 | PR #27 aberto em rascunho, destinado à `master`, com um commit `2be6ce9`. Inclui runtime local do Player Analyst, memória mediada, contrato tipado, guardas de evidência e homologação metodológica em bancada. A revisão esportiva humana continua pendente. |
| Sports MCP Evolution | PR #28 aberto em rascunho, com um commit `517cfa2` sobre `2be6ce9`. O GitHub indicou ambos os rascunhos como integráveis contra suas bases nessa conferência. |
| Workspace | O checkout `codex/sports-mcp-evolution` começou limpo e sincronizado com a branch remota. As mudanças da consolidação estão locais. Foram inventariados sete worktrees, incluindo três registros marcados como `prunable`, que foram preservados. |

[PR #25](https://github.com/oalangomes/Project_Atlas_Tracker/pull/25) · [PR #27](https://github.com/oalangomes/Project_Atlas_Tracker/pull/27) · [PR #28](https://github.com/oalangomes/Project_Atlas_Tracker/pull/28)

O #28 estende `SportsTools` e o transporte v1, retém o modo vinculado e o dossiê do #27, e sua bancada OpenCode usa o agente e a configuração existentes. Os PRs também tocam os mesmos cinco arquivos `docs/backlog-consolidado.md`, `docs/roadmap.md`, `docs/sports-mcp/README.md`, `docs/sports-mcp/capability-matrix.md` e `scripts/atlas_sports_mcp.py`. Uma simulação de merge de três vias com o ancestral anterior ao #27 produziu conflitos em backlog, roadmap e no servidor MCP. A base encadeada atual preserva a evolução acumulada.

## Capacidade disponível e trabalho residual

A matriz final distingue **15 capacidades implementadas e homologadas**, **18 parciais**, **duas viáveis sem implementação integral**, **uma indisponível nos dados homologados** e **duas bloqueadas por governança**. A categoria exclusiva de dependência de fonte complementar tem zero linhas. Dependências de fonte para completar recortes já implementados constam entre as 18 parciais. O inventário coincide com as **29 operações v2** exercitadas na bancada anterior, incluindo dois leitores financeiros com autorização explícita do host. A conferência cruzou as chaves dos 38 registros com os cenários registrados e com o inventário anunciado. [Matriz de capacidades](capability-matrix.md#distribuição-das-38-capacidades) · [Inventário das 29 operações](tool-inventory.md#catálogo-evolution)

| Lacuna | Necessidade, esforço e bloqueio |
| --- | --- |
| Timeline única | Cortes, calendário e movimentos já podem ser consultados separadamente sob revisão comum. Um feed unificado só se justifica quando um consumidor precisar de ordenação e paginação conjunta. Esforço pequeno a médio, com definição dos eventos, desempate temporal, cursor e testes de fronteira. |
| Avaliação de candidato | A busca, os atributos e o desempenho sustentam coleta de fatos. Uma avaliação exige posição-alvo, critérios, comparandos e amostra mínima acordados. Esforço médio depois da decisão metodológica e da qualificação dos comparandos. |
| Recortes parciais | Métricas minuto a minuto, posicionamento tático, adequação de função, promoção exata e agregação por fase precisam de dados com vínculo explícito e testes próprios. Qualificar a fonte precede aumentar a projeção. |
| Finanças completas | Salário registrado e cobertura são acessíveis no recorte privado. Categoria de orçamento real, moeda, periodicidade e demais restrições exigem evidência e governança adequadas para cada campo. |
| Publicações | O catálogo editorial depende de acervo autorizado, audiência, versionamento e retirada controlada. A trilha é independente da integração local do MCP. |

## Regressão de cobertura em ARGILA H/179

| Universo | Resultado confirmado em stdio |
| --- | --- |
| Histórico importado de Robertson | 15 atuações, 980 minutos, nota de jogo ponderada 7,85. |
| MatchStats completo com Robertson registrado | 23 partidas. |
| União individual, deduplicada por fixture | 24 partidas. |
| Partidas elegíveis do clube no filtro de desempenho | 29 partidas. |
| Cobertura de exportação do clube no corte | 29 jogos concluídos, com 27 exportações completas, uma parcial e uma ausente. |

A primeira execução anterior tratou a união de 24 como MatchStats. O campo curto `observed_fixtures`, as contagens agrupadas em `quality` e a descrição genérica favoreciam a leitura ambígua. A consolidação adiciona `player_fixture_counts` e `managed_fixture_matchstats_coverage`, usa nomes que indicam jogador, fonte e universo, e preserva os campos anteriores. O denominador assinado do agregado individual mantém as chaves preexistentes. A revisão focal recuperou a prova dos dois leitores, percorreu as 24 atuações por cursor e verificou os dois períodos de comparação. [Campos e granularidade](response-contract.md#participação-do-jogador-e-cobertura-do-clube)

## Requalificação autônoma via OpenCode

Uma sessão nova do agente `player-analyst` em OpenCode 2.4.6 e Ollama local `qwen3.5:9b` recebeu o corte, o jogador, a tarefa e o formato de saída. O conjunto de leitores v2 autorizados ficou disponível para seleção. A instrução inicial não forneceu nomes de ferramentas, sequência de chamadas, números esperados ou referências. A sessão terminou em **128,25 s**, com código de saída 0 e sem correção durante a execução. Das dez chamadas registradas, seis completaram e quatro retornaram erro de execução. A bancada preservou JSON e um Markdown renderizado dos mesmos campos, com o rótulo **saída candidata**.

| Critério | Observação |
| --- | --- |
| Escopo e perfil | Identificou corte 179, temporada 2 e data 17/12/2026. Consultou o perfil e devolveu Alex Robertson, EA 259677, overall 74. A consulta dedicada de contexto retornou erro. As respostas válidas das outras consultas continham o escopo correto. |
| Seleção e cobertura | Consultou desempenho e cobertura do clube. Reportou corretamente 23 partidas do jogador em MatchStats completo, 24 na união, 29 jogos concluídos do clube e 27 exports completos do clube. |
| Histórico e denominador | Citou 15 atuações do histórico, mas escreveu 876 minutos e nota ponderada `null`. Informou 30 jogos elegíveis. As duas respostas válidas de desempenho registraram 29 elegíveis. O leitor neutro confirmou 980 minutos e 7,85 para o histórico. |
| Referências | Não chamou a revalidação de evidências. Uma citação usou um identificador emitido pelo MCP e outra apresentou `placeholder_ref_468394`. A prova emitida foi verificável no controle neutro. |
| Limitações e entrega | Indicou cobertura parcial e ausência de época verificável no checkpoint. A consulta adicional de histórico foi vazia e a saída mencionou ausência de observações compatíveis de base. JSON e Markdown são consistentes entre si. A saída esportiva foi reprovada pela conferência do caso. |

Nesta sessão o agente distinguiu as duas fontes que motivaram o ajuste. As divergências remanescentes apareceram ao selecionar valores, compor a narrativa e citar referências. A telemetria registra o estado das chamadas iniciais que falharam. A causa específica desses quatro erros não foi demonstrada. Os resultados não dão suporte a promover a execução autônoma v2 para uso operacional.

## Evidências e regressões

- A homologação anterior verificou contratos do catálogo v2, v1, identidade, tempo, proveniência, paginação, limites, segurança e isolamento. Hiatos de cobertura e fontes foram classificados por capacidade. `stdio.json` inclui os 29 nomes v2, o caso pós-jogo de Nottingham Forest 2–5 Plymouth com 29 participantes e as provas verificadas.
- A consolidação aprovou 33 testes em `tests.test_atlas_sports_knowledge`, `tests.test_atlas_sports_mcp` e `tests.test_player_analyst`. O roteiro `--coverage-only` voltou aos leitores afetados no mesmo H/179, sem repetir a bateria completa. A comparação contra `517cfa2` confirmou seis referências idênticas nos quatro leitores afetados. A identidade do arquivo permaneceu igual durante o ensaio. SHA-256, `quick_check` e chaves estrangeiras são evidências da homologação anterior da mesma cópia.
- A falha HTTP `test_running_atlas_refuses_a_pending_package_after_switch_and_restart_imports_it` ocorreu no bootstrap de prontidão inicial, antes do cenário de troca de autoridade, na baseline limpa `42e999c`, no Marco 2 e na bancada Evolution. Os três registros existentes apontam para `start(controlled=True)` e espera de `runtime_state.json`/`api/status`. O caminho do teste, o launcher, settings e autoridade não foram alterados nesta frente. As outras três verificações daquela execução de autoridade operacional passaram. A causa raiz da falha de prontidão continua em aberto.
- Evidências locais da consolidação em `artifacts/sports-mcp-evolution/consolidation/`, nos arquivos `matrix-review.json`, `coverage.json`, `proof-continuity.json`, `focused.log`, `autonomous.json` e `autonomous.md`. Baseline HTTP em `artifacts/atlas-intelligence-probe/baseline-authority.log`, reprodução Marco 2 em `artifacts/atlas-intelligence-m2/readiness.log` e reprodução Evolution em `artifacts/sports-mcp-evolution/readiness.log`.

## Sequência e escopo da integração

1. Preservar o #25 já integrado. Ele é a base de auditoria e documentação.
2. Revisar o #27, que reúne Marco 1 e Marco 2 no mesmo commit e fornece a base do dossiê e do modo vinculado. A revisão esportiva do agente é um aceite próprio.
3. Depois da integração do #27, validar a base efetiva do #28 e confirmar seus arquivos e commits antes de apontá-lo para a `master`. Um merge que preserve `2be6ce9` como ancestral permite conferir a continuidade do diff. Após squash ou rebase, reconstruir a comparação sobre a árvore integrada e conferir os hunks do servidor e da documentação, pois o hash do commit-base pode divergir. Reexecutar os gates focados se a árvore mudar.
4. Integrar o #28 com os ajustes locais deste parecer mediante autorização de publicação. Manter seleção explícita do catálogo. Considerar o Match Analyst como próximo agente somente na retomada autorizada, com aceite próprio de provas do pós-jogo e de distinção entre cobertura e participação. O Marco 3 permanece pausado. [Roadmap do Atlas](../roadmap.md)

| PR | Arquivos que pertencem ao escopo |
| --- | --- |
| #25, 13 arquivos já integrados | `docs/README.md` e `docs/sports-mcp/{README,aggregated-tools-design,architecture-discovery-report,capability-matrix,consumer-integration,current-state,data-source-matrix,implementation-roadmap,response-contract,security-and-governance,testing-strategy,tool-inventory}.md`. |
| #27, 18 arquivos | `atlas/{intelligence_memory,intelligence_process,player_analyst,player_analyst_claims,server_http}.py`, `atlas/player_analyst_prompt.md`, `requirements-intelligence.txt`, `schemas/player-analyst-v1.json`, `scripts/atlas_sports_mcp.py`, `tests/{qualify_player_analyst,qualify_player_analyst_m2,test_player_analyst}.py`, `docs/{atlas-agentic-intelligence,atlas-intelligence-m1,backlog-consolidado,roadmap}.md`, `docs/sports-mcp/{README,capability-matrix}.md`. |
| #28, 20 arquivos publicados e um parecer local novo | `scripts/{atlas_sports_mcp,atlas_sports_knowledge,atlas_sports_readers,atlas_sports_domains}.py`, `tests/{qualify_sports_mcp_evolution,qualify_sports_mcp_opencode,test_atlas_sports_knowledge}.py`, `docs/{backlog-consolidado,roadmap}.md`, `docs/sports-mcp/{README,capability-matrix,consumer-integration,current-state,data-source-matrix,evolution-qualification,implementation-roadmap,response-contract,security-and-governance,testing-strategy,tool-inventory}.md` e este `evolution-integration-review.md`. |

O Sports MCP está pronto com ressalvas para integrar como fundação factual. A Comissão nativa segue como inteligência padrão, com contrato e aceite próprios para o dossiê agêntico. A retomada do Marco 3 depende de decisão de escopo após integração e de seus testes específicos de pós-jogo. Checkpoints, logs brutos e artefatos internos permanecem na bancada local.
