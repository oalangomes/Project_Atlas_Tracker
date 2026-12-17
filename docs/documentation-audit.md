# Auditoria documental pós-Storage V2

Revisão de 17/12/2026 sobre `master` em `4d8e437`. O merge da PR #15,
`95a9c97`, já estava no histórico da base. O checkout começou limpo.
Os caminhos existentes foram preservados para manter navegação, geração
do catálogo e referências anteriores.

Este registro descreve a consolidação publicada em `1898747`. A
[auditoria final do PR #19](documentation-review-pr19.md) reconcilia a
documentação local com a implementação e registra as verificações posteriores.

O fechamento do backlog de 17/12 tem parecer próprio e usa esta revisão
como origem documental. [Auditoria de fechamento](backlog-closure-audit.md)

## Inventário documental

| Grupo | Documentos inspecionados e uso |
| --- | --- |
| Entrada, desenvolvimento e CI | [README](../README.md), [integração contínua](continuous-integration.md) e [validação Windows](windows-native-validation-2026-12-03.md). O README é a entrada de instalação. O guia de CI descreve comandos atuais, e o registro Windows tem medidas e versões datadas. Foram comparados os [workflows](../.github/workflows) e a ferramenta de [build](../tools/build_frontend.mjs). |
| Operação vigente e modelo | [Qualificação e operações](atlas-storage-v2-qualification.md), [exportadores](exporter-operations.md), [mapa do banco](database_map.md) e [identidade](player-identity.md). Os capítulos datados dos exportadores permanecem históricos. [Contrato de snapshot](../schemas/FC26_CareerTracker_Snapshot_Contract_v1.2.0.json) e o runtime complementam o contrato em Markdown. |
| Módulos, métricas e relatórios | [Comissão](comissao-tecnica-atlas.md), [cobertura no Hub](technical_commission_hub_coverage.md), [replay da Comissão](replay-comissao-tecnica-cli.md), [cobertura](coverage-audit.md), [reconciliação de xG](saved-xg-reconciliation.md), [comparação](player-comparison.md), [atributos](player-attribute-reports.md), [relatórios mensais](monthly-reports.md), [catálogo](indicator-catalog.md) e [matriz gerada](indicator-catalog-matrix.md). A matriz deriva do [gerador versionado](../scripts/generate_indicator_catalog.py). Mantêm regras funcionais e resultados identificados por recorte. |
| Planejamento e pesquisa | [Backlog](backlog-consolidado.md), [plano de novembro e seus 18 documentos complementares](plano-evolucao-2026-11-10/README.md) e [inteligência agêntica](atlas-agentic-intelligence.md). Os IDs e os acordos do plano antigo documentam origem e escopo. O contrato MCP v1 está vigente. OpenCode, ai-memory e a Comissão agêntica seguem no [roadmap](roadmap.md). |
| Arquitetura e operação históricas | [Estratégia de longo prazo](atlas-long-term-storage-strategy.md), [otimização](atlas-storage-optimization.md), [performance](atlas-read-performance.md), [C3](atlas-cycle3-benchmarks.md), [C4](atlas-cycle4-benchmarks.md), [C5](atlas-cycle5-benchmarks.md), [C6](atlas-cycle6-benchmarks.md), [C7](atlas-cycle7-postmatch.md), [C8](atlas-cycle8-operations.md), [C9](atlas-cycle9-operations.md), [C10](atlas-cycle10-operations.md), [C11](atlas-cycle11-operations.md) e [retirada de bancadas](atlas-storage-retirement.md). São fontes de desenho, alternativas, testes e medições. Use os gates no contexto em que foram executados. |
| Auditorias de produto e utilitário | [UX](auditoria-ux-funcional-2026-11-27.md), [comparação e relatórios](auditoria-comparacao-relatorios-2026-12-01.md), [retenção](auditoria-retencao-artifacts-2026-12-09.md) e [sonda juvenil](../exporter/FC26_YouthTournamentProbe_README.md). Preservam recortes de auditoria. A sonda é utilitário opcional. |
| Código, docstrings e testes | Foram conferidas as fronteiras de [launcher](../run.py), [watcher](../atlas/watcher.py), [worker](../atlas/storage_import_worker.py), [importador](../atlas/importer.py), [admissão](../scripts/atlas_cycle9_authority.py), [H](../scripts/atlas_cycle6_hybrid.py), [sincronização](../scripts/atlas_storage_v2_delta.py), [backup/reversão](../scripts/atlas_storage_v2.py) e [HTTP](../atlas/server_http.py). A [matriz dos consumidores](architecture.md#contratos-de-integração) aponta para os testes e registros correspondentes. |

## Inconsistências encontradas

| Achado | Consolidação |
| --- | --- |
| O estado de bancada em A e o congelamento de H apareciam como orientação atual. | O [roadmap](roadmap.md) e o [guia operacional](atlas-storage-v2-qualification.md) registram a implantação. Os ciclos datados seguem como evidência e apontam para os procedimentos vigentes. |
| Autoridade, sequência lógica e checkpoint transacional estavam espalhados entre qualificação, código e ensaios. | [Referência](storage-v2.md) e [pipeline](incremental-ingestion.md) registram a decisão, as etapas e seus invariantes, preservando o procedimento existente. Os experimentos de publicação com sidecar e diretórios de bancada permanecem no histórico. |
| README e tabela antiga dos exportadores informavam versões anteriores. | O [README](../README.md#lua-scripts) e o [guia dos exportadores](exporter-operations.md#versões-no-checkout-atual) referenciam as constantes atuais. A versão carregada em jogo depende da comprovação da sessão. |
| Caminhos e instruções específicas de carreira apareciam no material histórico e em um exemplo corrente do MCP. | O [exemplo vigente](atlas-agentic-intelligence.md#atlas-sports-mcp-v1--14122026) recebe o escopo por variáveis. Os caminhos de máquina observados em relatórios datados ficam como contexto. Os procedimentos atuais resolvem caminhos pelo perfil e pelo acervo identificado. |
| Perfis, Hub, MatchStats e Comissão tinham descrições válidas em várias frentes, com recortes diferentes. | A [matriz de integração](architecture.md#contratos-de-integração) direciona ao contrato existente, preservando a separação entre cobertura de teste, caso operacional e proposta. |
| Planos de IA misturavam o Sports MCP implementado e a integração agêntica futura. | O [contrato MCP](atlas-agentic-intelligence.md#atlas-sports-mcp-v1--14122026) está identificado como implementado e consultado em H. ACP, memória longitudinal e geração com revisão permanecem experimentos ou frentes planejadas conforme a evidência. |
| H vinculável ao runtime podia sugerir compatibilidade direta com toda ferramenta de A. | O [guia](atlas-storage-v2-qualification.md#autoridade-e-consumidores), os [relatórios](monthly-reports.md#geração-por-linha-de-comando) e o [README](../README.md#importing-a-career-from-the-private-project-atlas-build) delimitam os caminhos de manutenção e exportação. |

### Achados de código sem alteração de implementação

- `watcherActive` deriva de `restartRequired`. O laço do watcher pode
  capturar exceções sem expor a causa no status, e o worker aguarda resposta
  do pipe sem timeout explícito na chamada. Acompanhe o avanço de
  `lastScanAt` e correlacione com o log. Uma espera indefinida foi identificada
  como possibilidade no código, sem reprodução operacional nesta revisão.
  [Status](../atlas/server_state.py) · [laço](../atlas/watcher.py) · [pipe](../atlas/storage_import_worker.py)
- `--scan` devolve sucesso na ausência de resultado `failed`, inclusive se
  houver `pending` ou `retry`. O resultado individual e a confirmação por
  ID/hash determinam se houve importação. [Launcher](../run.py) · [resultados](../atlas/importer.py)

## Auditoria de links, comandos e apresentação

| Verificação | Resultado |
| --- | --- |
| Baseline | 55 documentos, 699 referências internas, 63 destinos internos inválidos. |
| Correções | Quatro âncoras GitHub corrigidas em backlog, catálogo e comparação. As 59 referências privadas em Ciclo 9 (2), Ciclo 10 (7), Ciclo 11 (46) e Retenção (4) mantêm o localizador histórico em texto. [Recuperação confirmada](evidence-index.md#política-de-acervo) |
| Markdown e links | 62 documentos analisados e convertidos para HTML com markdown-it 14.1.0. As 892 referências internas resolvem, com slugs conferidos por github-slugger 2.0.0. A checagem incluiu imagens, referências e 60 blocos cercados. Links externos ficaram fora da conferência de disponibilidade. |
| Mermaid | Os diagramas de [Comissão](atlas-agentic-intelligence.md#fluxo-e-fronteira-da-comissão) e [ingestão](incremental-ingestion.md) passaram no parser Mermaid 11.12.0. |
| Exemplos de comandos | 48 blocos PowerShell aceitos pelo parser. `--help` do launcher, dos 13 subcomandos de Storage V2, do Sports MCP e do migrador legado conferiu opções e argumentos. API, funções Python de reconciliação e recuperação e comandos de CI foram comparados com seu código e workflows. |
| Integridade do acervo | 44 arquivos da PR #15 conferidos contra o manifesto e seus blobs. O pacote original do corte 168 passou no validador em leitura de arquivos, com hash e ID compatíveis com o acervo. Backups grandes foram localizados por metadados e selos registrados. |
| Escopo | `git diff --check` passou e a inspeção encontrou 13 Markdown modificados e 7 novos. A revisão foi documental, sem iniciar o launcher, abrir A/H, fazer operações no banco ou executar comandos de restauração. |

## Alterações entregues

O [índice](README.md) organiza a navegação. O [mapa da arquitetura](architecture.md),
a [referência de Storage V2](storage-v2.md) e o [pipeline](incremental-ingestion.md)
são os pontos de entrada técnicos. O [guia operacional](atlas-storage-v2-qualification.md)
foi ampliado com condições de parada, reversão, restauração e diagnóstico. O
[índice de evidências](evidence-index.md) documenta a retenção e os registros
recuperáveis. O [roadmap](roadmap.md) atualiza os marcos do backlog. Esta
auditoria preserva os achados, a correção de referências e a trilha de validação.
