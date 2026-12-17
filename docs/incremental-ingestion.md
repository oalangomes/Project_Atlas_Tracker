# Pipeline incremental de captura e importação

Este fluxo descreve o launcher normal de um workspace com H publicado. `--scan` e `--import-snapshot` são operações explícitas de ingestão no processo do launcher. A opção `--authority-lab` usa o registro isolado e segue sua própria admissão. [Pontos de entrada](../run.py) · [Storage V2](storage-v2.md)

```mermaid
flowchart TD
    A["FC26 escreve snapshot e marcador READY"] --> B["Watcher consulta a raiz configurada"]
    B --> C["Worker H obtém admissão na época anexada"]
    C --> D["Valida manifesto, conteúdo e identidade"]
    D -->|"Duplicado"| E["Registra e arquiva como duplicado"]
    D -->|"Aprovação pendente"| F["Mantém pacote em ready"]
    D -->|"Falha do pacote"| G["Registra erro e move para failed"]
    D -->|"Novo e autorizado"| H["Abre transação e grava snapshot"]
    H --> I{"Prefixo de IDs e hashes coincide?"}
    I -->|"Sim"| J["Reusa cache ou checkpoint persistido"]
    I -->|"Não"| K["Reconstrói identidades do prefixo"]
    J --> L["Grava novo corte e recompõe o sufixo se necessário"]
    K --> L
    L --> M["Salva checkpoint, resequencia e confirma commit"]
    M --> N["Move pacote e devolve resultado ao watcher"]
    N --> O["Runtime lê Hub e MatchStats e pode promover vínculo"]
    O --> P["HTTP e frontend consultam corte e cobertura"]
    M --> Q["Leitores da geração veem o corte confirmado"]
    H -->|"SQLite ocupado"| R["Mantém em ready para nova varredura"]
```

## Descoberta e validação

1. `HotFolderWatcher._run` repete a varredura. O intervalo padrão é 3 segundos, e sinais internos podem antecipar a próxima rodada. Eventos do diretório de saves no Windows acordam a leitura do save após estabilização. O marcador do pacote e a validação regem a descoberta de snapshots. [Watcher](../atlas/watcher.py)
2. `HotFolderWatcher.scan_once` pega a raiz configurada e chama `StorageImportWorker.scan` antes de adquirir a vaga de escritor no processo pai. O worker iniciado com `spawn` reutiliza seu `HybridImporter` entre chamadas, confere a raiz e adquire a admissão da época na qual foi aberto. [Worker](../atlas/storage_import_worker.py) · [admissão](../scripts/atlas_cycle9_authority.py)
3. `SnapshotImporter.import_ready_root` examina subdiretórios imediatos de `ready` com `READY`, valida e agrupa pelo fingerprint candidato da carreira. O manifesto fixa schema, arquivos e ordem. O hash de conteúdo agrega os nomes declarados e os bytes dos arquivos presentes em ordem de nome, excluindo manifesto, índice do manifesto e log do exportador conforme o validador. O importador procura ID externo **ou** hash já existente. O guard de identidade do perfil ativo pode retornar `pending` e conservar a fila até aprovação no Setup. [Contrato JSON](../schemas/FC26_CareerTracker_Snapshot_Contract_v1.2.0.json) · [validador](../atlas/manifest.py) · [importador](../atlas/importer.py)

## Transação, checkpoint e inserção retroativa

- `SnapshotImporter.import_validated` resolve a carreira e grava snapshot, arquivos, metadados e observações na mesma transação. `_chronological_snapshots` ordena por temporada, data, contadores gerenciados e globais, horário de exportação e ID externo. `_resequence` calcula `import_sequence` e `same_day_sequence`, preserva o registro da ordem antiga quando aplicável, invalida a dinâmica a partir do primeiro corte afetado e recalcula a vida das entidades. [Importador](../atlas/importer.py) · [comprovantes e resequenciamento](../atlas/derived_receipts.py) · [invalidação](../atlas/derived_state.py)
- `HybridImporter._persist_player_states` calcula o prefixo anterior ao corte entrante como lista ordenada de `(snapshot_id, content_hash)`. Tenta o cache de memória por carreira e depois `load_identity_checkpoint` em `experiment`, chave `identity-prefix-v1:{career_id}`. O checkpoint contém o escopo e as identidades por EA ID com início da identidade e campos já conhecidos. A igualdade é da lista ordenada inteira. Se faltar checkpoint compatível, reconstrói as identidades lendo os cortes do prefixo. [Implementação H](../scripts/atlas_cycle6_hybrid.py) · [formato do checkpoint](../scripts/storage_player_states_prototype.py)
- No apêndice normal, H grava apenas o novo corte na representação estática. Na inserção no meio do histórico, o importador reconstrói as observações do sufixo, atualiza sua sequência e remove versões órfãs da carreira. A reutilização de versão usa o fingerprint e compara o conteúdo da linha. `save_identity_checkpoint`, mesmo commit das observações, grava o escopo final para a próxima transação. O trabalho de resequenciamento e de manutenção das entidades ainda faz parte de cada importação. [Persistência H](../scripts/atlas_cycle6_hybrid.py) · [reutilização de versões](../scripts/storage_player_states_prototype.py) · [transação SQLite](../atlas/db.py)

## Interrupção e entrega aos consumidores

| Situação | Resultado previsto pelo código |
| --- | --- |
| Interrupção antes do commit | SQLite reverte o conjunto de dados e checkpoint. A próxima rodada pode retomar a entrada em `ready`. Cache em memória é descartável e só é aceito quando casa com o prefixo persistido. |
| Commit antes do arquivamento do pacote | A movimentação da pasta ocorre depois do commit. Se o pacote ainda estiver em `ready`, a consulta de duplicidade evita criar outro snapshot. Confira o SQLite pelo ID/hash antes de tratar uma falha de arquivamento como rollback. |
| SQLite ocupado ou pacote inválido | Locks transitórios retornam `retry`. A rotina recupera também pacotes antigos em `failed` quando o erro registrado corresponde a lock/busy. Uma falha de validação registra `import_error.json` e pode mover o pacote a `failed`. |
| Worker encerra ou geração muda | Após ruptura da conexão o worker é descartado e a próxima varredura pode recriá-lo. A época obsoleta é recusada. Reinicie o runtime na época publicada para voltar a escrever nela. |
| Commit de snapshot e vínculo | O watcher sinaliza a fila da Comissão quando recebe importação bem-sucedida do worker. MatchStats processa os pacotes no runtime, pode promover vínculo Hub no novo recorte, e os leitores consultam a geração anexada. O frontend consulta status e atualiza as vistas de partida afetadas. |

Fontes: [worker](../atlas/storage_import_worker.py) · [importador](../atlas/importer.py) · [watcher](../atlas/watcher.py) · [promoção MatchStats](../atlas/match_stats_importer.py) · [atualização no frontend](../frontend/src/bindings.ts). Regressões existentes: [escritor interrompido e troca de época](../tests/test_atlas_cycle9_authority.py) · [launcher, worker e fila](../tests/test_atlas_operational_authority.py) · [rollback de importação](../tests/test_operational_recovery.py) · [vínculo da captura](../tests/test_match_stats_pipeline_linkage.py).

O checkpoint acima trata identidade estática da carreira. O checkpoint WAL do SQLite sela páginas para backup e troca de geração. Recibos de derivados e comprovantes de captura têm contratos distintos. [Guia operacional](atlas-storage-v2-qualification.md) · [matriz de evidências](evidence-index.md)
