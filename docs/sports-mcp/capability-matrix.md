# MCP Capability Matrix

A classificação avalia a superfície **Sports MCP v1**. Leitores da API Atlas e consultas do Sheffield aparecem como evidência de viabilidade e duplicidade. Cada uma das 38 capacidades recebe um estado principal.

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
