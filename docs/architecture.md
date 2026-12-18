# Arquitetura e contratos de integração

O Atlas acompanha carreiras do FC26 em workspaces locais. O exportador Lua produz pacotes a partir do jogo, o importador persiste as observações, e as consultas selecionam carreira, corte e fonte. A Comissão nativa pode acrescentar relatórios com proveniência própria. O catálogo de métricas define significado, denominador e disponibilidade. [Exportadores](exporter-operations.md) · [dados](database_map.md) · [indicadores](indicator-catalog.md)

| Fronteira | Responsabilidade e entrada no código |
| --- | --- |
| FC26 e sistema de arquivos | O AutoCapture coordena recibos Hub, MatchStats e snapshots completos. O [contrato do manifesto](../schemas/FC26_CareerTracker_Snapshot_Contract_v1.2.0.json) descreve o snapshot. O [guia do exportador](exporter-operations.md#snapshot-completo-recibo-e-detalhe-são-artefatos-diferentes) descreve os três artefatos. |
| Perfil e launcher | [`run.py`](../run.py), [paths](../atlas/paths.py) e [workspaces](../atlas/workspaces.py) resolvem perfil, exportação e banco. O runtime HTTP escuta no loopback. A abertura normal usa uma autoridade H por workspace. |
| Ingestão e persistência | A thread [HotFolderWatcher](../atlas/watcher.py) coordena a varredura. No launcher H normal, [StorageImportWorker](../atlas/storage_import_worker.py) é o processo filho que roda o [importador de snapshots](../atlas/importer.py). O [importador de MatchStats e recibos Hub](../atlas/match_stats_importer.py) roda no processo principal. [Fluxo incremental](incremental-ingestion.md) |
| Armazenamento | H usa projeções compatíveis com o esquema canônico sobre uma representação física compactada. A aparece na migração de arquivos antigos e nas bancadas históricas. O [registro](../scripts/atlas_cycle9_authority.py) controla admissão de escritores e publicação de gerações. [Storage V2](storage-v2.md) |
| Entrega | A [API](../atlas/server_http.py) compartilha a geração anexada ao [AppState](../atlas/server_state.py) com os módulos locais. O launcher serve [o bundle](../atlas/static/app.js) do checkout, produzido pelo [build do frontend](../tools/build_frontend.mjs). Um cliente externo inicia o Sports MCP por stdio com caminho e escopo explícitos. |

## Configuração e ciclo de vida

1. `run.py` obtém `SingleInstanceLock`, resolve o workspace escolhido ou
   registrado como ativo em `workspaces.json` e abre o banco. A configuração
   resolve `snapshotRoot` por workspace e o launcher normal espelha a raiz
   no `export_path.txt` lido pelo Lua. No diretório de dados do workspace,
   `storage-authority.json` vincula a autoridade do workspace à geração H.
   [Launcher](../run.py#L196) · [paths](../atlas/paths.py) · [autoridade](../scripts/atlas_cycle9_authority.py#L41)
2. O launcher normal abre `HybridImporter` na geração H. A opção de laboratório preserva os ensaios de autoridade históricos.
   O launcher constrói `AppState`, sobe o HTTP em `127.0.0.1` e inicia as
   threads de varredura, mídia e relatórios automáticos no processo principal.
   Em H normal, o filho de snapshots é iniciado quando recebe a primeira
   varredura. A opção `--scan` faz uma rodada e sai. `POST /api/import/scan`
   usa a varredura do runtime já em execução. [Inicialização](../run.py#L260) · [rotas](../atlas/server_http.py#L1066)
3. `POST /api/shutdown` sinaliza o encerramento do servidor. Ao sair do
   loop HTTP, o launcher para watcher, fila automática e mídia, fecha o
   servidor e encerra o worker de snapshots no `finally` externo. A sessão
   Sports MCP é iniciada e encerrada por seu cliente. [Encerramento](../run.py#L334) · [entrada stdio](../scripts/atlas_sports_mcp.py#L481)

## Contratos de integração

| Consumidor | Superfície e regra | Evidência |
| --- | --- | --- |
| Hub e Partida | `GET /api/snapshots/{snapshot_id}/matches[/{fixture_id}]`. Recibo do Hub pode antecipar placar e dados elegíveis à espera do snapshot completo. A observação confirmada do snapshot assume a fonte quando disponível. Confirme origem, escopo e cobertura antes de interpretar lacunas. | [Consultas de partida](../atlas/server_query_matches.py) · [testes de Hub](../tests/test_save_hub_capture.py) · [operação](evidence-index.md#operação-no-workspace) |
| MatchStats | `GET /api/careers/{career_id}/capture-diagnostics?snapshot_id={snapshot_id}` exige um corte explícito. O vínculo elegível depende de fixture, carreira e observação. Um export parcial mantém sua cobertura e origem. | [Diagnóstico](../atlas/capture_diagnostics.py) · [vínculo](../atlas/match_stats_importer.py) · [testes](../tests/test_match_stats_pipeline_linkage.py) · [operação](evidence-index.md#operação-no-workspace) |
| Perfil | `GET /api/snapshots/{snapshot_id}/players/{player_id}?derived=stored` lê derivados persistidos sem gerar. A abertura normal pode solicitar derivados. Preserve estados de ausência, incompatibilidade e dados observados. | [Rota HTTP](../atlas/server_http.py) · [consulta](../atlas/server_query_entities.py) · [registro operacional de consumidores](evidence-index.md#operação-no-workspace) |
| Comissão | `GET /api/careers/{career_id}/commission` usa `snapshot_id` ou o último corte elegível da carreira/temporada e pode publicar cache de métricas. `GET /api/careers/{career_id}/commission/report-cache` consulta o relatório salvo. Geração, fila e backfill têm operações próprias. A publicação obedece à admissão da geração e reconfere a fonte. | [Rotas](../atlas/server_http.py#L154) · [contrato funcional](comissao-tecnica-atlas.md) · [implementação](../atlas/commission.py#L1009) · [teste de publicação](../tests/test_commission_report_publication.py) · [gravação em H](evidence-index.md#operação-no-workspace) |
| Relatórios e métricas | `GET /api/careers/{career_id}/sporting-reports` exige `season_index` e `snapshot_id`. A rota abre a geração anexada com leitor lógico e suporta `format=markdown`. `GET /api/indicators/catalog` oferece definições sem filtros de carreira. Métricas esportivas preservam fonte, cobertura e denominador. | [Rotas](../atlas/server_http.py#L384) · [relatórios mensais](monthly-reports.md) · [catálogo](indicator-catalog.md) · [testes de API](../tests/test_monthly_report_api.py) |
| Sports MCP | Seis ferramentas por stdio, com workspace, carreira, temporada e corte declarados em cada chamada de ferramenta. A sessão confere o rótulo de workspace configurado e valida carreira, temporada e limite de corte no arquivo informado. O operador escolhe o arquivo publicado. A mudança de geração exige reconfiguração explícita. | [Contrato v1](atlas-agentic-intelligence.md#atlas-sports-mcp-v1--14122026) · [implementação](../scripts/atlas_sports_mcp.py#L115) · [testes](../tests/test_atlas_sports_mcp.py) · [sonda em H](evidence-index.md#operação-no-workspace) |
| Análise e inteligência | Dinâmica, finanças, Comissão determinística e análise por provedor são módulos do runtime. Relatórios com modelo usam a configuração vigente e a validação do módulo Comissão. OpenCode, ai-memory e a Comissão agêntica estão planejados para integração. | [AppState](../atlas/server_state.py#L53) · [geração e publicação](../atlas/commission.py#L4172) · [roadmap](roadmap.md#próximas-frentes) |
| Estado e cobertura | `GET /api/status` mostra época e progresso da varredura. `GET /api/careers/{career_id}/coverage-audit?snapshot_id={snapshot_id}` audita o corte explícito. A seleção exibida no frontend pode continuar num corte anterior. | [AppState](../atlas/server_state.py) · [auditoria de cobertura](coverage-audit.md) |

Preserve a identidade da carreira e a origem do dado ao propagar um corte entre telas ou ferramentas. O identificador do snapshot é uma chave persistente, enquanto `import_sequence` expressa a cronologia e pode mudar com inserções retroativas. Os [testes de seleção](../frontend/tests/selection.test.cjs) e de [escopo do Sports MCP](../tests/test_atlas_sports_mcp.py) exercitam essas fronteiras. A abrangência da evidência operacional está no [índice de evidências](evidence-index.md).

## Ingestão de evidências de save

A fronteira de extração usa o adapter FC26, aquisição estável, pacote JSON/JSONL e READY. O importador admitido reconcilia a coorte por fixture e corte, grava as projeções lógicas em H e publica o recibo a partir da testemunha da transação. Snapshots e MatchStats fornecem evidências complementares. [Arquitetura de ingestão](unified-ingestion/architecture.md) · [Matriz de domínios](unified-ingestion/domain-migration-matrix.md)
