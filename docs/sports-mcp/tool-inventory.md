# Inventário das ferramentas Sports MCP

## Catálogo Evolution

O catálogo padrão preserva seis operações v1. `--catalog evolution` inclui as leituras nativas, e seus filtros tipados e `outputSchema` aparecem em `tools/list`. Duas operações financeiras requerem opt-in do host, e o vínculo a jogador reduz a lista. O escopo comum tem `workspace`, `career_id`, `season_index`, `snapshot_id` e, opcionalmente, `expected_revision`. Leituras de descoberta aceitam `mode=active` para resolver o teto configurado. Listas usam `limit` e `cursor`.

| Operação | Filtros e projeções principais |
| --- | --- |
| `get_career_context`, `list_available_snapshots` | Corte explícito ou teto. A lista filtra temporada de destino e datas. |
| `list_matches`, `get_match_details`, `get_match_statistics`, `compare_matches` | Calendário por datas, time e competição. Detalhe, estatísticas por equipe ou participantes de um fixture e comparação entre dois fixtures. |
| `search_players`, `get_player_profile`, `get_player_history` | Nome literal e time. Ficha ou atributos. A seção `feet` preserva o identificador do pé dominante e o valor registrado de perna ruim separadamente. Série de cortes pela mesma encarnação. |
| `get_sporting_report` | [Relatórios de desempenho e evolução](response-contract.md#relatorios-nativos) e [produtos coletivos](response-contract.md#consultas-coletivas-por-snapshot). Seções, relatório estruturado completo e Markdown paginado. Catálogo sem vínculo individual. |
| `get_player_performance`, `compare_player_periods`, `compare_players`, `compare_snapshots` | Atuações ou agregado, competição e datas. Comparação de janelas, de dois jogadores ou de um atributo registrado em dois cortes. |
| `get_player_analysis` | Produtos nativos do Atlas para o atleta do elenco gerido. `commission` lê forma, amostra, posição observada e comparação funcional. `monthly` lê o relatório mensal por atleta, incluindo os adversários de divisão superior classificados no próprio relatório. As duas seções aceitam o vínculo ao jogador. |
| `get_current_squad` | Clube, posição nominal, composição, inscrições ou profundidade nominal. |
| `get_comparison_facets`, `get_club_summary` | Opções registradas de jogador, mês e competição. Identidade e força do elenco capturado de um clube. |
| `get_team_performance`, `compare_team_periods`, `get_team_trends`, `get_tactical_metrics` | Clube, competição e intervalo. Comparação opcional de dois clubes sob os mesmos filtros. Posse validada por jogo ou período. |
| `get_rotation_report`, `get_commission_ratings` | Rotação por temporada, mando e adversário. Nota ponderada da Comissão com amostra, calculada sem persistência. |
| `get_competition_context`, `get_competition_standings`, `get_competition_performance`, `get_competition_player_rankings` | Objetos, grupos, classificação de liga ou objeto, desempenho e líderes. `section=full` pagina todos os elegíveis e o padrão mantém os cinco primeiros. |
| `search_transfer_targets`, `get_transfer_history`, `get_loan_events`, `get_youth_squad` | Prospecção no snapshot, registros de transferência e empréstimo observados, atributos e trajetória da base. |
| `get_player_financial_profile`, `get_squad_financial_summary` | Campos contratuais e cobertura salarial habilitados pelo host via `--private-fields` em escopo sem vínculo a jogador. |
| `get_data_quality_report`, `get_data_provenance` | Cobertura de exportação por partida do clube e revalidação de item com a consulta original. A participação individual está no denominador do leitor de desempenho. |
| `get_indicator_catalog`, `get_capture_quality`, `get_coverage_summary` | Catálogo nativo completo por família, evidência esportiva de captura por partida e resumo de cobertura do corte. |

## Schemas compartilhados da v1

Cada `inputSchema` é um objeto fechado com `workspace` (string de 1–128 caracteres), `career_id` e `snapshot_id` (inteiros de 1 a 2⁵³−1) e `season_index` (inteiro de 0 a 2⁵³−1). Todos são obrigatórios. Booleanos ficam fora dos inteiros. As cinco consultas aceitam `limit` opcional de 1–50, com padrão 20, e `cursor` opcional de 1–512 caracteres. `fixture_id` e `player_id` usam a faixa de inteiros positivos. O catálogo anuncia `readOnlyHint:true` e `destructiveHint:false`. [Schemas](../../scripts/atlas_sports_mcp.py#L23).

`tools/list` anuncia apenas `inputSchema`. O schema abaixo descreve a saída efetiva. `structuredContent` contém o objeto e `content` contém uma entrada `text` com o JSON do mesmo objeto. `isError` é booleano. [Serialização](../../scripts/atlas_sports_mcp.py#L349).

| Campo de sucesso | Tipo e semântica |
| --- | --- |
| `scope` | Objeto com os quatro campos de entrada do escopo e `import_sequence` inteiro. |
| `source_revision` | String SHA-256 hexadecimal calculada para a projeção inteira da consulta. |
| `items` | Array da página. Cada item tem `item_id` string, `value` específico da ferramenta (aceita nulo), `temporal_identity` objeto/nulo, `origin` e `evidence_kind` strings, `coverage` string, `unit` string/nulo, `denominator` objeto/nulo, `metric_id` string, `metric_version` inteiro ou string conforme métrica, `source` objeto e `evidence_refs` array unitário. |
| `item_count` | Inteiro com o total da consulta antes do recorte da página. Em verificação, conta os itens da consulta refeita. |
| `next_cursor` | String opaca para o cliente ou `null`. O offset é assinado, separado por consulta e atrelado à revisão. |
| `limitations` | Array de strings. Uma cópia anterior à view de acumulados Hub ganha uma nota adicional. |
| `verified` | Booleano presente apenas na verificação bem-sucedida como chamada. |

`source.kind=snapshot` inclui `snapshot_id` e `content_sha256`. `hub_result` inclui `snapshot_id`, `fixture_id` e `capture_id`. `match_export` inclui `id`, `snapshot_id`, `pipeline_capture_id` (pode ser nulo), `content_hash` e `linkage_method` (pode ser nulo). `evidence_refs` usa o schema de `reference` descrito em `verify_evidence`. [Itens e fontes](../../scripts/atlas_sports_mcp.py#L108).

Os consumidores identificados por código são o piloto OpenCode ACP do Atlas, o piloto de mediação ai-memory nas consultas de partida e prova, o validador de claims e as sondas de qualificação/bancada indicados por ferramenta. A Comissão nativa e o Sheffield Hub têm leitores próprios. A autorização comum é o processo ter acesso de leitura ao arquivo escolhido e a chamada coincidir com workspace/carreira/temporada/corte aceitos. O v1 não tem ACL por ferramenta, rede ou campo. [Consumidores](consumer-integration.md) · [Governança](security-and-governance.md).

| Limite ou falha comum | Comportamento efetivo |
| --- | --- |
| Entrada e execução | Linha de até 64 KiB incluindo a quebra. Uma chamada ativa. Timeout de conexão SQLite de 1 s e progress handler cooperativo de 20 s em passos de 2.000 instruções da VM após abrir o leitor. Não há prazo global rígido para código Python, instalação de views ou serialização. |
| Volume | Teto de 60 KiB na serialização de `tool_result` das páginas, incluindo JSON duplicado no texto. Remove o último item quando preciso e emite cursor. `payload_too_large` se o primeiro item excede o orçamento. O limite controla a saída. As consultas materializam itens e calculam hash antes da paginação. |
| Chamada válida no transporte | `isError:true` com `structuredContent:{"code":"..."}` e texto correspondente. Códigos comuns `invalid_arguments`, `scope_denied`, `cut_unavailable`, `invalid_cursor`, `revision_changed`, `copy_not_checkpointed`, `payload_too_large` e `source_read_failed` (falhas inesperadas, sem detalhe de SQL ou caminho). Reiniciar invalida cursores por trocar a chave. O cursor está ligado ao escopo, ferramenta e entidade, com `limit` ajustável. |
| Protocolo | `-32700` parse, `-32600` requisição/ID/tamanho, `-32602` params/versão, ferramenta desconhecida ou task, `-32002` antes de inicializar, `-32000` ocupado e `-32601` método não suportado. Cancelamento sinaliza a chamada e suprime sua resposta quando aceito. `cancelled` também existe no caminho direto de `SportsTools.call`. |

## `career_context`

- Catálogo em inglês · “Read the authorized sporting context at a cut.” Entrada e página comuns. Um item `context` com `value` objeto `{career_date, managed_team_ea_id, managed_team_name, managed_completed_fixture_count}`. Data e nome são texto (nome admite nulo), ID é inteiro/nulo, contagem inteira. `metric_id=career.context`, versão 1, origem snapshot, cobertura `available`, unidade e denominador nulos.
- `_scope` lê dois registros de `snapshots`, pelo teto e pelo corte de escopo, e `_context` projeta os quatro campos. `_hub` é utilizado na revisão comum. Não descobre corte vigente nem lista carreiras/snapshots. `cut_unavailable` inclui corte inexistente, acima do teto ou temporada incompatível. Exercitado em H e em teste de escopo. Consumidores · piloto ACP e sonda H. [Código](../../scripts/atlas_sports_mcp.py#L132) · [Testes](../../tests/test_atlas_sports_mcp.py#L53).

## `data_coverage`

- Catálogo · “List MatchStats coverage of completed managed fixtures in the full snapshot.” Entrada e página comuns. Um item por fixture, `item_id` como ID decimal em texto, `value` `{fixture_id:int, date:string|null, reason:string|null}`, identidade `{fixture_id}`, `metric_id=matchstats.coverage`, versão `EVIDENCE_VERSION`, `origin=coverage_audit`, `evidence_kind=derived`, `unit=fixture`, denominador `{"fixtures":1}`. Cobertura `complete`, `partial`, `unlinked` ou `absent`. O motivo de `complete` é nulo. Fonte do export candidato quando presente, senão snapshot.
- `_coverage` filtra IDs de `fixtures JOIN fixture_observations` da carreira/corte. `snapshot_fixture_evidence` seleciona observações concluídas do clube, ordena por data/ID, escolhe candidato MatchStats do mesmo escopo pela sequência e completude/vínculo e examina `match_team_detailed_stats`. O helper também lê fatos auxiliares do save, mas esta ferramenta devolve somente estado, motivo e referência de cobertura MatchStats. Jogos adicionados apenas por overlay Hub ficam fora do denominador. Lista vazia é válida. Consumidores · sonda H, bancada e piloto com catálogo disponível. [Código](../../scripts/atlas_sports_mcp.py#L168) · [SQL de cobertura](../../atlas/metric_evidence.py#L174) · [Teste em H](../../tests/test_atlas_sports_mcp.py#L53).

## `match_stats`

- Catálogo · “Read the selected fixture result and bounded team indicators.” Acrescenta `fixture_id` obrigatório. Primeiro item `result`, com `value` `{date, is_completed, home_score, away_score, home_penalties, away_penalties, home_team_name, away_team_name}`. Data e nomes são texto ou nulo; flag `is_completed` é inteiro 0/1 ou nulo; placar e pênaltis são inteiros ou nulos. Identidade `{fixture_id}`, métrica `fixture.result` v1, unidade `goal` e denominador de uma fixture. Sem placar completo, os quatro campos de placar/pênaltis ficam nulos. A origem é `snapshot` ou `fc26_hub` com a referência correspondente.
- Para um export elegível com dois times, até mais seis itens `<teamIndex>:<campo>` com valor numérico/nulo e identidade `{fixture_id, team_id}`. Completo oferece `shots`, `passes` e `npk_expected_goals`; recuperação `partial_save_recovery` oferece `shots`, `passes` e `xg` com origem `fc26_save_mxif`. Prefixo `team.` em `metric_id`, versão `DETAILED_MODEL_ID`, unidades `shot`, `pass` e `expected_goal`. A cobertura individual preserva `absent`, `partial` ou `available` e o denominador de uma fixture. O classificador v1 usa `observed` também nesses itens. A natureza específica de uma extração recuperada deve ser refinada por campo em eventual v2.
- `_fixture_results` consulta `current_fixture_observations JOIN fixtures LEFT JOIN hub_match_results`. Sem observação retorna `fixture_unavailable`. `_match` usa `linked_match_export`: vínculo e status elegíveis, mesma temporada, sequência permitida, resolução de supersessão, confirmação de origem fora do Hub ou `hub_fixture_verified` com captura correspondente. Verifica adicionalmente a carreira do snapshot-fonte. `detailed_match_teams` lê `match_team_detailed_stats`, ordena por lado e exige duas linhas. Sem export elegível, fora da carreira ou sem par de times, só o resultado e uma limitação. Posse, participantes, eventos e detalhes táticos ficam fora.
- Consumidores · ACP, piloto ai-memory, validador de claims, bancada e sonda H. Testes cobrem H, paginação, nulo versus zero, escopo do export, Hub, parcial e subprocesso. [Código](../../scripts/atlas_sports_mcp.py#L215) · [Vínculo e leitor das equipes](../../atlas/match_stats.py#L515) · [Testes](../../tests/test_atlas_sports_mcp.py).

## `player_progress`

- Catálogo · “Read overall and potential for the incarnation known at the selected cut.” Acrescenta `player_id` obrigatório (EA ID). Item por observação profissional, `item_id` como ID do snapshot em texto, `value` `{career_date:string, overall:int|null, potential:int|null}`, métrica `player.rating_progress` v1, unidade `rating_point`, sem denominador, fonte snapshot. Identidade tem `key`, `eaPlayerId`, `firstSnapshotId`, `firstCareerDate`, `reusedEaId` e `method`. `coverage=available` se houver pelo menos um dos valores, senão `absent`.
- `_progress` chama `player_identities`, que usa `snapshots`, `player_states` lógico e `youth_player_states`. Depois lê estados profissionais da mesma carreira e temporada até `(import_sequence,id)`, em ordem crescente, e filtra pela encarnação resolvida. A ausência de jogador é sucesso vazio com limitação. Uma identidade observada só na base pode existir sem linhas profissionais. Não devolve atributos detalhados, histórico entre temporadas, clube por observação ou narrativa de desenvolvimento. Consumidores · piloto e sonda H. [Código](../../scripts/atlas_sports_mcp.py#L277) · [Identidade](../../atlas/player_identity.py) · [Escopo e ID reciclado](../../tests/test_atlas_sports_mcp.py#L194).

## `recent_form`

- Catálogo · “List dated completed managed fixtures at the cut, newest first, with observed results and fixture IDs.” Entrada e página comuns. Um item de `fixture.result` por fixture, mesmo schema de `result` de `match_stats`, com `item_id` igual ao ID da fixture em texto.
- `_fixture_results` filtra por carreira, snapshot, participação do clube gerenciado, concluída e data não vazia até `career_date`. Ordena por data, hora e ID decrescentes. Usa overlay Hub elegível. Inclui linhas concluídas sem placar utilizável com cobertura `absent`. O recorte é o calendário materializado no corte. Não há filtros parametrizados de competição, time, período ou estado, nem cálculo de forma. Consumidores · piloto ACP e sonda H. [Código](../../scripts/atlas_sports_mcp.py#L215) · [Regressão de calendário](../../tests/test_atlas_sports_mcp.py#L120).

## `verify_evidence`

- Catálogo · “Verify a previously returned evidence reference in the requested cut.” Entrada comum sem `limit` ou `cursor`; exige `reference`, objeto fechado com `tool` (enum das cinco consultas), `subject_id` (0–2⁵³−1), `item_id` (string 1–128) e `sha256` (string 1–64; schema v1 não impõe padrão hexadecimal). Sujeito deve ser positivo somente para `match_stats` e `player_progress`, zero para as demais. `invalid_reference` quando essa regra falha.
- `_items` reexecuta a projeção inteira da ferramenta de origem com as mesmas tabelas e gates. `_proof` compara a igualdade da referência derivada do escopo e item. Sucesso entrega `items:[]`, `next_cursor:null`, `verified` e os metadados da projeção refeita. Divergência resulta em `verified:false` quando a projeção é válida. Falha de escopo ou fixture preserva o erro da consulta. Não confirma por si só uma afirmação escrita nem igualdade da revisão geral anterior. Consumidores · ACP, ai-memory, validador de claims, sonda H. [Código](../../scripts/atlas_sports_mcp.py#L325) · [Prova e claims](../../tests/test_atlas_sports_mcp.py#L163).
