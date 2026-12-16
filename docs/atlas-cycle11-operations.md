# Atlas · Ciclo 11 · Integridade operacional e encerramento da pesquisa

10/12/2026, horário de São Paulo. O HEAD local, a referência `origin/feat/atlas-audit-evolution` e a ponta consultada via `git ls-remote` coincidiram em `5e743cbbfd966b87f2484a2ef3ba0dad173d5ad3`. O HEAD inicial e final é o mesmo. A auditoria de retenção de 09/12 e `scouting-2026-27/` já estavam na árvore local. A consolidação deste ciclo está no relatório e no backlog, pendente de autorização para commit.
[Ciclo 10](atlas-cycle10-operations.md) · [Backlog](backlog-consolidado.md#ciclo-11--encerramento-da-pesquisa).

**Decisão proposta.** Congelar a candidata Storage v2 para uso em bancada e retomar a evolução esportiva sobre A. A recuperação seletiva do ARGILA segue como P0 operacional. Adoção de H depende de recuperação integral, proteção de consumidores históricos, homologação de autoridade em operação e gates de desempenho.

## P0 · Estado de ARGILA e proteção imediata

O listener local em 8765 era o PID 21312. O estado do launcher e o log registram início às 16:51 de 10/12. A correção `a34916a` está no checkout, com arquivos alterados após 23:13 e commit às 23:44. A API identifica o produto como 1.2.7 e o workspace como ARGILA (`ws_f5151a33099c`). Esse número de versão não identifica o commit. O processo antecede os arquivos corrigidos e o SQLite observado não contém `derived_historical_pending`. A correção existe em disco e sua ativação no processo em execução não está comprovada.

O verificador de 42 nós retornou `missing` para mundo e dinâmica em 128, `incompatible` para o comprovante de mundo em 129, e `stale` por entradas divergentes em 140 e 141. As outras 17 provas de mundo no escopo verificaram. As 20 dinâmicas com comprovante ficaram em `dependencies_unverified`. A ordem de dependência é 139 → 143 → 140 → 141 → 142. A leitura passiva mostrou a discrepância operacional. Em 140 e 141, o Perfil retornou HTTP 200 e `storedDerivatives.state=ready`, com GER dinâmico 71, GER do FC26 70 e estimativa de mercado. Em 140, a Comparação forneceu duas estimativas. A listagem do Elenco sem finanças e as opções da Comparação retornaram 200. O status registrou 83 exports MatchStats, 79 vinculados, quatro pendentes e 81 capturas pareadas. São contagens de disponibilidade, com a qualidade de cada amostra regida por sua origem.
[Prévia integral](../artifacts/atlas-cycle11-2026-12-10/argila-recovery-preview.json) · [Inspeção HTTP](../artifacts/atlas-cycle11-2026-12-10/argila-http-readonly.json) · [Verificador](../atlas/derived_receipt_verification.py).

| Jornada | O que continua utilizável | Ressalva durante a pendência |
| --- | --- | --- |
| Perfil e evolução individual | Identidade, histórico de clubes, GER, potencial e atributos do FC26, histórico de crescimento capturado, dados de partidas e acumulados com fonte identificada. | A resposta armazenada confirmou falsa prontidão. GER e potencial do modelo, estatística simulada ou combinada e histórico que reutilize estimativas precisam de ressalva no corte correspondente. A aba de evolução pode continuar usando os pontos observados. |
| Scouting e tabelas simuladas | Buscas e filtros baseados exclusivamente em observações estáticas, quando disponíveis por uma superfície passiva. | O comparativo de Scouting do Storage v2 mede o serviço `scouting_board`. Ele consome a dinâmica, inclusive para filtros por origem e ordenação por delta. Mundo simulado e ranking por dinâmica ficam sob ressalva. O ensaio de bancada não prova a apresentação em uma sessão do ARGILA. |
| Comparação | Estatísticas, amostra, minutos, fontes MatchStats, histórico e atributos observados. | `comparison_many` enriquece a Comparação com estimativas da dinâmica gravada. O risco de reuso foi observado para dois jogadores no corte 140. |
| Financeiro, elenco e relatório de atributos | Salário gravado, contratos, valores observados do FC26 e lançamentos efetivos. | Estimativa de mercado, remuneração estimada e projeções que a alimentam herdam a confiança do modelo. O relatório de atributos usa `comparison_many` para valor. Elenco com finanças e Clube têm caminhos que pedem o modelo. |
| Comissão e relatórios de partidas | A consulta de fatos usa fixtures, MatchStats, histórico observado e cobertura. Relatórios assentados exclusivamente nesses fatos seguem elegíveis conforme seu próprio contrato de revisão. | Ressalvar apenas conclusões cujo dado de entrada venha de dinâmica, mundo simulado ou estimativas. A leitura de código não mostrou dependência direta do preparo nativo da Comissão nas tabelas de mundo/dinâmica. O conteúdo de cada relatório salvo não foi reavaliado. |
| Histórico mensal e da temporada | Agregados de MatchStats, save e deltas oficiais com cobertura e corte explícitos. | Se o relatório incorporar o enriquecimento de atributos/valor ou fontes simuladas, ressalvar esses campos. Manter o restante e as lacunas de cobertura originais. |

Fontes de implementação por jornada. [Perfil, evolução e Clube](../atlas/server_query_entities.py) · [Scouting](../atlas/player_dynamics.py) · [Comparação](../atlas/player_comparison.py) · [Financeiro](../atlas/player_finance.py) · [Atributos](../atlas/player_attribute_reports.py) · [Comissão](../atlas/commission.py) · [Relatórios temporais](../atlas/report_player_statistics.py).

Enquanto a recuperação estiver pendente, orientar o uso de consultas de origem observada, como Elenco com `view=roster`, partidas, MatchStats e acumulados, mantendo a carreira e o corte. O Perfil com `derived=stored` é passivo, mas seu `ready` nos cortes legados mede presença e compatibilidade de modelo, sem verificar as assinaturas. Usar a prévia como referência para o status desses cortes. O cliente do Perfil usa o GET padrão, que chama o gerador. Essa rota e as consultas de Clube, mundo simulado e Scouting que pedem geração ficaram fora das sondagens operacionais. [Rotas de leitura](../atlas/server_http.py) · [Cliente do Perfil](../frontend/src/views_people.ts) · [Leitura armazenada](../atlas/player_dynamics.py).

Em A/H no código em disco, a marca criada em novas importações históricas protege a leitura e o gerador. O verificador passivo conserva os estados `stale`, `dependencies_unverified`, `incompatible` e `missing`. Para cortes marcados, o Perfil armazenado conserva fatos e sinaliza `recovery_pending`. A operação que exige aquele modelo responde 409. Reiniciar carregaria a guarda para eventos novos, mas uma tabela recém-criada não recupera a marca histórica do erro legado. A abertura plena dos derivados do escopo requer primeiro recuperação verificada. Se for necessário disponibilizar as jornadas afetadas antes disso, ainda há trabalho de engenharia para fazer os consumidores históricos falharem de modo seguro por corte, sem geração em GET e com os fatos observados disponíveis. [Marca e guarda](../atlas/derived_receipts.py) · [Verificação](../atlas/derived_receipt_verification.py).

## P0 · Prévia seletiva, capacidade e procedimento

A origem manteve tamanho, mtime, WAL sem conteúdo, configurações e último import antes e depois da consulta. O SQLite convencional `mode=ro` falhou neste processo Windows. A prévia usou `mode=ro&immutable=1` e `query_only`, com verificação do checkpoint e do status HTTP nas duas pontas. A contagem continua em **147 cortes**, maior ID e último corte temporal **148**, carreira SQLite 1, último import 10/12 às 14:48:30 BRT, 40 comprovantes e **26.003.132.416 bytes**. A prévia percorre de 05/07 a 08/10/2026 na carreira e reproduziu o escopo de 148.

| Escopo | Prévia atual |
| --- | --- |
| Mundo | 128, 129, 140 e 141 |
| Dinâmica em ordem temporal | 128–139, 143, 140–142, 144–148 |
| Linhas armazenadas a preservar antes da substituição | 2.412 de simulação de ligas, 60.575 de estatísticas simuladas, 4 marcadores de mundo e 450.891 estados dinâmicos. Total de 513.882 linhas. |
| Comprovantes a arquivar | 3 de mundo e 20 de dinâmica |
| Dependentes armazenados fora do plano | Zero |
| SHA-256 da prévia | `319a0f6cccd4f15e6419c0517e005424e0ce53ab480c0e720f406310de1592aa` |
| Arquivo de reversão proposto para a bancada | `F:/Atlas-ARGILA-Cycle11-Undo/argila-through-148-undo.sqlite3`. Novo caminho reservado no plano, arquivo ainda inexistente. |

A reserva existente usa o tamanho lógico do banco e margem de 10%. Sem cópia inicial, exige **80.609.710.489 bytes** em volume único ou **54.606.578.073 bytes** para o banco e **28.603.445.657 bytes** para a reversão em volumes separados. Para bancada, a cópia inicial soma **26.003.132.416 bytes** ao volume de trabalho. Isso leva o volume de trabalho a **80.609.710.489 bytes** com reversão separada ou **106.612.842.905 bytes** em volume único. O espaço efetivo do arquivo de reversão será medido no ensaio. A reserva não é previsão do tamanho do arquivo.

| Volume | Disco físico Windows | Livre na prévia (bytes) | Déficit para OPS-02 integral (bytes) |
| --- | ---: | ---: | ---: |
| A | 3 | 60.733.943.808 | 45.878.899.097 |
| C | 1 | 42.427.105.280 | 64.185.737.625 |
| D | 0 | 82.997.047.296 | 23.615.795.609 |
| F | 2 | 65.476.612.096 | 41.136.230.809 |

O mapeamento físico veio dos extents de volume do Windows. D: conserva o backup independente anterior de **22.259.601.408 bytes** e A: conserva a restauração desse recorte. D: é o único volume que satisfaz nominalmente o orçamento da cópia de trabalho seletiva, com **2.387.336.807 bytes** acima do mínimo e reversão em F:. O uso de D: para bancada requer caminho distinto do backup retido e decisão explícita do operador. Na aplicação em ARGILA, C: tem déficit de **12.179.472.793 bytes** mesmo com reversão em outro disco. O lote de limpeza abaixo é insuficiente para fechar esse déficit. Revalidar os valores no momento autorizado.
[Checkpoint e reservas](../artifacts/atlas-cycle11-2026-12-10/argila-checkpoint-capacity.json) · [Prévia para comparação, Ciclo 10](../artifacts/atlas-cycle10-2026-12-10/argila-recovery-preview-148-scope.json) · [Preflight do executor](../atlas/derived_recovery_execution.py).

### Janela controlada

1. Autorizar separadamente a bancada, a parada/reabertura, a atualização operacional e eventual aplicação. Registrar commit aprovado, PID, identidade do workspace, carreira, corte e configuração de visibilidade. Preservar os exports pendentes e os saves.
2. Preparar cópia consistente via SQLite Backup API com destino novo e preflight antes de copiar. Em operação, parar o Atlas e seus escritores de forma coordenada e verificar ausência do listener. Conferir a identidade da carreira e a integridade da cópia. Preservar o backup histórico e validar um backup atualizado independente antes de qualquer aplicação no ARGILA.
3. Recalcular o plano na cópia e revisar o hash e os escopos. Exemplo de prévia com paths explícitos em PowerShell.

   ```powershell
   py -3 -B -m scripts.recover_derived_states --database $AtlasCycle11Copy --career-id 1 --snapshot-id $AtlasCycle11Target --settings $AtlasCycle11Settings --archive $AtlasCycle11Undo
   ```

4. Aplicar primeiro na cópia isolada com `--apply --expected-plan-sha256 $AtlasCycle11PlanHash`. Usar arquivo de reversão novo. O executor reconfere a prévia sob a transação, arquiva comprovantes e linhas originais e verifica a saída antes de confirmar. Verificar todos os novos comprovantes, o escopo dos dependentes e a identidade do recorte. Comparar hashes e contagens por tabela/chave dos dados observados, MatchStats, Hub, acumulados, relatórios e identidades, com conferência de schema, `integrity_check` e `foreign_key_check`.
5. Exercitar a reversão na bancada com `--restore` primeiro em prévia, depois com `--apply`. Conferir os comprovantes e estados originais recuperados, inclusive as marcas. Para demonstrar novamente o estado recuperado após o teste de reversão, repetir o fluxo na mesma bancada com plano revalidado e arquivo de reversão distinto. Validar Perfil, Comparação financeira, estimativas, consulta de Scouting e fatos da Comissão, incluindo ausência de gerações implícitas nas leituras usadas pela homologação.
6. Somente após a bancada e a capacidade operacional aprovadas, realizar a janela de ARGILA, com o banco A e o Atlas parado. Antes de reabrir, conferir os resultados e preflight, manter caminho de reversão, e testar fatos e derivados em controle passivo. Reabrir pelo launcher aprovado registrando o commit de implantação, novo PID, o workspace correto e o comportamento da guarda em bancada. Um processo novo por si só não homologa o conteúdo histórico.

Nenhum arquivo de reversão foi criado e nenhuma aplicação ou troca de runtime ocorreu no Ciclo 11.
[Executor e CLI](../scripts/recover_derived_states.py) · [Reset e restauração](../scripts/atlas_recovery_rehearsal.py).

## ARM-05 · Autoridade e administração

O laboratório fixa uma época por instância. A admissão cooperativa usa `BEGIN IMMEDIATE` em registro SQLite, com WAL e `synchronous=FULL`. A vaga abrange a transação e o fechamento de conexões, e publicação revalida a revisão e a paridade lógica dos dois arquivos antes da troca atômica da época. Leitores abertos mantêm a época. Escritores aposentados são recusados. O watcher cobre importação, promoções MatchStats/Hub, fila e movimento de arquivos. A Comissão mantém inferência fora da admissão, readquire a vaga para gravar e verifica a época. O Ciclo 10 demonstrou A → H → A, preservação de importações, sete jornadas HTTP e corridas de Hub e comprovantes. A cobertura é do runtime isolado com `--authority-lab`.
[Contrato e evidência](atlas-cycle10-operations.md#arm-05--cobertura-operacional-isolada) · [Registro e guardas](../scripts/atlas_cycle9_authority.py).

| Ferramenta ou entrada | Classificação e procedimento |
| --- | --- |
| `run.py --authority-lab`, watcher, `--scan`, `--import-snapshot`, rotas de importação e publicação do aplicativo isolado | Integrados à autoridade em A/H. A época é tomada na inicialização. Voltar a operar sobre a nova época requer novo processo ou nova invocação. |
| Backup pelo aplicativo | Integrado à autoridade no fluxo A coberto. Para o protocolo integral documentado, reconciliar para A e usar o caminho homologado para backup/restauração. Evitar confundir uma cópia física de H com uma restauração A. |
| Reset pelo aplicativo | Integrado em A. H exige reconciliação prévia para A. O reset é uma operação autorizada e com janela offline própria. |
| `recover_derived_states.py --authority-lab` | Integrado para aplicação em A. Prévia em A é somente leitura. H é recusado e exige reconciliação para A. |
| `recover_derived_states.py --database` | Conexão direta. Prévia e conferência de reversão em leitura. Aplicação/reversão offline e somente em A, com hash/plano revisados e preflight. |
| `recalculate_reused_estimates.py` | Conexão direta por `RepairDatabase`. Prévia somente leitura. `--apply` offline em A, com arquivo de desfazer e guarda do próprio reparo. Sem integração ao registro. H depende de reconciliação para A. |
| `migrate_private_atlas.py` | SQLite direto no destino e staging. Migração legada offline, em cópia/destino A preparado. Sem suporte a layout H. |
| `atlas_recovery_rehearsal.py`, `performance_workspace.py`, pilotos físicos `storage_*flows.py`, `storage_*prototype.py`, migração/incremental/ingestão de `storage_player_state*` e scripts experimentais `atlas_cycle*` | Abrem SQLite diretamente para cópias, medições, estágios ou operações administrativas. Executar na bancada retida, com fontes explícitas, preflight e isolamento. A ferramenta de publicação do Ciclo 9 usa seu registro no fluxo próprio. A compatibilidade H vale apenas para o adaptador que o ensaio declara. |
| `audit_derived_states.py`, `audit_career_coverage.py`, `audit_commission_reports.py`, `audit_credential_footprints.py`, `audit_fixture_identity.py`, `audit_player_registrations.py`, `audit_save_fields.py`, `generate_monthly_reports.py`, `find_similar_players.py`, `reconcile_saved_xg.py`, `inventory_management.py` e `storage_inventory.py` | SQLite direto em leitura. Apontar para geração explícita, preferindo cópia consistente. Relatório, Markdown ou inventário são saídas próprias. Consultas lógicas sobre tabelas compactadas de H precisam do adaptador ou de A reconciliado. Inventário físico descreve a representação aberta. |
| `storage_temporal_inventory.py`, `atlas_commission_local_pilot.py` e Sports MCP experimental | Fonte direta em leitura, com modos por ferramenta. Usar checkpoint sem WAL quando a abertura for imutável. Os pilotos seguem isolados. Sports MCP continua com pesquisa suspensa. |
| `replay_commission_reports.py` e launchers de replay | Escrita via API do runtime que recebe o trabalho. A auditoria por arquivo, quando pedida, usa SQLite direto em leitura. Em laboratório, apontar o replay para a instância da época ativa. |
| Cliente SQLite externo ou SQL manual | Fica fora do registro da autoridade. Auditoria em cópia somente leitura. Manutenção gravável offline em A ou após reconciliação de H para A. |

Para manutenção offline, usar a API/CLI com autoridade quando existir. Para as ferramentas diretas de escrita, parar as instâncias e escritores autorizados, verificar a época e o caminho, operar sobre A, preservar backup e reconciliar antes de reabrir. Bloquear uso incompatível via seleção de entrada e procedimento é suficiente para esta fase experimental. A aplicação operacional exigiria homologar essa disciplina e impedir ferramentas diretas de operar sobre uma geração publicada enquanto ela é servida.

## PERF-03 / ARM-01 e ARM-02 · Desempenho consolidado

A matriz usa medianas por variante, razões calculadas antes do arredondamento e intervalos mínimo–máximo observados. Os resultados de Scouting incluem serviço e serialização. Escrita mede o importador até commit. Impacto é estimado do relógio do serviço. Frequência no produto, latência até o quadro útil e efeito sobre interação continuam sem medição. Os valores de frequência de importação vêm do inventário anterior de 138 cortes.

| Jornada | Cenário | p50 A / H (ms) | Mín–máx A / H (ms) | H/A | Amostra | Frequência | Impacto potencial | Custo de otimização | Gate |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| Padrão T1 | Repouso | 35,05 / 40,88 | 31,40–46,06 / 38,60–50,27 | 1,16634× | 5 pares | Desconhecida | +6 ms no serviço | Sem ação | Passou |
| Padrão T1 | Importador na mesma instância | 54,69 / 113,68 | 44,62–60,05 / 109,10–124,04 | 2,07862× | 5 pares | Desconhecida | +59 ms no serviço | A medir | **Excedeu** |
| Padrão T2 | Repouso | 33,35 / 43,82 | 31,25–57,12 / 39,61–61,45 | 1,31391× | 5 pares | Desconhecida | +10 ms no serviço | A medir | **Excedeu** |
| Padrão T2 | Importador na mesma instância | 49,13 / 109,26 | 42,47–70,63 / 104,43–122,27 | 2,22361× | 5 pares | Desconhecida | +60 ms no serviço | A medir | **Excedeu** |
| Delta crescente | Repouso | 24,99 / 29,52 | 24,84–35,06 / 28,02–38,01 | 1,18126× | 5 pares | Desconhecida | +5 ms no serviço | Sem ação | Passou |
| Delta crescente | Importador na mesma instância | 37,74 / 79,73 | 31,68–45,47 / 73,90–93,51 | 2,11266× | 5 pares | Desconhecida | +42 ms no serviço | A medir | **Excedeu** |
| Busca textual | Repouso | 707,65 / 869,92 | 623,00–792,51 / 809,37–1080,50 | 1,22932× | 5 pares | Desconhecida | +162 ms no serviço | Alto · SQL/codec | **Excedeu** |
| Busca textual | Importador na mesma instância | 800,11 / 2348,59 | 735,06–924,33 / 2123,18–2477,10 | 2,93534× | 5 pares | Desconhecida | +1548 ms no serviço | Alto · SQL/codec | **Excedeu** |
| Filtros compostos | Repouso | 549,58 / 805,52 | 475,14–603,93 / 627,34–871,43 | 1,46568× | 5 pares | Desconhecida | +256 ms no serviço | Alto · SQL/codec | **Excedeu** |
| Filtros compostos | Importador na mesma instância | 631,86 / 2233,78 | 578,89–822,44 / 2018,94–2415,25 | 3,53523× | 5 pares | Desconhecida | +1602 ms no serviço | Alto · SQL/codec | **Excedeu** |
| Padrão T2 | Repouso · controle da dinâmica | 32,53 / 45,01 | 32,14–43,22 / 39,48–51,75 | 1,38360× | 5 pares | Desconhecida | +12 ms no serviço | A medir | **Excedeu** |
| Padrão T2 | Geração dinâmica · 1.024 atletas | 39,67 / 49,36 | 38,75–42,84 / 45,90–54,14 | 1,24429× | 5 pares | Desconhecida | +10 ms no serviço | A medir | **Excedeu** |
| Busca textual | Repouso · controle da dinâmica | 609,18 / 871,84 | 572,92–639,16 / 796,42–935,93 | 1,43118× | 5 pares | Desconhecida | +263 ms no serviço | Alto · SQL/codec | **Excedeu** |
| Busca textual | Geração dinâmica · 1.024 atletas | 1283,86 / 1665,71 | 1198,75–1342,35 / 1655,59–1733,96 | 1,29742× | 5 pares | Desconhecida | +382 ms no serviço | Alto · SQL/codec | **Excedeu** |
| Filtros compostos | Repouso · controle da dinâmica | 417,25 / 613,49 | 404,56–539,83 / 605,23–659,69 | 1,47030× | 5 pares | Desconhecida | +196 ms no serviço | Alto · SQL/codec | **Excedeu** |
| Filtros compostos | Geração dinâmica · 1.024 atletas | 935,36 / 1214,20 | 916,20–986,04 / 1154,73–1333,08 | 1,29811× | 5 pares | Desconhecida | +279 ms no serviço | Alto · SQL/codec | **Excedeu** |
| Busca textual | Mesma instância · controle | 896,83 / 2315,66 | 764,49–957,79 / 2254,03–2482,21 | 2,58206× | 5 pares | Desconhecida | +1419 ms no serviço | Alto · SQL/codec | **Excedeu** |
| Busca textual | Importador separado | 839,64 / 964,51 | 706,85–1041,44 / 893,39–1082,77 | 1,14872× | 5 pares | Desconhecida | +125 ms no serviço | Sem ação | Passou |
| Padrão T1 | Importador separado | 53,99 / 57,76 | 50,75–66,24 / 49,92–83,71 | 1,06978× | 5 pares | Desconhecida | +4 ms no serviço | Sem ação | Passou |
| Padrão T2 | Importador separado | 57,27 / 54,92 | 48,15–70,04 / 50,32–85,46 | 0,95910× | 5 pares | Desconhecida | H mais rápido | Sem ação | Passou |
| Delta crescente | Importador separado | 45,05 / 40,00 | 38,34–46,82 / 36,59–73,99 | 0,88783× | 5 pares | Desconhecida | H mais rápido | Sem ação | Passou |
| Filtros compostos | Importador separado | 536,06 / 643,62 | 506,44–656,57 / 635,37–784,56 | 1,20064× | 5 pares | Desconhecida | +108 ms no serviço | Baixo benefício | **Excedeu** |
| Importação | Primeiro corte | 5083,39 / 5457,37 | 4746,81–5220,30 / 5315,16–6093,40 | 1,07357× | 3 pares | 1/138 | +374 ms no importador | Sem ação | Passou |
| Importação | Incremental | 4756,25 / 5172,88 | 4129,66–5315,41 / 4467,14–5232,58 | 1,08760× | 3 pares | 131/138¹ | +417 ms no importador | Sem ação | Passou |
| Importação | Poucas mudanças | 4179,35 / 4567,86 | 4141,26–5326,98 / 3675,71–4741,29 | 1,09296× | 3 pares | Incluído em 131/138¹ | +389 ms no importador | Sem ação | Passou |
| Importação | Muitas mudanças | 4882,83 / 5043,30 | 4314,82–5618,49 / 4852,94–5424,38 | 1,03286× | 3 pares | Incluído em 131/138¹ | +160 ms no importador | Sem ação | Passou |
| Importação | Virada | 5969,91 / 6434,93 | 4186,42–6330,53 / 4930,85–7150,88 | 1,07789× | 3 pares | 1/138 | +465 ms no importador | Sem ação | Passou |
| Importação | Incremental pós-virada | 3842,95 / 4807,45 | 3644,43–6015,87 / 4716,90–5658,34 | 1,25098× | 3 pares | Subconjunto sem contagem¹ | +964 ms no importador | Baixo benefício | **Excedeu** |
| Padrão T1 | Repouso · aquecido no Ciclo 8 | 37,92 / 44,86 | 33,96–60,07 / 41,48–71,25 | 1,18304× | 12 pares | Desconhecida | +7 ms no serviço | Sem ação | Passou |
| Padrão T2 | Repouso · aquecido no Ciclo 8 | 34,09 / 41,10 | 32,07–42,79 / 39,81–45,90 | 1,20580× | 12 pares | Desconhecida | +7 ms no serviço | A medir | **Excedeu** |
| Delta crescente | Repouso · aquecido no Ciclo 8 | 23,83 / 30,27 | 22,98–35,24 / 27,47–47,38 | 1,27023× | 12 pares | Desconhecida | +6 ms no serviço | A medir | **Excedeu** |
| Busca textual | Repouso · aquecido no Ciclo 8 | 606,50 / 881,94 | 568,11–870,79 / 803,78–1365,98 | 1,45414× | 12 pares | Desconhecida | +275 ms no serviço | Alto · SQL/codec | **Excedeu** |
| Filtros compostos | Repouso · aquecido no Ciclo 8 | 422,52 / 610,48 | 403,73–447,64 / 591,66–688,93 | 1,44488× | 12 pares | Desconhecida | +188 ms no serviço | Alto · SQL/codec | **Excedeu** |
| Padrão | Importação concorrente · Ciclo 8 | 43,71 / 65,37 | 41,94–45,47 / 46,95–105,47 | 1,49565× | 2/4² | Desconhecida | +22 ms no serviço | A medir | **Excedeu** |
| Busca textual | Importação concorrente · Ciclo 8 | 892,41 / 1700,07 | 716,03–1068,79 / 989,36–2046,55 | 1,90503× | 2/4² | Desconhecida | +808 ms no serviço | Alto · SQL/codec | **Excedeu** |

¹ As classes incrementais detalhadas estão dentro dos 131 cortes e suas frequências individuais seguem desconhecidas. ² Duas leituras sobrepostas em A e quatro em H. O excesso descreve as amostras do Ciclo 8, com sobreposição desigual e sem inferência de p95. A primeira leitura de cada série aquecida foi excluída. A importação histórica teve controles funcionais, com cinco ocorrências no inventário e sem série A/H comparável de duração.

[Escrita A/H](../artifacts/atlas-cycle6-2026-12-09/write/write.json) · [Repouso e concorrência estática](../artifacts/atlas-cycle9-2026-12-10/scouting/scouting.json) · [Controle por processo](../artifacts/atlas-cycle9-2026-12-10/scouting/scouting-process.json) · [Concorrência dinâmica](../artifacts/atlas-cycle9-2026-12-10/scouting/scouting-dynamic.json) · [Consultas adicionais](../artifacts/atlas-cycle9-2026-12-10/cycle10-scouting/scouting-residual.json) · [Séries do Ciclo 8](atlas-cycle8-operations.md#perf-03--scouting-e-perfil) · [Matriz estruturada](../artifacts/atlas-cycle11-2026-12-10/matriz-desempenho.json).

Busca textual e os três cenários adicionais simples passaram com importador separado. Os filtros compostos excederam o limite por **0,34 ms** apesar do acréscimo total de 107,55 ms no serviço. O pós-virada ultrapassou a margem por **3,76 ms** e adicionou 964,50 ms ao importador. A razão original reprova os dois. O custo de buscar correção só para essas margens é desproporcional à precisão disponível. Em repouso e sob geração dinâmica, texto e filtros ainda acrescentaram de aproximadamente 160 a 382 ms. O diagnóstico aponta para resolução de versões, ordenação temporária e CPU de decodificação. No composto com processo separado, H decodificou 21.473 envelopes para 21.471 candidatos inspecionados. As contagens dependem dessa inspeção. Preservar ranking, contagens, filtros e semântica. Retomar otimizações de armazenamento somente se frequência e tempo de quadro útil justificarem o custo. [Diagnóstico e contadores](atlas-cycle10-operations.md#perf-03--casos-residuais-do-scouting-e-slos).

### SLOs propostos para decisão do operador

| Jornada | Gate relativo vigente | Alvo absoluto proposto | Frequência e impacto para decisão |
| --- | --- | --- | --- |
| Importação incremental, inclusive pós-virada | ≤ 1,25× A por cenário | p95 do importador ≤ 6 s | 131/138 no inventário anterior. Medir pacote pronto → corte consultável separadamente da derivação e atualização visual. |
| Primeiro corte e virada | ≤ 1,25× A | p95 ≤ 8 s, com orçamentos internos de +1,2 s de estática e +1 s de espera do escritor | Um corte de cada em 138. O relógio até o corte consultável mede o impacto. |
| Importação histórica | ≤ 1,25× A por volume de sufixo comparável | Estabelecer prazo absoluto depois de medir importação e conferência integral de comprovantes por faixa de cortes afetados | 5/138 no inventário anterior. A duração comparável não foi medida. Medir tempo até retomada das jornadas dependentes. |
| Scouting padrão e delta crescente | ≤ 1,20× A | p95 de serviço ≤ 100 ms e diferença p95 ≤ 20 ms | Frequência desconhecida. Separar cache frio, repouso e concorrência, com quadro útil medido à parte. |
| Scouting textual e filtros compostos | ≤ 1,20× A | Hipóteses para validação de p95 de serviço ≤ 1,0 s em repouso e ≤ 1,75 s sob escrita/geração. Medir e decidir o limite de quadro útil pelo uso real. | Frequência desconhecida. Priorizar a diferença material sob geração dinâmica e o custo em repouso. |
| Contenção, troca e recuperação | Zero regressão de disponibilidade e integridade. CPU e pico de memória privada p95 ≤ 1,25× A | Espera adicional do leitor p95 ≤ 100 ms e até 256 MiB adicionais de memória privada. Fixar prazo absoluto de recuperação só com ensaio integral na origem atual. | Frequências desconhecidas para as contenções. Medir episódios, fila e duração da indisponibilidade no ensaio e na janela controlada. |

Os alvos absolutos ficam sujeitos a decisão. Para p95, usar pelo menos 100 observações independentes por variante e classe, janelas comparáveis, alternância A/H e intervalo de confiança de 95% para razão e diferença. Quando o intervalo cruzar o gate, registrar resultado inconclusivo, sem converter desvio observado em aprovação. Cinco pares de leitura e três de escrita sustentam o diagnóstico atual. Medir espaço em regime e pico, WAL, CPU, RAM, todo o custo de escrita e manutenção de consistência de qualquer alteração. A economia física de 11,84 GB das duas famílias é de bancada. Índice, cache ou campo adicional só justificam uma rodada se o ganho líquido compensar write amplification, invalidação e manutenção.

## OPS-02 · Recuperação integral

O tamanho da origem e o requisito **106.612.842.905 bytes** no mesmo volume de destino seguem iguais. O cálculo usa cópia inicial, três tamanhos lógicos e margem, além de um backup atualizado em dispositivo independente. A medição de espaço livre atualiza o déficit, sem novo ensaio integral. O menor déficit é **23.615.795.609 bytes** em D:, que também guarda o backup histórico. A recuperação integral permanece condição externa de adoção. Recalcular o preflight quando houver troca material de origem ou disponibilidade de volume capaz de atingir o requisito.
[Contrato de reset](../atlas/career_reset.py) · [Evidência dos requisitos](atlas-cycle10-operations.md#ops-02--recuperação-integral-e-discos).

## ARTIFACTS · Lista consolidada para autorização

Os seis candidatos do manifesto anterior conferiram por SHA-256, identidade do arquivo, alocação, um link e abertura exclusiva, sem sidecars associados. Desses, três permanecem vinculados a `publication.json` da geração H publicada, e o banco de estágio também consta em `static/published.json`. **Preservar** `source.sqlite3`, `dynamic.sqlite3` e `static/stage/players.sqlite3` daquela geração, total de 964.640.768 bytes. Preservar o estado de autoridade, o arquivo de reversão anterior, os pacotes nativos, os resultados finais em JSON e as referências A/H do Ciclo 6. O pacote usado pelo leitor foi validado contra o hash registrado e as duas fontes da receita abriram com quatro cortes. Os seis temporários antigos de escrita do Ciclo 6 já constam no diário de exclusão do Ciclo 8 e continuavam ausentes. A revisão adicional confirmou preservação das fontes retidas. [Manifesto anterior](../artifacts/atlas-cycle10-2026-12-10/manifesto-bancadas.json) · [Diário do descarte anterior](../artifacts/atlas-cycle8-2026-12-10/limpeza-urgente/exclusoes.jsonl).

| Caminho exato sob `artifacts/` | Bytes alocados em C: | Justificativa |
| --- | ---: | --- |
| `atlas-cycle9-2026-12-10/cycle10-scouting/A.sqlite3` | 722.579.456 | Cópia do par do Scouting. Origem e resultado retidos. |
| `atlas-cycle9-2026-12-10/cycle10-scouting/H.sqlite3` | 423.358.464 | Cópia híbrida do mesmo ensaio. Origem e resultado retidos. |
| `atlas-cycle9-2026-12-10/cycle10-scouting/static-worker-phase.txt` | 16 | Sinal transitório do worker, recriado pelo script da bancada. |
| **Total proposto em C:** | **1.145.937.936** | Ganho efetivo a medir se houver autorização. |

Não há lote proposto em A:, D: ou F:. A limpeza aguarda autorização explícita para os três caminhos da tabela. Na execução autorizada, reconferir os caminhos resolvidos, os hashes, a identidade dos arquivos, os handles, os sidecars e as origens. Medir espaço antes e depois e verificar o backup e as referências preservadas. [Manifesto do Ciclo 11](../artifacts/atlas-cycle11-2026-12-10/manifesto-retencao.json) · [Receita do Scouting](../scripts/atlas_cycle9_scouting.py).

## Homologações externas e pesquisa

- **EXT-01.** Na verificação pontual não havia processo de FC 26 identificado nem janela do Atlas visível. O watcher HTTP seguia ativo. Aguardar partida natural autorizada com a interface já aberta e correlacionar o mesmo capture ID com MatchStats, Hub, acumulados, snapshot pareado, relatório automático, rearme, PID reutilizado, retorno dos workers a ociosos e primeiro quadro atualizado. Em Hub ocioso, registrar a dependência do callback elegível do Live Editor. A verificação dispensa refresh manual ou navegação excepcional. [Procedimento de captura](exporter-operations.md) · [Limite do callback](atlas-cycle8-operations.md#hub-ocioso).
- **SEG-01.** A homologação existente de HTTP/DPAPI permanece disponível. O operador controla a troca da possível credencial legada e a segunda conta Windows. Salvar substituta pela interface protegida, verificar estado sanitizado na conta proprietária e, após confirmar a troca, tratar a credencial anterior no provedor e os arquivos legados sob autorização. Repetir a verificação de isolamento em segunda conta autorizada. Nenhuma credencial foi manuseada neste ciclo. [Runbook de segurança](plano-evolucao-2026-11-10/entrega-0-estabilizacao-seguranca-contratos.md#armazenamento-protegido-e-rotação-sob-controle-do-operador--09122026).
- **IA-02.** OpenCode, Sports MCP, ai-memory e expansão A/B/C permanecem congelados. Preservar os seis casos, três aprovados, e o fluxo da Comissão nativa. As regressões de fatos e cache passaram nesta rodada. A inferência real ficou fora da verificação. [Evidências dos seis casos](atlas-cycle6-benchmarks.md#ia-02--auditoria-dos-quatro-casos-e-hipótese-longitudinal).

## Verificação e backlog

- **94 testes Python passaram**, com zero falhas e skips na seleção. A seleção cobre integridade histórica A/H, geração concorrente, recuperação seletiva e reversão, registro e runtime de autoridade, Comparação, relatórios mensais, financeiro do Elenco e contratos de fatos/cache da Comissão. [Log](../artifacts/atlas-cycle11-2026-12-10/python-regressions.log).
- A primeira sondagem HTTP de várias rotas interrompeu por timeout. A repetição dirigida confirmou Perfis armazenados 140/141, estimativas da Comparação 140 e acesso à lista de Elenco e às opções de Comparação, com checkpoint constante. A jornada visual, reabertura do ARGILA, recuperação operacional, recuperação integral, benchmark novo e inferência real ficaram sem execução. Frontend, bundle e Lua ficaram fora das regressões deste ciclo documental.
- A conferência de Git incluiu `git diff --check` para arquivos rastreados e comparação contra arquivo vazio para o relatório novo. O relatório e o backlog são as únicas alterações rastreáveis deste ciclo.
- Os resultados de bancada são reproduções e controles isolados. A leitura em ARGILA comprovou a divergência histórica e a exposição de estimativas. Homologação de recuperação, ativação do runtime atualizado e aceite visual permanecem pendentes.

| Classificação | Pendência ou resultado |
| --- | --- |
| Engenharia resolvida | Nova invalidação histórica A/H, preservação de comprovantes, recuperação/reversão transacional e autoridade de runtime ensaiadas. Contrato de administração documentado. |
| Engenharia ainda necessária | Se as jornadas derivadas precisarem ser usadas antes da recuperação, fazer o consumo histórico respeitar a validade por corte em Perfil/Comparação/Scouting/financeiro, manter acesso observado e retirar geração implícita desses caminhos de leitura. |
| Homologação operacional | Bancada seletiva em cópia atual, ativação comprovada do runtime em A, verificação após recuperação e EXT-01 em partida natural. Autoridade em operação precede qualquer consideração de H. |
| Bloqueio de capacidade | C: não atinge o preflight seletivo. OPS-02 integral não cabe nos volumes observados. |
| Decisão do operador | Autorizar a bancada seletiva e decidir sobre D:, reservar capacidade independente para backup, aprovar a janela em A, o lote de três artefatos, o SLO e as duas pendências de SEG-01. |
| Pesquisa adiada | Atlas Storage v2 e ajustes de Scouting de baixo retorno, OpenCode, Sports MCP, ai-memory e expansão A/B/C. |

Retomar a candidata quando houver capacidade para os ensaios de recuperação no tamanho atual, janela autorizada, cobertura de autoridade nas ferramentas usadas e evidência operacional que justifique medir as regressões materiais. Até lá, preservar o checkout candidato, os manifestos e as entradas reproduzíveis.

## Encerramento da pesquisa e preparação operacional · 11/12/2026

O operador decidiu **congelar o Storage v2 em bancada** e voltar a evoluir o produto sobre o SQLite A. O congelamento abrange benchmarks, variantes de compactação e recuperação integral distribuída. Os gates continuam em 1,20× para leitura e 1,25× para escrita. A retomada depende de capacidade para recuperação integral, autorização explícita, homologação dos gates e manutenção compatível com o contrato de autoridade. O HEAD inicial e final desta preparação permanece `5e743cbbfd966b87f2484a2ef3ba0dad173d5ad3`, também conferido no remoto. O commit da documentação está sujeito a autorização. Os arquivos independentes da árvore local ficaram fora da consolidação.

### P0 · Janela de reinício e condições de aceite

O preflight identificou ARGILA (`ws_f5151a33099c`), carreira SQLite 1, Plymouth Argyle (EA ID 1929), com o fingerprint da carreira coincidente com o workspace. O listener em 8765 era o PID 21312, com início em 10/12 às 16:51 BRT. O SQLite A manteve 147 cortes, último ID 148, 26.003.132.416 bytes, WAL e journal sem dados. O watcher estava sondando, `ready/` estava vazio e `incoming/` tinha um pacote parcial de 21/11. MatchStats tinha quatro pendências. A Comissão automática tinha sete jobs prontos, com uma consulta HTTP 200 confirmando relatório publicado e evidência MatchStats completa. O replay retroativo ainda reportava um job `queued` e dois `running` com últimas atualizações em 4, 5 e 7 de novembro. Esses registros exigem preservação, e o status armazenado por si só não demonstra atividade atual. A observação do journal e das filas é pontual. [Preflight](../artifacts/argila-operational-closeout-2026-12-11/preflight-argila.json) · [Filas e Comissão](../artifacts/argila-operational-closeout-2026-12-11/filas-e-comissao.json).

| Sonda | Processo ativo | Controle isolado com inicialização do código corrigido |
| --- | --- | --- |
| Perfil armazenado 140 e 141 | HTTP 200, `ready` para mundo e dinâmica, com estimativa de mercado e dados observados | Na fixture legada, a inicialização criou a tabela de marcas vazia. A leitura continuou `ready` e devolveu o derivado mesmo com comprovantes `stale`. A sonda não chamou os geradores. |
| Comparação no corte 140 | HTTP 200, duas estimativas de mercado | `comparison_many` verifica a marca histórica e o contexto de visibilidade. O aceite requer confirmar ausência de valores quando a linhagem estiver pendente. |
| Elenco somente observado e Comissão publicada | HTTP 200 e conteúdo disponível | Manter acesso equivalente no aceite. |
| Geração histórica e Scouting | Avaliação pelo código. Os caminhos que chamam geradores foram preservados na coleta operacional. | O Scouting chama `ensure_snapshot`. O teste de aceite precisa bloquear o uso derivado antes dessa chamada no escopo legado. |

**Resultado do controle.** Reabrir o checkout corrente corrigiria a fronteira de novas inserções, mas deixa os derivados legados expostos. O reinício foi mantido pendente porque a proteção exigida depende de tratar a leitura do legado de forma passiva, por corte e dependência. É preciso indicar `recovery_pending` na aplicação, expor `stale` e `dependencies_unverified` conforme a prova, preservar `missing` e `incompatible`, suprimir estimativas afetadas e manter fatos observados e relatórios sustentados por esses fatos. Aplicar a proteção antes de qualquer `ensure_snapshot` acionado ao ler o corte protegido. Usar a prévia assinada como escopo de homologação. O verificador pode ser exercitado sem recálculo de modelos.
[Controle de reabertura](../artifacts/argila-operational-closeout-2026-12-11/controle-reabertura-legado.json) · [Guardas existentes](../atlas/derived_receipts.py) · [Leitores e gerador](../atlas/player_dynamics.py) · [Estimativas da Comparação](../atlas/player_finance.py).

Na janela futura, primeiro validar a proteção em fixture legada, com registro das rotas do Perfil, Comparação, serviço de Scouting, estimativas, fatos, MatchStats, Hub e acumulados, incluindo um corte de controle e a Comissão em leitura do cache. Depois confirmar a versão de implantação e a identidade do ARGILA. Embora banco e código indiquem schema 5, o launcher normal executa inicialização aditiva e atualizações de schema, pode recompilar o frontend, carrega referências e credenciais protegidas e inicia watcher, processamento de mídia e Comissão. O watcher pode reexaminar o save e importar pacotes quando a fila mudar. A Comissão pode receber ou reencaminhar trabalhos. Tratar o reinício como operação de escrita e conferir esses efeitos antes de liberar a janela.
[Inicialização](../run.py) · [Schema](../atlas/db.py) · [Watcher](../atlas/watcher.py) · [Comissão automática](../atlas/automatic_match_reports.py).

Com a proteção validada e a janela autorizada, registrar o PID e parar a instância por encerramento normal. Confirmar saída do listener e dos escritores, filas, arquivos de journal, cópia de segurança quando aplicável e estado do pacote parcial. Reabrir com o interpretador atual, commit aprovado e `--workspace ws_f5151a33099c`. Vincular o novo PID ao caminho executado e aos hashes dos módulos de guarda antes da partida. Repetir sondas passivas em 140 e 141 e no controle não afetado. Conferir a disponibilidade de fatos, MatchStats, Hub, acumulados, estimativas corretas e um relatório publicado, sem enfileirar novos relatórios durante o teste. Conferir avanço de `lastScanAt`, corte e invariantes do checkpoint depois da inicialização prevista. Sinalizar qualquer alteração não planejada antes de reabrir as jornadas afetadas.

### Retenção · Categorias A e B

Os seis paths da proposta anterior foram revalidados por SHA-256, identidade, link único, acesso exclusivo e ausência de auxiliares associados. Os ensaios e resultados permaneceram retidos. A revisão anterior já havia eliminado os seis bancos de rodada do Ciclo 6. As duas tentativas interrompidas de reconciliação do Ciclo 8 ficaram sem os bancos intermediários grandes, com os pacotes e a execução final retidos. Permanecem indispensáveis o par A/H do Ciclo 6 utilizado pelas receitas, a projeção de referência do Ciclo 2, os bancos finais e de autoridade dos Ciclos 8–10 e os prefixos e arquivos de reversão com dependência registrada. Uma revisão por tamanho das maiores bases restantes identificou referências, resultados físicos de integridade, reversões e bancos reconciliados únicos. Tamanho semelhante não é prova de equivalência.

| Categoria | Caminho exato sob `artifacts/` | Bytes alocados em C: |
| --- | --- | ---: |
| A · Seguro após autorização de descarte | `atlas-cycle9-2026-12-10/cycle10-scouting/A.sqlite3` | 722.579.456 |
| A · Seguro após autorização de descarte | `atlas-cycle9-2026-12-10/cycle10-scouting/H.sqlite3` | 423.358.464 |
| A · Seguro após autorização de descarte | `atlas-cycle9-2026-12-10/cycle10-scouting/static-worker-phase.txt` | 16 |
| B · Condicionado à desativação comprovada | `atlas-cycle9-2026-12-10/cycle10-native/publication/generation-5cc4ec14e41c4d38bd0a55ba779f450a/source.sqlite3` | 722.587.648 |
| B · Condicionado à desativação comprovada | `atlas-cycle9-2026-12-10/cycle10-native/publication/generation-5cc4ec14e41c4d38bd0a55ba779f450a/dynamic.sqlite3` | 122.269.696 |
| B · Condicionado à desativação comprovada | `atlas-cycle9-2026-12-10/cycle10-native/publication/generation-5cc4ec14e41c4d38bd0a55ba779f450a/static/stage/players.sqlite3` | 119.783.424 |

A soma é **1.145.937.936 bytes em C:** imediatamente elegíveis com autorização e **964.640.768 bytes em C:** condicionados. Os outros volumes têm zero bytes propostos para descarte. Mesmo com as duas categorias, faltariam **10.053.063.049 bytes** do preflight operacional na coleta de 11/12. O ganho realizado permanece zero.
[Manifesto revalidado](../artifacts/argila-operational-closeout-2026-12-11/manifesto-retencao.json) · [Histórico de retenção](atlas-cycle8-operations.md#artefatos-e-limpeza).

Nos laboratórios `cutover` e `cycle10-native`, o registro atual aponta para A na época 3, com sete cortes, mas os diários de publicação ainda se declaram `published` em H. Cada banco H direto tem seis cortes e registra escrita híbrida confirmada. `DirectPublication.rollback()` recusaria desfazer a publicação com essas escritas. No `cutover` antigo, os três estágios apontados pelo diário já estão ausentes. A ocorrência foi registrada como estado encontrado, sem inferir nova autorização de descarte. Manter ambos os bancos H diretos e os A reconciliados.

Para avaliar desativação, autorizar uma janela exclusiva apenas da bancada escolhida e provar que o registro da autoridade aponta para o A reconciliado local, que os processos da bancada e seus leitores terminaram e que os seis cortes antes da reconciliação e o sétimo posterior permanecem auditáveis. Verificar abertura independente do H direto e a integridade e identidade dos A/H retidos, preservando os arquivos de reversão, os pacotes originais e as receitas. Arquivar os ponteiros de publicação H e do estágio estático com seus hashes, impedindo que os launchers da bancada os tratem como ativos. Manter o histórico do registro e os manifestos como evidência, vedando reuso do diretório para nova publicação. Só então submeter o lote B específico à autorização de descarte. A reconciliação, a retirada de manifestos de descoberta e a exclusão se limitam à árvore da bancada. O Atlas operacional não participa desse procedimento.
[Protocolo de autoridade](../scripts/atlas_cycle9_authority.py) · [Publicação direta H](../scripts/atlas_cycle6_hybrid.py).

### Reserva da bancada seletiva e aplicação operacional

Na conferência em 11/12, origem, configurações e último import coincidiam com a prévia assinada até 148. Permanecem quatro cortes de mundo, 21 de dinâmica e zero dependentes armazenados fora do plano. Os volumes permanecem em dispositivos distintos. D: tem **82.997.047.296 bytes livres**, com margem de **2.387.336.807 bytes** sobre o total pré-cópia de **80.609.710.489 bytes**. F: tem **65.476.612.096 bytes livres**, com margem de **36.873.166.439 bytes** sobre a reserva de reversão. Os caminhos novos e sem sobreposição são `D:/Atlas-ARGILA-Cycle11-Recovery/argila-working.sqlite3` e `F:/Atlas-ARGILA-Cycle11-Undo/argila-through-148-undo.sqlite3`. O backup histórico de **22.259.601.408 bytes** continua em diretório separado em D:, no disco físico distinto de C:. Não usar seu diretório nem consumi-lo como fonte para a recuperação atual. Acrescentar um caminho distinto em F: para uma nova reversão se a recuperação final for reaplicada após o exercício de rollback.

O SHA-256 integral do backup histórico coincidiu com o manifesto original. Tamanho, data de modificação e estado dos journals permaneceram estáveis durante a leitura. [Conferência do backup em D:](../artifacts/argila-operational-closeout-2026-12-11/backup-historico-d.json).

Além da autorização da bancada, a cópia precisa passar por uma conexão WAL-aware e consistente ao ARGILA. A abertura convencional `mode=ro` do SQLite pela conta de execução atual falhou. A leitura imutável pontual foi suficiente para conferir o checkpoint, mas não é apropriada para uma cópia longa com escritores ativos. Antes de copiar, usar a SQLite Backup API através de uma leitura comprovadamente consistente com a conta que pode abrir a origem. Se o acesso exigir parar escritores, solicitar autorização separada para a janela. Revalidar bytes e dispositivos imediatamente antes da cópia. No ensaio executar integralmente a [janela controlada](#janela-controlada) desta página, com prévia e hash novos, preservação de comprovantes, teste de reversão e verificação física antes de reassumir a candidata. Registrar também consumo real em D: e F:.

C: tinha **42.442.936.320 bytes livres**, déficit seletivo de **12.163.641.753 bytes** com reversão separada. A aplicação operacional exige autorização própria, proteção retroativa comprovada, bancada aprovada, preflight, backup atualizado independente e ordem de execução com o Atlas parado e sem escritores. O reset integral permaneceu fora desta preparação e requer os mesmos 106.612.842.905 bytes no volume de destino antes da cópia.

### Estado ao encerrar a preparação

- O controle de proteção retroativa falhou no aceite da versão atual. A verificação HTTP posterior ao reinício depende da correção e da janela autorizada. O runtime manteve operação em A e a Comissão publicou fatos observados.
- A bancada seletiva aguarda autorização específica e abertura consistente da origem. A aplicação operacional permanece bloqueada por capacidade, proteção e homologação.
- As bancadas de referência, os manifestos, hashes, resultados, reversões e origens foram mantidos. O lote A aguarda autorização de descarte. O lote B exige desativação formal e autorização independente.
- EXT-01 segue aguardando partida natural com o Atlas aberto. SEG-01 segue com as pendências do operador. IA-02 permanece suspensa. Não houve novos benchmarks, alteração de SLO, migração ou restart operacional.

## Proteção retroativa dos derivados

O controle legado reproduz a importação histórica sem a guarda do Ciclo 10, a divergência das sequências assinadas e a falsa prontidão após a inicialização criar a tabela de marcas vazia. A inicialização agora registra os cortes de mundo e dinâmica que já têm linhas ou comprovantes. Esse cadastro consulta índices e ocorre uma vez por banco. Ele não recalcula modelos nem assina gerações históricas. [Regressão](../tests/test_legacy_derived_review.py) · [Guarda](../atlas/derived_legacy_review.py).

O Perfil comunica `recovery_pending` e expõe a situação da prova em `storedDerivatives.evidence` e `worldEvidence`. O verificador existente distingue `verified`, `stale`, `dependencies_unverified`, `incompatible`, `missing` e evidência que precisa de revisão humana. Antes da revisão de um corte, ou quando sua certificação perde a vigência, a leitura mostra `not_audited`. A guarda impede que uma tela gere a dinâmica enquanto o corte ou sua linhagem estiverem pendentes. Comparação, atributos e finanças omitem o enriquecimento dependente do modelo. O Perfil conserva GER, potencial e salário observados, partidas e os acumulados disponíveis. A projeção financeira independente que usa atributos observados continua identificada pela própria fonte. A Comissão e os relatórios apoiados em fatos mantêm seus contratos de elegibilidade.

A revisão explícita reutiliza as assinaturas de entradas, saídas e predecessores. Publica os vereditos numa transação SQLite que também fixa a revisão auditada. O contrato inclui as versões da prova e do modelo e o contexto de visibilidade. Gatilhos invalidam essa validação quando há escrita nas fontes ou nas saídas relevantes. O efeito é conservador para escritas em fontes compartilhadas. Até uma nova revisão, os cortes legados afetados pela revisão vencida entregam os dados observados. Leituras HTTP consultam o veredito cadastrado. Nenhuma leitura HTTP executa a auditoria dos payloads. [Verificador](../atlas/derived_receipt_verification.py) · [CLI de auditoria](../scripts/audit_derived_states.py).

### Bancada de ARGILA e atualização da prévia

O ensaio usa `D:/Atlas-ARGILA-Cycle11-Recovery/argila-working.sqlite3` e arquivos de reversão novos em `F:/Atlas-ARGILA-Cycle11-Undo/`. O backup histórico está em outro diretório de D:. A cópia consistente via SQLite Backup API foi obtida em modo de leitura WAL, com revisão 147, corte 148, carreira 1 do Plymouth Argyle e fingerprint do workspace ARGILA. O diretório de evidências é `artifacts/argila-retroactive-2026-12-11/`.

O commit local do encerramento é `1e739bf`. A limpeza removeu os três caminhos do lote A registrados no manifesto. A medição imediatamente posterior mostrou **1.145.933.824 bytes** livres a mais em C:. Os três caminhos do lote B continuam presentes com os tamanhos do manifesto. O backup histórico de **22.259.601.408 bytes** manteve o SHA-256 original. A cópia em D: tem **26.003.136.512 bytes** e foi concluída em **429 s**. [Limpeza](../artifacts/argila-retroactive-2026-12-11/cleanup-a.json) · [Backup independente](../artifacts/argila-retroactive-2026-12-11/backup.json) · [Cópia consistente](../artifacts/argila-retroactive-2026-12-11/copy.json).

O inventário indexado das duas famílias levou **1,12 s** na cópia real. A auditoria explícita levou **1.610,58 s** e examinou **294 nós**. Havia 40 comprovantes, com mundo verificado em 17 cortes, incompatível em 129 e desatualizado em 140 e 141 por divergência no componente assinado do snapshot. As 20 dinâmicas com comprovante ficaram em `dependencies_unverified`. A sonda direta da aplicação em leitura retornou `recovery_pending` em 140 e 141, com GER e potencial observados 70 na amostra, estimativas da Comparação omitidas e Scouting bloqueado. [Custo inicial](../artifacts/argila-retroactive-2026-12-11/inventory-timing.json) · [Auditoria](../artifacts/argila-retroactive-2026-12-11/review-before.json) · [Sonda direta](../artifacts/argila-retroactive-2026-12-11/guards-before.json).

A suíte completa executou 904 casos de Python, com 881 aprovados e 23 pulados. A compilação TypeScript conferiu o bundle candidato e os 179 testes de frontend passaram. O teste inicial do bundle escreveu no checkout servido pelo processo ativo. O bundle candidato foi guardado na bancada e o arquivo servido foi restaurado a partir de `1e739bf`, com o hash conferido em `/app.js`. O TypeScript corrigido permanece na árvore de trabalho. [Regressões Python](../artifacts/argila-retroactive-2026-12-11/python-suite.log) · [Hashes do pacote candidato](../artifacts/argila-retroactive-2026-12-11/candidate-sha256.json).

A prévia atual da cópia manteve **quatro cortes de mundo, 21 de dinâmica e zero dependentes armazenados fora do plano**. O SHA-256 revisado é `55374d0515e626a7cb67a56e7c3f048dc1544cd06517ccd758c5c908d08a3c89`. Às 09:45, C: tinha **53.026.320.384 bytes** livres para a reserva de **54.606.586.675 bytes** da origem até o corte 148. [Prévia assinada](../artifacts/argila-retroactive-2026-12-11/preview.json).

Os logs operacionais registraram uma parada às 12:39 e nova abertura às 12:58, por atividade externa a esta execução. O watcher importou o corte 149, de 17/10/2026 na carreira, elevando a contagem para 148 snapshots. O verificador recalculou a prévia desse checkpoint em SQLite somente leitura. O plano operacional passou a **cinco cortes de mundo, 22 de dinâmica e zero dependentes armazenados fora do plano**, com hash `f658436ee6c424fcff5ba24ed8764be619b97df12183d0e88b73445d3bad6cb9`. A reserva seletiva subiu para **54.744.048.844 bytes** e o déficit observado às 12:59 foi de **20.741.592.268 bytes** em C:. A bancada conserva a revisão capturada até 148. [Prévia após a nova importação](../artifacts/argila-retroactive-2026-12-11/operational-preview-after-import.json) · [Capacidade da origem](../artifacts/argila-retroactive-2026-12-11/operational-capacity.json).

Na cópia, duas publicações da Comissão retornaram prontas com MatchStats completo e conteúdo gravado. A amostra anterior à recuperação registrou 84 linhas em `match_stat_exports`, 2.377 linhas de jogadores detalhadas, 24 resultados Hub, seis lotes de acumulados Hub, 1.051.552 linhas em `season_stat_states` e 1.717 relatórios no cache. São contagens das tabelas, com critérios diferentes dos contadores de estado do Atlas. [Sonda observada](../artifacts/argila-retroactive-2026-12-11/observed-consumers-before.json).

A conferência dos maiores artefatos remanescentes identificou bancos reconciliados, origens da publicação, referências e prefixos de recuperação e de comprovantes. Esses arquivos conservam dependências já registradas. A limpeza efetiva se limita ao lote A.

A primeira aplicação isolada foi confirmada em **1.296,30 s**, no mesmo escopo da prévia. Foram verificados 42 nós e o arquivo de reversão terminou essa etapa com **1.936.912.384 bytes** e estado `committed`. A cópia passou a retornar `ready` em 140 e 141, com provas de mundo e dinâmica verificadas. A Comparação voltou a fornecer duas estimativas na amostra e o Scouting voltou a responder com o modelo disponível. GER e potencial do FC26 permaneceram 70 para o jogador amostrado. O relatório de Comissão com MatchStats completo continuou disponível. [Aplicação](../artifacts/argila-retroactive-2026-12-11/applied.json) · [Sondagem após a aplicação](../artifacts/argila-retroactive-2026-12-11/guards-applied.json).

A comparação direcionada após o commit confirmou as mesmas contagens e SHA-256 anteriores em `match_stat_exports`, `match_player_detailed_stats`, `hub_match_results`, `hub_season_stat_batches`, `season_stat_states` e `technical_commission_report_cache`. [Hashes das tabelas protegidas](../artifacts/argila-retroactive-2026-12-11/observed-consumers-after.json).

A conferência integral comparou **90 tabelas** por contagem, esquema e SHA-256 de linhas ordenadas e confirmou igualdade com a cópia anterior à recuperação. A checagem `integrity_check` retornou `ok` e `foreign_key_check` não retornou ocorrências. A prévia de reversão retornou `restore_ready` em **1.070,91 s**. [Antes da aplicação](../artifacts/argila-retroactive-2026-12-11/observations-before.json) · [Após a aplicação](../artifacts/argila-retroactive-2026-12-11/observations-after.json) · [Prévia da reversão](../artifacts/argila-retroactive-2026-12-11/undo-preview.json).

A reversão terminou em **3.037,45 s** e o arquivo em F: registrou `restored`. O executor comparou as linhas restauradas com o arquivo e conferiu suas referências. A nova auditoria comparou os resultados integralmente com os da auditoria anterior à aplicação e recuperou os mesmos vereditos. 140 e 141 voltaram a `recovery_pending`, com mundo `stale` e dinâmica `dependencies_unverified`. A Comparação e o Scouting voltaram a omitir os derivados desse escopo. Os dados observados e o relatório publicado da Comissão continuaram disponíveis na sonda. [Reversão](../artifacts/argila-retroactive-2026-12-11/restored.json) · [Comprovantes originais reavaliados](../artifacts/argila-retroactive-2026-12-11/review-restored.json) · [Sonda após a reversão](../artifacts/argila-retroactive-2026-12-11/guards-restored.json).

A reaplicação terminou em **1.156,81 s**, verificou os 42 nós e gravou um segundo arquivo de reversão com estado `committed`. A consulta isolada retornou a `ready` em 140 e 141, com Comparação, Scouting e Comissão disponíveis conforme as respectivas provas. A alocação NTFS medida foi de **26.003.259.392 bytes** para a cópia em D: e **3.873.824.768 bytes** para os dois arquivos em F:. O backup histórico separado em D: conserva **22.259.601.408 bytes**. [Reaplicação](../artifacts/argila-retroactive-2026-12-11/resumed.json) · [Sonda após a reaplicação](../artifacts/argila-retroactive-2026-12-11/guards-resumed.json) · [Alocação física](../artifacts/argila-retroactive-2026-12-11/physical-allocation.json).

A conferência final da reaplicação confirmou novamente os hashes, contagens e esquemas das 90 tabelas. O SQLite retornou `ok` em `integrity_check` e zero ocorrências em `foreign_key_check`. A execução de bancada encerrou com código zero. Os dois arquivos de reversão permanecem em F: com os hashes calculados após o uso. A sonda HTTP isolada inicial excedeu o limite de 240 s no disco de bancada. Os resultados reais de consumidor deste relatório são dos serviços executados contra a cópia com escrita SQLite bloqueada. [Conferência final da bancada](../artifacts/argila-retroactive-2026-12-11/observations-resumed.json) · [Hashes dos arquivos de reversão](../artifacts/argila-retroactive-2026-12-11/undo-archives-sha256.json).

Às 14:43 de 11/12/2026, o ARGILA operacional mantinha o corte **149**, **148 snapshots** e **40 comprovantes**. C: tinha **48.610.287.616 bytes livres** para uma reserva de **54.744.048.844 bytes**, com déficit de **6.133.761.228 bytes**. A aplicação operacional segue sujeita a autorização própria, à capacidade e a uma bancada atualizada para o escopo de 149. A validação da instância operacional por API e interface tem autorização separada. O Storage v2 permanece congelado. [Capacidade final](../artifacts/argila-retroactive-2026-12-11/operational-capacity-final.json).

```powershell
$AtlasWork = 'D:/Atlas-ARGILA-Cycle11-Recovery/argila-working.sqlite3'
$AtlasEvidence = 'backups/atlas-storage-retirement-2026-12-11/recovery-current'
$AtlasSettings = 'backups/atlas-storage-retirement-2026-12-11/argila-settings.json'
$AtlasUndo = 'F:/Atlas-ARGILA-Cycle11-Undo/argila-through-148-undo.sqlite3'
python -B -m scripts.audit_derived_states --database $AtlasWork --career-id 1 --snapshot-id 148 --settings $AtlasSettings --review-legacy --output (Join-Path $AtlasEvidence 'review-148-reproduced.json')
python -B -m scripts.recover_derived_states --database $AtlasWork --career-id 1 --snapshot-id 148 --settings $AtlasSettings --archive $AtlasUndo
```

O comando `--review-legacy` grava o cadastro de revisão. Executá-lo com caminho explícito em banco A offline, com autorização para escrever nesse banco. Para aplicar o plano, conferir o escopo da prévia e passar o seu hash em `--apply --expected-plan-sha256`. Antes de restaurar, executar `--restore` sem `--apply` para validar o arquivo. Com a reversão aplicada, a revisão de leitura pode confirmar de novo as pendências dos comprovantes originais. Uma segunda aplicação exige nova prévia e outro arquivo de reversão.

### Reinício operacional, sujeito a autorização separada

1. Conferir os resultados de bancada, a capacidade, os arquivos do pacote candidato e a revisão do ARGILA. Registrar o caminho do interpretador e o PID do listener em 8765. Preservar o estado das filas, o pacote parcial e o backup.
2. Na janela aprovada, encerrar pela rota usada pelo launcher e esperar a saída do listener confirmado. Conferir que não há escritores do Atlas e que os exports e journals estão no estado registrado para a janela.
3. Reiniciar pela raiz do checkout com os hashes aprovados. Os dois logs mais recentes do launcher registraram `C:/Python312/python.exe`. Confirmar esse caminho para o PID da janela. Com o interpretador registrado, usar os comandos abaixo.

   ```powershell
   Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8765/api/shutdown' -ContentType 'application/json' -Body '{}'
   Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue
   # Depois de confirmar a parada e as condições da janela
   # Aplicar o procedimento de publicação explícita do bundle abaixo.
   & 'C:/Python312/python.exe' -B .\run.py --workspace ws_f5151a33099c --port 8765 --no-browser
   ```

4. Em outro PowerShell, confirmar o novo PID de 8765, a linha de comando e a versão dos arquivos carregados. Usar `/api/status` para confirmar o workspace, a contagem de cortes, a revisão e a retomada do watcher. Conferir Perfil normal e `?derived=stored`, Comparação e Elenco observado em 140 e 141, um corte de controle e um relatório publicado. Na interface, verificar que o aviso corresponde à resposta e os campos observados continuam presentes. Um corte pendente pode passar de `not_audited` a `stale` após revisão autorizada do próprio banco.
5. Se a janela exigir retorno, encerrar o processo candidato pelo mesmo POST e confirmar a liberação de 8765. Abrir o checkout de retorno preparado a partir de `1e739bf` com o mesmo interpretador e os mesmos parâmetros. O checkout de retorno preserva modificações paralelas no checkout atual. A proteção legada ficará indisponível nesse código. Usar as consultas observadas até liberar novamente o candidato. Confirmar workspace, corte, importação e filas pelo status. Uma restauração de dados exige autorização e janela próprias.

### Publicação explícita do bundle

O `outFile` do TypeScript apontava para `atlas/static/app.js`. Tanto `npm run build` quanto a chamada direta ao `tsc` no launcher escreviam o arquivo lido pelo servidor a cada requisição. Uma compilação na árvore do listener podia, portanto, trocar o JavaScript em execução. O destino padrão agora é `frontend/.build/app.js`, o `check` continua compilando em diretório temporário e o launcher serve o bundle distribuído que está no checkout.

1. Registrar o SHA-256 servido em `/app.js` e em `atlas/static/app.js` antes da validação. Executar `npm --prefix frontend run build` e `npm --prefix frontend test`. Conferir que os dois hashes operacionais permanecem idênticos aos respectivos valores iniciais.
2. Em uma janela de publicação aprovada, com o listener encerrado, conferir `Get-FileHash -Algorithm SHA256 frontend/.build/app.js` com a revisão aprovada. Guardar o bundle anterior ou identificar o checkout de retorno. Publicar com `Copy-Item -LiteralPath frontend/.build/app.js -Destination atlas/static/app.js`, verificar o hash gravado e executar `npm --prefix frontend run check`.
3. Depois da reabertura aprovada, comparar o SHA-256 da resposta de `/app.js` com o do artefato publicado. Se divergir, investigar o diretório servido e a revisão antes de liberar a interface.

## Homologação operacional do ARGILA no corte 149

O [encerramento das bancadas](atlas-storage-retirement.md) registra o acervo privado e a resolução de caminhos históricos. O plano abaixo é evidência do corte 149. O avanço do ARGILA exige nova prévia antes da aplicação operacional.

Em 11/12/2026, o PID `30256` servia `127.0.0.1:8765` com `C:/Python312/python.exe` 3.12.1 e Atlas 1.2.7. A linha de comando confirmou `run.py` no checkout operacional. O log do startup e as APIs identificaram `ws_f5151a33099c`, carreira 1, Plymouth Argyle. A versão anunciada é comum às revisões. A tabela de guarda criada no restart e o comportamento das rotas identificam o backend corrigido em execução. O processo serve o JavaScript diretamente do checkout. O SHA-256 servido, o arquivo estático e o candidato isolado coincidiram em `a3b7e932c0f7c057474379e31d2b1d433d8eb7f8be9864c72b434c477b4f4627` antes e depois da validação. A compilação direta por `tsc` também preservou o hash e o timestamp de escrita do bundle servido. O commit de isolamento altera o próximo startup e o destino de futuras compilações. [Evidências consolidadas](evidence/argila-operational-149.json).

O watcher avançou `lastScanAt`. O ARGILA manteve os 148 snapshots e o último corte ID 149 de 17/10/2026. Na verificação final da fila, não havia snapshot `ready`. A Comissão manteve sete resultados automáticos `ready`. O replay mantém um registro `queued` e dois `running`, com últimas atualizações em novembro. Esses registros não comprovam jobs em execução. A revisão retroativa era `-1`, com 147 registros de mundo e 147 de dinâmica ainda sem veredito publicado. A checagem de leitura identifica a condição como `not_audited`. A prévia independente verificou os comprovantes e identificou as causas precisas, com mundo `stale` em 140 e 141 e dependências dinâmicas sem comprovação. Em 149, o mundo está ausente e a dinâmica permanece pendente por dependência do histórico. A revisão do cadastro operacional exige uma escrita explícita e fica incluída na janela da recuperação.

| Consumidor | Resultado observado |
| --- | --- |
| Perfil | HTTP 200 em 140, 141 e 149 no modo armazenado. O Perfil padrão em 140 também retornou 200 e `recovery_pending`. GER, potencial e sete linhas oficiais na amostra permaneceram disponíveis. |
| Comparação | HTTP 200 nos três cortes. Mercado Atlas ausente para os dois jogadores amostrados. Salário e sua origem permaneceram disponíveis. |
| Scouting | `scouting_board` interrompeu com `HistoricalRecoveryPending` nos 22 cortes do plano usando a origem em leitura e uma conexão que rejeita geração. O serviço interno carece de rota HTTP própria nesse checkout. |
| Financeiro | Elenco completo HTTP 200 em 140 e 149, com 31 jogadores e zero estimativas do modelo dinâmico em cada corte. Livro do clube HTTP 200, com estado de configuração e dados de navegação próprios. |
| MatchStats, Hub e Comissão | Diagnóstico de captura HTTP 200. O status manteve 83 exports de MatchStats, 79 vinculados e quatro pendentes. A Comissão retornou HTTP 200, `ready`, `complete` e relatório publicado para a fixture 468240 no corte 148. |

Os hashes de comprovantes, linhas detalhadas de MatchStats, recibos Hub e acumulados do corte 149 permaneceram iguais entre as sondas iniciais e finais. A contagem de relatórios ficou estável. O checkpoint SQLite principal permaneceu igual, com zero bytes pendentes no WAL quando medido. As sondas usaram GET e não iniciaram nova geração, revisão ou fila. [Evidência HTTP](../artifacts/argila-operational-closeout-2026-12-11/http-current.json) · [Escopo e hashes observados](../artifacts/argila-operational-closeout-2026-12-11/consumer-additional.json).

### Timeout e custo da guarda

O startup do listener operacional levou aproximadamente 4,8 s entre a primeira linha e a abertura da porta, incluindo 3,85 s da compilação antiga. Nas sondas seriais, os Perfis armazenados responderam em 5,87–6,55 s, a Comparação em 0,52–0,56 s e o Perfil padrão repetido em 5,30 s. Sondas sobrepostas atingiram 25,21–47,56 s nos logs do listener. Outra chamada ao Perfil padrão passou de 25 s e encerrou no servidor em 34,19 s. Os logs anteriores já registravam 21,87–24,53 s em algumas consultas semelhantes ao Perfil 140.

Na chamada instrumentada em C: com SQLite em leitura, o Perfil levou 4,60 s, dos quais 4,29 s em `sqlite3.Connection.execute`. A apresentação e serialização levaram 0,43 s. A chamada direta que inclui a guarda e a consulta à estimativa armazenada levou 4,6 ms. O timeout de 240 s da bancada ocorreu antes dos cabeçalhos HTTP. A medição sustenta uma latência concentrada na consulta ao banco e sensível à sobreposição de leituras. C: e F: são SSDs SATA. D: é um dispositivo SATA independente cujo tipo de mídia o Windows não identificou. O timeout histórico em D: ainda carece de atribuição conclusiva ao dispositivo ou à contenção. As medições dispensam uma correção na guarda nesta etapa. [Perfil em C:](../artifacts/argila-operational-closeout-2026-12-11/profile-timing-C.json) · [Repetição do Perfil HTTP](../artifacts/argila-operational-closeout-2026-12-11/profile-default-retry.json).

Depois do rollback, uma nova sonda do mesmo Perfil em D:, com listener isolado e SQLite imutável, retornou HTTP 200 e `ready` em 70,75 s. O listener iniciou em 6,4 ms. A chamada direta logo depois levou 4,51 s, com 4,11 s em `sqlite3.Connection.execute`, 24,6 ms na sonda da guarda com a estimativa armazenada e 0,43 s de apresentação e serialização. A diferença entre a primeira leitura e a repetição é compatível com espera de E/S que cai quando os dados entram em cache. As bancadas de C: e D: estavam em estados distintos de recuperação, e a contenção no evento anterior de 240 s não pôde ser reconstituída. [Sonda HTTP e instrumentação em D:](../artifacts/argila-operational-closeout-2026-12-11/profile-timing-D.json).

### Escopo e procedimento da futura janela

A prévia calculada novamente contra a origem em SQLite imutável, com checkpoint estável, reproduziu o hash `f658436ee6c424fcff5ba24ed8764be619b97df12183d0e88b73445d3bad6cb9`. Os cortes de mundo são `128, 129, 140, 141, 149`. Os de dinâmica, em ordem causal, são `128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 143, 140, 141, 142, 144, 145, 146, 147, 148, 149`. O incremento de 149 são dois nós ausentes, um de mundo e outro de dinâmica, com dependências do mundo 149 e da dinâmica 148. O plano preserva zero dependentes armazenados fora do escopo de substituição. Os 450.891 estados dinâmicos e 63 mil linhas de mundo a arquivar continuam os mesmos, pois o corte 149 chegou sem saídas derivadas. O pacote original arquivado validou o ID externo `20261211T155806Z-42ca50185254f602` e o hash `c3c40bd7cefd2e6e668a8bb9cc4eb7faf50f7d9a7203a50a07d8aa10c30bf864`. [Prévia recalculada](../artifacts/argila-operational-closeout-2026-12-11/current-plan.json).

#### Bancada incremental até 149

A bancada recuperada em D: foi reutilizada em uma transação revertida ao final. O importador leu o pacote original, preservando a origem. Após conciliar caminho e horário locais de importação na transação, cada componente dos insumos de mundo e dinâmica coincidiu com o operacional, incluindo 14 exports MatchStats selecionados. A contagem operacional de cache da Comissão era uma entrada maior que a da bancada. O cache não integra os insumos de mundo ou dinâmica. O ensaio comprova a equivalência das dependências do escopo de 149.

A importação e a comparação de insumos terminaram em 123,14 s. A prévia incremental terminou em 498,86 s e selecionou apenas mundo e dinâmica de 149. Em 965,69 s, os dois nós estavam verificados, com 44 nós conferidos na cadeia, 21.471 estados dinâmicos novos e zero dependentes armazenados fora do plano. O rollback dos derivados levou 0,70 s e conservou as 21.471 linhas observadas de 149 na transação. O rollback externo também retirou a importação de 149 da bancada.

A checagem final do executor encontrou o WAL ainda presente antes de fechar a última conexão e retornou código 1. Uma checagem independente após o fechamento confirmou a bancada novamente no corte 148, com 42 comprovantes, revisão 5, arquivo principal estável e journals vazios ou ausentes. Os SHA-256 dos dois arquivos de reversão em F: coincidiram com os registros anteriores. Este ensaio valida o rollback transacional do incremento. O exercício persistente de recuperação, arquivo de reversão e reaplicação permanece registrado até 148. [Importação, geração, rollback e conferência dos arquivos](../artifacts/argila-operational-closeout-2026-12-11/increment-through-149.json).

| Volume | Reserva confirmada para o plano de 149 |
| --- | ---: |
| C: trabalho e margem | 54.744.048.844 bytes |
| F: arquivo de reversão novo e margem | 28.675.454.156 bytes |
| D: cópia de segurança consistente e independente, em caminho novo | 26.068.594.688 bytes lógicos, com espaço disponível a reconfirmar |

O cálculo para outra bancada integral em D: exigiria 80.812.643.532 bytes livres e tinha déficit de 23.819.412.684 bytes na coleta. A reserva para o backup atualizado cabe isoladamente em D: com a reversão em F:. O backup histórico em D: e os dois arquivos de reversão de 148 em F: têm caminhos próprios e devem ser preservados. A recuperação permanece condicionada ao preflight operacional, ao backup atualizado verificado e à autorização específica.

Os parâmetros de referência da janela são os seguintes. Confirmar identidade, disponibilidade dos destinos e igualdade das configurações com a prévia imediatamente antes de executar.

```powershell
$AtlasSource = Join-Path $env:LOCALAPPDATA 'ProjectAtlasTracker/workspaces/ws_f5151a33099c/atlas_tracker.sqlite3'
$AtlasSettings = 'backups/atlas-storage-retirement-2026-12-11/argila-settings.json'
$AtlasUndo = 'F:/Atlas-ARGILA-Cycle11-Undo/argila-operational-through-149-undo.sqlite3'
$AtlasPlanSHA256 = 'f658436ee6c424fcff5ba24ed8764be619b97df12183d0e88b73445d3bad6cb9'
```

1. Definir a janela e registrar o listener, outros escritores, fila de snapshots, watcher, Comissão e imports pendentes. Encerrar o Atlas pelo procedimento aprovado. Confirmar o encerramento do listener e dos processos que podem tocar no banco. Manter o backup histórico, a bancada e os dois arquivos de reversão anteriores. Capturar o inventário observado e o inventário de relatórios que citaram estimativas dentro do escopo.
2. Criar o backup consistente via SQLite Backup API num caminho inédito em D:, proposto `D:/Atlas-ARGILA-Operational-149/argila-before-recovery.sqlite3`. Verificar `integrity_check`, `foreign_key_check`, identidade, checkpoint e SHA-256. Confirmar origem, espaço efetivo e a reserva de reversão em dispositivo distinto. O arquivo de reversão proposto é `F:/Atlas-ARGILA-Cycle11-Undo/argila-operational-through-149-undo.sqlite3`. O caminho do backup e o do undo precisam estar livres. Qualquer alteração do corte, das fontes, da configuração ou do hash exige nova prévia e revisão do escopo.
3. Com os gates cumpridos e autorização específica, consultar a prévia com `python -B -m scripts.recover_derived_states --database $AtlasSource --career-id 1 --snapshot-id 149 --settings $AtlasSettings --archive $AtlasUndo`. Aplicar com o mesmo comando acrescido de `--apply --expected-plan-sha256 $AtlasPlanSHA256`. Usar configurações controladas e o banco ARGILA já identificado. Na bancada 148, a aplicação levou 1.296,30 s, a reversão 3.037,45 s e a reaplicação 1.156,81 s. Reservar tempo adicional para backup e validação, com medição específica de 149 registrada à parte.
4. Antes de liberar escritores, exigir 44 nós verificados, zero dependentes armazenados fora do plano, `integrity_check = ok`, zero violações de chave estrangeira e igualdade dos dados observados e relatórios originais. Relatórios cuja fundamentação derivada mudou devem ser sinalizados com os cortes e fontes afetados. Guardar seus originais e eventuais revisões em registros distintos.
5. Em falha após a aplicação, manter Atlas e escritores parados e executar o comando com `--restore`, sem `--apply`, para conferir o arquivo e o estado. Com `restore_ready`, repetir com `--restore --apply` dentro da janela autorizada. Verificar os hashes e o estado de proteção revertido. Se a reversão for recusada, preservar o banco e o pacote para inspeção. Uma recuperação que regrave a origem a partir do backup exige autorização própria.
6. Reabrir somente após o aceite, com o build explícito se requerido pela janela. Confirmar API, página do Perfil e Comparação, disponibilidade de observações e do relatório histórico, funcionamento do watcher e Comissão, além de que a resposta continua vinculada ao ARGILA. Encerrar a janela com os resultados, hashes e os pontos de interrupção exercitados.

### Capacidade e retenção

C: tinha 51.812.683.776 bytes livres na última medição de retenção, com déficit de 2.931.365.068 bytes. D: tinha 56.993.230.848 bytes e F: 61.468.299.264 bytes. Os volumes estão em dispositivos distintos. O preflight seletivo no operacional continua bloqueado. [Preflight e revisão](../artifacts/argila-operational-closeout-2026-12-11/current-preflight.json).

O inventário registra 2.531.794.091 bytes de caches e instalador temporário em C: sujeitos às verificações de uso de cada caminho. O instalador do VS Code pode ser retirado após confirmar o fim da atualização. Os caches de npm, pip, Gradle, Puppeteer, MongoDB, Chrome e Edge são reproduzíveis e exigem encerrar os respectivos consumidores. O repositório Maven pode guardar resultados instalados localmente e ficou fora do lote. O tamanho consolidado desses caches e instalador não cobre sozinho o déficit medido.

Há 7.014.871.325 bytes adicionais para avaliar como transferência de evidência fria de C: para F:. São as bancadas `atlas-cycle6-2026-12-09/direct-native`, `atlas-cycle8-2026-12-10/reconciliacao-captura` e quatro arquivos SQLite de prefixo dos ensaios PERF-04, discriminados no manifesto. Para a transferência, reservar a reversão do ARGILA em F:, confirmar desativação e ausência de handles nos caminhos, validar hashes e reabertura do acervo, remapear as referências e solicitar autorização específica antes de quitar as origens. As duas propostas totalizam 9.546.665.416 bytes lógicos, sujeitos à alocação e às verificações. O lote A antigo já saiu de C: na janela anterior. Os 964.640.768 bytes do lote B seguem protegidos. Esta rodada recuperou zero bytes. [Manifesto de retenção atualizado](../artifacts/argila-operational-closeout-2026-12-11/retention-current.json).

## Plano operacional do ARGILA no corte 151

O ARGILA avançou para o corte 151, com data de carreira 18/10/2026, 150 snapshots e 40 comprovantes armazenados. A prévia usou o banco em leitura, conferiu o pacote original e preservou zero dependentes armazenados fora do escopo. O SHA-256 lógico do plano é `c35a9087710810c7b62383c766015483a63bbccf1eb7c50a16da5bd9c55bae2a`. [Prévia completa](../backups/atlas-storage-retirement-2026-12-11/recovery-current/preview-151.json).

| Família | Cortes no plano |
| --- | --- |
| Mundo | `128, 129, 140, 141, 149, 150, 151` |
| Dinâmica em ordem causal | `128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 143, 140, 141, 142, 144, 145, 146, 147, 148, 149, 150, 151` |

A origem tinha 26.199.732.224 bytes após a limpeza. A reserva atualizada é de **55.019.437.670 bytes em C:** e **28.819.705.446 bytes em F:**. A prévia repetida no corte 151 manteve o mesmo hash mesmo com a variação de 8 KiB na alocação lógica. O executor recalcula os valores no SQLite antes de escrever. Se o corte, o hash da prévia, a identidade, os insumos ou o espaço mudarem, interromper a janela e atualizar o plano. [Prévia repetida](../backups/atlas-storage-retirement-2026-12-11/recovery-current/recheck-151.json).

O backup histórico de 126 cortes em D: não estava mais no caminho documentado na pré-checagem. O operador autorizou a limpeza após validar um novo backup independente do corte atual. O SQLite Backup API produziu `D:/Atlas-ARGILA-Operational-Recovery-2026-12-11/argila-before-recovery-cut-151.sqlite3`, com 26.199.724.032 bytes e SHA-256 `2b8df8d331c4587c37138f8bc3ae41469d6ec3b1b57b8d8fcd3176e0d4dc7bfe`. A cópia bit a bit em A: teve o mesmo hash e passou em `integrity_check` e `foreign_key_check`. O arquivo de D: foi selado antes da exclusão e a cópia em A: é a única usada para escrever durante a homologação. [Evidência do backup](../backups/atlas-storage-retirement-2026-12-11/recovery-current/backup-151.json).

Na bancada do corte 151, a aplicação em WAL levou **18 min 20 s**, verificou **48 nós** e confirmou zero dependentes invalidados fora do escopo. A prévia da reversão retornou `restore_ready` em **2 min 13 s**. O executor restaurou o banco de bancada em **6 min 17 s** e registrou `restored` no arquivo de reversão em F:. Os tempos foram medidos na bancada, em dispositivo diferente do banco em produção, e excluem as conferências antes e depois de aplicar. [Execução na bancada](../backups/atlas-storage-retirement-2026-12-11/recovery-current/rehearsal-151.json).

Na checagem posterior à reversão, os hashes das tabelas revertidas coincidiram com os estados originais registrados no arquivo de reversão. Os hashes das dez consultas sobre dados observados também coincidiram com o backup. O SQLite da bancada restaurada retornou `integrity_check = ok` e zero violações de chave estrangeira. A verificação dos comprovantes reproduziu a prévia original. O arquivo de reversão da bancada tem SHA-256 `47dc1bea8dace292d986f52eae1cd244deffa1757de4e00fa7c481fa778f4e95`. [Verificação posterior à reversão](../backups/atlas-storage-retirement-2026-12-11/recovery-current/rehearsal-151.json).

Às 19:55 de 11/12, C: tinha **77.157.392.384 bytes livres** e F: tinha **58.524.745.728 bytes livres**, com margens de **22.137.954.714** e **29.705.040.282 bytes**, respectivamente. C:, D: e F: foram verificados como dispositivos distintos. O corte, o hash do plano, a identidade do backup e a ausência do novo arquivo de reversão operacional foram reconferidos. O Atlas seguia ativo, com o watcher avançando e a Comissão respondendo. A janela operacional aguarda autorização. [Preflight final](../backups/atlas-storage-retirement-2026-12-11/recovery-current/operational-final-gates-151.json).

### Parâmetros da janela de aplicação

```powershell
$AtlasSource = Join-Path $env:LOCALAPPDATA 'ProjectAtlasTracker/workspaces/ws_f5151a33099c/atlas_tracker.sqlite3'
$AtlasSettings = 'backups/atlas-storage-retirement-2026-12-11/argila-settings.json'
$AtlasUndo = 'F:/Atlas-ARGILA-Cycle11-Undo/argila-operational-through-151-undo.sqlite3'
$AtlasPlanSHA256 = 'c35a9087710810c7b62383c766015483a63bbccf1eb7c50a16da5bd9c55bae2a'
```

1. Em janela autorizada, encerrar o Atlas pelo procedimento normal e confirmar que o listener e todos os escritores terminaram. Registrar frente de importação, fila da Comissão, PID, versão, identidade do banco, configuração e corte. Confirmar o backup independente e os dois volumes de reserva. Usar um destino de reversão que ainda não exista.
2. Executar a prévia passiva com `python -B -m scripts.recover_derived_states --database $AtlasSource --career-id 1 --snapshot-id 151 --settings $AtlasSettings --archive $AtlasUndo`. Conferir o hash e o escopo desta página. Aplicar somente na janela e com autorização específica, acrescentando `--apply --expected-plan-sha256 $AtlasPlanSHA256`.
3. Antes de reabrir, exigir 48 nós verificados, zero dependentes invalidados fora do plano, `integrity_check = ok`, zero violações de chave estrangeira e igualdade dos dados observados e relatórios originais. Depois da reabertura, conferir o ARGILA, watcher, importador, Perfil, Comparação e Comissão.
4. Se precisar reverter, manter a instância e escritores parados. Executar o mesmo comando de prévia com `--restore`. Com `restore_ready`, repetir com `--restore --apply`. Confirmar que o arquivo registra `restored`, que as evidências originais voltaram e que os valores observados permaneceram estáveis. Se a prévia de reversão recusar o estado encontrado, preservar banco e arquivos para inspeção. A restauração integral a partir do backup exige uma decisão específica.
