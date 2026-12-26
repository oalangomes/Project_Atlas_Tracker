# Contrato de resposta

## Contrato Evolution 2.0

O stdio anuncia a versão de servidor `2.0.0` quando iniciado com `--catalog evolution`. As ferramentas v1 preservam seu próprio resultado. Os nomes e schemas de entrada por operação são descobertos por `tools/list`.

O limite de 60 KiB do Evolution inclui a linha JSON-RPC completa com o ID, as duas representações dos dados da ferramenta e a quebra de linha. `tools/list` pode retornar `nextCursor` quando o catálogo excede o limite. Envie esse valor como `params.cursor` no próximo `tools/list` até concluir a descoberta. O cursor vale na mesma sessão.

| Campo | Forma implementada |
| --- | --- |
| `schema_version` e `status` | `2.0` e um de `ok`, `empty`, `partial`, `unavailable`, `error`. `empty` significa consulta válida com população vazia. Ausência da fonte elegível pode ser `unavailable`. |
| `context` | Workspace, carreira, temporada, ID do snapshot, data no jogo, sequência de importação, `layout=H`, `epoch`, `data_revision` e `query_parameters`. Versões registradas de schema e exportador aparecem em contexto da carreira. O identificador de adapter de outro jogo depende de uma fonte qualificada. |
| `data.items` | `item_id`, `metric_id`, `metric_version`, `value_kind`, `value`, `unit`, `coverage`, `denominator`, `reference_id`. Nulos e chaves omitidas em famílias esparsas indicam dado ausente. Zero só aparece se observado ou calculado sobre dados disponíveis. |
| `data.next_cursor` | Cursor opaco ligado à consulta normalizada, ao processo e à revisão. Paginação pode retornar menos que o limite para respeitar o orçamento. |
| `provenance` | Lista de `reference_id`, `item_id` e `source`. A fonte pode incluir snapshot e hash, export e vínculo, captura Hub, conjunto de fixtures ou observação de arquivo de carreira. |
| `quality` e `warnings` | Contagens e denominadores relevantes ao leitor, com códigos de aviso em array de strings. Cobertura é do universo solicitado, com cobertura por métrica oferecida nos agregadores. |
| `error` | Código seguro e `retryable` em `status=error`. O MCP sinaliza `isError`. Rejeições de protocolo se mantêm no nível JSON-RPC. |

Passe `expected_revision` nas consultas que precisam compartilhar a revisão de uma descoberta anterior. Para revalidar uma evidência, envie a `get_data_provenance` o nome `tool`, `item_id`, `reference_id`, `data_revision` e `query_parameters` devolvidos. A ferramenta reexecuta a projeção no escopo e responde `data.verified`. Fontes legais para uma interpretação esportiva dependem da semântica da alegação. IDs de liga, objeto de competição, jogador/encarnação e fixture têm namespaces próprios.

### Identidade para comparar leituras

`context.read_identity` do Evolution contém `scope`, `policy`, `contract`, `build` e `data`. Os GETs HTTP de relatórios publicam os mesmos campos em `X-Atlas-Sports-Read-Identity`, mantendo o corpo da resposta. O status local informa a versão do contrato e o build que o processo consegue atestar. Qualquer campo ausente ou nulo deixa a comparação inconclusiva. No desempenho, a vista desktop `snapshot` e o Evolution podem comparar as fontes SQLite consumidas no mesmo corte. A apresentação da UI, o perfil remoto, atributos e semestre ainda carecem de testemunho comparável. [Matriz de verificação](../atlas-intelligence-matriz-paridade.md)

`data_revision` permanece opaco e vinculado à sessão Evolution. A revisão incorpora o build e a política efetiva. Se houver alteração, o consumidor deve refazer a consulta, obter outro cursor e recuperar os recibos desse contexto. O V1 conserva seu formato de recibo.

