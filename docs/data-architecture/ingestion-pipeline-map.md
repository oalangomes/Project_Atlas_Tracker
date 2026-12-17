# Pipelines de aquisição e transformação

O [pipeline incremental vigente](../incremental-ingestion.md) especifica descoberta, guard, falhas, retry, checkpoint, resequenciamento e publicação de snapshots. O [guia de exportadores](../exporter-operations.md) descreve os artefatos e os marcadores. Aqui o foco é a convergência com fontes independentes e as fronteiras onde a linhagem perde granularidade.

```mermaid
flowchart TD
    Lua["AutoCapture ou snapshot Lua"] --> Snap["Manifesto, CSV e READY"]
    Lua --> Recibo["Recibo Hub e totais opcionais"]
    Lua --> Detalhe["MatchStats e MATCH_READY"]
    Snap --> Worker["SnapshotImporter ou HybridImporter"]
    Worker --> Cut["Transação do snapshot e checkpoint H"]
    Recibo --> Link["Validação e vínculo de partida"]
    Detalhe --> Match["MatchStatsImporter valida e grava export"]
    Match --> Link
    Cut --> Link
    Link --> Hub["Resultado e totais Hub elegíveis"]
    Link --> Export["Export vinculado ou pendente"]
    Save["Save estabilizado"] --> Bin["Leitores FC26 e checagem de fixture"]
    Bin --> Extra["Observações complementares e recuperação parcial"]
    Cut --> View["Leitura na geração anexada e no corte"]
    Hub --> View
    Export --> View
    Extra --> View
    View --> Consumers["API HTTP, análise e Sports MCP"]
```

| Fluxo | Entrada, checkpoints e saída | Consistência, falha e perda de informação |
| --- | --- | --- |
| Integral | `SnapshotValidator.validate` valida manifesto, marcador e CSVs. `SnapshotImporter.import_ready_root` agrupa por fingerprint e ordena. `import_validated` deduplica por ID externo ou hash, aplica identidade, grava uma transação e finaliza a pasta depois. `HybridImporter._persist_player_states` compõe observações, versões e prefixo. | Erros do pacote vão para `failed`, lock transitório pode voltar à fila. Corte confirmado é visível na geração autoritativa sem trocar época. CSV conhecido recebe colunas de consulta e JSON onde previsto. CSV extra usa chave heurística e `INSERT OR IGNORE`, portanto uma colisão pode perder uma linha. `manifest.csv` e `unresolved_player_names.csv` ficam fora da ingestão genérica. [Passos e garantias](../incremental-ingestion.md) · [Opcionais](../../atlas/importer.py#L378) |
| MatchStats | `MatchStatsImporter.scan_once` descobre artefatos, `_read_files` extrai três CSVs. `_validate_export` valida status, contagem, lados, IDs e ranges. `import_export` calcula hashes e grava export com status pendente, elementos tipados e JSON. `reconcile_export` tenta vínculo, reprocessado se necessário. | Validação exige dois lados, pelo menos 14 participantes e sete por lado. Dedup semântico incorpora captura quando ela está disponível. O vínculo é outra etapa após a transação do export. Identidade ambígua mantém pendência. Coerção remove algumas representações textuais e os demais CSVs de diagnóstico ficam no pacote original. [Código](../../atlas/match_stats_importer.py#L75) · [Testes](../../tests/test_match_stats_pipeline_linkage.py) |
| Resultado Hub | `_hub_result_candidate` verifica recibo, identidade e fixture compatível. `_link_by_pipeline_capture` usa captura e placar conciliados, persistindo o estado elegível. `_promote_hub_links_locked` usa observação concluída posterior, mesma carreira/temporada/fixture e placar. | Hub pode anteceder o snapshot. Resultados provisórios têm gate próprio e saem do overlay corrente quando entra snapshot posterior. Um vínculo pode ser supersedido. [Vínculo do Hub](../../atlas/match_stats_importer.py#L430) · [Promoção](../../atlas/match_stats_importer.py#L636) |
| Acumulado Hub | `import_hub_season_stats` lê `<capture_id>.season.csv`. `parse_hub_season_stats` valida limite, cabeçalho, identidade, tipos e ranges. `_includes_hub_appearances` exige avanço coerente com as aparições do detalhe. | Cadeia exige export vigente confirmado pelo Hub e último snapshot. Persiste lote com hash/JSON. A view escolhe a linha Hub por chave e preserva a alternativa do snapshot onde cabível. [Validação e seleção](../../atlas/hub_season_stats.py#L27) · [Views](../../atlas/db.py#L380) |
| Save e runtime | O watcher aguarda sinal e estabilidade do save. `SavePossessionImporter.scan_once` usa leitores binários e associação à última fixture, com persistência dos subconjuntos elegíveis, incluindo contexto de tática/feed. `fc26_save_transfer_fees` concilia eventos de negociação ao histórico existente. | Blocos opcionais e flags alteram a cobertura. Recuperação parcial mantém proveniência distinta e exclusão nos agregados estritos. O SQLite retém projeções e hashes específicos, sem cópia integral do save ou offset por campo salvo. [Watcher](../../atlas/watcher.py) · [Save](../../atlas/fc26_save_possession.py#L166) · [Transferências](../../atlas/fc26_save_transfer_fees.py) |
| Referência e entradas locais | `ReferenceImporter.ensure_builtin` semeia referência, com importação local separada. Mídia e contexto manual entram por serviços específicos. Finanças gera eventos e pode contabilizá-los com fonte registrada. | Referência e nome ajustado podem mudar a apresentação. Entrada manual e derivada têm lifecycle próprio. [Referência](../../atlas/reference.py) · [Manual](../../atlas/manual_data.py) · [Finanças](../../atlas/finance_core.py) |
| Comissão e derivados | Após corte, `AutomaticMatchReportWorker` coordena fila, janela de espera do detalhe e revalidação de publicação. Dinâmica e mundo têm geração/recibos próprios. | Chegada tardia de evidência pode invalidar derivados. Disponibilidade por fonte, recibos, estados de cache e dependências precisam acompanhar a resposta. [Fila](../../atlas/automatic_match_reports.py) · [Derivados](../../atlas/derived_state.py) · [Publicação](../../tests/test_commission_report_publication.py) |

Mudanças semânticas a preservar num adapter incluem coerção `int(float(s))`, distinção entre texto vazio e `NULL`, resumo MatchStats coergido a valores tipados, prioridade do Hub e deduplicação por chaves que representam escopos diferentes. A evidência bruta é a referência para reprocessar campos descartados ou reinterpretar tipos. [Importação de CSV](../../atlas/importer.py#L23) · [Coerção MatchStats](../../atlas/match_stats_importer.py#L56)

Pulsos de transferência têm estruturas persistidas. `transfer_pulses` tinha zero linhas no H consultado. A descoberta de um caminho completo equivalente ao importador de snapshots para um pulso natural permanece **NÃO VERIFICADA**. [DDL](../../atlas/db.py#L1380) · [Exposição e consultas](../../atlas/server_utils.py) · [Teste de eventos por snapshot](../../tests/test_snapshot_transfer_events.py)

A entrega dos acumulados usa `current_season_stat_states` no leitor lógico. O enriquecimento consulta a observação profissional no snapshot-base e preserva a equipe representada. Ingestão, validade do lote e expiração do overlay continuam na fronteira registrada acima. [Contrato da projeção](hub-overlay-identity-contract.md)
