# Testes e homologação

## Execução Evolution

`tests.test_atlas_sports_knowledge` usa uma fixture híbrida descartável. Exercita catálogo vinculado, modo ativo, escopo, agenda futura, paginação, prova, revisão, autoridade ativa, nulo/zero, proibição de escrita, interrupção e limite da resposta. `tests.test_atlas_sports_mcp` preserva o protocolo v1, cancelamento, fontes e integridade do arquivo de teste.

`tests.qualify_sports_mcp_evolution` roda o cliente neutro no checkpoint H/179. Mede latência e bytes via stdio, percorre páginas e confronta as atuações com a Comissão nativa em leitura. `tests.qualify_sports_mcp_opencode` executa o Player Analyst existente em diretório isolado, com seleção explícita de ferramentas. A saída do modelo entra como evidência de integração, enquanto os valores esportivos são conferidos no cliente e nos leitores canônicos. [Procedimento e resultados](evolution-qualification.md).

## Auditoria anterior

O critério operacional é **Layout H**. Exercitar as novas ferramentas na superfície MCP por stdio e através do leitor lógico que instala as views de H. A suíte existente foi preservada por compatibilidade com o contrato publicado.

## Inventário executado

`python -B -m unittest -v tests.test_atlas_sports_mcp` é o equivalente reprodutível da execução com geração de bytecode desabilitada. A suíte existente passou integralmente, com **11 testes**. O fixture é `OperationalRecoveryTests.setUp`, que cria raiz temporária, contexto com duas carreiras e dados sintéticos. Nenhuma instância Atlas ou banco operacional foi aberto. [Suíte](../../tests/test_atlas_sports_mcp.py) · [Fixture](../../tests/test_operational_recovery.py#L53).

| Casos existentes | Verificação observada |
| --- | --- |
| `test_all_six_tools_keep_the_same_evidence_on_hybrid` | Exercita as cinco consultas e a revalidação de provas em H, views e DDL negada. Inclui verificação histórica do leitor legado que já existia na suíte. |
| `test_pages_and_evidence_match_the_reader_and_preserve_no_observation_vs_zero` | Paginação, prova/cursor, coerência com leitor e zero/ausente. |
| `test_consistent_copy_before_hub_totals_still_exposes_legacy_fixtures` | Cópia de esquema anterior aos totais Hub ainda lê fixtures. |
| `test_recent_form_is_bounded_by_managed_team_calendar_and_cut` | Inclui jogos gerenciados concluídos até a data e exclui agendados/fora de escopo do resumo. |
| `test_match_stats_does_not_expose_an_export_bound_to_a_foreign_career_cut` | Export associado a snapshot-fonte de outra carreira tem indicadores retidos. |
| `test_claims_must_match_value_provenance_revision_nature_and_scope` | Revalidação da projeção exige os campos tipados além da referência. |
| `test_cut_scope_and_recycled_ea_id` | Teto, carreira e segmentação da identidade por EA ID reciclado. |
| `test_hub_revision_invalidates_cursor_and_history_excludes_provisional_evidence` | Overlay Hub, invalidação de cursor, histórico e exclusão de evidência provisória. |
| `test_partial_export_bounds_and_sqlite_write_protection` | Export parcial, guardas de escopo e proteção da conexão SQLite. |
| `test_stdio_real_subprocess_preserves_both_files_and_operational_rows` | Subprocesso stdio em fixture, com asserções sobre conteúdo e arquivos da fixture. |
| `test_stdio_cancels_an_inflight_tool_and_accepts_a_later_ping` | Cancelamento de tool em curso e `ping` posterior. |

Uma sonda desta auditoria também abriu exclusivamente **um H descartável** em um subprocesso MCP. Preparou a fixture temporária com duas carreiras, selou o artefato de entrada, gerou H com `install_database`, iniciou o MCP em stdio com a cópia H estática e negociou `2025-11-25`. Confirmou as seis ferramentas no catálogo, executou as cinco consultas, revalidou cinco referências, verificou um zero observado, bloqueio de outra carreira e DDL em TEMP e igualdade dos hashes dos arquivos da fixture H antes/depois. Essa sonda complementa a suíte com o fluxo H por stdio.

## Evidência complementar no código

As seguintes suítes foram identificadas como candidatas a regressão. Elas não foram executadas nesta auditoria.

| Família | Testes ou fonte existente |
| --- | --- |
| Autoridade, H e overlay | [Autoridade operacional em fixture](../../tests/test_atlas_operational_authority.py) · [H](../../tests/test_atlas_cycle6_hybrid.py) · [Overlay do Hub](../../tests/test_hub_overlay_identity.py) |
| Identidade, detalhe e qualidade | [Identidade](../../tests/test_player_identity.py) · [Detalhe e vínculo MatchStats](../../tests/test_match_stats_pipeline_linkage.py) · [Posição/formação](../../tests/test_match_lineups.py) · [Estatísticas de relatório](../../tests/test_report_player_statistics.py) |
| Leitores de domínio | [Atributos](../../tests/test_player_attribute_reports.py) · [Ranking](../../tests/test_competition_leaders.py) · [Tabela](../../tests/test_competition_standings.py) · [População](../../tests/test_competition_population.py) · [Transferências](../../tests/test_snapshot_transfer_events.py) · [Finanças do elenco](../../tests/test_squad_finance.py) · [Base](../../tests/test_youth_development_report.py) |
| Publicação | [Publicação de relatório](../../tests/test_commission_report_publication.py) · [Publicação de métricas](../../tests/test_commission_metric_publication.py) |

## Regressões propostas em H

| Cenário | Resultado observável |
| --- | --- |
| Autoridade H e gerações distintas | Um cliente com corte exato recebe a época H selecionada. Após publicar outra geração no registro descartável, um novo pedido de vigente abre a época nova; o leitor anterior não mistura resultados. Teto/corte ausente e `cut_not_materialized` têm estado próprio. |
| Overlay de resultado e acumulados | Dado Hub elegível no último corte, seu placar e seus pênaltis são apresentados juntos. Dado um corte histórico ou uma chegada posterior, a regra de visibilidade e a revisão mudam como declarado. No acumulado, nome e clube atual usam a observação exatamente no corte e clube representado permanece na partição original. |
| Ausências, homônimos e ID reciclado | Mesmos nomes com IDs diferentes permanecem distintos. Contradição observada em um EA ID divide a série no corte correto. Um corte sem registro ou com campo nulo preserva lacuna; uma ausência intermediária não apaga identidade nem permite junção com outra carreira. |
| Mudança de clube e promoção | A mesma encarnação atravessa dois clubes com evidência de cada corte. Totais pela equipe representada e elenco atual permanecem distintos. Uma promoção observada separa dados de base e profissional por fixture/corte. |
| Histórico versus vigente, retificações e dados tardios | Um pedido histórico ignora observações futuras. Mesmo dia com cortes distintos é desambiguado por ordem/ID. Nova sequência, supersessão ou chegada Hub muda cursor/revisão pertinente. Comparação preserva os dois recortes e explicita indisponibilidade. |
| Campo indisponível, zero e resultados vazios | Um zero observado é retornado com fonte. Falta de dado, fonte ou vínculo têm estados documentados. `empty` só para seleção autorizada executada sem itens. Ausência de cobertura não vira ponto zero em série. |
| Observado, inferido, estimado e calculado | Um fixture que contém parcial MXIF e export completo preserva versões, métricas e origem. Uma formação inferida e custo modelado não assumem natureza observada. `/90`, diferenças em p.p. e soma de taxas usam componentes válidos da mesma amostra. |
| Paginação e orçamento | Cursor prende versão, escopo, revisão, filtros, ordenação e permissões. Sem duplicar ou saltar itens confirmados nos empates. Testar repetir página, alteração de revisão, payload acima do teto, cancelamento, limite de seleção e uma única chamada v1 ativa. |
| Consistência entre ferramentas | Mesmo H, corte e evidência produzem valores equivalentes em lista, detalhe, agregado e verificação. Comparar somente métrica, unidade, recortes, origem e grão equivalentes. Teste de regressão prova a exclusão de export ambíguo e carreira-fonte estrangeira. |
| Isolamento e proteção | Com duas carreiras, workspaces e adapters em fixtures, testar cursores, globais, chaves de cache, provas, permissionamento de finanças, nenhuma escrita via DML, DDL, TEMP e attach. Verificar igualdade de hashes no H estático e ausência de brechas por rotas que geram derivados. |
| Compatibilidade e consumidores | Golden tests de v1 em H cobrem schema, `isError`, provas antigas, ordem e casos de erro. Validar v2 em cliente MCP neutro e depois em OpenCode. No Sheffield, o crosswalk e a conferência das projeções usam o **mesmo fato esportivo** em H e no artefato do Hub, incluindo nota/minutos, revisão, disponibilidade e provas independentes. |
| Publicação e revogação | Tentar consultar documento sem aprovação, de outra carreira, privado em catálogo público e retirado. Verificar redação, ausência de identificadores de operação e visibilidade por audiência, inclusive via referências e caches. |

## Sequência de aceite

1. Cobrir cada schema, cenário de ausência e verificação de prova em unitário com H descartável.
2. Subir subprocesso stdio do candidato em H e validar contrato v1/v2, EOF, cancelamento, estabilidade da fonte e a mudança de revisão. Medir janela pequena e grande em consulta fria e aquecida.
3. Homologar fixtures representativas com isolamento e condições de escrita concorrente controladas na cópia. Contratos de identidade e overlay usam duas carreiras, cortes de mais de uma temporada, homônimos e dados tardios.
4. Homologar consumidor por consumidor. Provar contexto, correspondência de claims e ausência de dados futuros. Exigir aceite de audiência e trilha de aprovação para publicações. A aprovação em fixture permanece distinta da sondagem operacional posterior.