O testemunho de desempenho é incremental e mede até 32 MiB de entradas SQL codificadas. Ao ultrapassar esse orçamento, a leitura pode retornar seus dados com a identidade de fonte inconclusiva. A memória do leitor e a latência em H operacional ainda precisam de medição.

<a id="relatorios-nativos"></a>

### Relatórios nativos

`get_sporting_report` exige o escopo explícito e `report` igual a `performance` ou `attributes`. Comece por `section=catalog` para descobrir períodos, seções, meses parciais e lacunas. A consulta padrão traz `summary`. Reutilize a revisão da descoberta em `expected_revision`, inclusive entre seções diferentes. Se a revisão mudar, descarte a composição e reinicie a descoberta.

| Seleção | Comportamento |
| --- | --- |
| Sem filtro temporal | Temporada observada até o corte. |
| `month` | Mês civil em `YYYY-MM`. No desempenho, mantém a comparação anterior do relatório mensal. Sem partida concluída, retorna `empty` e o motivo em `warnings`. |
| `start_month` e `end_month` | Meses inclusivos. O desempenho remove a comparação com o mês anterior ao início. Um segundo par `other_start_month` e `other_end_month` permite unificar dois intervalos de desempenho que se sobrepõem. Intervalos disjuntos devem ser consultados separadamente. |
| `semester` | Somente desempenho. `1` seleciona janeiro a junho, `2` seleciona julho a dezembro. A síntese e os atletas usam o agregado semestral da tela. O Markdown usa o exportador de intervalo com as datas do semestre civil, mesmo que parcial. |
| `scope` e `query` | Somente atributos. Grupo `professional` por padrão, `youth`, `loans` ou `season`. Busca nativa por nome ou ID. O período restringe o detalhe mensal. Cadastro, grupo, comparação da temporada e contrato autorizado continuam vinculados ao corte. |
| `language` | Disponível no Markdown de atributos. Aceita `pt-BR` por padrão, `en-GB` e `es-ES`. |
| `section` | `months` traz os resumos mensais, `matches` as partidas do desempenho, `players` o agregado individual e `player_months` o detalhe mensal. As duas últimas aceitam `player_id`. `full` reúne a síntese e as seções estruturadas. `markdown` entrega blocos de texto em ordem de `index`. Concatenar `content` sem inserir separadores até `next_cursor=null`. |
| `section=rates` | Somente em `report=performance`. Aceita `player_id` e `foundation` opcionais. O catálogo descreve `foundations`, `rateFields` e `rateSources`. Cada item assinado contém um jogador, um fundamento e uma fonte no período selecionado. |

Para obter os passes de dezembro, acrescente ao escopo fixado os filtros
`{"report":"performance","section":"rates","player_id":258523,"foundation":"passes","month":"2026-12"}`.
Sem mês, semestre ou intervalo, a consulta cobre a temporada até o corte.
Leia `value.rates` com os [totais, médias e denominadores nativos](../monthly-reports.md).
O percentual de cobertura de um indicador é individual. O estado parcial da consulta
também pode refletir o mês em curso ou uma lacuna coletiva.

Em fichas longas de `players`, `player_months` e `full`, `statistics.fixtureParts`
pode substituir `statistics.fixtures`. Percorra o mesmo cursor até o fim e concatene
`value.fixtures` dos itens pelos IDs indicados, na ordem da lista. Todos têm recibo
próprio. As taxas permanecem no item principal. Esses blocos não representam atletas extras.

O relatório de desempenho reúne todas as competições e os amistosos concluídos do clube, com pontos de liga separados. A chave da partida é o par carreira e `fixtureId`. As taxas, amostras, fontes e posições observadas vêm da projeção nativa. `quality` informa unidades, meses, cobertura e filtros. Para conferir uma afirmação do Markdown, consulte também o item estruturado com os mesmos filtros. Cada bloco e item tem referência própria.

