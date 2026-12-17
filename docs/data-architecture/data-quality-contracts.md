# Qualidade e semântica dos valores

O Atlas já valida identidade, presença de arquivos, algumas faixas e o estado de export. Catálogo, DAD-05, diagnóstico, recibos de derivados e provas do MCP cobrem aspectos complementares. O catálogo define indicadores, a cobertura mede a disponibilidade no recorte, e o diagnóstico informa o estado de uma captura. Um pacote válido ou completo ainda pode deixar campos ausentes. [Validador de snapshots](../../atlas/manifest.py) · [Validador MatchStats](../../atlas/match_stats_importer.py#L105) · [Cobertura](../coverage-audit.md) · [Evidência MCP](../../scripts/atlas_sports_mcp.py#L108)

## Contrato de referência por campo

| Dimensão | Regra proposta | Evidência atual e lacuna |
| --- | --- | --- |
| Identidade e tipo | Definir ID estável do campo, sujeito, granularidade, tipo, domínio aceitável, timezone quando houver e unidade explícita. | DDL e catálogo cobrem parte do escopo. Campos de JSON e origem binária exigem definição e testes por versão. |
| Obrigatoriedade | Diferenciar chave imprescindível, valor obrigatório por capacidade declarada e valor opcional. | Snapshot rejeita certas identidades e gera avisos de faixa. Parte das normalizações descarta o motivo original. |
| Natureza e origem | Identificar observado, derivado exato, estimado, inferido por regra, inferido por IA, inserido pelo usuário e indisponível. Identificar fonte primária e método de aquisição em atributos próprios. | `origin`, `evidence_kind`, `operativeSource` e `stats_origin` existem em projeções específicas. O significado de tags como `performance_source=observed` precisa ser preservado no contexto do produtor. |
| Ausência e validade | Distinguir campo ausente, quebra de validação, origem incompatível, falta de vínculo, cobertura parcial e valor zero observado. | DAD-05 e MatchStats preservam parte desses estados. Defaults e coerção podem mesclar ausência e falso, como em MVP tipado. |
| Cobertura | Identificar numerador coberto, universo de referência e janela. Taxas trazem seus componentes, denominador e motivo quando suprimidas. | Métricas da Comissão, Relatórios, Comparação e cobertura do MCP têm amostras distintas. [DAD-05](../coverage-audit.md) |
| Tempo, atualização e revisão | Registrar data da observação, disponibilidade, corte solicitado, corte fonte e revisão. Evidência supersedida mantém identidade no histórico. | Snapshots, exports e MCP cobrem partes desse contrato. Uma época de geração também precisa ser distinguida da revisão de uma resposta. |
| Produção e confiança | Informar parser/transformação/modelo, versão, insumos e confiança quando definida/calibrada. Indicar limitações observadas de origem e método. | Recibos, catálogo e modelos versionam seus próprios cálculos. Não há envelope transversal de confiança e lineage por campo. |

## Exemplos de aceite

| Campo | Expectativa de um consumidor |
| --- | --- |
| `player.potential` | Se houver observação elegível, publicar pontos do snapshot com origem e identidade temporal. Se houver projeção da base, expor como outro valor, com produtor e evidências. Quando ausente, emitir indisponibilidade com motivo, sem preencher com projeção ou zero. [Base](../../atlas/youth_trajectory.py) · [MCP](../../scripts/atlas_sports_mcp.py#L277) |
| `wage.currentObserved` e `wage.market` | Em contrato de 11.500 por semana, preservar fonte do valor observado. Em falta de contrato, a estimativa pode aparecer no espaço de exibição com natureza explícita. Moeda e periodicidade precisam ser legíveis para exportadores e agentes. [Perfil financeiro](../../atlas/player_finance.py#L521) |
| `fixture.score` | Em Hub elegível, preservar capture ID, corte-base e origem transitória. Após confirmação, devolver a observação do snapshot quando elegível. Um placar de 0 a 0 exige observação concluída, como qualquer outro placar. [View](../../atlas/db.py#L300) · [MCP](../../scripts/atlas_sports_mcp.py#L193) |
| `match.team.npk_expected_goals` e `match.team.xg` | MatchStats pode fornecer NPK-xG e recuperação parcial fornecer xG. Publicar as unidades e origem com IDs de métrica distintos. O agregado estrito só usa a população elegível do campo. [Contrato MCP](../../scripts/atlas_sports_mcp.py#L238) · [Catálogo](../indicator-catalog.md) |
| `pass_accuracy_pct` e `shots_per90` | Zero observado participa da amostra. Denominador zero ou ausente mantém taxa indisponível. Informar população e minutos aceitos. Um percentual nunca vira média direta de percentuais de partidas. [Agregação](../../atlas/match_stats.py#L224) · [DAD-05](../coverage-audit.md) |
| `club.profitability` | Valor fora de 1–10 preservado no bruto e com aviso. Cálculo do controle salarial EA fica indisponível. Contrato observado e estimativa Atlas continuam avaliáveis conforme suas entradas. [Caso H-168](../evidence-index.md#operação-no-workspace) · [Regra](../../atlas/financial.py#L310) |

Para OpenCode, a apresentação pode exigir que fatos esportivos indiquem fonte e referência revalidável, e que números calculados ou inferidos usem rótulo de natureza e qualidade do item. Em revisão divergente, a consulta deve recompor a evidência ou declarar indisponibilidade. A memória deve guardar interpretações com escopo, revisão e referências, aplicar limite temporal e respeitar a política de supersessão. O mecanismo pode ser validado offline com itens das ferramentas existentes e exemplos de falta de campo, corte errado, geração substituída e export parcial. [Superfície atual](consumer-dependencies.md#sports-mcp-e-opencode) · [Política e roadmap](../atlas-agentic-intelligence.md)
