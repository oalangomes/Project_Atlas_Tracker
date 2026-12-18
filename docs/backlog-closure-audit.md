# Fechamento do backlog e nova linha de base do Atlas Tracker

> Esta auditoria preserva os estados da linha de base. O BASE-03 foi concluído em 18/12/2026. Consulte o [aceite operacional](unified-ingestion/save-ingestion-operations.md#aceite-do-base-03-em-argila) e o [backlog vigente](backlog-consolidado.md#estado-vigente).

## Resumo executivo

**BACKLOG RECONCILIADO COM RESSALVAS.** O ciclo anterior pode ser encerrado.
A recuperação do ARGILA, a adoção de H na época 2 e a ingestão incremental
têm evidência nos recortes registrados. A fixture 468344, Plymouth Argyle
3 × 0 Norwich City, documenta Hub, MatchStats vinculado, snapshot completo
168 e diagnóstico HTTP `complete`. A abrangência de outros resultados
e a confirmação da atualização visual ficaram na fila.

**O próximo ciclo de desenvolvimento pode começar por OpenCode**, com
ferramentas esportivas locais de leitura, escopo e permissões explícitos.
Os aceites para credenciais, provedor externo, memória e publicação são
condições das respectivas capacidades. A recuperação pós-virada e os
aceites nativos remanescentes seguem na fila. [Roadmap](roadmap.md) ·
[Backlog vigente](backlog-consolidado.md#estado-vigente)

## Metodologia

1. Fixação do checkout inicialmente limpo em `87e5ffe`, branch
   `codex/atlas-storage-v2-docs`. As refs locais `master` e `origin/master`
   apontavam para `4d8e437`. O diff de `master..87e5ffe` contém Markdown.
   A integração local do PR #14 em `367eade` já inclui a cabeça `c6d1d2a`,
   a correção `defe721` e o registro de Norwich em `5c21bfb`. Os avisos de
   “promoção pendente” do preflight privado são anteriores a esse merge.
   Para a publicação desta auditoria, confirmou-se a integração documental
   do PR #19 na `master` em `f53e835`.
2. Busca de famílias nos documentos atuais, commits e patches Markdown
   alcançáveis pelas refs locais, inclusive planos, auditorias e documentos
   retirados. Confronto dos planos de novembro e do backlog de dezembro
   com os módulos atuais, testes existentes e registros de operação.
   Os merges locais dos PRs #1–12 e #14–18 e o relatório do PR #19
   dão a trilha de integração. A existência de código, um merge e uma CI
   verde têm escopos diferentes de uma homologação operacional. O parecer
   usa a revisão Git fixada no início da auditoria.
3. Conferência direta por SHA-256 de dez registros privados: preflight,
   auditoria de publicação, launcher pré-writers, runtime, snapshot
   completo, MatchStats, Sports MCP, ARG-157, H-RET e manifesto PR15.
   Foram lidos os registros de fixture, promoção, publicação e sessão MCP.
   A conferência da integridade física do pacote, backup e SQLite
   permanece vinculada às verificações na data dos registros.
   [Índice e selos](evidence-index.md#operação-no-workspace)
4. Um único estado por ID, aplicado ao escopo original ou ao recorte
   explícito da entrega. Um item substituído identifica quem assumiu a
   responsabilidade. O campo final indica o destino vigente ou a condição
   que poderia justificar reentrada. Evidência herdada vem identificada
   pelo registro, e código e testes citados foram consultados sem execução.
   A relevância, as dependências e o risco dos saldos também constam na
   [reavaliação](#reavaliação-das-pendências) e na fila.

## Inventário dos identificadores históricos

| Família | Escopo encontrado | Fonte de origem |
| --- | --- | --- |
| DAD, EXT, PERF, ARM | DAD-01–07, EXT-01–07, PERF-01–05, ARM-01–05 | [Backlog histórico](backlog-consolidado.md#revisões-e-evidências-históricas) |
| FUT, IA, SEG, OPS, UX | FUT-01–05, IA-01–03, SEG-01–02, OPS-01–03, UX-01–03 | [Backlog histórico](backlog-consolidado.md#revisões-e-evidências-históricas) |
| H | H01–H35 | [Matriz Hub](plano-evolucao-2026-11-10/matriz-reaproveitamento-hub-atlas.md) |
| BL | BL-01–BL-13 | [Bloqueios Hub](plano-evolucao-2026-11-10/backlog-metricas-hub.md) |
| AT e P | AT-001–AT-025, P01–P12 | [Plano de execução](plano-evolucao-2026-11-10/plano-execucao-integracao-hub.md) · [entregas](plano-evolucao-2026-11-10/README.md) |
| CAT | CAT-01–CAT-05 | [Catálogo](indicator-catalog.md) |
| Marcos e iniciativas sem um ID da fila | ARG-157, H-166, H-PUB-2, H-RUNTIME, H-MCP, H-168, H-168-MS, H-RET, PR15, fases P0 a P4 dos PRs #2–6, P0.1/P0.2 do Ciclo 7 e iniciativas nomeadas abaixo | [Acervo](evidence-index.md) · [Ciclo 7](atlas-cycle7-postmatch.md) · [histórico e reconciliação](documentation-audit.md) |

São **130 IDs de backlog e catálogo** nas seis primeiras linhas. As
referências operacionais do índice e os marcos sem código próprio aparecem
na matriz de iniciativas. `FC-26` e `SHA-256` são, respectivamente, grafia do
jogo e algoritmo de hash. Os números de entrega 0–5 são agrupadores dos
pacotes P/AT. `PERF01 isolado` é a cópia usada para medir PERF-01. T1 e T2
são variantes de medição de Scouting ligadas a PERF-03. A lista ARTIFACTS
do Ciclo 11 está rastreada em H-RET e PR15. O plano cloud antigo está em
`2810973:docs/roadmap_cloud_integration.md`; sua configuração, prova com
provedores e replay reaparecem nos destinos SEG/IA.

## Evidências e referências de código

Os códigos E01–E16 abaixo indexam fontes desta auditoria. A coluna de testes
identifica cobertura presente na árvore. A última coluna delimita o registro
operacional ou a ausência de prova para o cenário em questão.

| Ref. | Implementação atual | Cobertura automatizada consultada | Registro operacional e limite |
| --- | --- | --- | --- |
| E01 · Catálogo, cobertura e rótulos | [Catálogo](../atlas/indicator_catalog.py), [auditoria](../atlas/coverage_audit.py), [diagnóstico de capturas](../atlas/capture_diagnostics.py) | [Catálogo](../tests/test_indicator_catalog.py), [cobertura](../tests/test_coverage_audit.py), [diagnóstico](../tests/test_capture_diagnostics.py), [seleção/UX](../frontend/tests/selection.test.cjs) | Auditorias reais de cobertura e capturas no corte 127. H-168 tem diagnóstico da fixture. Amplitude visual em H continua aberta. [Cobertura](coverage-audit.md) · [P03](plano-evolucao-2026-11-10/p03-contrato-evidencias.md) |
| E02 · xG, save e semântica | [xG](../atlas/save_xg_reconciliation.py), [MatchStats](../atlas/match_stats.py), [paridade](../atlas/save_field_parity.py), [posse e passes](../atlas/fc26_save_possession.py) | [xG](../tests/test_save_xg_reconciliation.py), [paridade](../tests/test_save_field_parity.py), [posse](../tests/test_fc26_save_possession.py), [gol contra](../tests/test_match_stats_own_goal_linkage.py) | Sheffield 1593/export 6 é o par real de referência para save versus MatchStats. Testes de gols contra verificam vínculo, e a equivalência de fórmulas tem aceite próprio. [Reconciliação](saved-xg-reconciliation.md) |
| E03 · Corte, identidade e vínculo | [Identidades](../atlas/player_identity.py), [vínculos](../atlas/registration_audit.py), [histórico](../atlas/server_query_history.py), [fixture](../atlas/fixture_identity.py) | [Identidade do atleta](../tests/test_player_identity.py), [posições temporais](../tests/test_temporal_positions.py), [vínculos](../tests/test_registration_audit.py), [fixture](../tests/test_fixture_identity_ingestion.py) | Cortes de DAD-04 e divergência Ogbeta no corte 9. Abrangência por carreira e precedência pedem evidência própria. [Identidade](player-identity.md) |
| E04 · Comparação e relatórios | [Comparação](../atlas/player_comparison.py), [atributos](../atlas/player_attribute_reports.py), [mensal](../atlas/monthly_reports.py), [estatística](../atlas/report_player_statistics.py) | [Comparação](../tests/test_player_comparison.py), [atributos](../tests/test_player_attribute_reports.py), [mensal](../tests/test_monthly_reports.py), [estatística](../tests/test_report_player_statistics.py) | Origem e navegação reais em Plymouth. CAT-01/DAD-06 têm inspeção visual no corte 127. [Comparação](player-comparison.md) · [auditoria](auditoria-comparacao-relatorios-2026-12-01.md) |
| E05 · Captura e ingestão | [AutoCapture](../exporter), [watcher](../atlas/watcher.py), [worker](../atlas/storage_import_worker.py), [importador](../atlas/importer.py), [vínculo](../atlas/match_stats_importer.py) | [Lua/contrato](../tests/test_autocapture_postmatch_safety.py), [fila](../tests/test_autocapture_queue.py), [vínculo](../tests/test_match_stats_pipeline_linkage.py), [status](../tests/test_match_stats_status.py) | Corte 148 no ciclo operacional anterior e H-168 natural. O registro de H prova a promoção e a resposta da API. A matriz de resultados, foco da UI e rearmamento em sequência têm aceite separado. [Ciclo 8](atlas-cycle8-operations.md) · [pipeline](incremental-ingestion.md) |
| E06 · Gestão automática e academia | [Gestão](../atlas/management_inventory.py), [táticas salvas](../atlas/fc26_save_career_setup.py), [taxas de transferência](../atlas/fc26_save_transfer_fees.py), [trajetória](../atlas/youth_trajectory.py) | [Gestão](../tests/test_management_inventory.py), [transferências](../tests/test_fc26_save_transfer_fees.py), [relatório juvenil](../tests/test_youth_development_report.py), [sonda](../tests/test_youth_tournament_probe_contract.py) | Inventário de sete saves, trajetória real em cortes Plymouth e prova parcial de campos de gestão. A sonda carece de atuações juvenis com minutagem. [P03](plano-evolucao-2026-11-10/p03-contrato-evidencias.md) · [P09](plano-evolucao-2026-11-10/p09-base-transicao.md) |
| E07 · Performance e validade de derivados | [Perfil](../atlas/server_query_entities.py), [dinâmica](../atlas/player_dynamics.py), [simulação](../atlas/world_simulation.py), [comprovantes](../atlas/derived_receipts.py), [verificação](../atlas/derived_receipt_verification.py) | [invalidação](../tests/test_dynamics_invalidation.py), [ordem temporal](../tests/test_dynamics_import_order.py), [comprovantes](../tests/test_historical_derived_receipts.py), [verificação](../tests/test_derived_receipt_verification.py) | Jornadas e tempos históricos referem-se à montagem de cada bancada. Leitura no H foi registrada, e a amostra de primeira abertura continua limitada. [Medições](atlas-read-performance.md) · [ciclo 11](atlas-cycle11-operations.md) |
| E08 · H, backup e reversão | [Launcher](../run.py), [banco](../atlas/db.py), [codec](../atlas/json_storage_codec.py), [administração de H](../scripts/atlas_storage_v2.py), [pacotes compartilhados](../atlas/raw_package_usage.py) | [autoridade](../tests/test_atlas_cycle9_authority.py), [launcher](../tests/test_atlas_operational_authority.py), [codec](../tests/test_json_storage_codec.py), [recuperação](../tests/test_operational_recovery.py), [pacotes](../tests/test_shared_raw_packages.py) | H-PUB-2 registra paridade das 99 tabelas e reabertura antes dos escritores. H-RUNTIME registra escrita. Há reversão em cópia e preflight A/166. [Qualificação](atlas-storage-v2-qualification.md) |
| E09 · Goleiro, defesa, rotação | [Goleiros](../atlas/goalkeeper_metrics.py), [defesa](../atlas/defense_context.py), [rotação](../atlas/rotation_analysis.py) | [métricas GK](../tests/test_goalkeeper_metrics.py), [GK no Perfil](../tests/test_player_goalkeeper_context.py), [defesa](../tests/test_defense_context.py), [rotação](../tests/test_rotation_analysis.py) | P04/P05 registram cortes 7/9/11/120. Dois goleiros na mesma fixture e cadastro divergente têm cobertura auxiliar em fixture sintética. [P04](plano-evolucao-2026-11-10/p04-goleiros.md) · [P05](plano-evolucao-2026-11-10/p05-defesa-contextual.md) |
| E10 · Partida, XI, forma e modelo | [Pré-jogo](../atlas/pre_match_selection.py), [contexto](../atlas/match_competitive_context.py), [fases](../atlas/match_lineups.py), [participação](../atlas/fc26_save_participation.py), [regra de papéis](../atlas/commission_role_policy.py) | [XI](../tests/test_pre_match_selection.py), [corte pré-jogo](../tests/test_pre_match_history.py), [formação](../tests/test_match_lineups.py), [posição](../tests/test_match_position_provenance.py), [forma](../tests/test_p06_form_squad.py) | Pré-jogo real no corte 120, com liga/G6, copa e intervalo curto. A formação salva do próprio clube e estimativas de fases têm proveniência separada. [Aceite](comissao-tecnica-atlas.md#aceite-de-fut-01--03122026) · [táticas](plano-evolucao-2026-11-10/p07-contexto-tatico-manual.md) |
| E11 · Competições | [Consultas](../atlas/server_query_competitions.py), [regras](../atlas/competition_rules.py), [líderes](../atlas/competition_leaders.py) | [Tabela](../tests/test_competition_standings.py), [identidade](../tests/test_competition_identity_context.py), [líderes](../tests/test_competition_leaders.py), [frontend](../frontend/tests/selection.test.cjs) | Recordes e links verificados em recortes do P11. H-RUNTIME registra leitura. Aceites de formatos adicionais seguem separados. [P11](plano-evolucao-2026-11-10/p11-comissao-semestre.md) |
| E12 · Comissão nativa | [Comissão](../atlas/commission.py), [fila](../atlas/automatic_match_reports.py), [replay](../scripts/replay_commission_reports.py), [auditoria](../scripts/audit_commission_reports.py) | [cache](../tests/test_commission_cache_coherence.py), [publicação](../tests/test_commission_report_publication.py), [qualidade](../tests/test_commission_quality_sample.py), [replay](../tests/test_commission_replay_launcher.py) | Acervo v37 de cinco modos e escrita controlada em H. Qualidade esportiva e replay integral conservam seus aceites. [Comissão](comissao-tecnica-atlas.md) · [replay](replay-comissao-tecnica-cli.md) |
| E13 · Credenciais e provedores | [Credenciais](../atlas/llm_credentials.py), [rotas](../atlas/server_http.py), [provedores e cache](../atlas/commission.py) | [DPAPI/HTTP](../tests/test_native_credentials_http.py), [credenciais](../tests/test_llm_credentials.py), [proveniência](../tests/test_commission_provider_provenance.py) | Teste nativo isolado por usuário e ocorrência legada registrada de forma sanitizada. Outra conta e aceites externos carecem de prova. [Segurança](plano-evolucao-2026-11-10/entrega-0-estabilizacao-seguranca-contratos.md) |
| E14 · UX, distribuição e CI | [Frontend](../frontend/src), [exporter](../scripts/exporter_inventory.py), [workflows](../.github/workflows), [inventário do SQLite](../scripts/storage_inventory.py) | [seleção/UX](../frontend/tests/selection.test.cjs), [exporter](../tests/test_exporter_inventory.py), [armazenamento](../tests/test_storage_inventory.py) | UI real em recortes, CI histórica e monitor carregado nos aceites de instalação. A versão em disco, a versão carregada e a resposta visual têm evidências distintas. [UX](auditoria-ux-funcional-2026-11-27.md) · [exporter](exporter-operations.md) · [CI](continuous-integration.md) |
| E15 · Sports MCP e pilotos | [Sports MCP](../scripts/atlas_sports_mcp.py), [OpenCode](../scripts/atlas_sports_opencode_pilot.py), [memória](../scripts/atlas_sports_memory_pilot.py), [validação](../scripts/atlas_sports_grounding.py) | [MCP](../tests/test_atlas_sports_mcp.py), [casos longitudinais](../tests/fixtures/commission_intelligence_cases.json) | H-MCP verifica seis ferramentas em H. ACP, memória e fundamentação foram exercitados em pilotos delimitados. [Inteligência](atlas-agentic-intelligence.md) |
| E16 · Retenção e ARGILA | [Verificação e recuperação](../scripts/recover_derived_states.py), [leitor compartilhado](../atlas/raw_package_usage.py), [proteção](../atlas/derived_recovery_execution.py) | [execução](../tests/test_derived_recovery_execution.py), [pacotes](../tests/test_shared_raw_packages.py) | ARG-157 encerra a intervenção seletiva. PR15 e H-RET preservam trilha de remoções e lacunas de recuperação. [Acervo](evidence-index.md#operação-no-workspace) |

## Matriz de classificação individual

### Backlog de dezembro

| ID | Problema, resultado e aceite histórico | Estado | Entrega, evidência e decisão atual |
| --- | --- | --- | --- |
| DAD-01 | Inventariar fonte, fórmula, unidade, universo e consumidores em catálogo consultável. | CONCLUÍDO | Catálogo v6, 490 definições, 26 famílias e 15 consumidores. API independente de carreira, matriz e CI histórica em E01. Novos campos entram por evolução do contrato; cobertura real segue BASE-06. |
| DAD-02 | Reconciliar xG de fontes distintas, por mando e pênalti/gol contra; preservar semântica até paridade. | PESQUISA CONDICIONADA | Ferramenta e testes E02, uma de seis células reais em Sheffield. H-168 prova captura; o par com save e os eventos faltantes seguem BASE-07. |
| DAD-03 | Alinhar famílias posicionais de Comparação e Relatórios sem fabricar equivalência de posições. | CONCLUÍDO | E04 e CAT-02 entregam CAM/LAM/RAM como meia ofensivo, ST como atacante e desconhecidos preservados. JSON, Markdown e regressões do recorte. |
| DAD-04 | Reconstruir identidade, atributos e movimentos no corte correto, com empréstimo, retorno e reciclagem de ID tratados. | CONCLUÍDO | E03/E04 e aceite histórico no [contrato de identidade](player-identity.md). PR #18 acrescenta valor de transferência verificado. Cobertura adicional de trajetórias em BASE-09 e conflito de precedência em BASE-17. |
| DAD-05 | Conferir completude de evidência por fixture, fonte, campo e consumidor com denominadores explícitos. | CONCLUÍDO | E01: corte 127, 69 fixtures, 63 completas, uma parcial, cinco ausentes. CAT-03 mantém projeção opcional. Amplitude de apresentação em BASE-06 e paridade em BASE-07. |
| DAD-06 | Impedir preenchimento de atributo atual com referência de crescimento e explicar a data-base desconhecida. | CONCLUÍDO | E04, CAT-01. Oseni e Pepple com valores das duas origens conferidos em UI no corte 127. Limite de origem permanece explícito. |
| DAD-07 | Explicar divergência entre cadastro, folha, contrato e empréstimo antes de escolher precedência. | PESQUISA CONDICIONADA | E03 dá CLI, testes e conflito real no corte 9. Sem produtor independente do destino do empréstimo nesse caso. BASE-17. |
| EXT-01 | Encadear armação, export, recibo, ingestão, atualização, rearme e resultados variados. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E05 fecha o caminho natural até consumo em H-168. Evidência antiga de painel 148 pertence a outro cenário; UI/rearme e variantes do aceite original seguem BASE-02. |
| EXT-02 | Tornar visíveis capturas completas, parciais, ausentes, substituídas e sem carreira; permitir exportar diagnóstico. | CONCLUÍDO | E01. UI/JSON e duas revarreduras na cópia do corte 127 preservaram vínculos. H-168 confirma diagnóstico por API no caso completo. |
| EXT-03 | Demonstrar paridade por campo entre save e MatchStats antes de ampliar a fonte. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E02: 436 valores iguais no par Sheffield, 28 taxas indisponíveis, 16 slots sem prova e 11 atletas com diferença 90/96 min. Ferramenta pronta; abrangência em BASE-07. |
| EXT-04 | Decodificar entidades de gestão com unidade, data, estado e identidade. | PESQUISA CONDICIONADA | E06: esquema e inventário de cinco tabelas/62 campos. Várias famílias ainda sem semântica operacional; tática e partes do feed têm evidência própria. BASE-18. |
| EXT-05 | Obter snapshot independente do Lua com calendário e estado completos e equivalentes. | PESQUISA CONDICIONADA | Inventário de quatro arquivos/25 colunas no P03 e leitores parciais E02/E06. Valor depende de problema observado e prova genuína multicarreira. BASE-19. |
| EXT-06 | Atribuir cronologia, função por trecho, sobreposição, xA e outras métricas somente com fonte suficiente. | PESQUISA CONDICIONADA | E02/E09/E10 sustentam posição por atuação e aproximações rotuladas. Evento identificável para os campos restantes é o gatilho. BASE-20. |
| EXT-07 | Encontrar fonte automática de atuações dos torneios da base, ligada a jogador e partida. | PESQUISA CONDICIONADA | E06 tem contrato da sonda, sem fonte de minutos/gols/notas 5x5 ou 11x11. BASE-21. |
| PERF-01 | Medir oito jornadas com DOM, frame e HTTP, distinguindo primeiro acesso e aquecimento. | CONCLUÍDO | E07 e [linha de base](atlas-read-performance.md#oito-jornadas-no-navegador--03122026). Cópia de 22,26 GB e derivados presentes. Resultados descrevem o cenário medido. |
| PERF-02 | Reduzir espera pela geração pendente, preservar resultado e recuperar erro na mesma jornada. | CONCLUÍDO | E07. Caso 1–4 preservou respostas e 151.082 registros, com prévia e recuperação na UI. Ampliação depende de impacto demonstrado. [Medições](atlas-read-performance.md) |
| PERF-03 | Reduzir custo das consultas legadas e provar primeira abertura e comportamento sob escrita. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E07/E08. Índice e paridade documentados; acesso ao Perfil em H e Scouting medido em bancada. Falta amostra fria e concorrência representativa em BASE-04. |
| PERF-04 | Preservar invalidação e paridade dos derivados após vincular MatchStats, resequenciar, mudar visibilidade ou nomes. | CONCLUÍDO | E03/E07: guardas, verificador e regressões cobrem eventos listados. Recuperação legada tem registro ARG-157. Cache adicional e arquivamento ficam condicionados a necessidade em BASE-22. |
| PERF-05 | Reduzir latência de Rotação preservando correções temporais e o JSON. | CONCLUÍDO | E09 e [medição de Rotação](atlas-read-performance.md#perf-05--candidatos-do-clube-antes-da-ordenação-temporal--03122026): mediana HTTP 5,279 → 2,119 s, seis cenários com paridade. Meta descreve o recorte. |
| ARM-01 | Reduzir volume dos estados dinâmicos e manter contrato de leitores, rollback e integridade. | CONCLUÍDO | E08. Codec e adaptação integrados, paridade e operação de H registradas. A economia de bancada permanece contextual. |
| ARM-02 | Deduplicar estáticos com versões recuperáveis, escrita incremental e leitura temporal. | CONCLUÍDO | E08 e [Storage V2](storage-v2.md). H integra as observações e versões deduplicadas. H-PUB-2 e H-168 sustentam paridade e importação. |
| ARM-03 | Tornar espaço, objetos SQLite, WAL e capacidade verificáveis. | CONCLUÍDO | E14 e [inventário](atlas-storage-optimization.md#6-inventário-operacional-de-armazenamento--arm-03). Medição real em 126 cortes e `dbstat` de 225 objetos; inventário H-RET mantém trilha posterior. |
| ARM-04 | Aplicar política hot/warm/cold apenas se houver ganho líquido com acesso e recuperação intactos. | PESQUISA CONDICIONADA | E08 reduz o custo sem arquivamento seletivo por temporada. Só medir benefício incremental se a capacidade ou latência justificar. BASE-22. |
| ARM-05 | Publicar formato novo com preflight, paridade, guardas de autoridade, retomada e reversão. | CONCLUÍDO | E08. H publicado na época 2 com escrita e ingestão. Reversão em cópia e recuperação ordinária pós-virada têm aceites próprios em BASE-03. |
| FUT-01 | Explicar pré-jogo e propor XI elegível usando apenas o que era conhecido no corte. | CONCLUÍDO | E10 e aceite na UI para liga/G6, copa e calendário curto no corte 120. XI único, slots compatíveis e compromissos futuros sem minutos imputados. |
| FUT-02 | Consistência entre Perfis, Partida, Comissão e Rotação em vários universos de goleiro e defesa. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E09. Aceites dirigidos nos cortes 7/9/11/120 e cenários difíceis em fixture sintética. BASE-08 mantém abrangência real; minutos simultâneos em BASE-20. |
| FUT-03 | Mostrar trajetória, promoção por evidência e primeira atuação profissional capturada. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E03/E06. UI e recortes reais conferidos; faltam outros históricos e transições elegíveis. BASE-09. |
| FUT-04 | Fechar tabela, fases, recordes e temporada em formatos distintos, conservando a prova por partida. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E11/E04, com aceites em recortes e rótulo para lacuna ou empate. Ampliar formatos com dados confiáveis em BASE-10. |
| FUT-05 | Oferecer relatório coletivo de atributos com evolução, contrato, navegação e Markdown. | CONCLUÍDO | E04. Origem e quatro grupos validados no corte 127, com ida/volta e download, inclusive em largura estreita. |
| IA-01 | Revalidar cache da Comissão por versão, contexto, origem e fatos sem perder legado. | CONCLUÍDO | E12. Acervo com 1.695 linhas, 192 v37 e 189 elegíveis no recorte, regressões com oito modos e PT/EN/ES. H-RUNTIME registra escrita com guarda. |
| IA-02 | Sustentar afirmações com fatos e medir utilidade esportiva em amostras representativas. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E12/E15. Sete relatórios v37, cinco modos e revisão independente dirigida. Sports MCP v1 concluído em H; cobertura de modos e avaliação B/C conservam gates em BASE-11/16. |
| IA-03 | Liberar replay histórico mediante qualidade, retomada, limites e acervo preservado. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E12. CLI, fila e regressões disponíveis; execução em escala e entrega esportiva dependem de BASE-12. |
| SEG-01 | Proteger chaves no Windows, sanitizar superfícies e comprovar isolamento entre usuários. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E13. DPAPI/HTTP nativo isolado e decisão sobre vestígio legado documentados. UI nativa, segunda conta e eventual rotação em BASE-01. |
| SEG-02 | Provar autenticação, consentimento, falha, limites e custo com provedores reais. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E13. Guardas, testes instrumentados e opção offline existem. Aceite externo condicionado ao uso em BASE-13. |
| OPS-01 | Testar continuamente backend, frontend e paridade do bundle no fluxo GitHub. | CONCLUÍDO | E14. Workflows em uso, rodadas registradas Windows/Linux e frontend, com correção do runner em `c6d1d2a`. |
| OPS-02 | Recuperar backup e reset em escala sem perder recibos, carreiras ou pacotes referidos. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E08/E16: reversão isolada, prova de backup pré-virada e proteções de pacotes. Falta ponto independente recente em H confirmado e ensaio pós-virada (BASE-03). |
| OPS-03 | Inventariar distribuição e ativação dos exportadores e comprovar importação da versão instalada. | CONCLUÍDO | E14: inventário/ativação do trio registrado em 04/12 e snapshot 128 importado. A cadeia natural posterior em H sustenta a capacidade; cada versão nova conserva seu aceite. |
| UX-01 | Percursos operáveis por teclado, foco, largura estreita e idiomas com retorno ao contexto. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E14. Transferências a 390 px e retorno de rotas já têm prova. A amplitude pendente segue BASE-05. |
| UX-02 | Distinguir ausência, zero, parcial, origem efetiva e data observada em todas as superfícies. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E14/E01/E12. Várias jornadas verificadas, com upgrade de catálogo e casos PT/EN/ES cobertos por testes. Cruzamento completo segue BASE-06. |
| UX-03 | Concentrar manutenção histórica em Dados sem descaracterizar os consumidores observados. | CONCLUÍDO | E14. UI real no corte 127, consultas mantidas e regressões de escrita em bancos temporários. Idiomas e acessibilidade seguem BASE-05. |

### Capacidades H do Sheffield Hub

| ID | Problema, resultado e aceite histórico | Estado | Entrega, evidência e decisão atual |
| --- | --- | --- | --- |
| H01 | Dar visibilidade à cobertura por fixture e campo sem converter ausência em zero. | CONCLUÍDO | E01, corte 127 e H-168. O Atlas usa seu diagnóstico por fixture e auditoria por campo. BASE-06 trata de apresentação adicional. |
| H02 | Somar gols e assistências por fonte e período sem dupla contagem. | CONCLUÍDO | E02/E04. Agregação de observados e acumulados em trilhas de fonte distintas; auditoria do corte 127 e regressões de estatística individual. |
| H03 | Expor produção normalizada, com base em minutos elegíveis e amostra declarada. | SUBSTITUÍDO | /90 e denominadores específicos de Comparação e Relatórios assumiram o uso analítico. E04, CAT-05 e aceite de cobertura explicam o caso parcial. Uma taxa ou rótulo Sheffield adicional precisa de demanda própria. |
| H04 | Conciliar xG, xGA e pênaltis sem misturar NPK-xG e fórmulas diferentes. | PESQUISA CONDICIONADA | E02 preserva rótulos e tem um par real da matriz. BASE-07 define evidência para os eventos restantes. |
| H05 | Oferecer criação por passes-chave, enfiadas, cruzamentos e quebra-linhas quando mapeados. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E02: campos nativos e leitor de passes do save dão cobertura por campo. Só o par Sheffield sustenta parte da equivalência. BASE-07. |
| H06 | Reconstruir forma recente por cinco atuações válidas, com nota ponderada em ordem esportiva. | CONCLUÍDO | E10/E12, forma e carga no pré-jogo e amostra v37. Minutos, titularidade e fonte conservam seus próprios requisitos. |
| H07 | Qualificar amostra por minutos e jogos, preservando limiares de cada leitura. | CONCLUÍDO | E01/E12. A Comissão preserva 300/3 e 450/5 no contexto aplicável. Catálogo e testes distinguem outros consumidores. |
| H08 | Comparar produção e adequação por função jogada com pesos interpretáveis. | SUBSTITUÍDO | Comparação nativa, posição observada e adequação cadastral assumiram a leitura (E04/E10). Pesos Sheffield não foram adotados; função por fase fica em BASE-20. |
| H09 | Explicar utilização no XI e posição na hierarquia quando houver titularidade confiável. | SUBSTITUÍDO | Forma por minutos, participação confirmada e XI sugerido resolvem a leitura nativa de utilização (E10). Hierarquia formal continua indisponível quando falta prova; observar cobertura em BASE-07. |
| H10 | Comparar um concorrente ativo na mesma função, com amostra elegível. | SUBSTITUÍDO | Profundidade do pré-jogo e Comparação selecionável por família e papel cumprem a necessidade de comparação (E04/E10). Comparável automático depende de papel e cobertura; conservar sinalização em BASE-05/08. |
| H11 | Expor defesas, chutes no alvo e taxa com denominador coerente. | CONCLUÍDO | E09/CAT-04 e aceite do Perfil por atuação. Exemplo de divergência inibe taxa contextual e preserva a taxa de origem distinta. |
| H12 | Calcular contexto xGA−GA e por 90 apenas com goleiro elegível. | CONCLUÍDO | E09/P04. Contexto coletivo é separado do desempenho individual, com regra de fixture e denominadores. Índice Sheffield composto ficou fora; post-shot xG requer fonte (BASE-20). |
| H13 | Evitar atribuir o mesmo contexto coletivo a dois goleiros de uma partida. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E09: guarda e regressão exercitam troca. O recorte real publicado tem todos os goleiros cadastrados na posição; caso real de troca segue BASE-08. |
| H14 | Agregar ações defensivas individuais onde o campo observado está coberto. | CONCLUÍDO | E01/E02/E09. MatchStats alimenta agregador e catálogo; recortes de defesa e cobertura presentes. Comparação de novas fontes em BASE-07. |
| H15 | Mostrar exposição coletiva ponderada por minutos como contexto estimado. | CONCLUÍDO | E09, P05 registra amostras de setores em recortes reais, com rótulo de estimativa e separação de causalidade. |
| H16 | Publicar contexto por setor apenas com posição confiável e amostra mínima. | CONCLUÍDO | E09. Limiar de 270 min, amostra exibida acima/abaixo do corte e exclusão de posição incerta no aceite P05. |
| H17 | Explicar pares defensivos sem confundir co-presença e sobreposição temporal. | PARCIALMENTE CONCLUÍDO | E09 publica co-presença na mesma fixture. O contrato descarta a leitura de `min(A,B)` como minutos juntos. Prova temporal em BASE-20. |
| H18 | Identificar estrutura tática do XI usado e abster diante de titularidade incompleta. | PARCIALMENTE CONCLUÍDO | E10 tem fases e estimativas rotuladas, além de escalação salva do clube. Confirmação universal de estrutura depende de cronologia e XI real. BASE-20. |
| H19 | Ponderar nota por papel jogado sem rateá-la em funções sem minutos por fase. | PARCIALMENTE CONCLUÍDO | E10/E12 separam posição cadastrada e observada e agrupam quando elegível. Mudanças de papel dentro da atuação dependem de BASE-20. |
| H20 | Descrever modelo de jogo com posse, chances, saldos e alertas suportados. | SUBSTITUÍDO | Posse com origem explícita, contexto da partida e Rotação nativa assumiram a leitura, com regras próprias e abstenção (E02/E09). Limiares Sheffield e inferência de intenção dispensados; cobertura em BASE-07. |
| H21 | Contextualizar adversário e competição no tempo correto para evitar leitura causal indevida. | CONCLUÍDO | E10 combina contexto pré-jogo e recorte de adversário/competição. Corte 120 incluiu liga/G6 e copa; teste evita ler snapshot futuro. |
| H22 | Cruzar perfil posicional com uso observado e produção no elenco. | CONCLUÍDO | E04/E10, DAD-03 e P06. Perfil e Comparação conservam posição nominal e observada com regressões próprias. |
| H23 | Calcular score 5x5 a partir de atuações reais vinculadas ao jovem. | DESCONTINUADO | E06/BL-11: fonte inexistente no escopo observado e fórmula excluída por decisão do P09. EXT-07 pesquisa fonte nova em BASE-21, sem compromisso com o score. |
| H24 | Explicar prontidão e transição com GER/POT, jogos juvenis e entrada profissional. | SUBSTITUÍDO | Trajetória cadastral reconhecida e primeira atuação profissional capturada assumem a necessidade de observar transição (E06). Índice composto retirado; BASE-09 amplia a trajetória. |
| H25 | Sugerir prioridade de minutos a partir de atuações da academia e intenções revisáveis. | DESCONTINUADO | Faltam atuações juvenis e a direção de produto privilegia dados automáticos. E06 descreve o expansível observado, útil independentemente do plano de oportunidades. |
| H26 | Exibir evolução e desempenho em eixos separados, com observações datadas. | SUBSTITUÍDO | Evolução do Perfil, Comparação e relatório de atributos assumem a leitura (E04/E06). Margem ponderada do Hub deixa de ser necessária; casos juvenis em BASE-09. |
| H27 | Medir pressão externa e proteção de ativos só havendo propostas/interesse explícitos. | DESCONTINUADO | P10/AT-019 cancelados. Histórico automático de transferências (E03/E06) cobre movimentos observados, com escopo diferente do score. |
| H28 | Acompanhar todo o universo de jogadores e apoiar planos individuais revisáveis por frente. | SUBSTITUÍDO | Universo exibido e trajetória individual em Elenco/Perfil/Base (E04/E06). Planos manuais por frente ficaram fora do produto automático; BASE-09 amplia a evidência. |
| H29 | Resolver alias e identidade de atleta por carreira e ordem esportiva. | CONCLUÍDO | E03, DAD-04: histórico, alias e encarnação de jogador respeitam o corte. Divergência de vínculo multi-origem segue BASE-17. |
| H30 | Expor trajetória e produção por período, com amostra e dados juvenis/profissionais distintos. | CONCLUÍDO | E03/E04/E06, recortes de Perfil e relatórios. Períodos sem atuação seguem sem tal evidência; BASE-09 amplia transições. |
| H31 | Agregar temporada e competição canônicas sem duplicar observações. | CONCLUÍDO | E04/E11, identidade e agregações com testes e leituras de relatórios em recortes reais. Amplitude por formato em BASE-10. |
| H32 | Distinguir o universo aplicável, a lista completa e os resumos Top-N. | PARCIALMENTE CONCLUÍDO | E01/E11/E12 permitem conferir universo e cobertura de consumidores auditados. Falta prova transversal de renderização para todas as superfícies prioritárias. BASE-06. |
| H33 | Produzir acompanhamento periódico com fonte, cobertura e agregadores compartilhados. | SUBSTITUÍDO | Evolução mensal, fechamento sazonal e forma recente assumem o acompanhamento nativo (E04/E12). A cadência semanal do Hub carece de caso de produto adicional. |
| H34 | Consolidar painel e relatórios por jogador com fatos verificáveis e revisão. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E12: painel, fichas, cache e amostra real. Valor das recomendações e cobertura de modos em BASE-11; evolução agêntica em BASE-16. |
| H35 | Mostrar formação do clube sem atribuir ao rival uma composição inferida da folha. | CONCLUÍDO | E06/E10 e PR #17: formação e tática próprias gravadas no Elenco. Formação rival confirmada permanece dependente de BASE-20. |

### Bloqueios BL

| ID | Bloqueio original e aceite de saída | Estado | Como foi tratado e destino |
| --- | --- | --- | --- |
| BL-01 | Faltava contrato para exibir cobertura por campo, fonte, período e fixture. | SUBSTITUÍDO | E01 entrega catálogo e auditoria com ausência explícita e amostra. DAD-01/05 e EXT-02 encerram o bloqueio genérico. BASE-06 cobre apresentação. |
| BL-02 | Fórmulas de xG/xGA divergentes exigiam unidade, pênaltis e tabela de paridade. | PESQUISA CONDICIONADA | E02 mantém séries distintas, uma célula real coberta. DAD-02 / BASE-07. |
| BL-03 | Campo quebra-linhas sem correspondência comprovada na criação por passes. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E02 tem passes detalhados e campo do save. Equivalência 1:1 entre fontes segue em EXT-03 / BASE-07. |
| BL-04 | Uso tático de titularidade e hierarquia exigia XI, slots e fonte completos. | PARCIALMENTE CONCLUÍDO | E10 já dispõe de XI salvo, pré-jogo e participação em contextos específicos. Hierarquia e titularidade universal seguem sem presunção, BASE-07/20. |
| BL-05 | Nota por função exigia posição observada e duração confiável de cada papel. | PARCIALMENTE CONCLUÍDO | E10 distingue posição por atuação. Sem tempos por função, não cabe rateio. BASE-20. |
| BL-06 | Contexto de goleiro exigia reconciliação de taxa, xGA/GA e exclusão de troca. | SUBSTITUÍDO | E09 e CAT-04 implementam o serviço e o contrato conservador. BASE-08 trata de exemplos operacionais adicionais, incluindo troca. |
| BL-07 | Defesa por setor exigia amostra conjunta de posição, minutos, chutes e xGA. | SUBSTITUÍDO | E09 e FUT-02 entregam dados elegíveis, limiar e rótulo estimado. Ampliar amostra em BASE-08. |
| BL-08 | Minutos juntos reais exigiam cronologia e pares de substituição comprovados. | PESQUISA CONDICIONADA | E09 entrega co-presença conservadora e E02 registra ambiguidades de trocas simultâneas. BASE-20. |
| BL-09 | Proposta de coleta manual para distinguir estrutura, XI e sistema rival. | SUBSTITUÍDO | E10 usa escalação/tática capturadas e estima fases explicitamente. Estrutura rival só passa a confirmada com fonte, em BASE-20. |
| BL-10 | Suposta ausência geral de posse bloqueava leitura do modelo sem bola. | SUBSTITUÍDO | E02 e P08 integram posse real com origem e lacunas visíveis. Sem cobertura por partida, permanecem os saldos observados; BASE-07. |
| BL-11 | Ausência de atuações juvenis bloqueava score e prontidão. | PESQUISA CONDICIONADA | E06 confirma trajetória cadastral e evidência profissional sem depender de partidas juvenis. H23 foi retirado. Uma nova fonte só entra via BASE-21. |
| BL-12 | Medir pressão de mercado exigia interesse e propostas observáveis. | DESCONTINUADO | P10/AT-019 cancelados. O histórico de movimentos tem entrega própria em DAD-04 e PR #18 (E03/E06). |
| BL-13 | Divergência de aliases e competição ameaçava histórico e semestre. | SUBSTITUÍDO | E03/E11 e DAD-04/05 assumem identidade e cobertura com corte explícito. Novos conflitos de precedência seguem BASE-17. |

### Iniciativas AT

| ID | Problema, resultado e aceite histórico | Estado | Entrega, evidência e decisão atual |
| --- | --- | --- | --- |
| AT-001 | Proteger credencial nova/legada e resposta pública, inclusive falha, logs e troca de usuário. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E13 e SEG-01. Proteção de usuário e sanitização exercitadas; segunda conta, UI e decisão sobre ocorrência legada seguem BASE-01. |
| AT-002 | Impedir que posições históricas sejam preenchidas de observações futuras. | CONCLUÍDO | E03 e regressões temporais. Corte canônico e reconciliação observada na trilha DAD-04. |
| AT-003 | Estabilizar AutoCapture completo e provar ciclos reais controlados em jogo. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E05 e EXT-01. H-168 fecha o caso natural; variantes, UI já aberta e rearme em sequência seguem BASE-02. |
| AT-004 | Ampliar CI e integração para importação, posições, cache, recuperação e cloud. | PARCIALMENTE CONCLUÍDO | E14/E13. OPS-01 entregue, E05/E08/E12 têm regressões e cloud real segue BASE-13. |
| AT-005 | Criar contrato de completude com trilhas para fixture, campo e fonte. | CONCLUÍDO | E01, aceite EXT-02 e auditoria DAD-05. Novas fontes seguem BASE-07 e apresentação BASE-06. |
| AT-006 | Explicar divergências de indicadores como xA e de evolução GER/POT entre cortes, ou suspender a conclusão. | PARCIALMENTE CONCLUÍDO | E03/E04 separam identidades, observações e derivados. Paridade de métricas em BASE-07, precedência em BASE-17 e xA com fonte comprovada em BASE-20. |
| AT-007 | Garantir semântica de zero/ausente, universo, amostra e denominadores nos consumidores. | CONCLUÍDO | E01/E04 e CAT-05. Catálogo e auditoria cruzada cobrem o contrato publicado; novas telas e visualização seguem BASE-06. |
| AT-008 | Persistir, editar e atribuir observações estruturadas de treinador por fixture. | SUBSTITUÍDO | O Diário chegou a ser implementado, com [API legada](../atlas/manual_data.py) e [testes](../tests/test_match_diary.py). Foi retirado das fichas e o contexto automático de E06/E10 assumiu a jornada. |
| AT-009 | Registrar XI/estrutura e delimitar o desconhecido quando a evidência for parcial. | SUBSTITUÍDO | XI salvo, participação, pré-jogo e estimativas rotuladas assumiram o objetivo de obter contexto suficiente (E06/E10). BASE-07/20 cobre ampliação automática. |
| AT-010 | Estimar a formação adversária com hipótese, alternativa e sustentação observável. | PARCIALMENTE CONCLUÍDO | E10 deriva o XI inicial estimado quando o histórico apresenta frescor e vínculo. O modelo v3 se abstém de estimar formação final. Hipóteses alternativas com evidência suficiente e confirmação dependem de BASE-20. |
| AT-011 | Integrar contexto manual versionado à análise sem misturar fato e observação. | SUBSTITUÍDO | E10/E12 fundam a análise nativa em fatos automáticos; o histórico manual fica em Dados/Diário, protegido por contrato e testes. A integração obrigatória saiu do ciclo. |
| AT-012 | Medir rotação e utilização, com grupos, cobertura e retorno ao jogo observado. | CONCLUÍDO | E09, testes com três grupos e comparabilidade por métrica, recortes reais de Rotação. Mais formatos/posições em BASE-08. |
| AT-013 | Contextualizar dificuldade com competição, mando e força disponível no pré-jogo. | CONCLUÍDO | E10 e P08 preservam o corte anterior e mostram contexto quando disponível. A posse observada entra no modelo por contrato distinto (E02). |
| AT-014 | Mostrar profundidade do elenco por função e opções comparáveis. | CONCLUÍDO | E04/E10, P06 e pré-jogo entregam hierarquia por uso elegível, opções e cobertura. Escalação formal e função por fase têm limites próprios. |
| AT-015 | Comparar produção, criação e proteção defensiva entre grupos utilizados. | CONCLUÍDO | E02/E09/E10 e P08 entregam a leitura em Rotação, com elegibilidade por grupo/métrica. O aceite vale para o modelo descritivo; a amplitude de amostras segue BASE-08. |
| AT-016 | Comparar jogadores por forma, função, minutos, produção e força da amostra. | CONCLUÍDO | E04/E10, famílias posicionais e comparação /90 com amostra. Aceites de UX e paridade têm alcance próprio. |
| AT-017 | Mostrar histórico e evolução canônicos por atleta, corte e competição. | CONCLUÍDO | E03/E04, DAD-04 e FUT-05. Testes de encarnação, cortes e atributos e casos reais do contrato. Transições adicionais em BASE-09. |
| AT-018 | Acompanhar academia e transição com oportunidades e trajetória verificável. | CONCLUÍDO | E06 e P09 revisto: expansível, GER/POT e evidência profissional. O índice e os planos manuais foram retirados do escopo aprovado. BASE-09/21 tratam capacidades distintas. |
| AT-019 | Construir simulador de mercado e sucessão com sinais de interesse/proposta. | DESCONTINUADO | P10 cancelado. E03/E06 registram histórico de movimentos e taxas verificadas, com finalidade própria. |
| AT-020 | Comparar modelos/provedores por benchmark amplo. | DESCONTINUADO | O plano marcou fora do ciclo. O objetivo de selecionar capacidade esportiva passa a ter casos controlados e versões equivalentes em BASE-16, sem reter benchmark genérico na fila. |
| AT-021 | Avaliar amostra representativa e revalidar recomendações e cache da Comissão. | PARCIALMENTE CONCLUÍDO | E12, IA-01 e amostra IA-02. Qualidade dos modos restantes e revisão para liberação seguem BASE-11/12. |
| AT-022 | Entregar relatórios temporais com fonte, universo, notas, identidade e continuidade. | CONCLUÍDO | E04/E11/E12, P11 e PR #12. Relatórios mensais, sazonais e de atributos usam o corte e coberturas publicadas. Formatos adicionais em BASE-10. |
| AT-023 | Delimitar modos de provedor e liberação de geração com consentimento, custo e controle. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E12/E13. Controles presentes e testados. Operação externa e replay mantêm BASE-12/13. |
| AT-024 | Consolidar goleiros de modo canônico, sem duplicar contexto nos jogos com troca. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E09. Serviço e cenários 0/1/2 GL testados, com recortes reais no P04. Casos operacionais que faltam em BASE-08. |
| AT-025 | Publicar defesa contextual com setor, amostra e pares, preservando significado. | CONCLUÍDO | E09/P05, defesa estimada por minutos e co-presença no protocolo aprovado. Sobreposição factual é uma extensão condicionada, BASE-20. |

### Pacotes P e achados CAT

| ID | Problema, resultado e aceite histórico | Estado | Entrega, evidência e decisão atual |
| --- | --- | --- | --- |
| P01 | Isolar e sanitizar configuração, com migração protegida e teste cloud controlado. | PARCIALMENTE CONCLUÍDO | E13/E14. DPAPI, consentimento e testes funcionam em recortes; BASE-01/13 conservam aceites distintos. |
| P02 | Manter consultas históricas sem posição futura e permitir reversão preservando dados. | CONCLUÍDO | E03, AT-002. Caminho temporal e testes mantidos. |
| P03 | Unificar contrato de cobertura, xG/pênalti, proveniência e universo. | PARCIALMENTE CONCLUÍDO | E01/E02/E03. Contrato, diagnóstico, catálogo e auditoria concluídos, paridade de xG e ampliação do save em BASE-07. |
| P04 | Entregar goleiro com um/dois GL, denominador e modo seguro para ausência/zero. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E09 e teste de troca. Aceites reais em recortes, abrangência operacional complementar em BASE-08. |
| P05 | Defesa por posição e minutos confiáveis, pares e limiares com origem. | CONCLUÍDO | E09/P05. Aceites de setores, pares aproximados e rotação no escopo aprovado. BASE-20 pesquisa medir simultaneidade real. |
| P06 | Forma recente, família, função observada e histórico de trajetória do elenco. | CONCLUÍDO | E03/E04/E10, FUT-01, DAD-03/04. Escopo coberto e casos adicionais de fonte/função em BASE-07/20. |
| P07 | Registrar contexto tático com dados atribuídos, XI parcial e rival desconhecido. | SUBSTITUÍDO | Tática e XI salvos, posição observada e estimativa explícita assumiram a leitura (E06/E10). Diário permanece disponível com finalidade histórica. |
| P08 | Explicar rotação e modelo de jogo com posse disponível e adversário no corte. | CONCLUÍDO | E02/E09/E10, PR #11 e P08. Disciplina de cobertura e amostras permanece em BASE-07/08. |
| P09 | Entregar expansível da academia com GER/POT por snapshot e evidência profissional. | CONCLUÍDO | E06 e aceites do P09. FUT-03 conserva expansão do recorte em BASE-09; atuações juvenis seguem sem fonte demonstrada. |
| P10 | Simular mercado e sucessão com interesse e pressão formal. | DESCONTINUADO | Cancelamento registrado no plano. Histórico de movimentos tem uso observacional em DAD-04. |
| P11 | Entregar Comissão e leitura semestral com cobertura, cache, avaliação e consentimento. | PARCIALMENTE CONCLUÍDO | E04/E11/E12/E13. Relatórios e cache entregues, avaliação e operação a liberar em BASE-11/12/13. |
| P12 | Homologar AutoCapture por ciclo real em cópia segura e documentar falhas/limites. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E05. Evidência de caso natural H-168 e do 148; BASE-02 conserva amplitude. |
| CAT-01 | Atributo atual ausente era preenchido por referência de crescimento. | CONCLUÍDO | DAD-06, E04, zero/nulo e fontes separadas. UI real no corte 127. |
| CAT-02 | Família resumida comprometia comparação CAM versus ST e classificação de desconhecidos. | CONCLUÍDO | DAD-03, E04. Regressões e contrato de Comparação/Relatórios são concordantes. |
| CAT-03 | Projetar evidência de cinco campos do save somente quando a opção habilitada permitir. | CONCLUÍDO | DAD-05, E01/E02. Regressões com opção ligada/desligada e MatchStats prioritário. Ativação real permanece fora do aceite publicado; BASE-07 trata da prova de paridade. |
| CAT-04 | Taxas de defesa aparentemente divergentes exigiam explicar fórmulas e incompatibilidade. | CONCLUÍDO | E01/E09. Contrato distingue defesas/(defesas+gols) de contexto confrontado com chutes no alvo. E09 verifica o contexto indisponível em divergência. |
| CAT-05 | Totais e /90 de universos distintos pareciam incompatíveis sem denominador exposto. | CONCLUÍDO | DAD-05, E01/E04. Fonte, minutos pareados e denominadores documentados por consumidor; apresentação transversal segue BASE-06. |

### Marcos, iniciativas sem ID e trilha de PRs

| Iniciativa | Resultado ou aceite original | Estado | Evidência e disposição |
| --- | --- | --- | --- |
| ARG-157 · Recuperação de integridade | Corrigir os cortes afetados, auditar linhagem e reabrir preservando os fatos. | CONCLUÍDO | E07/E16 e comprovante operacional do 157. Os pontos históricos ausentes continuam no índice. |
| H-166 · Preflight e backup anterior à virada | Checar capacidade, paridade, integridade e checkpoint independente. | CONCLUÍDO | Metadado e selo conferidos; 165 snapshots, 65 comprovantes e corte 166 no preflight. BASE-03 trata da recuperação do H pós-virada. |
| H-PUB-2 · Storage V2 e migração | Provar paridade na publicação, época avançada e bloqueio de escritores antigos. | CONCLUÍDO | E08, paridade declarada no registro das 99 tabelas e launcher na época 2 antes dos writers. PR #14 integra a engenharia na `master` local. |
| H-RUNTIME · Operação após a publicação | Reabrir consumidores, retomar watcher e admitir gravação apenas em H. | CONCLUÍDO | E08/E12, verificação e consumidores preservados no acervo. A leitura medida só sustenta esse recorte. |
| H-168-MS · Captura imediata | Encadear recibo Hub, export e confirmação de MatchStats da fixture. | CONCLUÍDO | E05, registro de pacote/recibo e export 95 ligados à mesma captura no caso natural. |
| H-168 · Ingestão incremental integral | Persistir pacote completo, promover vínculo e ler a partida no corte correto. | CONCLUÍDO | E05/E08: corte 168, fixture 468344, 29 participantes, duas equipes e diagnóstico `complete`. O aviso financeiro `Profitability` pertence a outro contrato. |
| H-MCP · Sports MCP v1 | Ler carreira, cobertura, partida, forma e progresso; verificar referência por revisão e escopo. | CONCLUÍDO | E15 e registro da sessão H com cinco consultas mais `verify_evidence`. O contrato do cliente OpenCode ainda está em BASE-14. |
| H-RET · Inventário pós-virada | Localizar material crítico, registrar ausências e evidência de remoções. | CONCLUÍDO | E16 e índice do acervo: inventário pós-virada e adendo. Recuperabilidade física do checkpoint em H fica em BASE-03. |
| PR15 · Limpeza seletiva | Retirar artefatos obsoletos do Git, manter rastreabilidade e provas recuperáveis. | CONCLUÍDO | Merge `95a9c97`, arquivos rastreáveis por blob e SHA no manifesto segundo o índice. |
| Publicações antigas de bancada | Ensaiar publicação, migração e reversão antes da adoção. | DESCONTINUADO | As publicações de bancada retiradas em 11/12 cedem lugar ao H operacional. Os procedimentos, resultados e localizadores privados permanecem em [retirada de storage](atlas-storage-retirement.md). |
| Pilotos de fundamentação retirados | Exercitar validação de afirmações e operação local em script isolado. | SUBSTITUÍDO | Os três caminhos PR15 permanecem recuperáveis. Sports MCP v1 e o validador atual (E15) assumem a base de evidência. A avaliação ampla continua em BASE-16. |
| P0 · PR #2 | Fixar contrato e evidências de Match Center. | CONCLUÍDO | Merge `6b90ad3`. E01/E05 e o diagnóstico completo de H-168 sustentam o recorte atual. |
| P1 · PR #3 | Integrar inteligência individual e vínculo com os fatos do Perfil. | CONCLUÍDO | Merge `866cdfa`. E04/E10/E12 sustentam Perfil e leitura individual com guardas. A utilidade da IA tem o próprio aceite BASE-11. |
| P2 · PR #4 | Oferecer painel nativo de Comissão Técnica. | CONCLUÍDO | Merge `de6d3ca`. E12 registra painel, modos, cache e escrita controlada em H. |
| P3 · PR #5 | Assegurar coerência do prompt e proteção contra conclusões sem lastro. | CONCLUÍDO | Merge `20a53a2` e [testes da política](../tests/test_commission_prompt_policy.py) em E12. A revisão esportiva apontou lacunas e permanece em BASE-11. |
| P4 · PR #6 | Executar replay retroativo com escopo, progresso e integridade do cache. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | Merge `e6de61b`, CLI e testes E12. BASE-12 mantém o aceite de liberação. |
| P0.1 · Comissão automática no Ciclo 7 | Produzir relatório pós-jogo e publicar a revisão validada, reutilizando a instância. | CONCLUÍDO | Ciclos 7/8 registram geração nativa e publicação no 144/148. E12 cobre coordenação. O caso H-168 prova ingestão; a repetição visual da cadeia com a Comissão habilitada segue BASE-02. |
| P0.2 · Snapshot completo no Ciclo 7 | Encadear pacote integral no retorno normal do pós-jogo, com o ID do recibo. | CONCLUÍDO | Ciclo 8 no 148 e H-168 ligam export, recibo e snapshot integral. E05 e BASE-02 preservam o saldo dos cenários. |
| Corte final estimado de Cardiff · PR #10 | Evitar concluir a formação final a partir de posição e trocas incompletas. | CONCLUÍDO | Merge `085f2bf`, E10, modelo v3 com supersessão dos anteriores. Exibição final exige outra fonte, BASE-20. |
| Relatórios mensais e sazonais · PR #12 | Acompanhar carreira e corte com condições de fonte e navegação nos relatórios. | CONCLUÍDO | Merge `b9d810c`, E04/E11; contrato atual e evidência nos recortes temporais. |
| Credenciais em `.env` como estratégia cloud inicial | Distribuir e administrar chaves do provedor pela configuração antiga. | SUBSTITUÍDO | DPAPI e configuração sanitizada assumem o caminho Windows (E13). Vestígios de legado e mudança de conta têm aceite em BASE-01. |
| Replay cronológico do plano cloud | Condicionar liberação da geração histórica a qualidade, limites e rastreabilidade. | IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE | E12 e E13 assumem o contrato. Comparação genérica de modelos da proposta antiga foi encerrada com AT-020. |
| Função no elenco localizada · PR #16 | Exibir em PT-BR o papel indefinido sem perder o código exportado. | CONCLUÍDO | Merge `4d8e437` e regressão de contrato no frontend E14. O caso definido por PR é de rótulo; matriz ampla em BASE-05. |
| Escalações e táticas gravadas · PR #17 | Mostrar XI, banco e reserva e tática próprios conforme corte e clube. | CONCLUÍDO | Merge `625e6ed`, extrator E06 e apresentação nativa. A folha própria conserva seu escopo; provas de participação na partida seguem E10. |
| Taxas reais de transferência · PR #18 | Recuperar pagamento com evidência e separar acordo de saldo observado. | CONCLUÍDO | Merge `6fd811d`, E06/E14, regressões do leitor e da UI para origem e saldo. Cobertura de fontes segue o contrato DAD-04. |
| PlayStyles e PlayStyles+ | Recuperar e apresentar traits por fonte, preservando disponibilidade parcial. | CONCLUÍDO | [Consumidor](../atlas/player_playstyles.py), [leitor](../atlas/fc26_save_playstyles.py) e [testes](../tests/test_save_playstyles_report.py). O parecer histórico registra inspeção HTTP e Markdown no recorte, com campos sujeitos à origem. [Evidência](player-attribute-reports.md#playstyles-e-playstyles) |
| Restauração do checkpoint A em escala | Restaurar cópia integral e provar cortes, relatórios e identidade. | CONCLUÍDO | Ciclo 8 registra cópia restaurada com 126 cortes e 1.695 relatórios, com hash normalizado de páginas. O ensaio pertence à geração A. [Registro](atlas-cycle8-operations.md#artefatos-e-limpeza) |
| Salários do rival e aviso financeiro em H | Mostrar valor com origem ou disponibilidade coerente, sem mascarar índice inválido. | CONCLUÍDO | `70d0a12`, [estimativa](../atlas/player_finance.py), [regressões](../tests/test_squad_finance.py). H-168 degradado em finanças por 78 zeros de `Profitability` preservados, com controle salarial EA indisponível nesse índice. [Acervo](evidence-index.md#operação-no-workspace) |
| Hotfixes históricos de captura · novembro | Reduzir crashes e corrigir handlers do Live Editor na troca pós-jogo. | SUBSTITUÍDO | A sequência de `b9f48db` a `ac96484` está no Git em `docs/autocapture-postmatch-hotfix-2026-11-06.md`. O exportador e o fluxo incremental atuais assumiram a responsabilidade (E05). |
| Sports Intelligence Match Center · PR #1 | Consolidar ficha de partida e fatos esportivos para os consumidores nativos. | CONCLUÍDO | Merge `b0bef92`; Match Center e usos atuais em E01/E05/E10. Corte e origem permanecem parte do contrato. |
| Testes do transporte ACP, memória mediada e fundamentação | Provar viabilidade e limites em ambiente controlado com casos versionados. | CONCLUÍDO | E15 registra pilotos de ACP, armazenamento de revisões e verificação de evidência. A comparação A/B/C de qualidade equivalente continua em BASE-16. |
| Integração de OpenCode | Rodar sessão esportiva restrita com ações auditáveis. | PLANEJADO | E15 tem piloto ACP e contrato do leitor. BASE-14. |
| Integração de ai-memory | Persistir, recuperar e revisar hipóteses no escopo temporal permitido. | PLANEJADO | E15 tem mediação experimental. BASE-15. |
| Comissão Técnica Agêntica | Integrar dados, raciocínio, memória e ações autorizadas. | PLANEJADO | E12/E15 fornecem referência nativa, leitor, casos e fundamentação. BASE-16. |
| Consolidação documental pós-Storage V2 · PR #19 | Tornar operação, arquitetura e evidências rastreáveis e consistentes. | CONCLUÍDO | Parecer documental e base local `87e5ffe`. [Revisão](documentation-review-pr19.md) |
| Erros pós-commit e espera de varredura · PR #19 | Tornar distinguíveis estado persistido, pendência, retry e falhas diagnósticas. | PESQUISA CONDICIONADA | E05, inspeção estática aponta casos possíveis. Ocorrência operacional ou reprodução dirigida aciona BASE-23. |
| Checkpoint com corrupção estrutural · PR #19 | Determinar a recuperação segura diante de checkpoint ilegível. | NÃO VERIFICADO | [Carregador](../scripts/storage_player_states_prototype.py#L171) distingue falta/escopo divergente de erro estrutural. Corrupção fora da garantia atual; nenhum incidente foi localizado. BASE-03 é o caminho de recuperação por backup. |

## Matriz de substituição e consolidação

| Origem histórica | Solução ou agrupamento que assume a responsabilidade | Limite e destino vigente |
| --- | --- | --- |
| BL-01; H01/H02/H03/H07/H32; AT-005/007 | Catálogo DAD-01, auditoria DAD-05, diagnóstico EXT-02 e estatística por consumidor, CAT-05 (E01/E04). | BASE-06 trata os contextos visuais e universos ainda sem prova. |
| BL-02/03/04/05/10; H04/H05/H19/H20; AT-006 | Diagnóstico pareado e proveniência atual, DAD-02/03, EXT-03 e posse capturada (E02). | BASE-07 para paridade e BASE-20 para cronologia e função por trecho. |
| H08/H09/H10/H22/H26; AT-014/016/017 | Comparação, lista de opções por função, forma por minutos e relatório de atributos (E04/E10). | Guardas de amostra, origem e posição continuam por consumidor. |
| BL-06/07/08; H11–H17; AT-024/025; P04/P05 | Serviços canônicos de goleiro, defesa contextual e rotação (E09). | BASE-08 amplia amostras operacionais. BASE-20 condiciona minutos juntos e post-shot xG. |
| BL-09; H18/H35; AT-008/009/010/011; P07 | Escalação e tática automáticas e estimativa inicial explícita (E06/E10). Diário e perguntas são legado. | O novo caminho cobre a leitura do clube quando há origem. Hipóteses do rival e mudanças de fase dependem de BASE-20. |
| BL-11/12; H23/H24/H25/H27/H28; AT-018/019; P09/P10 | GER/POT e trajetória registrada, passagem observada ao profissional e transferências verificadas, em lugar de score e simulador (E03/E06). | BASE-09 amplia trajetórias. BASE-21 pesquisa fonte juvenil, sem decisão de retomada dos índices. |
| BL-13; H29/H30/H31/H33; AT-017/022; P06/P11 | Identidade por carreira, competições e relatórios temporais nativos (E03/E04/E11). | BASE-09/10/17 conforme lacuna. A cadência semanal do Hub saiu da fila. |
| AT-003 / P12 / EXT-01 e hotfixes antigos | Versão atual de captura, ligação por recibo, importação incremental e H-168 (E05/E08). | Aceite de construção encerrado no caso natural; BASE-02 cobre variantes, janela e rearme. |
| ARM-01/02/05, alternativas A/B/D e publicações de bancada | H publicado na época 2 e procedimento de reversão para A (E08). | Sem construir outro importador. BASE-03 trata a recuperação pós-virada e BASE-22 exige premissa de benefício para novo armazenamento/cache. |
| AT-001/004/021/023; P01/P11; IA-01/02/03; SEG-01/02 | Comissão nativa, cache/replay e guarda de provedores (E12/E13/E14). | BASE-01/11/12/13 retêm os aceites reais específicos. A comparação A/B/C para produto segue BASE-16. |
| Pilotos Sports MCP, ACP, memória e fundamentação | E15 consolida leitor v1 e instrumentos atuais. | BASE-14/15/16 seguem em ordem e têm aceite de integração próprio. |

## Iniciativas descontinuadas

- **Simulador e score de mercado** (P10, AT-019, H27, BL-12). O cancelamento
  está no plano. O histórico automático suporta a leitura de movimentos;
  pressão e intenção de mercado exigiriam uma fonte e escopo distintos.
- **Score 5x5 e prioridade de minutos manual da academia** (H23 e H25).
  A direção atual é trajetória automática. A falta de fonte de partidas
  da academia impede validar os insumos. H24/H28 foram substituídos pela
  trajetória observável e listas dos consumidores nativos.
- **Benchmark genérico de modelos** (AT-020). O histórico o deixou fora do
  ciclo. A necessidade atual é aferir precisão esportiva e custo nas
  tarefas representativas da integração. BASE-13 trata contrato real do
  provedor e BASE-16 trata qualidade controlada por caso.
- **Publicações de bancada retiradas**. Serviram para decidir e qualificar
  a adoção. A reconstituição usa as evidências preservadas no acervo.
  [Retirada](atlas-storage-retirement.md)

## Reavaliação das pendências

Os grupos abaixo usam critérios e dependências explícitos de cada item da
fila. O custo é descrito pela natureza do trabalho e pela disponibilidade
dos dados, sem estimativa de prazo ou esforço.

| Fila | Valor, custo e risco atuais | Dependência do ciclo agêntico |
| --- | --- | --- |
| BASE-01 e BASE-13 | Alto impacto quando há segredos ou cloud. Homologação envolve outra conta, autorização e controle de quota. Limites de provedor podem mudar. | Condições para expor credenciais e acionar provedor externo. A sessão inicial local pode prosseguir com ambiente restrito. |
| BASE-02 e BASE-23 | A cadeia completa já ocorreu. Validar novos resultados é custo de observação e correlação de registros; ausência de sinal ou sobreposição pode esconder uma captura incompleta. BASE-23 investiga apenas quando houver sintoma ou reprodução controlada. | Um leitor pode usar cortes já confirmados. Automação de pós-jogo tem os próprios gates. |
| BASE-03 | A recuperação agrega valor alto para operação. Ensaio em escala depende de espaço, ponto independente e janela de teste. Um manifesto com hash não substitui a reabertura e a paridade. | Compõe a preparação para qualquer futura ampliação de escrita ou replay. A prova da sessão local de leitura pode usar a origem publicada. |
| BASE-04 e BASE-22 | Medir a primeira abertura e regressões com concorrência tem custo de preparação. H já reduz volume e tem guardas. Arquivamento ou outro cache aumentariam superfície de invalidação e recuperação; só entram se resolverem um gargalo observado. | O contrato do runtime deve preferir leituras passivas com custo conhecido. As metas de bancada do H permanecem históricas. |
| BASE-05 e BASE-06 | Maior valor no uso cotidiano, com custo de matriz de navegador e idiomas. Os riscos principais são perder o corte ou interpretar ausência como zero; catálogo e testes já mitigam partes do problema. | A rastreabilidade dos fatos faz parte do runtime; a inspeção das superfícies nativas pode seguir em paralelo. |
| BASE-07 | Dados pareados sustentariam a expansão de fontes. A falta das cinco células e diferenças de relógio limitam a interpretação mesmo com CLI pronto. Validar amostras é menos arriscado que modificar precedência. | A sessão usa campos com fonte verificada e se abstém dos demais. Promoção de nova fonte depende do próprio aceite. |
| BASE-08, BASE-09 e BASE-10 | Ampliação de produto com coleta de cenários reais, sobretudo troca de GL, identidade, empréstimo e formatos de competição. A hipótese principal é diversidade de amostra, com implementação reaproveitável. | Capacidades nativas úteis como fatos. Novo consumidor herda origem, cobertura e guardas dos casos atuais. |
| BASE-11, BASE-12 e BASE-16 | A revisão humana e a amostra pareada são os custos mais relevantes. Riscos incluem conclusões genéricas, inferência tática sem prova, revisão obsoleta e geração em escala de conteúdo inelegível. | BASE-11 fornece referência independente para a Comissão Agêntica. BASE-12 é um gate da execução histórica nativa. O primeiro runtime pode operar apenas no nível de ferramenta e evidência. |
| BASE-14 e BASE-15 | O leitor e os pilotos reduzem o trabalho inicial. Os riscos principais são acesso além do escopo, execução implícita, mistura de carreiras e memória recuperada antes de ficar elegível. | BASE-14 estabelece a fronteira. BASE-15 depende dela e do contrato de evidência. |
| BASE-17 | Vale investigar onde uma divergência muda elenco, empréstimo, academia ou relatório. A fonte independente é a parte incerta; regra global alteraria vários consumidores. | A memória pode preservar o conflito com revisão. Precedência automática exige prova por consumidor. |
| BASE-18, BASE-19, BASE-20 e BASE-21 | Pesquisa de fonte tem custo incerto e risco de confundir layout com semântica. Há produto útil com táticas, cadastro, posição observada e trajetória atuais. Novos campos e snapshot alternativo dependem de valor concreto e amostra demonstrável. | Runtime e Comissão podem trabalhar com lacunas explícitas. Novas capacidades entram somente quando as origens forem verificáveis. |

## Novo backlog priorizado

A [fila vigente](backlog-consolidado.md#estado-vigente) é a referência
para ID, problema, resultado, prioridade, estado, dependências, aceite,
evidência e próxima ação. Os 23 itens se distribuem assim:

| Prioridade | Itens | Escopo |
| --- | --- | --- |
| P0 | BASE-01 | Credenciais e legado. |
| P1 | BASE-02 a BASE-07 | Captura, restauração, Perfil, experiência, cobertura e paridade de fontes. |
| P2 | BASE-08 a BASE-16 | Aceites esportivos e de IA, provedores e integrações na ordem planejada. |
| P3 | BASE-17 a BASE-23 | Fontes, precedência, crescimento, cache e diagnóstico investigados sob condição. |

## Dependências para OpenCode

| Etapa | Condição e resultado |
| --- | --- |
| Começar OpenCode | Usar Sports MCP v1 com sessão local isolada e origem autorizada. Fixar workspace, carreira, limite explícito do snapshot e revisão. O cliente precisa validar referências e preservar ausência, cobertura e denominador. |
| Aceitar a fronteira de runtime | Limitar ferramentas e ambiente, registrar sessão e invocações, negar escrita, chamadas fora do escopo e uso de credenciais sem autorização. Verificar cancelamento, timeout, erro de ferramenta, revisão alterada e tentativas de consultar outra carreira ou corte futuro. A integração deve tratar o GET normal do Perfil e a Comissão como superfícies com possíveis efeitos; usar MCP ou leitura passiva de contrato comprovado. |
| Habilitar conexão externa | Acionar BASE-01/13 antes de entregar credenciais a um runtime ou conectar provedor com custo. Fallback, consentimento, modelo efetivo e origem precisam aparecer no traço. |
| Integrar memória longitudinal | Depois de BASE-14, requerer tipo de registro, identidade, corte da observação, corte de disponibilidade, revisão, referências, contradição, supersessão, orçamento e retenção. Captura de sessão obedece decisão própria. |
| Integrar Comissão Técnica Agêntica | Depois de runtime e memória, usar contratos e casos nativos como referência. Exigir avaliação A/B/C equivalente e revisão humana, limitações explícitas de publicação e operações autorizadas. |

Nenhum saldo anterior exige concluir seu desenvolvimento para abrir a
primeira sessão local e passiva. Há trabalho obrigatório dentro da
integração, sobretudo confinamento, escopo, verificação de referência e
trilha de execução. A recuperação de H, a UX, a captura ampliada e as
pesquisas de dados podem avançar no Atlas nativo em paralelo.
[Contratos de integração](architecture.md#contratos-de-integração) ·
[Trilha agêntica](atlas-agentic-intelligence.md)

## Limitações e itens não verificados

- A evidência operacional é datada. A revisão conferiu os metadados da
  virada e da fixture, sem consultar serviço ativo, abrir A/H ou executar
  o FC26. Não se atribui ao processo em execução o SHA exato do checkout
  auditado.
- O acervo consultado não confirma ponto independente de H no corte 168
  nem restauração pós-virada a partir dele. Checkpoint estruturalmente
  corrompido segue **NÃO VERIFICADO** como cenário de recuperação.
- A API de H-168 prova a cadeia da fixture, sem amostra abrangente de
  rearme, empate/derrota, gol contra, início tardio ou atualização
  visual na mesma sessão já aberta. Os 78 avisos financeiros descrevem
  o pacote observado; não certificam a qualidade financeira de outros
  cortes.
- Abertura fria do Perfil e amplitude real de acessibilidade e idiomas
  ainda carecem das matrizes de BASE-04/05/06. As medições anteriores
  dependem do recorte, cache e carga observados.
- Permanecem condicionados à fonte ou à amostra os casos de paridade
  xG, precedência de vínculos, cronologia, gestão e partidas da academia.
  As evidências históricas privadas foram usadas conforme a rastreabilidade
  publicada; o acervo inteiro e seus backups físicos não foram reabertos.
- Outra conta Windows, comportamento real de serviços externos sob falha
  e custo, replay em escala e avaliação pareada A/B/C com revisão humana
  continuam pendentes. Os testes e ensaios citados são evidências de seus
  próprios cortes e não foram reexecutados nesta auditoria documental.

## Parecer final

**BACKLOG RECONCILIADO COM RESSALVAS.** O ciclo anterior está encerrado
para fins de desenvolvimento. A linha de base registra o Storage V2
operacional e a ingestão incremental comprovada no caso natural.
A fila vigente expressa as homologações, ampliações e condições que
continuam relevantes. **O próximo ciclo de desenvolvimento pode começar
por OpenCode nas condições de leitura local e escopo controlado acima.**