O vínculo individual impede a operação de grupo. O host habilita dados de contrato com `--private-fields`. Por padrão, os dados privados são retirados antes do cache e da renderização. A projeção usa os snapshots autorizados, sem estimativa externa de valor de mercado, leitura de save atual ou personalizações de exibição. O catálogo mantém em memória apenas o último produto e a última projeção, condicionados à revisão, permissões e seleção. A verificação detalhada está no [registro de CT-03](../atlas-intelligence-stage-2.md).

O HTTP aceita a mesma união inclusiva na rota `/sporting-reports`. Em `/sporting-reports/attributes`, `view=snapshot` seleciona o perfil público de atributos observados, com o filtro HTTP `q`. O perfil exclui dados financeiros na origem e informa quando a observação de PlayStyles do save atual é indisponível no corte. Uma configuração local de aliases ou ocultação incompatível recusa essa vista antes da pesquisa. A vista padrão `view=ui` continua com sua própria apresentação.

### Consultas coletivas por snapshot

No Evolution, use `get_sporting_report` com `report=performance`, `section=collective` e um `product`. No HTTP desktop, use `GET /api/careers/{id}/sporting-reports/collective` com `season_index`, `snapshot_id` e a mesma seleção esportiva. Os filtros desconhecidos, repetidos e vazios são recusados na rota. A seleção aceita temporada até o corte, `month`, intervalo inclusivo ou `semester`. `evolution` usa apenas dois intervalos disjuntos e em ordem cronológica.

O corpo HTTP e o fato `collective:summary` informam `product`, `teamEaId`, `windows`, `populations`, `warnings` e `rowCount`. O corpo HTTP traz `rows`. No Evolution, percorra `next_cursor` para recuperar os fatos `collective:{id}` na mesma ordem. Cada fato tem recibo próprio. Uma comparação informa denominadores dos dois lados no recibo. Fonte parcial, meses em andamento e população sem amostra elegível aparecem na cobertura. Use a identidade pública para conferir corte, política, build e a fonte SQLite testemunhada.

| Produto | Seleção adicional |
| --- | --- |
| `ranking` | `foundation`, `metric`, `source`, `unit`, `direction` e `position` opcional. |
| `comparison` | `player_id`, `other_player_id`, `foundation`, `source` e `unit`. |
| `dossier` | `player_id`. O item inclui o seletor de detalhe `section=rates`. |
| `consistency` | `player_id` e `position` opcionais. |
| `evolution` | `left_start_month`, `left_end_month`, `right_start_month`, `right_end_month`, `foundation`, `source`, `unit` e `player_id` opcional. |
| `opposition` | `player_id` opcional. O denominador distingue jogos da equipe de jogos com participação do atleta. |

A consulta de grupo exige catálogo Evolution sem vínculo a jogador. No desktop, requer apresentação compatível com o perfil de observação. Aliases ativos ou ocultação local levam à recusa antes da leitura. A rota coletiva e as demais [consultas tipadas do Plano 02](../superpowers/plans/2026-12-24-atlas-inventario.md) ficam no HTTP desktop. As rotas de lista tipadas recebem `limit` de 1 a 50 e `offset`. O Evolution usa seu cursor opaco e os limites do envelope 2.0.

### Calendário e partidas no HTTP local

As vistas tipadas de `/api/snapshots/{id}/matches` e `/api/snapshots/{id}/matches/{fixture}` consultam o corte em leitura. Os resultados estruturados incluem `status`, `items`, `quality`, `warnings` e `next_offset`. As listagens admitem até 50 itens por consulta. No MCP, a navegação segue o cursor opaco e preserva recibos próprios.

| Vista HTTP local | Operação Evolution | Seleção |
| --- | --- | --- |
| `calendar` na lista | `list_matches` | Equipe, competição, datas e `fixture_state` opcional, com `completed`, `scheduled` e `unknown`. |
| `summary` no detalhe | `get_match_details` | Uma partida no corte. Resultados futuros ficam ausentes. |
| `teams`, `participants` e `report` no detalhe | `get_match_statistics` | Seção do export elegível. Participantes aceitam `player_id`. A projeção preserva disponibilidade e proveniência. |
| `comparison` no detalhe | `compare_matches` | Partida do caminho e `other_fixture_id` no mesmo corte. |
| `tactics` na lista ou no detalhe | `get_tactical_metrics` | Posse observada no save por intervalo ou por partida, com cobertura. |

