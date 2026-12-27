# MCP Capability Matrix

## Inventário automatizado de superfícies de leitura

`tests/fixtures/sports_read_capabilities.json` registra contratos HTTP e MCP por perfil, operação e variante. As famílias e referências `H01`–`H56`/`M01`–`M30` partem do [inventário bidirecional de 24/12](../../docs/superpowers/plans/2026-12-24-atlas-inventario.md); são candidatos de navegação, não equivalências aprovadas. `candidate_targets()` resolve cada referência para os registros concretos de perfil e variante que existem e filtra perfis vinculados e campos privados sem autorização. As 17 opções da ponte da Comissão permanecem no inventário por família e em estado pendente. O teste `tests.test_sports_surface_inventory` extrai rotas do despacho GET com AST, enumera seletores finitos e obtém schemas do `tools/list`/`describe` nos catálogos legacy, Evolution e comissão. Assim, novas rotas, ferramentas, variantes removidas ou schemas alterados exigem revisão explícita do manifesto.

O inventário é uma lista de superfícies observáveis, não uma declaração de paridade entre HTTP e MCP. `verified_pairs` só deve conter pares cuja equivalência funcional tenha evidência própria; entradas ainda sem par seguem pendentes por perfil e família. `state: pending` significa que a cobertura cruzada não foi comprovada por este inventário. A extração rejeita seletores dinâmicos e usos de caminho não classificados para que uma nova forma de despacho não desapareça silenciosamente.

Os grupos A–F e O seguem a classificação do inventário de 24/12. O indica uma superfície operacional ou de mídia excluída com justificativa; validação rejeita exclusão de família esportiva, referências H/M desconhecidas, campos obrigatórios ausentes e provas sem teste correspondente. Uma referência conhecida que não resolve para um perfil autorizado permanece pendente. Os perfis são enumerados separadamente, incluindo jogador vinculado e catálogos com campos privados habilitados. Os testes sintéticos verificam que perfis managed/read e player/read não listam as ferramentas financeiras privadas e que chamadas diretas por MCP são recusadas. Isso prova o catálogo local em fixture; não é homologação de uma sessão operacional nem acesso ao H.

Para atualizar após mudança de contrato, rode `.venv/Scripts/python.exe -B -m unittest tests.test_sports_surface_inventory`. O erro lista contratos novos, obsoletos e campos alterados. Revise a origem, política de corte, dimensões, estados, ordem e exceções antes de atualizar o manifesto; não marque pares como verificados apenas porque os nomes se parecem.

A primeira tabela preserva a classificação da auditoria de **Sports MCP v1** integrada pelo PR #25. A matriz final compara as mesmas 38 capacidades com o catálogo Evolution qualificado em bancada.

