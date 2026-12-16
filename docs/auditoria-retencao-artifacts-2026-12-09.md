# Revisão de retenção de `artifacts/`

Inventário de 09/12/2026 no commit `d86e8a8`, na branch `feat/atlas-audit-evolution`. A pasta inteira é ignorada pelo Git. O inventário encontrou **138 pastas e 9 arquivos na raiz, com 70.510 arquivos e 77.252.942.692 bytes (77,25 GB)** no total. Os tamanhos são a soma dos comprimentos dos arquivos. O espaço a liberar depende da alocação do volume. A revisão não moveu nem removeu dados.

A busca em arquivos versionados encontrou referências com caminho em 27 documentos. Em scripts, `recalculate_reused_estimates.py` usa `artifacts/player-identity-repair` como saída padrão da reparação. A busca estática não encontrou dependência do runtime do Atlas em caminhos específicos de `artifacts/`. A análise não cobre scripts locais externos, handles de outros processos ou referências montadas dinamicamente. A lista de referências literais inclui exemplos de saídas futuras, padrões de nomes e caminhos de evidência histórica.

## Espaço e prioridade

| Origem | Tamanho do grupo | SQLite, WAL e SHM | Destino proposto |
| --- | ---: | ---: | --- |
| `perf01-2026-12-03` | 22,27 GB | 22,26 GB | Preservar a base de referência e o manifesto enquanto sustentarem novas medições e verificações documentadas. |
| `perf02-2026-12-03` | 22,27 GB | 22,27 GB | Preservar manifesto, medição e receita. Liberar a cópia de trabalho depois de verificar a reprodução a partir da PERF-01 e encerrar sessões que apontem para ela. |
| `atlas-cycle2-2026-12-08` | 12,55 GB | 12,55 GB | Conservar manifesto, resultados e matrizes das variantes. Os sidecars em escala foram usados no Ciclo 3. Conferir insumos, parâmetros e resultados ainda dependentes deles antes de liberar. |
| `atlas-cycle4-2026-12-09` | 2,45 GB | 2,45 GB | Preservar resultados, digest de origem e registros da falha. Avaliar a liberação dos bancos de ensaio, incluindo a cópia do navegador de 1,00 GB. |
| `atlas-cycle5-2026-12-09` | 8,71 GB | 8,67 GB | Usar o `artifact-inventory.json` do ciclo. Preservar resultados e controles. Liberar gerações seladas, bancos de Perfil e de escrita conforme a reprodução e a investigação dos ensaios interrompidos. |

Essas cinco pastas somam **68,25 GB**. SQLite, WAL e SHM respondem por **75,27 GB (97,4%)** no conjunto total. A primeira leva a avaliar é **33,39 GB** de bancos e auxiliares em PERF-02 e nos Ciclos 4 e 5. Incluindo os sidecars do Ciclo 2, o teto sobe para **45,93 GB**, mantendo a PERF-01. São candidatos condicionados. A revisão não reexecutou as bancadas nem checou todos os bancos experimentais individualmente. [Referência de leitura](atlas-read-performance.md), [Ciclo 3](atlas-cycle3-benchmarks.md), [Ciclo 4](atlas-cycle4-benchmarks.md), [Ciclo 5](atlas-cycle5-benchmarks.md).