O acesso remoto preserva a vista legada dessas rotas. As vistas tipadas do grupo de partidas estão habilitadas para o servidor desktop local. A paridade foi ensaiada com fixtures de teste. [Matriz de verificação](../atlas-intelligence-matriz-paridade.md)

### Participação do jogador e cobertura do clube

`get_player_performance` informa `quality.player_fixture_counts` no recorte de jogador, datas e competição solicitados. Em `summary`, o denominador associado à referência do item contém os mesmos valores com as chaves preexistentes. A projeção assinada mantém seu formato. As comparações publicam `player_fixture_counts` por período ou jogador em `quality`.

| Campo em `player_fixture_counts` | O que conta | Robertson, H/179 |
| --- | --- | ---: |
| `eligible_managed_fixtures_in_query` | Jogos elegíveis do clube gerido, com os filtros da consulta. | 29 |
| `player_fixtures_in_history_or_complete_matchstats` | União por fixture em que há registro individual de histórico ou de MatchStats completo. | 24 |
| `player_fixtures_in_snapshot_history` | Fixtures com atuação individual no histórico importado do snapshot. | 15 |
| `player_fixtures_in_complete_matchstats` | Fixtures com registro do jogador em um export completo e elegível. | 23 |

A seção `snapshot_history` mantém minutos e nota de partida ponderada na sua amostra. Robertson tem 980 minutos e nota 7,85 nessa seção. `get_data_quality_report` informa `quality.managed_fixture_matchstats_coverage` para o clube gerido no corte, com `completed_managed_fixtures_at_cut` e `fixtures_by_matchstats_state`. Em H/179, o clube tem 29 jogos concluídos, dos quais 27 têm MatchStats completo, um tem recuperação parcial e um tem export ausente. Esses estados medem a disponibilidade do export por jogo do clube. A presença de um atleta é consultada no recorte individual. Os campos curtos preexistentes de `quality` permanecem como aliases de compatibilidade.

### Produtos analíticos nativos por atleta

`get_player_analysis` exige `player_id` além do escopo Evolution. Cada seção devolve um item, com recibo revalidável por `get_data_provenance`.

| Seção | Leitor nativo e conteúdo | Limites |
| --- | --- | --- |
| `commission` (padrão) | `commission._commission_metrics` com persistência desativada. Projeta o jogador, a versão do cálculo, a cobertura, as notas ponderadas, a forma, a posição observada e a comparação funcional quando admissível. | A Comissão usa suas amostras e regras existentes. A seção se abstém quando o EA ID foi reutilizado e a agregação nativa não garante separação da encarnação. Posição observada tem origem por atuação e não comprova instrução tática. |
| `monthly` | `monthly_reports.build_season_report`. Projeta os meses da identidade atual, com uso, nota aritmética, melhor e pior atuação, indicadores por posição, produção, comparação mensal e as atuações já classificadas contra adversários superiores. | Mês vigente pode estar parcial. Superior significa divisão superior na classificação do relatório no corte. Essa regra é distinta de força de elenco medida por overall pré-jogo. Minutagem e nota mensal conservam a precedência do próprio leitor. |
| `monthly_summary` | Seleção dos mesmos meses e adversários de `monthly`, com exposição, notas, posições e amostra. | Serve ao briefing quando o relatório completo excederia o orçamento de uma página. |
| `keeper` | Contexto de goleiro dos exports elegíveis e `summarize_keeper_matches` com denominadores nativos. | Finalizações no alvo conciliadas para a taxa de defesas. Minutos válidos próprios para cada taxa por 90. |
| `defense` | Ações e contexto de `defense_context` por setor observado. | Contexto coletivo estimado, sem reconstrução de eventos. |

