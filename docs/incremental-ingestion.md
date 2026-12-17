# Pipeline incremental de captura e importação

O fluxo está implementado e foi observado em operação em H. No launcher normal
com H publicado, o servidor e o watcher ficam no processo principal. Um processo
filho persistente importa os snapshots. `--scan` e `--import-snapshot` executam
a ingestão explícita no processo do launcher. `--authority-lab` seleciona um
registro isolado e usa o importador no processo do launcher. [Pontos de entrada](../run.py) · [H-168](evidence-index.md#operação-no-workspace)

```mermaid
flowchart TD
    A["Lua fecha manifesto, move pacote para ready e escreve READY"] --> B["Watcher lê a raiz da sessão e chama o worker H"]
    B --> C["Worker confere raiz e admissão da época anexada"]
    C --> D["Descobre diretórios marcados e valida os pacotes"]
    D -->|"Inválido"| G["Registra erro e encaminha para failed"]
    D -->|"Válido"| E["Agrupa por fingerprint e ordena o lote"]
    E --> F{"ID externo ou hash já existe?"}
    F -->|"Sim"| J["Arquiva como duplicado"]
    F -->|"Não"| I{"Identidade admitida?"}
    I -->|"Aprovação pendente"| P["Mantém em ready"]
    I -->|"Admitida"| T["Abre transação e grava dados do snapshot"]
    T --> X{"Prefixo de IDs e hashes compatível?"}
    X -->|"Sim"| U["Reusa identidades do cache ou checkpoint"]
    X -->|"Ausente ou divergente"| V["Reconstrói identidades do prefixo"]
    U --> W["Grava corte, recompõe sufixo quando necessário e salva checkpoint"]
    V --> W
    W --> S["Resequencia, registra partidas concluídas e confirma commit"]
    T -->|"Falha pré-commit"| R["Reverte a transação: retry se lock, failed para erro do pacote"]
    S --> Q["Leitor da geração vigente pode consultar o corte confirmado"]
    S --> K["Finaliza identidade do perfil e move o pacote"]
    G --> Z["Worker devolve resultados da varredura"]
    J --> Z
    P --> Z
    R --> Z
    K --> Z
    Z --> H["Processo principal varre Hub e MatchStats e pode promover vínculo"]
    H --> M["Frontend consulta estado e refaz leituras conforme a seleção"]
```

O diagrama mostra os caminhos normais de uma varredura. Uma falha do worker ou
de uma etapa pós-commit pode interromper a devolução do resultado. As regras
dessas falhas estão abaixo.

No Windows, notificações do diretório de saves acordam o watcher para ler
informações do save após estabilização. A descoberta de snapshots usa a
varredura de `ready`. [Laço e notificações](../atlas/watcher.py#L42)

## Contrato por etapa

| Etapa | Responsável | Entrada, saída e garantia |
| --- | --- | --- |
| 1. Captura | Lua incorporado em [AutoCapture](../exporter/FC26_AutoCapture_v1.1.1.lua#L2080) e [Snapshot avulso](../exporter/FC26_Snapshot_v1.1.0.lua) | Fecha o manifesto, move o diretório e escreve `READY`. O pacote capturado é a saída do exportador. O recibo Hub e o pacote MatchStats têm seus próprios arquivos e marcadores. |
| 2. Descoberta e admissão | `HotFolderWatcher._run`, `scan_once`, `StorageImportWorker.scan`, `_serve`, `SnapshotImporter.import_ready_root` | O watcher consulta a raiz do perfil em cada varredura, em geral a cada 3 s ou quando acordado. O filho recebe a raiz pelo pipe, confirma que ainda é a configurada e segura a admissão da época enquanto varre. Só subdiretórios imediatos de `ready` com `READY` entram no lote. O processo pai aguarda o worker antes de adquirir sua própria admissão. [Watcher](../atlas/watcher.py#L108) · [worker](../atlas/storage_import_worker.py#L12) · [descoberta](../atlas/importer.py#L128) |
| 3. Identificação e hash | `SnapshotValidator.validate`, `_content_hash` | Lê `READY`, `manifest.json`, metadados de identidade e ordem, tamanhos, contagens e colunas conforme o [contrato de snapshot](../schemas/FC26_CareerTracker_Snapshot_Contract_v1.2.0.json). A saída é `ValidatedSnapshot` com avisos e SHA-256 calculado localmente nos nomes ordenados e bytes dos arquivos declarados e presentes. `manifest.json`, `manifest.csv` e `export_log.txt` ficam fora desse hash. [Validador](../atlas/manifest.py#L98) · [hash](../atlas/manifest.py#L271) |
| 4. Sequência do lote | `SnapshotImporter.import_ready_root`, `ValidatedSnapshot.ordering_key` | Agrupa os pacotes já validados por fingerprint candidato. Ordena cada grupo por temporada, data, contadores de fixtures concluídas gerenciadas e globais, hora UTC e ID na chave de ordenação do manifesto. A ordem persistida da carreira usa `_chronological_snapshots` com o ID externo gravado no banco como desempate final. [Lote](../atlas/importer.py#L128) · [chave](../atlas/manifest.py#L46) · [ordem persistida](../atlas/importer.py#L561) |
| 5. Deduplicação e identidade | `SnapshotImporter.import_validated`, `_resolve_career`, `CareerIdentityGuard.inspect_snapshot` | Procura em toda a geração o ID externo **ou** o hash de conteúdo. Cada campo tem unicidade no SQLite e a colisão concorrente reconhecida volta pela consulta de duplicidade. Um pacote novo passa pelo guard do perfil ativo. `pending` mantém o pacote em `ready` para decisão em Setup. [Importador](../atlas/importer.py#L163) · [unicidade](../atlas/db.py#L54) · [guard](../atlas/career_identity.py#L104) |
| 6. Transação por snapshot | `SnapshotImporter.import_validated`, `Database.transaction`, `HybridDatabase.transaction` | `BEGIN IMMEDIATE`, sob a guarda de escrita. Identidade no SQLite, snapshot, arquivos, metadados, estados, checkpoint H, ordem e registro local de partidas concluídas são confirmados juntos. A transação de uma pasta pode confirmar antes de outra pasta do mesmo lote. [Escrita](../atlas/importer.py#L179) · [transação SQLite](../atlas/db.py#L1806) · [adaptador H](../scripts/atlas_cycle6_hybrid.py#L121) |
| 7. Checkpoint e reuso | `HybridImporter._persist_player_states`, `load_identity_checkpoint`, `save_identity_checkpoint` | O prefixo é a lista ordenada `(snapshot_id, content_hash)` anterior ao novo corte. O cache fica por carreira no mesmo worker. A próxima opção é `experiment.identity-prefix-v1:{career_id}`, com escopo e identidades por EA ID. A lista inteira deve coincidir. Checkpoint ausente ou com escopo divergente causa releitura do prefixo com `_source_cut`. Ao gravar o checkpoint, o escopo inclui o novo corte e o sufixo refeito. [Importador H](../scripts/atlas_cycle6_hybrid.py#L127) · [checkpoint](../scripts/storage_player_states_prototype.py#L171) |
| 8. Apêndice ou inserção retroativa | `_persist_player_states`, `append_identity_batches`, `_resequence` | No apêndice, H grava as observações estáticas do novo corte e referencia versões existentes quando fingerprint e conteúdo coincidem. A inserção retroativa recompõe observações e identidades daquele corte em diante, ajusta a sequência H e remove versões órfãs da carreira. O resequenciamento comum atualiza `import_sequence` e `same_day_sequence`, registra mudanças de ordem aplicáveis, invalida a dinâmica desde o primeiro corte afetado e recalcula a vida das entidades. [H](../scripts/atlas_cycle6_hybrid.py#L133) · [reuso de versões](../scripts/storage_player_states_prototype.py#L202) · [cronologia](../atlas/importer.py#L569) · [comprovantes](../atlas/derived_receipts.py) |
| 9. Resultado e visibilidade | `finalize_after_commit`, `_move_imported`, `HotFolderWatcher.scan_once`, `AppState.status` | Finalização da identidade do perfil, movimentação da pasta e evento de importação vêm após o commit. O corte persistido passa a integrar a geração publicada quando o commit ocorre no arquivo autoritativo. A época fica igual. `Authority.switch` publica **gerações** em uma transação diferente, com admissão e paridade próprias. [Finalização](../atlas/importer.py#L192) · [autoridade](../scripts/atlas_cycle9_authority.py#L125) · [estado HTTP](../atlas/server_state.py#L94) |
| 10. Consumidores | `MatchStatsImporter.scan_once`, `_promote_hub_links_locked`, `AutomaticMatchReportWorker` e polling HTTP | Após o retorno da varredura de snapshots, o processo principal executa a etapa de Hub/MatchStats, mesmo com lote vazio. Um vínculo provisório pode ser promovido se uma observação posterior da mesma carreira, temporada e fixture confirmar placar e conclusão. O retorno bem-sucedido do filho sinaliza a fila local da Comissão. O frontend pode seguir o corte mais recente ou preservar o histórico escolhido. [Watcher](../atlas/watcher.py#L108) · [promoção](../atlas/match_stats_importer.py#L630) · [fila](../atlas/automatic_match_reports.py) · [polling](../frontend/src/bindings.ts#L712) |

## Resultado em falhas e repetições

| Caso | Comportamento e limite |
| --- | --- |
| Arquivo alterado antes da validação | Tamanho ou contagem divergente do manifesto pode invalidar o pacote. Se o pacote ainda for válido, o validador calcula o hash dos bytes que leu. Mesmo ID externo com hash diferente retorna `duplicate`. Outro ID com o mesmo hash também retorna `duplicate`. IDs e hashes ambos inéditos podem entrar como novo snapshot após o guard. O importador pressupõe estabilidade dos arquivos após `READY`. O código não refaz a conferência de todo o conteúdo no momento da gravação. [Validador](../atlas/manifest.py#L98) · [duplicidade](../atlas/importer.py#L163) |
| Falha antes do commit | Uma falha dentro da transação desfaz snapshot, observações e checkpoint daquela entrada. Lock transitório retorna `retry`, e um erro do pacote na varredura pode mover a pasta a `failed` com `import_error.json`. A rotina recupera de `failed` apenas o caso reconhecido de lock/busy. [Transação](../atlas/db.py#L1806) · [recuperação da fila](../atlas/importer.py#L79) |
| Falha após o commit | O corte já confirmado pode continuar acessível mesmo se a finalização ou a movimentação falhar. Se a pasta continuar em `ready`, nova varredura reconhece a entrada pelo ID/hash. O retorno `imported`, a movimentação e as transações dos consumidores são efeitos distintos. [Importador](../atlas/importer.py#L179) |
| Reinício, pipe quebrado ou época retirada | O worker usa a mesma geração anexada pelo launcher. Em ruptura do pipe, descarta o filho e uma próxima varredura pode iniciá-lo de novo. Em época retirada, o registro recusa escrita e a retomada na época publicada requer reabrir o runtime. Uma chamada sem resposta do filho não tem timeout explícito no pipe. [Worker](../atlas/storage_import_worker.py#L51) · [admissão](../scripts/atlas_cycle9_authority.py#L125) |
| Checkpoint ausente, divergente ou malformado | Ausência e escopo divergente levam à reconstrução do prefixo. JSON ilegível ou estrutura inválida pode lançar exceção no carregador. Recuperação automática desse estado e consistência sob alterações de arquivos após `READY` não foram verificadas. [Checkpoint](../scripts/storage_player_states_prototype.py#L171) |

## Do pacote à leitura

| Marco | Evidência de passagem |
| --- | --- |
| Capturado | Pacote integral com manifesto e marcador emitidos pelo Lua. |
| Descoberto | O worker enumerou a pasta marcada na raiz do perfil. |
| Importado | Um pacote válido foi aceito para a carreira. O registro de snapshot por ID externo/hash no SQLite é a prova persistente do commit. A pasta pode ter sido arquivada depois. |
| Corte persistido | Existe ID interno e sequência na carreira, com as observações e o checkpoint H do commit. |
| Corte publicado | O commit está na geração apontada pelo registro. Uma importação normal não incrementa a época. |
| Disponível na API | O processo leitor consulta a geração anexada, a carreira e o ID de snapshot pedidos. O vínculo e a cobertura MatchStats podem ficar prontos em uma varredura posterior. |

A promoção de vínculo provisório usa a confirmação de fixture e placar no
snapshot posterior. A mesma captura no recibo, no export e no snapshot é
evidência adicional do caso H-168. A consulta de promoção aceita confirmação
posterior sem exigir o mesmo `captureId` no snapshot integral.
[Promoção](../atlas/match_stats_importer.py#L636) · [H-168](evidence-index.md#operação-no-workspace)

Provas existentes: [apêndice, reutilização, retroativo e rollback em H](../tests/test_atlas_cycle6_hybrid.py) ·
[resequenciamento e invalidação](../tests/test_dynamics_import_order.py) ·
[launcher, admissão e reinício](../tests/test_atlas_operational_authority.py) ·
[vínculo de MatchStats](../tests/test_match_stats_pipeline_linkage.py) ·
[operação no corte 168](evidence-index.md#operação-no-workspace).