Os dois manifestos PERF registram 126 cortes. O manifesto PERF-02 aponta para a cópia PERF-01 como origem. A origem original da PERF-01 ainda existe, mas o tamanho mudou desde o corte da bancada. O arquivo `atlas-consistent.sqlite3` do backup independente em `D:` existe e tem os 22.259.601.408 bytes registrados. O registro do ensaio documenta a igualdade com a origem. Esta revisão conferiu presença e tamanho do backup. A releitura do SHA-256 e a verificação do conjunto de insumos ficam para qualquer decisão de remover a referência ou testar uma restauração. Tratar cada banco, WAL e SHM como um conjunto até confirmar que o ensaio terminou. [Registro da recuperação](atlas-cycle3-benchmarks.md#ops-02--restauração-em-destino-separado).

## O que guardar

- **Recuperações e provas privadas da carreira.** Guardar `plymouth-luton-2026-04-12-recovery.partial.json` (fixture 423357, snapshot 123, export 61), os recibos e extrações de `argila-last-match-*` (o recibo verificado inclui a fixture 474175, snapshot 130, export 72), e os recortes de save, relatórios de verificação e vínculos de `postmatch-monitor-2026-12-08` e `capture-*`. Preservar os arquivos de desfazimento em `player-identity-repair`, em especial o `*-before.json` da troca de estimativas. Os recibos registram a gravação em banco. Os arquivos separados preservam o material de origem ou de reversão. [Operação do exportador](exporter-operations.md), [reparação de identidade](player-identity.md).
- **Evidência de validações reais.** Guardar resultados finais, manifestos e saídas necessárias para explicar falhas ou contestar resultados de desempenho, capacidade, proveniência, inferência ou segurança. Nos ciclos recentes, conservar resultados brutos, manifestos e saídas de teste conforme a política já registrada no Ciclo 5. Em grupos antigos, reter a menor evidência que sustenta a conclusão. Um resumo útil registra commit, comando, origem/corte, hash quando disponível, unidade, tamanho da amostra, conclusão e limite. [Ciclo 5](atlas-cycle5-benchmarks.md), [estratégia de armazenamento](atlas-long-term-storage-strategy.md).
- **Entregáveis da carreira.** Guardar os relatórios de `season-transition-2026-12-07`, PlayStyles e atributos quando representam um corte ou uma entrega usada para decidir. Manter junto a identificação do save ou snapshot e os limites dos campos. Documentar o método e, se houver demanda de consulta recorrente, manter apenas a edição escolhida no acervo de relatórios. [Atributos e PlayStyles](player-attribute-reports.md), [relatórios mensais](monthly-reports.md).

O backup em `D:` fica sob a política de recuperação. Saves, dumps SQLite, exportações detalhadas, configurações, prompts, rastros de inferência e inventários de credenciais devem permanecer privados. Um arquivo em `artifacts/` fica de fora do Git mesmo quando citado por uma página versionada.

## O que tornar persistente

| Origem | Extrair | Destino existente |
| --- | --- | --- |
| `historical-match-enrichment-2026-12-08/resultado.md`, `capture-regression-2026-12-08/diagnostico.md` e recibos de recuperação | Janela de validade do MXIF, método de vinculação e inspeção sem escrita, cobertura por partida e regra para uma nova tentativa. Sheffield United, Reading e Sparta continuaram sem a fonte histórica elegível. Cultural e Luton permaneceram parciais. A conferência registrou 4.216 comparações de passes/passes completos sem divergência dentro desse recorte. | [Operação do exportador](exporter-operations.md) e, para critérios de origem e cobertura, [contrato de evidências](plano-evolucao-2026-11-10/p03-contrato-evidencias.md). |
| `perf01-2026-12-03/measure_read_api.py`, `perf02-2026-12-03/measure_pending_api.py`, `ux03-profile-2026-12-03/benchmark_search.py` e sondas semelhantes | Comandos, origem dos dados, cenário frio/aquecido e método de comparação. Promover para `scripts/` somente a sonda recorrente que preenche lacuna das ferramentas existentes, após retirar caminhos privados e revisar sua execução em cópia. | [Desempenho de leitura](atlas-read-performance.md), [preparação de cópias](../scripts/performance_workspace.py) e scripts de bancada já versionados. |
| `atlas-audit-2026-12-08` e `atlas-cycle2-*` a `atlas-cycle5-*` | Registrar, onde faltar, qual arquivo prova cada limite ou decisão e quais entradas permitem repetir o teste. Preservar em privado os arquivos citados que contêm dados da carreira ou de inferência. | [Estratégia de armazenamento](atlas-long-term-storage-strategy.md), [Ciclo 3](atlas-cycle3-benchmarks.md), [Ciclo 4](atlas-cycle4-benchmarks.md), [Ciclo 5](atlas-cycle5-benchmarks.md) e [pesquisa de IA](atlas-agentic-intelligence.md). |
| `season-transition-2026-12-07`, `playstyles` e `attribute-report` | Regra de corte na virada de época e seleção de fonte. Se o relatório for referência da carreira, preservar sua edição final com temporada, corte e cobertura. | [Relatórios mensais](monthly-reports.md), [atributos](player-attribute-reports.md) e acervo `docs/reports/`. |
| `windows-native-2026-12-03`, `windows-tools-2026-12-03` e `ci-ops01` | Já há documentação para versões, procedimentos e limites. A receita de verificação que roda a partir de `artifacts/` merece promoção se continuar sendo usada. A sonda `browser-smoke.cjs` é chamada pelo guia Windows. | [Validação nativa Windows](windows-native-validation-2026-12-03.md), [CI](continuous-integration.md) e testes existentes de frontend. |

Nestes destinos, a migração deve atualizar a seção existente e trocar referências só depois de conferir que o resumo preserva origem, escopo e limitações. O inventário atual registra as propostas.

## O que eliminar após autorização

1. **Limpeza direta.** A pasta vazia `scouting_2026_27/` dentro de `artifacts/`, caches Python e de teste em cópias encerradas e os oito logs soltos da raiz depois de confrontar as referências documentais. A pasta `scouting-2026-27/` da raiz do projeto é outra entrada. Ela contém scripts locais e está fora do escopo. `commission_ollama/comissao_tecnica.png` é uma captura avulsa. Conservar apenas se ainda servir como registro visual.
2. **Cópias de preparação de commits.** Priorizar `candidate-tree`, `reference-tree` e `baseline-tree` com alterações já cobertas pelo Git. Esses nomes aparecem em 80 grupos e somam 57.173 arquivos, 1,03 GB. Em quatro amostras, os 18 arquivos declarados como alterados corresponderam aos respectivos commits ancestrais de HEAD, normalizando CRLF. São `capture-fix-commit` (`2e5e136`, 9), `backlog-next-steps` (`776bebf`, 1), `dad07-registration-docs` (`060d1eb`, 2) e `perf04-generation-races` (`329980f`, 6). Antes de descartar cada árvore, conferir arquivos fora desse manifesto, patches de trabalho paralelo, arquivos ignorados e insumos de teste que só existam ali.
3. **Duplicatas comprovadas.** Quatro respostas de API têm bytes idênticos em `capture-regression-2026-12-08` e `historical-match-enrichment-2026-12-08`. São elas `api-130-474171.json`, `api-130-474175.json`, `api-131-468148.json` e `api-131-478789.json`. Manter uma cópia privada e ajustar a referência que depender da outra. `api-131-468168.json` difere e deve manter as duas versões até a explicação da diferença.
4. **Saídas reconstruíveis.** Liberar perfis isolados de navegador, instaladores que já têm origem/hash no guia, builds intermediários, logs repetidos e os bancos de bancada aprovados. Reaproveitar o manifesto e a receita verificada. Para reter um subconjunto, conferir presença e hash dos arquivos no destino antes de remover as cópias locais. Para SQLite, conferir a origem/recorte e a reprodução em cópia isolada. Os arquivos de diagnóstico de falha e de reversão seguem o tratamento de evidência privada.

## Inventário por entrada

As recomendações indicam o tratamento principal de cada entrada. Pastas mistas podem conter material a preservar e material descartável. A coluna de referências indica menções em documentos versionados e ajuda a encontrar o contexto. A ausência de menção é apenas o resultado da busca por caminhos literais.

- **Preservar** — origem, recuperação, baseline ou evidência operacional que deve continuar acessível.
- **Consolidar** — extrair a regra, o resultado ou o procedimento para o destino apropriado e conservar o comprovante privado.
- **Revisar bancada** — separar os comprovantes dos bancos, perfis, instaladores e outras cópias de ensaio.
- **Conferir commit** — verificar árvore, patch e manifesto antes de retirar cópias intermediárias.
- **Resumir evidência** — confrontar saídas finais com a documentação e conservar a amostra necessária para seus limites.
- **Remover com autorização** — vazio ou saída simples após as verificações indicadas acima.

| Entrada em `artifacts/` | Arquivos | Bytes | Proposta | Docs com menção |
| --- | ---: | ---: | --- | ---: |
| `argila-last-match-fallback-2026-12-07/` | 73 | 12.715.461 | Preservar | 0 |
| `argila-last-match-followup-2026-12-07/` | 75 | 12.767.633 | Preservar | 0 |
| `arm01-2026-12-04/` | 730 | 13.189.657 | Resumir evidência | 1 |
| `arm01-flows-2026-12-04/` | 736 | 13.306.592 | Resumir evidência | 1 |
| `atlas-audit-2026-12-08/` | 5 | 41.403 | Consolidar | 3 |
| `atlas-cycle2-2026-12-08/` | 48 | 12.547.963.362 | Revisar bancada | 6 |
| `atlas-cycle3-2026-12-09/` | 30 | 578.268 | Preservar | 1 |
| `atlas-cycle4-2026-12-09/` | 54 | 2.453.490.057 | Revisar bancada | 1 |
| `atlas-cycle5-2026-12-09/` | 254 | 8.709.315.496 | Revisar bancada | 1 |
| `attribute-report/` | 7 | 1.136.046 | Consolidar | 1 |
| `backlog-next-steps-2026-12-07/` | 608 | 10.362.684 | Conferir commit | 0 |
| `capture-fix-2026-12-08/` | 986 | 46.990.256 | Preservar | 1 |
| `capture-fix-commit-2026-12-08/` | 15 | 650.438 | Conferir commit | 0 |
| `capture-regression-2026-12-08/` | 12 | 2.646.105 | Consolidar | 1 |
| `chronology-dates-2026-12-04/` | 713 | 14.918.957 | Resumir evidência | 1 |
| `chronology-text-2026-12-04/` | 713 | 15.025.741 | Resumir evidência | 1 |
| `ci-ops01/` | 165 | 24.899.038 | Revisar bancada | 1 |
| `commission_ollama/` | 1 | 385.534 | Remover com autorização | 0 |
| `comparison-coherence/` | 17 | 4.969.001 | Resumir evidência | 1 |
| `dad-final/` | 12 | 12.295.757 | Resumir evidência | 2 |
| `dad01-leader-consumers-2026-12-07/` | 702 | 12.949.160 | Resumir evidência | 1 |
| `dad02/` | 7 | 47.228 | Preservar | 1 |
| `dad03/` | 5 | 136.451 | Resumir evidência | 1 |
| `dad04/` | 3 | 20.431 | Resumir evidência | 1 |
| `dad05/` | 506 | 21.650.371 | Revisar bancada | 1 |
| `dad06/` | 632 | 31.924.950 | Conferir commit | 1 |
| `dad07-registration-2026-12-07/` | 1.469 | 25.905.406 | Resumir evidência | 1 |
| `dad07-registration-docs-2026-12-07/` | 605 | 10.355.264 | Conferir commit | 0 |
| `ext03-2026-12-04/` | 732 | 13.731.220 | Preservar | 1 |
| `ext04-2026-12-04/` | 732 | 13.541.317 | Resumir evidência | 1 |
| `ext05-contract-inventory-2026-12-07/` | 599 | 10.123.626 | Consolidar | 1 |
| `fut01-2026-12-03/` | 4 | 155.876 | Resumir evidência | 1 |
| `fut02-2026-12-03/` | 7 | 4.875.160 | Resumir evidência | 1 |
| `fut02-defense-2026-12-03/` | 17 | 1.760.038 | Resumir evidência | 1 |
| `fut02-profile-2026-12-03/` | 4 | 1.985.898 | Resumir evidência | 1 |
| `fut03-2026-12-03/` | 14 | 624.821 | Resumir evidência | 1 |
| `fut03-club-conflict-2026-12-07/` | 1.467 | 26.210.042 | Resumir evidência | 1 |
| `fut03-club-conflict-docs-2026-12-07/` | 601 | 10.328.091 | Conferir commit | 0 |
| `fut03-profile-2026-12-03/` | 9 | 475.232 | Resumir evidência | 1 |
| `fut04-grouping-2026-12-04/` | 779 | 39.692.255 | Resumir evidência | 1 |
| `fut04-pending-teams-2026-12-04/` | 700 | 38.487.171 | Resumir evidência | 2 |
| `fut04-population-2026-12-04/` | 700 | 26.856.970 | Resumir evidência | 1 |
| `fut04-records-2026-12-03/` | 13 | 1.135.199 | Resumir evidência | 1 |
| `fut04-standings-2026-12-04/` | 785 | 39.436.294 | Resumir evidência | 1 |
| `fut04-transfer-leaders-2026-12-07/` | 715 | 39.190.606 | Resumir evidência | 1 |
| `historical-match-enrichment-2026-12-08/` | 11 | 2.735.707 | Consolidar | 0 |
| `hub-automation-commit-y5o5y3x_/` | 707 | 16.864.371 | Conferir commit | 0 |
| `ia01-2026-12-03/` | 3 | 2.124 | Resumir evidência | 1 |
| `ia02-2026-12-03/` | 14 | 651.030 | Resumir evidência | 1 |
| `ia02-refresh-2026-12-04/` | 585 | 9.805.241 | Resumir evidência | 1 |
| `indicator-catalog/` | 5 | 3.709 | Resumir evidência | 0 |
| `ops02-2026-12-03/` | 3 | 12.562 | Revisar bancada | 1 |
| `ops02-config-writer-2026-12-07/` | 704 | 12.902.069 | Resumir evidência | 1 |
| `ops02-metric-cache-2026-12-07/` | 1.486 | 30.585.803 | Resumir evidência | 1 |
| `ops02-metric-cache-docs-2026-12-07/` | 599 | 10.266.830 | Conferir commit | 0 |
| `ops02-other-writers-2026-12-07/` | 1.470 | 26.123.259 | Resumir evidência | 1 |
| `ops02-other-writers-docs-2026-12-07/` | 601 | 10.314.942 | Conferir commit | 0 |
| `ops02-package-identity-2026-12-04/` | 761 | 150.505.434 | Preservar | 1 |
| `ops02-replay-enqueue-2026-12-07/` | 705 | 12.967.997 | Resumir evidência | 1 |
| `ops02-replay-parent-reset-2026-12-07/` | 700 | 12.967.256 | Resumir evidência | 1 |
| `ops02-report-publication-2026-12-07/` | 715 | 12.956.518 | Resumir evidência | 1 |
| `ops02-report-publication-code-2026-12-07/` | 9 | 637.574 | Resumir evidência | 0 |
| `ops02-report-publication-docs-2026-12-07/` | 598 | 10.212.096 | Conferir commit | 0 |
| `ops02-report-publication-final-2026-12-07/` | 703 | 13.047.197 | Resumir evidência | 1 |
| `ops02-shared-packages-2026-12-07/` | 749 | 265.801.411 | Preservar | 1 |
| `ops03-install-2026-12-04/` | 11 | 109.253 | Resumir evidência | 1 |
| `ops03-runtime-2026-12-04/` | 14 | 222.564 | Preservar | 1 |
| `perf01-2026-12-03/` | 108 | 22.270.085.558 | Preservar | 5 |
| `perf02-2026-12-03/` | 49 | 22.272.286.483 | Revisar bancada | 2 |
| `perf03-aggregate-2026-12-03/` | 19 | 6.192.004 | Resumir evidência | 1 |
| `perf03-analysis-2026-12-03/` | 27 | 5.832.587 | Resumir evidência | 1 |
| `perf03-assignment-json-2026-12-07/` | 624 | 22.494.446 | Resumir evidência | 1 |
| `perf03-calendar-index-2026-12-04/` | 708 | 418.591.718 | Revisar bancada | 1 |
| `perf03-covering-transfers-2026-12-04/` | 709 | 239.227.818 | Revisar bancada | 1 |
| `perf03-current-profile-2026-12-07/` | 13 | 1.922.640 | Resumir evidência | 1 |
| `perf03-denominator-counts-2026-12-07/` | 7 | 24.068 | Resumir evidência | 1 |
| `perf03-global-residual-2026-12-04/` | 707 | 24.886.235 | Resumir evidência | 1 |
| `perf03-index-pairing-2026-12-04/` | 589 | 9.783.078 | Resumir evidência | 1 |
| `perf03-indexed-arrays-2026-12-07/` | 723 | 23.553.986 | Resumir evidência | 1 |
| `perf03-legacy-grouped-json-2026-12-07/` | 2 | 4.740 | Resumir evidência | 0 |
| `perf03-loan-stream-2026-12-04/` | 706 | 24.896.239 | Resumir evidência | 1 |
| `perf03-operational-index-2026-12-07/` | 641 | 27.385.433 | Resumir evidência | 1 |
| `perf03-readers-2026-12-04/` | 792 | 24.346.289 | Resumir evidência | 1 |
| `perf03-remaining-2026-12-04/` | 1.337 | 34.681.671 | Resumir evidência | 1 |
| `perf03-residual-2026-12-03/` | 27 | 3.856.913 | Resumir evidência | 1 |
| `perf03-residual-profile-2026-12-04/` | 715 | 25.174.199 | Resumir evidência | 1 |
| `perf03-shared-calendar-2026-12-07/` | 1.457 | 36.518.100 | Resumir evidência | 1 |
| `perf03-shared-calendar-docs-2026-12-07/` | 599 | 10.285.142 | Conferir commit | 0 |
| `perf03-transfer-allocations-2026-12-04/` | 587 | 9.823.622 | Resumir evidência | 1 |
| `perf03-transfer-index-2026-12-03/` | 12 | 272.424 | Resumir evidência | 1 |
| `perf03-visibility-2026-12-04/` | 4 | 18.830 | Resumir evidência | 1 |
| `perf04-2026-12-04/` | 736 | 13.304.660 | Resumir evidência | 1 |
| `perf04-alias-2026-12-04/` | 743 | 13.408.514 | Resumir evidência | 1 |
| `perf04-competition-2026-12-04/` | 765 | 40.185.575 | Resumir evidência | 1 |
| `perf04-derived-2026-12-04/` | 768 | 13.836.449 | Resumir evidência | 1 |
| `perf04-fixtures-2026-12-04/` | 753 | 13.475.555 | Resumir evidência | 1 |
| `perf04-generation-races-2026-12-04/` | 792 | 1.602.929.247 | Revisar bancada | 1 |
| `perf04-ingestion-2026-12-04/` | 754 | 13.534.708 | Resumir evidência | 1 |
| `perf04-input-order-2026-12-04/` | 698 | 1.133.114.538 | Revisar bancada | 1 |
| `perf04-inputs-2026-12-04/` | 788 | 14.387.012 | Resumir evidência | 1 |
| `perf04-league-name-order-2026-12-04/` | 718 | 1.133.959.961 | Revisar bancada | 1 |
| `perf04-metadata-2026-12-04/` | 761 | 15.686.096 | Resumir evidência | 1 |
| `perf04-order-2026-12-04/` | 739 | 13.333.988 | Resumir evidência | 1 |
| `perf04-rank-policy-2026-12-04/` | 695 | 13.939.547 | Revisar bancada | 1 |
| `perf04-receipts-2026-12-04/` | 807 | 693.421.095 | Revisar bancada | 1 |
| `perf04-receipts-cli-2026-12-04/` | 794 | 14.290.624 | Resumir evidência | 1 |
| `perf04-recovery-execution-2026-12-04/` | 693 | 1.154.298.128 | Revisar bancada | 1 |
| `perf04-recovery-plan-2026-12-04/` | 688 | 12.713.861 | Resumir evidência | 1 |
| `perf04-recovery-shared-2026-12-04/` | 677 | 12.425.980 | Resumir evidência | 0 |
| `perf04-represented-team-2026-12-04/` | 722 | 454.060.266 | Revisar bancada | 1 |
| `perf04-visibility-2026-12-04/` | 741 | 13.372.676 | Resumir evidência | 1 |
| `perf05-residual-2026-12-03/` | 21 | 999.145 | Resumir evidência | 1 |
| `player-comparison-publication/` | 475 | 7.780.988 | Conferir commit | 0 |
| `player-comparison-validation/` | 6 | 14.697 | Revisar bancada | 1 |
| `player-identity-repair/` | 6 | 2.113.525 | Preservar | 1 |
| `playstyles/` | 1.023 | 41.989.644 | Consolidar | 1 |
| `postmatch-monitor-2026-12-08/` | 20 | 31.408.427 | Preservar | 1 |
| `scouting_2026_27/` | 0 | 0 | Remover com autorização | 0 |
| `season-transition-2026-12-07/` | 47 | 11.101.862 | Consolidar | 0 |
| `seg01-native-http-2026-12-07/` | 705 | 12.898.398 | Preservar | 1 |
| `selective-identity-commits/` | 3.798 | 69.695.150 | Conferir commit | 0 |
| `ux-imports-2026-12-04/` | 558 | 9.538.260 | Resumir evidência | 1 |
| `ux01-chronology-filter-2026-12-04/` | 618 | 12.472.685 | Resumir evidência | 1 |
| `ux02-chronology-2026-12-04/` | 615 | 12.240.416 | Resumir evidência | 1 |
| `ux02-commission-partial-2026-12-07/` | 1.513 | 31.481.305 | Resumir evidência | 1 |
| `ux02-commission-partial-docs-2026-12-07/` | 600 | 10.301.383 | Conferir commit | 0 |
| `ux02-fees-2026-12-03/` | 6 | 1.387.277 | Resumir evidência | 1 |
| `ux02-fixture-scores-2026-12-04/` | 599 | 38.172.642 | Resumir evidência | 1 |
| `ux02-leader-eligibility-2026-12-07/` | 725 | 39.300.904 | Resumir evidência | 1 |
| `ux02-provider-2026-12-03/` | 11 | 602.090 | Resumir evidência | 1 |
| `ux02-saved-cards-2026-12-07/` | 622 | 10.894.814 | Resumir evidência | 2 |
| `ux02-saved-cards-docs-2026-12-07/` | 598 | 10.246.382 | Conferir commit | 0 |
| `ux02-world-provenance-2026-12-07/` | 721 | 39.389.772 | Resumir evidência | 1 |
| `ux03-club-names-2026-12-03/` | 553 | 9.638.256 | Resumir evidência | 1 |
| `ux03-profile-2026-12-03/` | 1.296 | 23.562.587 | Consolidar | 2 |
| `ux03-season-review-2026-12-04/` | 1.088 | 19.447.018 | Resumir evidência | 1 |
| `windows-native-2026-12-03/` | 52 | 3.768.864 | Revisar bancada | 1 |
| `windows-tools-2026-12-03/` | 17 | 51.574.366 | Revisar bancada | 1 |
| `chronology-event-text-tests.log` | 1 | 27.590 | Remover com autorização | 0 |
| `plymouth-luton-2026-04-12-recovery.partial.json` | 1 | 48.906 | Preservar | 0 |
| `recovery-execution-targeted-final.log` | 1 | 103 | Remover com autorização | 0 |
| `recovery-execution-targeted.log` | 1 | 102 | Remover com autorização | 0 |
| `ux02-fees-tests.log` | 1 | 14.137 | Remover com autorização | 1 |
| `ux02-frontend-tests.txt` | 1 | 11.530 | Remover com autorização | 0 |
| `ux02-provider-tests.log` | 1 | 14.898 | Remover com autorização | 0 |
| `ux03-club-names-frontend.log` | 1 | 19.636 | Remover com autorização | 1 |
| `ux03-season-review-frontend.log` | 1 | 20.720 | Remover com autorização | 1 |
