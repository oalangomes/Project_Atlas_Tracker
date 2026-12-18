# Contrato de resposta proposto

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
