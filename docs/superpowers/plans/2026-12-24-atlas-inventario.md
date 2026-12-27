# Inventário bidirecional das leituras do Atlas · 24/12/2026

**Ponto de partida para a [especificação](../specs/2026-12-24-atlas-paridade-global-design.md).** Inspeção estática da árvore local com alterações sobre `e0eb5bb`. Foram identificados 56 padrões de despacho GET no [servidor desktop](../../../atlas/server_http.py), 30 definições em [TOOLS](../../../scripts/atlas_sports_knowledge.py), o verificador adicional de proveniência, sete nomes legados em [DESCRIPTIONS](../../../scripts/atlas_sports_mcp.py) e 17 operações da [ponte da Comissão](../../../scripts/atlas_investigation_mcp.py). Os padrões não são o denominador da paridade. Cada um pode representar diversas leituras. As linhas indicam onde começar a inspeção, sem atestar equivalência, autorização ou execução.

Os números de linha servem apenas para localizar a versão de partida. Usar método, caminho normalizado e variante como chaves estáveis. Cada `{id}` corresponde à entidade imediatamente anterior. Há duas formas de leitura de Intelligence, catálogo e edição. As ações de revisão, cancelamento e decisão usam escrita. Mídia aceita cache, miniatura e original. Examinar separadamente o [adaptador remoto](../../../atlas/remote_web.py) e sua lista READ, inclusive consulta de estado de tarefa exclusiva do adaptador. Estado de fila é operacional, um relatório esportivo que ele referencie continua no grupo F. Rotas POST que geram, escrevem ou iniciam modelos ficam fora do objetivo de leitura. Classificar por efeito real se houver novos despachos.

## Do HTTP ao Sports MCP

A agrupa escopo, histórico e qualidade. B agrupa relatórios e partidas. C cobre jogadores, clubes e elencos. D cobre análise e Comissão nativa. E cobre competições, transferências e base. F cobre produtos privados, mistos e editoriais. O indica 12 padrões operacionais ou de mídia propostos para exclusão justificada. Os outros 44 padrões exigem decomposição e prova. Um traço indica ausência de associação direta identificada no catálogo Evolution. Toda associação precisa de verificação campo a campo.