O MCP enumera os produtos e preserva os campos do Atlas. As projeções de análise têm escopo de elenco gerido no corte e deixam explícitos fonte, método, denominador e cobertura. Nenhum índice ou peso adicional é aplicado pelo MCP. Para candidatos externos há cadastro, adequação e avaliação de funções em `get_player_profile`. A [qualificação do departamento](evolution-qualification.md#produtos-do-departamento-no-pr-30) descreve as seções de perfil, pós-jogo e elenco, com os limites das amostras.

### Métricas determinísticas da versão 1

| Métrica | Método, unidade e denominador | Ausência e proveniência |
| --- | --- | --- |
| `player.performance` por fixture | União de fixtures geridos com participação registrada. Para minutos e nota de jogo, cada campo MatchStats elegível tem precedência sobre o mesmo campo do histórico. Minutos somam valores conhecidos. Nota média aritmética por atuação com nota, duas casas. | Sem somar duas fontes da mesma partida. A resposta mantém minutos/nota de cada origem, contagem da amostra e fixtures associados. |
| Histórico de atuação do snapshot | Minutos somados nas linhas observadas. Para `weighted_rating_15_minutes`, regra de ponderação da Comissão nas atuações importadas de pelo menos 15 minutos, duas casas. Unidade nota de partida. | Denominadores separados entre histórico, universo e MatchStats. A Comissão também admite contribuição registrada para sua contagem de forma. |
| Contadores e eficiência MatchStats | Quantidades e xG sem pênalti por soma, xG e xA apresentados com três casas. Aproveitamento de passe é o total de completos dividido pelo total de tentativas, vezes 100, segundo o agregador canônico. | Campos ausentes ficam fora do denominador da soma. Taxas exigem seus insumos elegíveis. A recuperação parcial não entra na amostra completa. |
| NPK-xG, xA, chutes e passes-chave por 90 | Agregador nativo em modo preciso. Soma da métrica × 90 ÷ minutos positivos das linhas que possuem a métrica, duas casas no resultado. | A taxa fica ausente se um contribuinte carece de minutagem positiva. O item informa os minutos usados. |
| `team.performance` | Soma de gols a favor/contra e W/D/L pelo placar, sem penalidades de desempate. MatchStats agrega chutes, passes, completos e NPK-xG com cobertura por campo. | Jogos sem placar observado ficam fora de W/D/L e gols. Partidas sem export completo ficam fora da amostra detalhada. |
| Variação absoluta entre recortes | Diferença direita menos esquerda sobre contadores observados e minutagem do atleta ou somas de resultados do clube. | As respostas incluem denominadores dos dois lados. Pontos de nota ou atributos usam as operações e escalas específicas. |
| `team.possession_mean` | Média aritmética dos percentuais de posse do lado observado no save, duas casas. Unidade percentual. | Denominadores de partidas elegíveis e observadas. Cada observação tem fonte MXIF e corte. |
| `player.snapshot_delta` | Valor observado posterior menos anterior, em pontos de overall, potencial ou atributo de mesmo nome. | `null` quando um lado não tem o campo. Escala do jogo é distinta de nota de partida. |
| `competition.snapshot_leader` | Leitor Atlas de líderes. Consolida partições dos clubes representados. Notas são ponderadas por aparições válidas, com piso `max(3, round(max_aparições × 0,25))`. Retorna cinco líderes por métrica. | Os desempates canônicos usam métrica secundária ou amostra e depois identidade. O universo é o acumulado do corte, sem overlay ao vivo ou simulação. |
| `squad.composition` e `sporting.coverage` | Contagens por posição nominal, idade datada e estados de cobertura. | Contagens discriminam universo elegível, dado desconhecido e observação válida. |

## Proposta histórica de contrato

O servidor oferece o envelope a novas operações com `outputSchema` explícito e versões próprias. O contrato esportivo independe do transporte. Em MCP, o payload é o `structuredContent`; a cópia textual permanece disponível enquanto houver clientes que a utilizem.

| Campo | Contrato proposto |
| --- | --- |
| `schema_version` | Versão do envelope. Versões de métrica e adapter têm campos próprios. |
| `status` | `ok` para resultado válido conforme pedido, `empty` para seleção executada com zero itens, `partial` quando parte do dado solicitado está disponível, `unavailable` quando a seleção é válida e sua fonte/capacidade está ausente, `error` para rejeição ou falha. Uma lista sem observações em uma fonte suportada pode ser `empty`; falta de fonte ou de corte materializado é `unavailable`. |
| `context` | IDs estáveis e autorizados de workspace/carreira, `game`, `adapter_id`, `adapter_version`, `season_index`, `epoch` e `snapshot_id` resolvido, `career_date`, `data_revision`, `query_parameters` normalizados. `epoch` significa época de autoridade H comprovada. Em caso de rejeição anterior à resolução, campos ainda desconhecidos ficam nulos ou o contexto fica nulo. `epoch` ausente em cópias sem registro informado recebe razão em qualidade. Fornecer contexto por recorte (`contexts`) em agregações de dois cortes. |
| `data` | Objeto tipado por ferramenta. Coleções têm `items` e paginação opaca com `next_cursor`; `total` é opcional e só aparece se exato. Campos ausentes são nulos no schema previsto, com causa em `quality.fields`. Para `error` ou `unavailable`, `data` pode ser nulo. |
| `provenance` | Coleção de referências com IDs opacos, origem, cadeia de aquisição, método, versão, natureza do valor e chaves de relação seguras. Itens/campos apontam para essas referências; agregados referenciam entradas e fórmula versionada. |
| `quality` | Universo/recorte, cobertura por campo, denominadores e estados tipados; `observed_count`, `eligible_count`, `missing_count` quando mensuráveis e razões quando não forem. Cada métrica publica unidade e grão (jogo, período, jogador ou corte), fonte e versão por valor. |
| `warnings` | Array de objetos com `code`, campo/escopo quando aplicável e mensagem segura. Usar para amostra pequena, incompatibilidade entre fontes, atraso de captura, recorte parcial, época desconhecida ou limite de precisão. |
| `error` | Opcional e presente em `status=error`, com código seguro, `retryable` e indicação de recuperação quando aplicável. Incluir `invalid_arguments`, `access_denied`, `scope_unavailable`, `revision_changed`, `invalid_cursor`, `budget_exceeded` e `source_read_failed`. Falhas de protocolo continuam JSON-RPC. `isError` é verdadeiro para falhas de execução/validação da ferramenta, com o envelope no resultado quando houver. |

### Aquisição e natureza

| Dimensão | Valores e exemplo |
| --- | --- |
| `acquisition` | Cadeia de etapas `direct_extraction`, `imported` ou `manual_record`. Um valor de posse observado pode ter sido extraído do save e importado no Atlas, com leitor e versão em cada etapa. Uma anotação do técnico entra como registro manual. |
| `value_kind` | `observed` para placar e valores registrados na fonte esportiva, `deterministic_calculation` para soma/taxa, `inference` para formação estimada a partir de posições ou intervalo de uma transferência, `estimate` para valor/salário modelado, `manual` para dado informado pelo usuário. Uma inferência pode ter algoritmo determinístico e ainda exigir natureza `inference`. |
| Origem e vínculo | `source_kind` identifica snapshot, resultado Hub, export MatchStats, recuperação de save, ledger, registro manual ou publicação. `reference_id` é opaco; recibo, comprovante de conteúdo, fórmula e versão são resolvidos conforme a permissão. Fonte importada e valor observado podem coexistir. |
| Cobertura | `available`, `partial`, `missing`, `not_applicable`, `withheld` ou `unsupported` no nível de campo/domínio. Distinguir ausência, fonte presente sem vínculo, dados filtrados pela amostra, corte indisponível e campo sem permissão. O contrato público pode usar um estado genérico quando `withheld` revelar a existência de dado privado. |

Exemplo sintético de uma métrica com cobertura parcial no clube. Identificadores e revisão são ilustrativos.

```json
{
  "schema_version": "2.0",
  "status": "partial",
  "context": {
    "workspace_id": "ws_demo", "career_id": "career_demo", "game": "EA Sports FC 26",
    "adapter_id": "fc26", "adapter_version": "1", "season_index": 1, "epoch": 2,
    "snapshot_id": "cut_demo", "career_date": "2026-10-31", "data_revision": "rev_demo",
    "query_parameters": {"metric_ids": ["team.possession_pct"]}
  },
  "data": {"items": [
    {"fixture_id": "fixture_demo1", "metric_id": "team.possession_pct", "metric_version": "1", "value": 52,
      "unit": "%", "grain": "fixture", "provenance_refs": ["ev_save"]},
    {"fixture_id": "fixture_demo2", "metric_id": "team.possession_pct", "metric_version": "1", "value": null,
      "unit": "%", "grain": "fixture", "provenance_refs": ["ev_scope"]}
    ], "next_cursor": null},
  "provenance": [
    {"reference_id": "ev_save", "source_kind": "save", "acquisition": ["direct_extraction", "imported"],
      "value_kind": "observed", "relation": "metric_value"},
    {"reference_id": "ev_scope", "source_kind": "snapshot", "acquisition": ["direct_extraction", "imported"],
      "value_kind": "observed", "relation": "fixture_in_scope"}
  ],
  "quality": {"eligible_count": 2, "observed_count": 1, "missing_count": 1,
    "fields": [{"metric_id": "team.possession_pct", "state": "partial", "reason": "save_block_missing"}]},
  "warnings": [{"code": "incomplete_sample", "message": "A amostra contém uma fixture sem observação da métrica."}]
}
```

Na projeção final, uma referência de escopo pode comprovar que a fixture pertence ao corte. A referência de um valor observado aponta à fonte que contém o valor. Denominadores distinguem contagem de jogos, minutos válidos, tentativas, jogadores cobertos e população elegível. O mesmo campo com zero observado mantém valor `0` e cobertura disponível. Agregados anexarão a revisão de cada corte e a regra de equivalência entre unidades.

## Revisões e migração

- Separar `epoch` do Storage V2, revisão verificável da geração e revisões de famílias de dados. `data_revision` é opaco, vinculado à época, cortes, versões de domínio consultadas e modelo/regra. Filtros, ordenação, identidade e escopo entram na validação de cursor, com autenticação feita pelo servidor. Usar marcas de revisão que detectem chegada tardia, supersessão e reordenação; quando a família não tem versão barata e confiável, iniciar em recortes materializados, sem prometer estabilidade de paginação entre leituras mutáveis.
- Colocar novos nomes e schemas lado a lado com os seis v1. Preservar argumentos, chaves, semântica, anotações, IDs, ordenação, erros, cursores, SHA-256 e versões MCP legadas enquanto os clientes estiverem vinculados. O mapeamento de v1 para v2 normaliza `scope` em `context`, `items` em `data`, cobertura e fontes nos novos campos. Informações ausentes no v1, como `epoch`, ficam explicitamente desconhecidas sem metadado confiável. [Contrato efetivo v1](tool-inventory.md).
- Clientes selecionam a versão pelo catálogo do servidor e guardam a versão junto a cada referência. O verificador legado mantém o algoritmo v1. O verificador novo qualifica escopo, revisão, valor, identidade, natureza e origem, e o resultado distingue a validade da referência da conclusão esportiva. Comparar a projeção antiga e a nova no mesmo H antes de migrar OpenCode e Sheffield. [Cenários de compatibilidade](testing-strategy.md).
