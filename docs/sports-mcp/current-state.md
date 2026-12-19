# Arquitetura atual

## Seleção Evolution

`--catalog evolution` adiciona os leitores v2 ao stdio. Em operação, o host passa `--authority-profile`, o banco selecionado, o workspace, a carreira e o teto. A inicialização usa `Authority.for_workspace` e exige coincidência de workspace, arquivo e geração H publicada. O backup de bancada pode ser aberto via `--immutable`, com época `null` e aviso explícito de que a época não foi aferida pelo registro.

Cada consulta abre uma transação SQLite lógica em leitura. A API valida a geração antes e depois da transação. Em geração ativa, `PRAGMA data_version` numa conexão observadora detecta commits de outras conexões sem manter transação aberta. O identificador da sessão faz revisões ativas perderem validade ao reiniciar o processo. No checkpoint a revisão depende da identidade e do estado do arquivo e do corte. Em ambos, consultas relacionadas usam o mesmo `expected_revision`. Se a geração ou revisão divergir, o consumidor reabre a seleção e refaz o conjunto afetado.

`(import_sequence,id)` delimita o teto. Consultas factuais também respeitam a data no jogo. A agenda pode mostrar datas futuras já capturadas, com placar e conclusão protegidos. A temporada é explicitamente validada para cada snapshot. O histórico de jogador filtra observações com a mesma encarnação. Para uma análise vinculada a jogador, o catálogo e os sujeitos dos leitores disponíveis são restringidos pelo processo hospedeiro. [Contrato](response-contract.md#contrato-evolution-20) · [Segurança](security-and-governance.md#controles-do-evolution).

## Execução v1

O cliente inicia um processo Python a partir de um ambiente que consiga importar o pacote local. `main` exige `--database`, `--workspace`, `--career-id` e `--through-snapshot`. O caminho do arquivo precisa existir e ser legível pelo processo. `--immutable` destina-se a uma cópia estática e checkpointada. A checagem de sidecars não certifica por si só consistência ou estabilidade do arquivo. A execução normal abre o SQLite em `mode=ro`. O processo termina no EOF de stdin e cancela a chamada pendente. [Entrada e ciclo de vida](../../scripts/atlas_sports_mcp.py#L456).

O transporte é MCP por JSON-RPC 2.0, uma mensagem por linha em stdio. O servidor anuncia `atlas-sports-mcp` `1.0.0`, aceita `2025-11-25` e `2025-06-18`, e oferece `2025-11-25` quando a versão solicitada está fora da lista. `initialize` e `notifications/initialized` precedem `tools/list` e `tools/call`. Há `ping`, cancelamento e uma chamada concorrente por processo, sem fila. O contrato anunciado consiste nas seis ferramentas do inventário. [Implementação](../../scripts/atlas_sports_mcp.py#L376).

```text
Cliente MCP ──stdio──> SportsTools ──conexão lógica em leitura──> geração SQLite H
                                      workspace, carreira, temporada e corte em cada chamada
Autoridade Storage V2 ──seleção operacional da geração──> operador ──arquivo e teto──> SportsTools
```

## Seleção e revisão

| Identificador | Uso atual |
| --- | --- |
| Workspace | Rótulo configurado no processo e comparado literalmente. O MCP não o cruza com o binding do Storage V2. |
| Carreira | `snapshots.career_id` deve coincidir com o ID interno configurado. A existência do `public_id` em `careers` não o torna parte de v1. |
| Temporada | `season_index` deve ser igual ao da linha do corte. O teto pode pertencer a outra temporada da mesma carreira. |
| Snapshot | `snapshots.id` e `import_sequence` ordenam o teto e o corte pela tupla `(import_sequence,id)`. `career_date` é a data no jogo. ID interno, identificador externo e sequência representam conceitos distintos. Uma inserção retroativa pode afetar a sequência. |
| Época de Storage V2 | `generations` no registro `authority.sqlite3` determina a geração vigente. A época não aparece no v1 e não é aferida por ele. `hybrid_writes.epoch` conta transações adaptadas em H. |
| Revisão atual | SHA-256 da codificação JSON canônica de `[content_hash do corte, revisão Hub, itens pré-paginação]`. A revisão Hub inclui presença da view de acumulados, lote visível com hash e resultados Hub visíveis com IDs e placares. Depende da consulta. Provas por item usam `[scope, item]`, sem incluir o `source_revision` da resposta. |

O operador escolhe a geração que o cliente abre. Uma troca de época exige apontar a sessão para o novo arquivo explicitamente. Um processo fixado na geração anterior pode continuar atendendo dados da geração anterior. O teto também permanece fixo até reinício com outros argumentos. [Resolução MCP](../../scripts/atlas_sports_mcp.py#L125) · [Autoridade e geração](../storage-v2.md).

## Camada de leitura e overlays

- **H é o único layout operacional desta especificação.** Em H, `open_logical_read` detecta `hybrid_writes` e instala views temporárias de `player_states` sobre `observations`/`versions` e de `player_dynamic_states` com `atlas_unpack` para os JSON codificados. `cuts` liga os cortes da representação. As views temporárias de temporada usam o `player_states` lógico. Em seguida, `query_only` é ativado. O MCP instala authorizer, timeout SQLite, limite cooperativo de execução e abre uma transação de leitura por chamada. O leitor histórico também abre A por código, utilizando as tabelas canônicas. [Leitor](../../atlas/db.py#L1473) · [Views H](../../scripts/atlas_cycle6_hybrid.py#L18).
- `current_fixture_observations` combina o snapshot com resultado Hub por `(snapshot_id,fixture_id)` no último corte persistido da carreira. Um corte mais recente torna invisível esse overlay no corte antigo, inclusive se estiver acima do teto MCP. Quando a origem é Hub, `_result_item` usa os pênaltis da própria linha Hub, mesmo se a view tiver coalescido valores do snapshot. `data_coverage` usa o denominador original do snapshot. [View](../../atlas/db.py#L361) · [Projeção MCP](../../scripts/atlas_sports_mcp.py#L193).
- `current_hub_season_stats` seleciona `MAX(capture_id)` entre lotes do último corte da carreira. O overlay de acumulados usa a partição de competição e clube representado do lote, com nome e vínculo atual somente de `(snapshot_id,ea_player_id)` no estado profissional lógico. Ausência de observação deixa nome/clube atual nulos. Clube representado continua sendo a âncora gerenciada do lote. O MCP usa metadados do lote no hash da revisão. Nenhuma das seis ferramentas entrega as linhas de acumulados Hub. [Views](../../atlas/db.py#L386) · [Contrato de identidade do Hub](../data-architecture/hub-overlay-identity-contract.md).
- `player_identities` resolve a encarnação de um EA ID usando a história profissional e juvenil disponível até a tupla do corte. Contradição observada de nome normalizado, nascimento ou nacionalidade abre segmento. Ausência, troca de clube e mudança de OVR não abrem segmento por si mesmas. A ferramenta v1 entrega OVR/potencial profissional na temporada pedida. Encarnações observacionalmente idênticas continuam indistinguíveis. [Identidade](../../atlas/player_identity.py) · [Histórico MCP](../../scripts/atlas_sports_mcp.py#L277).

Cada item carrega natureza, origem, cobertura, unidade, denominador, versão de métrica, identidade temporal e referência ao snapshot, recibo Hub ou export. Alguns campos opcionais são nulos. `verify_evidence` refaz a consulta e verifica igualdade da referência do item. A confirmação diz respeito ao item codificado e ao escopo. Para publicar uma alegação, valide também seu valor, significado e amostra. [Validação de alegações](../../scripts/atlas_sports_grounding.py) · [Inventário](tool-inventory.md).
