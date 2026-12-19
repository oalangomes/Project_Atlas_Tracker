---
name: atlas-sports-investigation
description: Investigar o Sports MCP, interpretar cobertura e revalidar evidências de um dossiê esportivo Atlas.
---

# Consulta e prova esportiva

- Confirme o escopo no `context` da resposta. Use os mesmos workspace, carreira, temporada, corte e revisão. Se uma revisão mudar, repita a cadeia essencial ou registre a interrupção. Um ID numérico fora desse escopo tem identidade indeterminada.
- Perfil descreve o cadastro no corte. O resumo de desempenho é autoridade para agregados do jogador. Consulte atuações para um fato de partida ou divergência específica. Use `limit` e o cursor emitido mantendo filtros. A primeira página é uma amostra, mesmo quando contém dados suficientes para uma observação.
- Para o jogador, leia `quality.player_fixture_counts`. A união conta fixtures distintos com histórico ou MatchStats completo. `player_fixtures_in_complete_matchstats` exige um registro do atleta no export. Os jogos elegíveis do clube abrangem também partidas sem evidência do atleta.
- A cobertura do clube vem de `get_data_quality_report` em `managed_fixture_matchstats_coverage`. Um export completo comprova disponibilidade de dados da partida. Consulte a fonte individual antes de concluir participação, minutagem ou titularidade.
- Para revalidar, copie `tool`, `item_id`, `reference_id`, `data_revision` e `query_parameters` da resposta original para `get_data_provenance`. `data.verified=true` revalida o item. Conferir se o valor citado tem a mesma semântica continua sendo responsabilidade do analista. Use o ID devolvido, sem reconstruir referências.
- Se dois registros divergirem, indique fonte e recorte. Preserve o valor explícito de cada fonte ou consulte a projeção própria. Ausência, parcialidade, zero e erro têm significados diferentes.

Exemplo fictício. O export do clube existe em oito de dez jogos. O atleta aparece em cinco exports e tem registros em seis jogos na união. Cada número mantém seu universo. Afirmar oito participações a partir da cobertura do clube excede a evidência.
