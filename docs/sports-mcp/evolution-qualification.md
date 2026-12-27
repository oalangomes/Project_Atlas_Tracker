# Homologação do Sports MCP Evolution

O catálogo Evolution adiciona 29 operações v2 por opção do processo hospedeiro. Os leitores usam somente Layout H. O catálogo padrão v1 com seis ferramentas e o modo vinculado do Player Analyst foram preservados. As 38 capacidades históricas estão classificadas por recorte, fonte, teste e limitação na [matriz final](capability-matrix.md#matriz-final-evolution).

## Base e escopo

- O PR #25 foi integrado em `42e999c170041e98518730b1be54f6cc47c05f6d`. Esta execução partiu do HEAD `2be6ce9737cd9362cffeadc2220064282045ccc2` do PR #27, em uma branch local separada `codex/sports-mcp-evolution`.
- A bancada usou o checkpoint ARGILA de 13.114.486.784 bytes, carreira 1, Plymouth Argyle, temporada 2, corte 179, data no jogo de 17/12/2026. O SHA-256 antes e depois foi `5769672b03c492db159e49ac7d100047e200532e58946e370bdfe8f1a459a242`. `PRAGMA quick_check(10)` devolveu `ok` e `foreign_key_check` terminou sem violações. O teste de autoridade ativa usou um registro H descartável. A cópia congelada declara a época como desconhecida.

## Paridade e cobertura do Marco 2

| Fonte, Robertson EA 259677 | Atuações | Minutos | Nota de jogo |
| --- | ---: | ---: | --- |
| Comissão nativa, cálculo determinístico | 15 | 980 | 7,85 ponderada |
| Evolution, somente histórico importado no corte | 15 | 980 | 7,85 ponderada na amostra de 15+ minutos |
| Evolution, participantes de MatchStats completo | 23 | 1.512 | Campo por atuação quando presente |
| Evolution, união por fixture, precedência por campo | 24 de 29 | 1.602 | 7,75 média aritmética das 24 notas |
| Dossiê legado consumido no Marco 2 | 4 | 262 | Notas individuais das partidas devolvidas |

O dossiê seleciona uma amostra de até quatro partidas elegíveis de MatchStats. A Comissão lê o histórico importado de atuações. A diferença observada decorreu desse limite e da origem dos dados. O cliente verificou paginação da consulta nova e recuperou as 24 atuações e 178 observações históricas até o corte. O resumo novo publica separadamente o universo elegível, a união, o histórico e o MatchStats completo. Na amostra de Robertson, o NPK-xG por 90 foi 0,62 sobre 1.512 minutos de MatchStats.

O controle nativo de Hazard, EA 242289, registrou 15 jogos, 1.350 minutos e nota de jogo ponderada de 6,47. A verificação nativa reutilizou `commission._read_data` e `analyze_players`, sem inferência ou persistência.

## Recortes esportivos exercitados

| Cenário | Evidência |
| --- | --- |
| Núcleo factual | Dez operações prioritárias exercitadas por stdio. O cliente verificou a prova de `coverage` no leitor, com a consulta e a revisão devolvidas. |
| Pós-jogo | Fixture `573819`, Carabao Cup, Nottingham Forest 2–5 Plymouth em 16/12/2026. Dados de dois times e 29 participantes. MatchStats mostra 5 e 9 chutes, respectivamente. |
| Cobertura do clube gerido | 29 jogos concluídos no corte, com 27 MatchStats completos, um parcial e um ausente. Posse do save cobriu 26 de 29, média observada de 51,35%. |
| Períodos | Robertson teve 15 de 17 fixtures observados na primeira janela e 8 de 9 na segunda. As janelas foram agosto–outubro e novembro–17/12/2026. Cada uma tem seus próprios denominadores. |
| Elenco e competição | Plymouth tinha três registros nominais de CAM. Liga `14` para tabela, competição objeto `824` para líderes e objeto `630` para a Carabao Cup. A comparação Plymouth–Forest na copa usou cinco e quatro placares, com cobertura MatchStats de cinco e um jogo, respectivamente. |
| Desenvolvimento e mercado | Brandão, EA 460020, tem 44 datas observadas na base e 75 no profissional. O último corte da base e o primeiro profissional foram 78 e 79 no mesmo dia do jogo. Data exata de promoção indisponível. A consulta de movimentações de EA 76223 devolveu oito observações rastreáveis, com possíveis repetições da mesma movimentação. |
| Finanças privadas | A bancada confirmou `31/31` salários registrados no elenco. A soma monetária, moeda e periodicidade da projeção permanecem indeterminadas. A consulta é habilitada pelo host para uso autorizado. |

## Desempenho e limites

O cliente stdio neutro executou cinco chamadas por cenário. Os bytes abaixo contam `structuredContent` e a cópia textual de compatibilidade no resultado MCP. A duração inclui a passagem pelo stdio, sem o tempo de inicialização do processo. A amostra serve como referência de bancada.

| Operação | p50 | p95 | Bytes MCP |
| --- | ---: | ---: | ---: |
| Contexto ativo | 4,55 ms | 4,88 ms | 2.796 |
| Detalhe de partida | 5,29 ms | 5,63 ms | 3.050 |
| Estatísticas dos dois times | 4,96 ms | 6,18 ms | 4.682 |
| Participantes pós-jogo | 8,06 ms | 11,91 ms | 55.136 |
| Desempenho de Robertson, resumo v2 | 24,20 ms | 32,43 ms | 5.576 |
| Histórico com atributos, primeira página | 58,17 ms | 59,57 ms | 59.104 |
| Comparação entre períodos | 35,31 ms | 36,22 ms | 9.570 |
| Comparação entre equipes | 14,43 ms | 15,60 ms | 5.020 |
| Revalidação de evidência | 19,16 ms | 21,51 ms | 1.498 |
| Dossiê v1, modo vinculado | 29,41 ms | 136,55 ms | 23.446 |

O resumo esportivo v2 tem 76% menos bytes que o dossiê legado completo nesta amostra. O dossiê também inclui ficha e desenvolvimento. Obter essas três partes no v2 exige consultas específicas. A primeira página `appearances` devolveu 23 de 24 itens, com 60.450 bytes, e a segunda completou a amostra. As 178 observações do histórico foram recuperadas sob uma revisão comum. A primeira página trouxe 20 observações.

O transporte limita a entrada a 64 KiB e a resposta MCP a 60 KiB, com 20 itens por padrão e até 50 por pedido. O cursor tem teto de deslocamento de 5.000. Algumas projeções limitam a materialização a 500 entradas, os rankings a 3.000 contribuições e a tendência a 12 meses. O SQLite usa espera de lock de 1 s e interrupção cooperativa em 20 s por leitura, verificada com consulta longa controlada. Há uma chamada ativa por processo. Chamada concorrente é rejeitada e o cancelamento descarta a resposta pendente. Históricos guardam um lote delimitado para validar identidades. Calendário, elenco e busca filtram e paginam em SQL.

Planos representativos em H usaram `idx_fixture_obs_date` para calendário, `player_team` para restringir busca nominal ao corte e `idx_match_player_detailed_player` para localizar partidas por participante. A busca literal continua exigindo teste do nome dentro dos registros do corte e os planos usaram ordenação temporária. Os picos de alocações Python medidos com `tracemalloc` foram 363 KiB para calendário, 530 KiB para histórico com atributos, 493 KiB para atuações e 188 KiB para participantes. Essa medição cobre o código Python da consulta. RSS total e cache do SQLite ficaram fora da medição.

## Segurança e regressão

O processo valida carreira, identidade, corte, temporada, geração e revisão antes de responder. A fixture demonstrou rejeição de carreira alheia, placar futuro, Layout A, referência adulterada, revisão vencida e tentativa de escrita. Uma conexão observadora detecta commits em H ativo. O catálogo vinculado recusa o acesso direto a outros jogadores. Os testes também verificaram zero observado versus campo ausente, cancelamento, interrupção e corte de payload com cursor. [Controles](security-and-governance.md#controles-do-evolution).

A regressão focada passou em 81 testes. A verificação adicional de transporte passou, incluindo rejeição de linha acima do limite e de uma segunda chamada concorrente. A suíte de autoridade operacional isolada passou em três de quatro testes. `test_running_atlas_refuses_a_pending_package_after_switch_and_restart_imports_it` voltou a falhar na prontidão HTTP da instância de teste. O mesmo ponto consta no `readiness.log` do Marco 2. A bancada preservou o hash do checkpoint e as verificações de integridade registradas acima.

## OpenCode e Player Analyst

O executável OpenCode CLI 2.4.6 usou o modelo Ollama local `qwen3.5:9b`, o ID de agente `player-analyst`, permissões reduzidas por cenário e diretório isolado. O Atlas forneceu uma instrução curta com escopo e ferramentas, e o modelo consultou os dados diretamente pelo MCP. O ensaio de descoberta completou três ferramentas em cinco tentativas, com 3.823 bytes de saída das ferramentas e 86,2 s de ponta a ponta. O ensaio de desempenho e qualidade completou duas ferramentas em cinco tentativas, com 3.488 bytes e 56,0 s.

A sessão agrupada de histórico atingiu o timeout de 150 s. Em sessões separadas, histórico e comparação de períodos completaram uma chamada cada, em 105,6 s e 89,7 s respectivamente. A revalidação por OpenCode devolveu `verified: true` em uma chamada de 672 bytes, em 79,8 s, com os argumentos de uma prova emitida pelo próprio MCP. O cliente neutro também revalidou essa prova e a transição observada de Brandão. A sessão final de perfil completou uma chamada de 1.483 bytes em 12,6 s e devolveu Robertson, overall 74, potencial 76 e posição nominal CAM no corte 179.

Na primeira sessão de desempenho o modelo descreveu a união de 24 jogos como MatchStats. Na repetição guiada pelos nomes dos campos, citou corretamente 24 na união, 15 no histórico e 23 em MatchStats. Essa chamada usou 2.643 bytes e completou em 13,5 s. O cliente neutro confirmou os números a partir dos leitores. A correção factual das conclusões do modelo continua sujeita à rubrica do Marco 2.

As nove operações requeridas para a jornada do jogador foram chamadas com sucesso no conjunto dos ensaios. As tentativas agrupadas tiveram erros de ferramenta e timeout. A revalidação guiada demonstra recuperação de uma evidência conhecida, e o cliente stdio tomou a própria resposta como origem dos argumentos da prova. As métricas de tokens devolvidas pelo runtime estão nos JSONs da bancada.

## Reprodução

```powershell
.venv/Scripts/python.exe -B -m unittest -v tests.test_atlas_sports_knowledge tests.test_atlas_sports_mcp tests.test_player_analyst
.venv/Scripts/python.exe -B -m tests.qualify_sports_mcp_evolution --database artifacts/atlas-intelligence-m2/argila-checkpoint.sqlite3 --output artifacts/sports-mcp-evolution/stdio.json
.venv/Scripts/python.exe -B -m tests.qualify_sports_mcp_opencode --database artifacts/atlas-intelligence-m2/argila-checkpoint.sqlite3 --opencode .tools/windows/opencode-2.4.6/opencode.exe --output artifacts/sports-mcp-evolution/opencode.json
```

Os resultados locais em `artifacts/sports-mcp-evolution` registram contagens, latências, bytes, chamadas e tokens quando observáveis. O checkpoint permanece no diretório de evidências do Marco 2 e as chamadas de autoridade ativa usam fixture descartável.

A [consolidação para integração](evolution-integration-review.md) registra o ensaio autônomo posterior, os nomes explícitos de cobertura e os limites do aceite do Player Analyst.

## Produtos do departamento no PR #30

O ensaio anterior permanece como registro histórico. O consumidor [intelligence_products](../../atlas/intelligence_products.py) usa diretamente o catálogo Evolution no processo do Atlas. No checkpoint, o leitor exige H selado. Em operação, exige a autoridade publicada e rejeita troca de geração ou revisão durante a montagem. O Atlas pagina os itens, verifica a referência de cada valor contra a consulta e a origem e grava os dados recebidos em `evidence`. A lista `facts` dentro de cada entrada identifica os trechos entregues ao especialista. As referências em fonte mutável dependem da sessão. O JSON da edição preserva o material lido para revisão posterior.

| Operação | Seções adicionais e origem nativa | Limite de interpretação |
| --- | --- | --- |
| `get_player_profile` | `roles` usa a ficha de atributos e funções do Atlas, com pares por posição no clube. `fit` usa `player_position_fit` para os grupos nativos. | Uma função adequada no cadastro não demonstra uma atuação nessa função. |
| `get_player_analysis` | `monthly_summary` compacta os meses de `build_season_report`. `keeper` usa `contexts_for_exports` e `summarize_keeper_matches`. `defense` lê as ações e o contexto de `defense_context` quando há setor observado. | Cada taxa tem sua própria amostra. O contexto defensivo pondera métricas coletivas por minutos e não localiza eventos no tempo. |
| `get_match_statistics` | `report` projeta o pós-jogo de `commission._briefing_facts`, inclusive os contrastes com médias anteriores. O XI usa a mesma prova de índices da rotação. | Exige partida do clube com MatchStats completo. Uma recuperação parcial só pode fornecer indicadores coletivos disponíveis. |
| `get_current_squad` | `pools` usa `squad_pool_profiles`. `planning` projeta a análise profunda do elenco da temporada importada. `commission` usa os cálculos individuais da Comissão e `team_identity` inclui a continuidade do XI. `tactics` lê as folhas e presets do save e `sectors` usa `defense_context`. | Grupos de posição se sobrepõem. A hierarquia de utilização relativa ao máximo de aparições não comprova titularidade ou papel contratual. Uma folha gravada não estabelece a tática de uma partida. |

O dossiê separa a nota ponderada da Comissão, as atuações com MatchStats completo, a união por partida e os relatórios de cada mês. As janelas do consumidor comparam o período anterior ao último mês disponível com o intervalo desse mês até o corte, usando `compare_player_periods`. O cadastro anterior vem da primeira observação da mesma identidade e temporada nos 60 dias anteriores, com variação de overall por `compare_snapshots`. São escolhas de recorte para o produto, sem novos pesos ou limiares de desempenho.

No H/179, a taxa de defesas de Hazard foi 66,7% sobre 18 defesas e 27 finalizações no alvo em 15 partidas reconciliadas. As defesas por 90 usaram 1.842 minutos em 20 partidas. Italo registrou 31 desarmes em 1.656 minutos de 18 partidas. Todd Cantwell, EA 225748, tinha cadastro no Blackburn R. e nenhuma participação elegível pelo clube gerido. A cobertura do comparado permanece separada da dele. O save tinha dez presets em duas folhas. O cenário de sucessão permanece condicional sem evidência de vaga, vigência e alternativas comparáveis, como prevê a [biblioteca metodológica](../sports-methodology-library.md).

Para reproduzir a prova pelo transporte stdio, o comando abaixo reconsulta a primeira referência de cada uma das doze seções e compara o SHA-256 do checkpoint antes e depois. Esse teste mede integridade do leitor, independentemente da revisão esportiva dos textos.

```powershell
.venv/Scripts/python.exe -B -m tests.qualify_sports_mcp_evolution --database artifacts/atlas-intelligence-m2/argila-checkpoint.sqlite3 --department-only --output artifacts/atlas-intelligence-department/qualification-evolution.json
```