O Player Analyst tem um modo vinculado a uma identidade e corte que cobre parte de C, D, H, I, J e K no `player_dossier`. Ele inclui ficha, posição nominal, slot gravado, data contratual registrada, evolução intratemporada e uma amostra MatchStats individual. Os estados abaixo continuam referidos ao catálogo padrão, e a cobertura do modo vinculado consta no [Marco 2](../atlas-agentic-intelligence.md#metodologia-e-lacunas).

| Estado | Critério |
| --- | --- |
| **Atende** | A capacidade já tem equivalente direto sob o escopo documentado. |
| **Parcial** | Uma ferramenta devolve parte dos campos, da população ou da temporalidade necessária. |
| **Composição** | Chamadas atuais resolvem um recorte determinístico com junção explícita. |
| **Ausente** | Não há operação MCP correspondente, com fonte identificada para pelo menos um escopo útil. |
| **Sem dados** | O dado solicitado para o significado completo carece de fonte comprovada. O recorte apoiado pode ser oferecido em outra capacidade. |
| **Investigar** | A decisão depende de uma fronteira, cobertura ou contrato ainda em aberto. |

| Domínio | Capacidade | Estado | Evidência, lacuna e encaminhamento |
| --- | --- | --- | --- |
| A · Career & Context | `get_career_context` | **Parcial** | `career_context` entrega data, clube e contagem no corte, com carreira e temporada no escopo. Acrescentar identidade estável, adapter, época verificada, revisão e capacidades em contrato novo. |
| A | `get_active_snapshot` | **Ausente** | O teto fixado e o corte pedido têm significados próprios. Resolver a geração publicada por um catálogo confiável; oferecer como modo de seleção do contexto. |
| A | `list_available_snapshots` | **Ausente** | `snapshots` e `_chronology` dão base. Listar observações acessíveis na geração e marcar o que materializa detalhes, com paginação e filtro de temporada. |
| B · Matches | `list_matches` | **Parcial** | `recent_form` cobre jogos concluídos do clube com data até o corte. Faltam calendário futuro, estados, filtros por competição/time e intervalo explícito. |
| B | `get_match_details` | **Parcial** | `match_stats` entrega placar e indicadores limitados. Projeção de Partida traz contexto, atuações e evidência. Selecionar `sections`, manter resumo compacto. |
| B | `get_match_statistics` | **Parcial** | Chutes, passes e NPK-xG ou xG parcial por lado estão em `match_stats`. Faltam famílias do catálogo, participantes, fontes por campo e dados auxiliares do save. |
| B | `compare_matches` | **Composição** | Duas chamadas `match_stats` no mesmo escopo produzem comparação limitada, alinhada por lado, métrica, unidade e fonte. A operação agregada deve fixar a leitura e sinalizar divergências, referência e cobertura dos dois jogos. |
| C · Players | `search_players` | **Ausente** | `player_states`/`youth_player_states` por corte e `_search` são pontos de reuso. Entregar resultados limitados, diferenciando homônimos e grupos. |
| C | `get_player_profile` | **Ausente** | `player_progress` é uma série de ratings, sem ficha. Reusar leitura de estado, identidade e vínculo da primeira seleção do Perfil. |
| C | `get_player_attributes` | **Ausente** | Há atributos registrados e relatório com evidências. Selecionar `attributes` no Perfil para o corte e usar série dedicada para o histórico. |
| C | `get_player_performance` | **Ausente** | Há `player_match_performances`, MatchStats e acumulados. Separar modo por atuação e agregado, com amostra e origem. |
| C | `get_player_history` | **Parcial** | `player_progress` cobre OVR e potencial na temporada atual do pedido. Histórico de observações e trajetória de clubes requerem leitura da encarnação em mais de uma temporada. |
| C | `get_player_longitudinal_profile` | **Ausente** | Combina identidade, atributos, atuações e trajetória por janela. Reusar seleção de `get_player_history` e séries, com seções opcionais. |
| D · Squad | `get_current_squad` | **Ausente** | `_squad`/`roster_states` dão base; fixar clube e corte e explicitar folha selecionada quando aplicável. |
| D | `get_squad_composition` | **Ausente** | Composição é projeção do elenco no corte. Oferecer em seção da mesma ferramenta com agrupamentos controlados. |
| D | `get_squad_depth` | **Ausente** | Relações de posições e folhas dão base nominal. Separar posição observada, elegibilidade e adequação calculada, sem transformar plano ou posição natural em titularidade. |
| E · Tactical Intelligence | `get_team_performance` | **Composição** | `recent_form` + `match_stats` calculam resumo limitado de resultados e métricas coletivas cobertas. Faltam agregação com uma transação, filtros e denominadores por indicador. |
| E | `get_tactical_metrics` | **Ausente** | Indicadores de chutes e passes em `match_stats` são insumos. A análise tática precisa de seleção de indicadores e origem no catálogo, dados do save e posição/formação elegível. |
| E | `get_team_trends` | **Ausente** | Relatórios temporais apoiam série coletiva. Consolidar com séries históricas por assunto/equipe, com amostra por métrica e baldes sem observações preservados. |
| E | `compare_team_periods` | **Ausente** | Nenhuma consulta atual fecha duas janelas comparáveis com filtros e cobertura equivalentes. Reusar agregador coletivo por período e biblioteca de séries. |
| F · Competitions | `get_competition_standings` | **Ausente** | `team_league_states` e leitores de competição distinguem tabela oficial, derivada e simulação. Exigir tipo de universo e cobertura por corte. |
| F | `get_competition_performance` | **Ausente** | Base em fixtures, competição e acumulados. Implementar como recorte de desempenho por sujeito e competição, com seleção validada de fase. |
| F | `get_competition_player_rankings` | **Ausente** | Há `competition_leaders` e overlay de acumulados. Exigir métrica, população, escopo da competição e ordem estável nos empates. |
| G · Transfers & Scouting | `search_transfer_targets` | **Ausente** | Busca na população observada, diferenciando cadastro, seleção e listas autorizadas. Não afirmar disponibilidade para negociar ou interesse de agentes. |
| G | `get_transfer_history` | **Ausente** | Eventos/pulsos, transações manuais e mudanças entre cortes existem. Publicar trilhas de evidência e precisão da data separadamente. |
| G | `evaluate_transfer_candidate` | **Investigar** | Atributos e modelos existentes permitem componentes determinísticos. Falta escolher uma regra de avaliação versionada por função, dados mínimos, universo e acesso, com critérios verificáveis. |
| H · Finance | `get_player_financial_profile` | **Ausente** | Há perfil financeiro Atlas e campos de contrato. Autorizar campos de salário/contrato por papel, com observado, modelo e ajuste distinguíveis. |
| H | `get_squad_financial_summary` | **Ausente** | `stored_squad_finances` e ledger permitem resumo por clube/período. Reportar cobertura salarial, moeda e exposição sem substituir nulos. |
| H | `get_financial_constraints` | **Sem dados** | Limites reais e completos de orçamento/negociação do jogo não estão comprovados como fonte genérica. Restrições cadastradas ou projeções Atlas podem vir em seção explicitamente atribuída e autorizada. |
| I · Youth & Development | `get_youth_squad` | **Ausente** | Há `youth_player_states` por corte. Status e vínculo juvenil devem usar escopo e fontes próprios. |
| I | `get_player_development` | **Parcial** | `player_progress` entrega apenas OVR/potencial profissional. `academy_journey`, atributos e crescimento permitem parte observável da trajetória, com promoção comprovada e planos numa projeção autorizada. |
| J · Historical Analytics | `get_historical_series` | **Parcial** | OVR/potencial intratemporada em `player_progress` é série restrita. Generalizar pelas métricas existentes com versões, fontes e granularidades explícitas. |
| J | `compare_snapshots` | **Composição** | `career_context` e `player_progress` em dois cortes permitem comparar contexto e ratings observados. Comparação de elencos, atributos ou competições requer fonte/nível de detalhe explícitos e prova dos dois lados. |
| J | `get_career_timeline` | **Ausente** | Há `_chronology` sobre cortes, partidas e fatos selecionados. Pode reutilizar a paginação do catálogo de snapshots e acrescentar eventos tipados em consulta própria se houver demanda. |
| K · Evidence & Provenance | `get_data_provenance` | **Composição** | Itens retornam origem, unidade, fonte, denominador e referência revalidável. Falta recuperar linhagem por campo, distinguir extração/importação e conferir também versão e revisão. |
| K | `get_data_quality_report` | **Parcial** | `data_coverage` responde estado de MatchStats por partida concluída do clube no snapshot. Faltam outros domínios, universo elegível e denominadores por métrica. |
| L · Intelligence Publications | `search_publications` | **Investigar** | Cache, relatórios automáticos e a coleção do Sheffield não constituem índice de publicações aprovadas do Atlas. Definir acervo, autorização e interface com Publication Engine. |
| L | `get_publication_details` | **Investigar** | Requer versão imutável, audiência, direitos por documento e evidências redigidas no catálogo aprovado. |

Ver também [inventário v1](tool-inventory.md), [fontes e leitores](data-source-matrix.md) e [consumidores com operações sobrepostas](consumer-integration.md).

## Operações a consolidar

- Contexto com seletor exato ou vigente. O catálogo de snapshots mantém paginação própria. Trajetória de carreira pode compor catálogo e eventos elegíveis.
- Detalhe de partida em seções de calendário, resultado e vínculo. Estatística tem filtros e paginação próprios para equipes e participantes. A separação entre detalhe e estatística só deve virar duas ferramentas se o despacho e o orçamento de payload mostrarem ganho.
- Perfil com seções de identidade, observações e atributos do corte. Histórico e perfil longitudinal partilham seletor de encarnação e leitor de séries. Desempenho por competição amplia filtros do mesmo agregador de jogador/equipe.
- Elenco, composição e profundidade como seções no mesmo corte. Períodos, tendências e comparações reusam o catálogo de métricas, a seleção de fixtures e a regra da amostra.
- Proveniência anexada ao dado na leitura. Consulta separada serve para revalidar referência ou explicar linhagem. Relatório de qualidade agrega cobertura sem repetir toda a fonte.

`verify_evidence` já atende diretamente à revalidação de uma referência v1 dentro do seu escopo. Seu equivalente futuro deve preservar a validação de referências antigas. Nenhuma ferramenta de IA generativa é necessária para fechar estas operações. [Contrato proposto](response-contract.md).

## Matriz final Evolution

**Homologada** indica que o recorte descrito tem dados reais no checkpoint H/179 e contrato verificado. **Parcial** indica que o recorte disponível foi exercitado e que parte da capacidade continua limitada pelas fontes ou pela política. **Disponível nos dados** indica trabalho de composição ou derivação residual com fonte identificada. As chaves na coluna Evidência localizam cenários do [relatório de homologação](evolution-qualification.md). Contrato, segurança, temporalidade e paginação têm testes transversais de fixture em `test_atlas_sports_knowledge.py`.

| Capacidade | Estado anterior | Estado atual | Fonte | Ferramenta | Testes | Evidência H/179 | Limitação |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A `get_career_context` | Parcial | Homologada | Carreira, corte, metadados | `get_career_context` | Escopo e igualdade ativo/exato | `active` | Versões de pacote observadas. Outros jogos não foram validados. |
| A `get_active_snapshot` | Ausente | Homologada | Teto de sessão, autoridade H | `get_career_context(mode=active)` | Binding, época, revisão | `active` | Época disponível somente em fonte vinculada. |
| A `list_available_snapshots` | Ausente | Homologada | Snapshots | `list_available_snapshots` | Corte, cursor | `snapshots` | Metadados no universo observado. |
| B `list_matches` | Parcial | Homologada | Fixtures, agenda e resultado | `list_matches` | Agenda futura, placar vedado, carreira | `calendar`, `future` | Apenas agenda conhecida no corte. |
| B `get_match_details` | Parcial | Homologada | Observação, resultado e vínculo | `get_match_details` | Existência e isolamento | `result` | Participantes têm consulta própria. |
| B `get_match_statistics` | Parcial | Parcial | MatchStats e recuperação parcial | `get_match_statistics` | Zero, ausência, cursor | `teams`, `participants` | Eventos minuto a minuto e métricas ausentes não são preenchidos. |
| B `compare_matches` | Composição | Parcial | Placares e MatchStats completos | `compare_matches` | Janela e mesmo corte | `matches` | Projeta dois jogos com o time e a fonte. Delta exige alinhar o sujeito. |
| C `search_players` | Ausente | Parcial | `player_states` | `search_players` | Busca literal, escopo vinculado | `search` | Cadastro profissional. A base tem leitura própria. |
| C `get_player_profile` | Ausente | Homologada | `player_states`, encarnação | `get_player_profile` | Isolamento de jogador | `profile` | Requer presença da encarnação no corte. |
| C `get_player_attributes` | Ausente | Homologada | `player_states.raw_json` | `get_player_profile(section=attributes)` | Leitor canônico de atributos | `attributes` | Campos desconhecidos como `null`. |
| C `get_player_performance` | Ausente | Parcial | Histórico e MatchStats completos | `get_player_performance` | Comparação com Comissão | `performance`, `appearances` | Jogos geridos observados no corte. Titularidade requer fonte própria. |
| C `get_player_history` | Parcial | Homologada | Snapshots e encarnação | `get_player_history` | Revisão e paginação | `history` | Sem interpolação. |
| C `get_player_longitudinal_profile` | Ausente | Parcial | Estado e partições por fixture | Perfil, histórico, desempenho e `compare_player_periods` | Paridade e corte | `history`, `player_periods` | Composição explícita com revisão comum. |
| D `get_current_squad` | Ausente | Homologada | `roster_states` | `get_current_squad` | Escopo e privacidade | `squad`, `depth` | Slot gravado só descreve o estado observado. |
| D `get_squad_composition` | Ausente | Parcial | Elenco, posição e nascimento | `get_current_squad(section=composition)` | Denominador da composição | `squad` | Idades só com data registrada. Distribuição de atributos ainda depende de composição dos leitores. |
| D `get_squad_depth` | Ausente | Parcial | Posição nominal e slot | `get_current_squad(section=depth,position=…)` | Filtro e cadastro | `depth` | Sem elegibilidade secundária ou adequação tática. |
| E `get_team_performance` | Composição | Homologada | Placares e MatchStats | `get_team_performance` | Conferência da amostra e da variação entre clubes | `team`, `compare_teams` | Vitórias, empates e derrotas pelo placar de jogo. |
| E `get_tactical_metrics` | Ausente | Parcial | Save MXIF validado e MatchStats | `get_tactical_metrics`, `get_team_performance` | Origem e denominador | `possession`, `team` | Posse é observável. Pressão, formações e funções requerem evidência própria. |
| E `get_team_trends` | Ausente | Homologada | Fixtures e MatchStats | `get_team_trends` | Baldes e teto temporal | `team_trends` | Meses civis no corte, até 12 meses. |
| E `compare_team_periods` | Ausente | Homologada | Mesmo agregador coletivo | `compare_team_periods` | Janelas e denominadores | `team_periods` | Dois intervalos ordenados e disjuntos. |
| F `get_competition_standings` | Ausente | Parcial | `team_league_states` | `get_competition_standings` | Comparação de namespace | `standings` | Tabela capturada e ID de liga. Sem classificação simulada ou Hub ao vivo. |
| F `get_competition_performance` | Ausente | Parcial | Fixtures, `competition_states` | `get_competition_performance`, `get_competition_context` | Filtro por competição | `competition_team`, `competition` | Fases capturadas disponíveis como contexto do clube gerido. Agregação por fase depende de vínculo verificável. |
| F `get_competition_player_rankings` | Ausente | Homologada | `season_stat_states`, líderes nativos | `get_competition_player_rankings` | Ordenação canônica | `leaders` | Cinco líderes da população capturada por métrica. |
| G `search_transfer_targets` | Ausente | Parcial | Cadastro profissional | `search_transfer_targets` | Filtros, ausência | `scouting` | A busca descreve inscritos e critérios registrados. |
| G `get_transfer_history` | Ausente | Parcial | Evento, extração e corte do save | `get_transfer_history` | Escopo e data de detecção | `transfers` | Observações repetidas podem descrever a mesma movimentação. Taxas e negociações fora da projeção. |
| G `evaluate_transfer_candidate` | Investigar | Dependente de derivação | Atributos e utilização | Perfil e desempenho como insumos | Pendência metodológica | `attributes`, `performance` | Definir função, critérios, comparandos e amostra mínima. |
| H `get_player_financial_profile` | Ausente | Parcial | `contract_states`, validade | `get_player_financial_profile` | Opt-in, isolamento | `private_contract` | Campo de salário registrado, sem unidade monetária ou periodicidade comprovadas nesta projeção. |
| H `get_squad_financial_summary` | Ausente | Parcial | Elenco e salários registrados | `get_squad_financial_summary` | Opt-in, denominador | `private_wages` | Cobertura salarial disponível. Total, moeda e periodicidade indisponíveis. |
| H `get_financial_constraints` | Sem dados | Indisponível nos dados homologados | Orçamento real do jogo sem recorte genérico confirmado | — | — | `private_wages` | Restrições modeladas e ledger exigem projeção própria e governança. |
| I `get_youth_squad` | Ausente | Homologada | `youth_player_states` | `get_youth_squad` | Cadastro e atributos | `academy` | Escopo da base, sem métricas profissionais. |
| I `get_player_development` | Parcial | Parcial | Trajetória canônica e estados de atleta/base | `get_player_history(section=development)`, `get_youth_squad` | Identidade e tempo | `history`, `development`, `academy` | Cotas de observações da base e do profissional, com dois cortes de transição. Data exata de promoção e planos seguem indisponíveis no contrato. |
| J `get_historical_series` | Parcial | Parcial | Observações de atleta e agregador coletivo | `get_player_history`, `get_team_trends` | Séries em granularidades próprias | `history`, `team_trends` | Sem API genérica de séries ou recortes interpolados. |
| J `compare_snapshots` | Composição | Parcial | Cortes e identidade profissional | `compare_snapshots` | Encarnação e escopo | `snapshot_delta` | Delta de overall, potencial ou atributo. Elenco e competições exigem outra projeção. |
| J `get_career_timeline` | Ausente | Disponível por composição parcial | Cortes, fixtures e eventos com data | `list_available_snapshots`, `list_matches`, `get_transfer_history` | Consultas com revisão | `snapshots`, `calendar`, `transfers` | Sem feed heterogêneo unificado. |
| K `get_data_provenance` | Composição | Homologada | Referência, filtros, fonte e revisão | `get_data_provenance` | Alteração de consulta/revisão, revalidação | `provenance` | Confirma identidade do item e seu conteúdo. Interpretação tem contrato próprio. |
| K `get_data_quality_report` | Parcial | Parcial | MatchStats e contagens de fontes | `get_data_quality_report` | Zero/ausência, cobertura | `coverage` | Indicadores e filtros adicionais em qualidade/denominadores das ferramentas do domínio. |
| L `search_publications` | Investigar | Bloqueada por governança | Acervo editorial autorizado | — | — | — | Depende de catálogo, versão, audiência e decisão de publicação. |
| L `get_publication_details` | Investigar | Bloqueada por governança | Versão editorial autorizada | — | — | — | Depende de referência editorial imutável e direitos por audiência. |

`compare_players` acrescenta uma operação útil fora da lista histórica. Ela usa a mesma metodologia e o mesmo filtro para os dois jogadores. A evidência `players` mede o recorte de Robertson e Hazard.

### Distribuição das 38 capacidades

| Classificação exclusiva | Total | Critério de fechamento |
| --- | ---: | --- |
| Implementadas e homologadas | 15 | Projeção disponível com evidência no recorte delimitado da linha. |
| Implementadas parcialmente | 18 | Operação exercitada com cobertura, granularidade ou escopo limitado. |
| Viáveis sem implementação integral | 2 | `get_career_timeline` está disponível por composição. `evaluate_transfer_candidate` tem insumos, com metodologia decisória pendente. |
| Dependentes exclusivamente de fonte complementar | 0 | Fonte complementar é uma limitação de capacidades parciais, por exemplo posicionamento tático e fase de competição. A contagem exclusiva evita duplicar essas linhas. |
| Indisponíveis nos dados homologados | 1 | `get_financial_constraints`, por ausência de orçamento real de jogo com cobertura comprovada. |
| Bloqueadas | 2 | Busca e detalhe de publicações dependem de acervo editorial autorizado, audiência e revogação. |

A [revisão de integração](evolution-integration-review.md) registra o esforço residual e os bloqueios por família. A soma considera as 38 capacidades da auditoria. Uma operação pode atender várias capacidades, e uma capacidade pode exigir composição.
