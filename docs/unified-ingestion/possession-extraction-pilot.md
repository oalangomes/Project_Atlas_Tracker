# Piloto de extração de posse FC26

A Fase 2A entrega um produtor explícito para a última partida identificada no save. A CLI abre o arquivo fornecido, aplica a leitura estável e reutiliza o parser MXIF/MHAM e o gate de posse adotados pelo legado. Os registros são publicados pelo [contrato v1](extraction-package-contract.md). O fluxo do watcher continua usando sua raiz, cache, dedup, prova de fixture e transação anteriores. [CLI](../../scripts/extract_fc26_possession.py) · [Aquisição](../../atlas/save_file.py) · [Parser](../../atlas/fc26_save_match.py) · [Scan legado](../../atlas/fc26_save_possession.py)

## Operação do piloto

Na raiz do checkout, use uma cópia autorizada do save e um diretório de saída isolado. `artifacts/` já está no `.gitignore`.

```powershell
python scripts/extract_fc26_possession.py extract caminho/CmMgr-copia --output-root artifacts/save-extractions
python scripts/extract_fc26_possession.py verify artifacts/save-extractions/ready/ID_DO_PACOTE
```

O primeiro comando imprime o path, o ID do pacote e a contagem. Use o path retornado como argumento de `verify`. O verificador recusa pacote incompleto, corrompido ou semanticamente inválido. O piloto não carrega módulos do banco ou do watcher. [Teste da CLI em processo novo](../../tests/test_fc26_possession_extraction.py)

```mermaid
flowchart LR
    Explicit["CLI recebe uma cópia do save"] --> Stable["Mesma leitura estável usada no scan"]
    Stable --> Parse["MXIF e MHAM com gate de posse"]
    Parse --> Records["Dois registros observados, com locator"]
    Records --> Stage["Manifesto e JSONL em staging"]
    Stage --> Verify["Confere conteúdo, contagem e hashes"]
    Verify --> Ready["READY e rename da pasta para ready"]
```

## Conteúdo e fonte

O contrato de posse versão 1 contém exatamente dois registros, `home` e `away`, com IDs de clubes da origem, data de jogo, placar, e os slots de jogadores que o MXIF retornou para cada lado. A posse é observada, em percentuais inteiros, e a soma deve ser 100. Um zero observado permanece zero. Slots do MXIF incluem candidatos presentes no bloco, sem prova de entrada em campo. IDs duplicados são mantidos nos slots e geram aviso. O vínculo com a fixture e o contexto canônico do Atlas exige prova externa e fica ausente.

O locator indica o bloco, o SHA-256 MXIF, o offset absoluto na fonte e o comprimento de quatro bytes. Os testes leem os quatro bytes little-endian e conferem o valor registrado. Campos indisponíveis `actual_participants` e `atlas_fixture_id` permanecem explícitos. [Produtor e verificador](../../atlas/fc26_possession_extraction.py)

## Exemplo sintético

Manifesto ilustrativo, formatado para leitura. Os hashes repetidos são valores de exemplo. Um pacote válido usa os digests dos seus próprios bytes e a serialização do contrato.

```json
{
  "package_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "package_version": 1,
  "package_schema_version": 1,
  "record_schema_version": 1,
  "extraction_id": "c13f7feab49040758438e5105e7ea201",
  "domain": "possession",
  "status": "complete",
  "game": "ea_fc_26",
  "game_version": null,
  "adapter_id": "fc26-possession",
  "adapter_version": "1.0.0",
  "producer_version": "atlas-fc26-match-v1",
  "source_type": "career_save",
  "source_file_name": "CmMgr-sintetico",
  "source_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "source_size_bytes": 6500,
  "source_modified_at": "2026-12-17T20:00:00Z",
  "extracted_at": "2026-12-17T20:00:02Z",
  "workspace_id": null,
  "career_id": null,
  "epoch_id": null,
  "snapshot_id": null,
  "cut": null,
  "revision": null,
  "record_count": 2,
  "artifact_files": [{
    "name": "possession.jsonl", "format": "jsonl", "format_version": 1,
    "sha256": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
    "size_bytes": 1120, "record_count": 2
  }],
  "available_fields": ["match", "original_id", "player_slots", "possession_pct", "source_locator"],
  "unavailable_fields": ["actual_participants", "atlas_fixture_id"],
  "warnings": []
}
```

Um registro do artefato, em uma linha na serialização efetiva. O pacote também contém o registro visitante, com 54%.

```jsonl
{"match":{"away_score":0,"away_team_id":361,"date":"2026-03-17","home_score":1,"home_team_id":1929},"nature":"observed","original_id":1929,"original_id_namespace":"ea_fc_26.team","player_slots":[1000,1001],"side":"home","source_locator":{"block":"MXIF","block_sha256":"dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd","byte_length":4,"byte_offset":37},"unavailable_fields":["actual_participants","atlas_fixture_id"],"unit":"percent","value":46,"warnings":[]}
```

## Validação e alcance

A suíte do piloto usa o gerador legado de saves para 34, 36, 40 e 42 slots, inclui 0% e 100% observados, e compara identidade, placar, jogadores por lado, valores, unidade, hash MXIF e offsets. Também exercita truncamento, data divergente, soma inválida, slots repetidos, mudança da fonte durante leitura, versões incompatíveis, manifesto e JSONL inválidos, contagem divergente, checksum incorreto, alteração semântica, falha de serialização e falha de READY. A repetição da mesma tentativa converge para o mesmo pacote verificado. Uma nova execução gera uma nova identidade e mantém os bytes de registros quando a fonte e a revisão permanecem iguais. [Testes](../../tests/test_fc26_possession_extraction.py)

A paridade verificada é de extração em fixtures sintéticas. A publicação usa a CLI sob demanda. A Fase 2B exercitou o importador, a recuperação entre commit e recibo, o escritor único da âncora e a paridade de escrita A/H em [cópias descartáveis](possession-import-lab.md). [Estratégia e critérios](migration-strategy.md)