| ID | Grupo | Origem e rota GET | Candidatos Evolution | Lacuna ou contraprova obrigatória |
| --- | --- | --- | --- | --- |
| H01 | O | [60](../../../atlas/server_http.py#L60) · `/api/media/files/{id}/{kind}` | — | Entrega binária de mídia. Preservar ACL e impedir exposição de caminhos. |
| H02 | F | [123](../../../atlas/server_http.py#L123) · `/api/intelligence[/{edition}]` | — | Catálogo e detalhe de edições. Apenas conteúdo esportivo autorizado, autor, corte e estado editorial. Nunca transformar parecer em observação. |
| H03 | A | [154](../../../atlas/server_http.py#L154) · `/api/indicators/catalog` | M01 | Catálogo global de indicadores, famílias, unidades, versões e critérios. O catálogo de relatórios é um subconjunto. |
| H04 | A | [160](../../../atlas/server_http.py#L160) · `/api/status` | M02 | Identidade do corte e versão de leitura. Estado de processos e diretórios ficam locais. |
| H05 | O | [163](../../../atlas/server_http.py#L163) · `/api/workspaces` | — | Gerência de workspaces. O leitor recebe apenas o escopo autorizado. |
| H06 | O | [166](../../../atlas/server_http.py#L166) · `/api/settings` | — | Preferências. Testar o efeito de aliases e visibilidade nas consultas. |
| H07 | O | [169](../../../atlas/server_http.py#L169) · `/api/llm/config` | — | Configuração do provedor. Nenhuma chave ou credencial no contrato. |
| H08 | O | [177](../../../atlas/server_http.py#L177) · `/api/media/status` | — | Estado do indexador de mídia. |
| H09 | O | [180](../../../atlas/server_http.py#L180) · `/api/media/progress` | — | Progresso da indexação. |
| H10 | O | [183](../../../atlas/server_http.py#L183) · `/api/media/assets` | — | Biblioteca de arquivos. Referências esportivas exibidas em fichas pertencem ao recurso da ficha. |
| H11 | O | [189](../../../atlas/server_http.py#L189) · `/api/media/competition-mappings` | — | Vínculos de mídia. Identidade esportiva de competição pertence a E. |
| H12 | O | [195](../../../atlas/server_http.py#L195) · `/api/reference/status` | — | Estado da base de referência. Não publicar localização. |
| H13 | O | [198](../../../atlas/server_http.py#L198) · `/api/ollama/models` | — | Inventário de modelos locais. |
| H14 | F | [202](../../../atlas/server_http.py#L202) · `/api/careers/{id}/commission/automatic-matches/{id}` | — | Distinguir disponibilidade de relatório por jogo do estado interno de uma tarefa. |
| H15 | F | [213](../../../atlas/server_http.py#L213) · `/api/careers/{id}/commission/report-cache` | — | Relatório elegível já existente, por modo, partida, jogador e modelo. Preservar expiração e origem. |
| H16 | F | [233](../../../atlas/server_http.py#L233) · `/api/careers/{id}/commission/report-jobs/{job}` | — | Separar resultado esportivo já publicado da fila, erro e telemetria. |
| H17 | F | [247](../../../atlas/server_http.py#L247) · `/api/careers/{id}/commission/retroactive-report-jobs/{job}` | — | Conferir se há conteúdo esportivo no lote retroativo. Vincular ao relatório elegível, sem acionar o lote. |
| H18 | A | [252](../../../atlas/server_http.py#L252) · `/api/careers` | M02 | Descoberta limitada à carreira autorizada. Não enumerar outras carreiras. |
| H19 | A | [268](../../../atlas/server_http.py#L268) · `/api/careers/{id}` | M02 | Identidade da carreira, temporada, clube e teto permitido. |
| H20 | A | [279](../../../atlas/server_http.py#L279) · `/api/careers/{id}/clock` | M02 | Data no jogo, relógio e procedência. Não inferir data pelo relógio local. |
| H21 | A | [309](../../../atlas/server_http.py#L309) · `/api/careers/{id}/snapshots` | M03 | Cortes, ordem, épocas, escopo de temporada, histórico anterior ao teto. |
| H22 | F | [328](../../../atlas/server_http.py#L328) · `/api/careers/{id}/finance` | — | Visão financeira por período sob política própria. Salários individuais não equivalem ao livro financeiro. |
| H23 | A | [334](../../../atlas/server_http.py#L334) · `/api/careers/{id}/club-names` | — | Aplicação consistente de aliases por carreira. Mapeamento administrativo só para perfil habilitado. |
| H24 | F | [339](../../../atlas/server_http.py#L339) · `/api/careers/{id}/commercial` | — | Visão comercial vinculada ao corte com acesso específico. Não gerar ofertas. |
| H25 | F | [345](../../../atlas/server_http.py#L345) · `/api/careers/{id}/manual-data` | — | Separar fatos manuais, autor e data conhecida de valores importados. Verificar escopo histórico. |
| H26 | F | [350](../../../atlas/server_http.py#L350) · `/api/careers/{id}/matches/{id}/diary` | — | Diário de partida privado com atribuição. Texto nunca concede permissão ou comprova evento. |
| H27 | C | [356](../../../atlas/server_http.py#L356) · `/api/careers/{id}/players/search` | M07 | Busca na carreira e no corte, homônimos e identidade temporal. Limitar ao teto. |
| H28 | O | [363](../../../atlas/server_http.py#L363) · `/api/backups` | — | Gerência de backups. |
| H29 | A | [367](../../../atlas/server_http.py#L367) · `/api/careers/{id}/compare` | M15 | Diferenças gerais entre cortes e variação individual de atributos têm abrangências distintas. |
| H30 | A | [376](../../../atlas/server_http.py#L376) · `/api/careers/{id}/chronology` | M03, M10 | Eventos e ordenação da cronologia, inclusive datas incertas e vínculos. |
| H31 | B | [382](../../../atlas/server_http.py#L382) · `/api/careers/{id}/sporting-reports/attributes` | M01 | Atributos por escopo, q/query, mês, intervalo, identidade, PlayStyles, finanças e idioma. JSON e Markdown. |
| H32 | B | [414](../../../atlas/server_http.py#L414) · `/api/careers/{id}/sporting-reports/semester` | M01 | Semestres civis 1 e 2, meses vazios, parciais e atletas. |
| H33 | B | [432](../../../atlas/server_http.py#L432) · `/api/careers/{id}/sporting-reports` | M01 | Desempenho, temporada, mês e intervalo. Todas as seções, detalhes por fonte e Markdown. |
| H34 | D | [470](../../../atlas/server_http.py#L470) · `/api/careers/{id}/analysis/rotation` | M17 | Rotação, posição efetiva, competição, mando, nível e formação rival. Identidade de equipe não cobre toda a rotação. |
| H35 | D | [487](../../../atlas/server_http.py#L487) · `/api/careers/{id}/analysis` | M18, M19, M20 | Sem view e com overview, performance, squad, seasons, records, season-report. Cobrir histórico multitemporada permitido. |
| H36 | D | [506](../../../atlas/server_http.py#L506) · `/api/careers/{id}/commission` | M17, M09 | Comissão nativa, funções, profundidade, avaliações, equipes e uso. Prova sem persistência. |
| H37 | D | [531](../../../atlas/server_http.py#L531) · `/api/snapshots/{id}/dashboard` | M02, M18 | Painel completo, métricas, totais, alertas e origem de cada bloco. |
| H38 | A | [535](../../../atlas/server_http.py#L535) · `/api/careers/{id}/capture-diagnostics` | M13 | Diagnóstico esportivo da captura, vínculo e pendências. Excluir caminhos e detalhes do processo. |
| H39 | A | [546](../../../atlas/server_http.py#L546) · `/api/careers/{id}/coverage-audit` | M13 | Auditoria por fonte, lacunas de captura e cobertura do save. |
| H40 | A | [560](../../../atlas/server_http.py#L560) · `/api/snapshots/{id}/coverage` | M13 | Cobertura do snapshot e de partidas. Preservar denominadores distintos. |
| H41 | C | [564](../../../atlas/server_http.py#L564) · `/api/snapshots/{id}/squad` | M17, M30 | Variantes full e roster. Elenco, táticas, folha, funções, finanças autorizadas e ausências. |
| H42 | B | [571](../../../atlas/server_http.py#L571) · `/api/snapshots/{id}/matches` | M04, M18 | Calendário, status de partida, placar, data e equipe. Respeitar as partidas ainda não disputadas. |
| H43 | B | [575](../../../atlas/server_http.py#L575) · `/api/snapshots/{id}/matches/{id}` | M05, M06, M16, M25 | Pré e pós-jogo, participantes, equipes, evidências, goleiros, posse, comparativo de partidas e parciais. |
| H44 | C | [579](../../../atlas/server_http.py#L579) · `/api/snapshots/{id}/player-comparison` | M14, M12 | Opções e par de atletas. Testar month, position, competition, utilization e opponentDivision. Janelas do mesmo atleta são variante própria. |
| H45 | C | [600](../../../atlas/server_http.py#L600) · `/api/snapshots/{id}/players/{id}` | M08, M09, M10, M11, M29 | Ficha completa e derived=stored, histórico, atributos, adequação, atuação, defesa, goleiro e remuneração protegida. |
| H46 | C | [610](../../../atlas/server_http.py#L610) · `/api/snapshots/{id}/clubs/{id}/squad` | M17 | Elenco de outro clube permitido, resumo e vínculos. |
| H47 | C | [615](../../../atlas/server_http.py#L615) · `/api/snapshots/{id}/clubs/{id}` | M17, M18 | Clube, histórico, agregado, jogadores, origem e competição. Não confundir com apenas a lista de atletas. |
| H48 | E | [619](../../../atlas/server_http.py#L619) · `/api/snapshots/{id}/competitions` | M21 | Competições, fases e identificadores reais. |
| H49 | E | [623](../../../atlas/server_http.py#L623) · `/api/snapshots/{id}/world-leagues/{id}` | — | Ligas mundiais. Identificar tabela capturada, simulada e mista, origem por clube e ranking. |
| H50 | E | [627](../../../atlas/server_http.py#L627) · `/api/snapshots/{id}/competitions/{id}` | M21, M22, M23, M24 | Detalhe, classificação, calendário e líderes. Diferenciar liga, competição e fase. Top cinco não representa tabela integral. |
| H51 | F | [631](../../../atlas/server_http.py#L631) · `/api/snapshots/{id}/contracts` | M29, M30 | Papéis contratuais, datas e ausência de valor. Separar salário, contrato e resumo financeiro. |
| H52 | E | [635](../../../atlas/server_http.py#L635) · `/api/snapshots/{id}/loans` | M27 | Empréstimos, situação e eventos por temporada. Preservar origem, início, fim e retorno. |
| H53 | E | [640](../../../atlas/server_http.py#L640) · `/api/snapshots/{id}/transfers` | M27, M26 | Movimentação observada, data efetiva, detecção, filtros, taxas autorizadas e prospecção em consulta distinta. |
| H54 | E | [645](../../../atlas/server_http.py#L645) · `/api/snapshots/{id}/youth` | M28, M10 | Inscrições, atributos, evolução, participação e mudança de estágio. Promoção só com prova. |
| H55 | C | [650](../../../atlas/server_http.py#L650) · `/api/search` | M07, M26 | Busca por entidade e prospecção com filtros. Não confundir jogador encontrado e elegibilidade. |
| H56 | O | [659](../../../atlas/server_http.py#L659) · `/api/imports` | — | Histórico de importações. Cobertura esportiva pertence a A. |
| H57 | B | `/api/careers/{id}/sporting-reports/collective` | M01 | Seis produtos coletivos, seleção explícita por produto e janela. |
| H58 | A | `/api/careers/{id}/sporting-reports/indicator-catalog` | M31 | Catálogo global por família. |
| H59 | A | `/api/careers/{id}/sporting-reports/career-context` | M02 | Contexto exato da carreira autorizado no desktop. |
| H60 | A | `/api/careers/{id}/sporting-reports/snapshot-catalog` | M03 | Cortes no histórico conhecido até o snapshot pedido. |
| H61 | A | `/api/careers/{id}/sporting-reports/capture-quality` | M32 | Diagnóstico esportivo sem caminhos ou fila. |
| H62 | A | `/api/careers/{id}/sporting-reports/coverage-summary` | M33 | Resumo de disponibilidade do MatchStats por partida elegível. |
| H63 | C | `/api/careers/{id}/sporting-reports/player-search` | M07, M26 | Pesquisa literal ou prospecção de inscrições profissionais observadas. |
| H64 | C | `/api/careers/{id}/sporting-reports/comparison-facets` | M34 | Facetas nativas dos filtros de comparação. |
| H65 | C | `/api/careers/{id}/sporting-reports/club-summary` | M35 | Clube e força do elenco capturado. |
| H66 | C | `/api/careers/{id}/sporting-reports/player-profile` | M08 | Perfil e atributos observados, adequação e pé. |
| H67 | C | `/api/careers/{id}/sporting-reports/player-analysis` | M09 | Seções esportivas da ficha com cálculo somente leitura. |
| H68 | C | `/api/careers/{id}/sporting-reports/player-history` | M10 | Histórico da encarnação no corte. |
| H69 | C | `/api/careers/{id}/sporting-reports/player-performance` | M11 | Resumo e atuações individuais nas partidas do clube gerido. |
| H70 | C | `/api/careers/{id}/sporting-reports/player-comparison` | M14 | Dois jogadores sob filtros idênticos de atuação. |
| H71 | C | `/api/careers/{id}/sporting-reports/player-periods` | M12 | Comparação individual em períodos disjuntos. |
| H72 | A | `/api/careers/{id}/sporting-reports/player-snapshot-delta` | M15 | Delta de atributo individual entre dois cortes elegíveis. |
| H73 | C | `/api/careers/{id}/sporting-reports/squad-registrations` | M17 | Inscrição, composição e profundidade nominal. |
| H74 | C | `/api/careers/{id}/sporting-reports/squad-context` | M17 | Tática salva, setores, grupos posicionais e planejamento do clube gerido. |
| H75 | D | `/api/careers/{id}/sporting-reports/team-performance` | M18 | Período de uma equipe ou comparação entre duas. |
| H76 | D | `/api/careers/{id}/sporting-reports/team-periods` | M19 | Janelas disjuntas para uma equipe e competição opcional. |
| H77 | D | `/api/careers/{id}/sporting-reports/team-trends` | M20 | Série mensal de desempenho com meses vazios. |
| H78 | D | `/api/careers/{id}/sporting-reports/rotation` | M36 | Continuidade por temporada, competição, mando, adversário e formação. |
| H79 | D | `/api/careers/{id}/sporting-reports/commission-ratings` | M37 | Nota ponderada, função observada e amostra, sem persistir. |
| H80 | E | `/api/careers/{id}/sporting-reports/competition-standings` | M22 | Classificação com ID de liga ou objeto de competição. |
| H81 | E | `/api/careers/{id}/sporting-reports/competition-groups` | M21 | Grupos e fases capturados de um objeto de competição. |
| H82 | E | `/api/careers/{id}/sporting-reports/competition-rankings` | M24 | Líderes elegíveis na classificação integral. |
| H83 | E | `/api/careers/{id}/sporting-reports/youth-observations` | M28 | Inscrição, atributos e trajetória observada da base. |
| H84 | E | `/api/careers/{id}/sporting-reports/loan-observations` | M38 | Empréstimos atribuídos a fonte conhecida no corte. |
| H85 | E | `/api/careers/{id}/sporting-reports/transfer-observations` | M27 | Mudança observada de clube e respectivas datas. |
| H86 | E | `/api/careers/{id}/sporting-reports/competition-context` | M21 | Catálogo capturado ou etapas observadas do clube gerido. |
| H87 | E | `/api/careers/{id}/sporting-reports/competition-performance` | M23 | Desempenho observado no objeto de competição e janela. |
| H88 | F | `/api/careers/{id}/sporting-reports/recorded-contract` | M29 | Contrato observado no corte, no desktop local e no catálogo gerido privado. |
| H89 | F | `/api/careers/{id}/sporting-reports/wage-coverage` | M30 | Cobertura do campo salarial por inscrição sob a mesma política privada. |

## Do Sports MCP ao HTTP

Testar variantes dos schemas realmente expostos segundo o perfil. O pareamento da tabela descreve vizinhança funcional. Por exemplo, comparar jogadores e comparar períodos de um jogador são operações distintas. Quando a tela atual não devolver o produto, manter o item pendente e criar a projeção HTTP correspondente na migração. Não contar uma soma feita pelo usuário ou pelo modelo como equivalência.

| ID | Operação | Dimensões enumeradas | Pontos de inspeção HTTP |
| --- | --- | --- | --- |
| M01 | `get_sporting_report` | report = performance, attributes · section = catalog, summary, months, matches, players, player_months, rates, full, markdown · foundation = finalizacao, criacao, passes, posse, defesa, duelos, disciplina, goleiro · scope = professional, youth, loans, season | H03, H31, H32, H33 |
| M02 | `get_career_context` | mode = exact, active | H04, H18, H19, H20, H37 |
| M03 | `list_available_snapshots` | mode = exact, active | H21, H30 |
| M04 | `list_matches` | Filtros do schema | H42 |
| M05 | `get_match_details` | Filtros do schema | H43 |
| M06 | `get_match_statistics` | section = teams, participants, report | H43 |
| M07 | `search_players` | Filtros do schema | H27, H55 |
| M08 | `get_player_profile` | section = profile, attributes, fit, roles, feet | H45 |
| M09 | `get_player_analysis` | section = commission, monthly, monthly_summary, defense, keeper | H36, H45 |
| M10 | `get_player_history` | section = profile, attributes, development | H30, H45, H54 |
| M11 | `get_player_performance` | section = summary, appearances | H45 |
| M12 | `compare_player_periods` | Filtros do schema | H44 |
| M13 | `get_data_quality_report` | Filtros do schema | H38, H39, H40 |
| M14 | `compare_players` | Filtros do schema | H44 |
| M15 | `compare_snapshots` | metric = 36 itens do schema | H29 |
| M16 | `compare_matches` | Filtros do schema | H43 |
| M17 | `get_current_squad` | section = registrations, composition, depth, commission, team_identity, pools, tactics, planning, sectors | H34, H36, H41, H46, H47 |
| M18 | `get_team_performance` | Filtros do schema | H35, H37, H42, H47 |
| M19 | `compare_team_periods` | Filtros do schema | H35 |
| M20 | `get_team_trends` | Filtros do schema | H35 |
| M21 | `get_competition_context` | Filtros do schema | H48, H50 |
| M22 | `get_competition_standings` | Filtros do schema | H50 |
| M23 | `get_competition_performance` | Filtros do schema | H50 |
| M24 | `get_competition_player_rankings` | metric = goals, assists, average_rating | H50 |
| M25 | `get_tactical_metrics` | Filtros do schema | H43 |
| M26 | `search_transfer_targets` | Filtros do schema | H53, H55 |
| M27 | `get_transfer_history` | Filtros do schema | H52, H53 |
| M28 | `get_youth_squad` | section = registrations, attributes | H54 |
| M29 | `get_player_financial_profile` | Filtros do schema | H45, H51 |
| M30 | `get_squad_financial_summary` | Filtros do schema | H41, H51 |
| M31 | `get_indicator_catalog` | Todos os indicadores ou família selecionada | H58 |
| M32 | `get_capture_quality` | Fatos de captura por partida | H61 |
| M33 | `get_coverage_summary` | Resumo da disponibilidade de MatchStats | H62 |
| M34 | `get_comparison_facets` | Valores nativos de jogadores, meses e competições | H64 |
| M35 | `get_club_summary` | ID do clube | H65 |
| M36 | `get_rotation_report` | Temporada específica ou histórico elegível, mando, competição e adversário | H78 |
| M37 | `get_commission_ratings` | Nota ponderada e amostra | H79 |
| M38 | `get_loan_events` | Observações por atleta ou equipe | H84 |

### Rotas de prova, compatibilidade e perfis

- `get_data_provenance` verifica um recibo da consulta MCP. A capacidade HTTP deve permitir rastrear a mesma informação esportiva até o corte, a fonte, a consulta e a revisão. Testar a leitura de origem nos dois sentidos e a recusa de recibo alterado. Tokens, cursores e algoritmos de validação permanecem próprios de cada canal.
- Legado geral — `career_context` → H19/H20, `data_coverage` → H40, `match_stats` → H43, `player_progress` → H45, `recent_form` → H42. `verify_evidence` controla recibos do legado. O perfil individual oferece `player_dossier` → H45 e `verify_evidence`. Não unir as permissões de perfis diferentes.
- Evolution — conferir o subconjunto `BOUND`, a seleção `PRIVATE`, a descoberta e a verificação da consulta original. Testar catálogo habilitado e negado. Autorização de dados individuais não inclui automaticamente leitura de todo o clube.
- Comissão — `elenco`, `base`, `tatica`, `perfil`, `comissao`, `taxas`, `desempenho`, `evolucao`, `partida`, `transferencias`, `mes`, `cobertura`, `jogos`, `buscar`, `pe`, `situacao`, `fundamento`. Estas operações representam escolhas permitidas ao agente. Mapear os argumentos efetivos de `operation()` e a redução de `_metrics()` aos produtos assinados. Uma expansão de catálogo não amplia automaticamente o acesso do agente.
- Novas capacidades planejadas — ranking por fundamento, comparação de atletas, dossiê, constância, evolução e contexto competitivo. Cada uma entra com os dois canais no mesmo incremento. A comparação nativa, o dossiê legado e os rankings de competição precisam ser avaliados para reaproveitamento segundo os respectivos denominadores.

## Reprocessamento obrigatório na implementação

Extrair literais e padrões do despachante com a árvore sintática, percorrer também auxiliares delegados e validar as rotas alcançáveis em testes de integração. Enumerar schemas de ferramentas a partir de `describe` ou `tools/list` para cada perfil, incluindo legado, Evolution e ponte. Conferir variantes de seleção, páginas, exportações e forma sem parâmetros. Qualquer despacho não classificado ou entrada removida sem migração explícita bloqueia a conclusão do inventário. Atribuir cada variante a um teste positivo, um negativo e um responsável de domínio.
