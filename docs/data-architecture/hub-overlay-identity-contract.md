# Contrato de identidade do overlay Hub

## Decisão arquitetural

**Estado.** Implementada na camada de leitura A/H e validada em bancos descartáveis. A base de produção continua com o runtime da sua janela operacional.

No código da auditoria, a view persistente usava `main.player_states`, vazia em H, e usava o clube gerenciado como fallback de clube atual. O lote real de Norwich reproduziu 86 nomes nulos sem perda de contadores. Um controle com clubes distintos isolou a atribuição incorreta do clube atual. [Detalhes e hash da amostra](source-lineage.md#overlay-ativo-de-totais-em-h)

| Conceito | Contrato |
| --- | --- |
| Identidade nativa | `ea_player_id` vem do lote Hub. O namespace é o título/formato e o escopo da carreira, quando aplicável. |
| Observação no corte | `(snapshot_id, ea_player_id)` identifica o estado profissional dentro da geração selecionada. `snapshot_id` já identifica uma carreira no SQLite. A PK de A e de `observations` em H admite uma linha para a chave. |
| Nome de exibição | `display_name` vem da observação. Ausência, valor nulo ou texto em branco devolvem `NULL`. O fallback visual pelo ID indica ausência de rótulo. |
| Identidade longitudinal | O Perfil pode resolver a encarnação com dados históricos. O acumulado devolve o ID de origem e a chave de corte. Uma encarnação anterior, outro workspace ou outro corte jamais fornece nome ou clube atual ao overlay. |
| Clube atual | `current_club_ea_id` vem de `player_states.team_ea_id` lógico no mesmo snapshot. Sem clube observado ou sem observação, devolve `NULL`. |
| Clube representado | `represented_team_ea_id` e o rótulo pertencem à partição do acumulado. O importador exige que o CSV Hub corresponda ao clube gerenciado do snapshot-base. A view recebe esse clube e rótulo da âncora persistida, que também existem quando a observação de jogador falta. |

[Identidade longitudinal](../../atlas/player_identity.py) · [Chaves de H](../../scripts/storage_player_states_prototype.py) · [Validação do lote](../../atlas/hub_season_stats.py)

## Implementação e alternativas

O Atlas instala `temp.hub_season_stat_rows` e `temp.current_season_stat_states` nas conexões de produto e no leitor somente leitura. A primeira resolve `player_states` lógico da conexão, a tabela A ou a projeção de `observations` e `versions` em H. A segunda preserva a união com os totais do snapshot e a precedência do Hub pela chave de quatro campos. A elegibilidade continua no mesmo `current_hub_season_stats`. Partições por clubes distintos permanecem disjuntas. [Projeções](../../atlas/db.py#L70) · [Adaptador H](../../scripts/atlas_cycle6_hybrid.py#L18)

Foram avaliados joins por tela, duplicação da view com dependência direta de `observations` e alteração persistente de schema. A projeção por conexão concentra o contrato para HTTP e leitores lógicos, reutiliza as chaves indexadas e evita migração nas gerações existentes. Há duas views temporárias adicionais por conexão. A representação persistente foi mantida para compatibilidade física e verificação de gerações. Consultas diretas qualificadas como `main.current_season_stat_states` acessam a representação histórica. Use a conexão Atlas com o nome lógico sem qualificação para ler os totais enriquecidos.

Dashboard agrega por EA ID e usa gols, assistências e jogos antes do ID crescente na ordenação. Na competição com totais Hub elegíveis, gols e assistências mantêm respectivo contador primário, disponibilidade e valor do secundário. Notas mantêm a nota e as partidas com nota. Em empate completo, EA ID crescente define apenas a ordem de apresentação, independente de nome. Sem overlay, Competições preserva o desempate anterior pelo nome e depois ID. As regras de elegibilidade de cada ranking e as métricas esportivas permanecem iguais. [Dashboard](../../atlas/server_query_dashboard.py#L47) · [Competições](../../atlas/server_query_competitions.py#L193) · [Ordenação](../../atlas/competition_leaders.py#L64)

## Regressão e operação

- **Sintética.** A e H graváveis descartáveis, com H sem linhas estáticas em `main.player_states`, conexões normais e somente leitura, jogador com outro clube, clube nulo, nome vazio, ausência de observação profissional, encarnação anterior, corte posterior e desativação do lote. As rotas de Perfil, Dashboard e Competições exercitam nomes, representação e desempates e a comparação confere cardinalidade e métricas.
- **Real arquivada.** Carreira 1, snapshot-base 167 (sequência 166), fixture 468344, captura `pmc_20261216_084927_8f7d7c86` e snapshot confirmatório 168. Os 30 jogadores, 86 partições e todos os contadores e notas do lote original são comparados nos dois formatos. O teste abre o H de origem em leitura imutável e monta apenas os recortes descartáveis. [Testes](../../tests/test_hub_overlay_identity.py) · [Provas originais](source-lineage.md#exemplo-verificado-do-arquivo-ao-consumidor)

Para repetir com o acervo autorizado, defina `ATLAS_NORWICH_H` para o H que conserva o lote histórico, com WAL e journal sem conteúdo pendente, e `ATLAS_NORWICH_HUB_CSV` para o CSV original do lote. Execute `python -B -m unittest tests.test_hub_overlay_identity -v`. Sem os dois caminhos, a suíte identifica a evidência privada como teste não executado e roda os controles sintéticos.

A validação desta mudança cobre o contrato de leitura, com dados históricos reais em overlay ativo reconstruído. A próxima ocorrência natural com o runtime atualizado será a evidência operacional de ponta a ponta da correção. [Consumidores](consumer-dependencies.md#impacto-do-overlay-de-totais-do-hub) · [Proveniência](data-quality-contracts.md)
