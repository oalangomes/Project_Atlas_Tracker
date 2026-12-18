# Unified Save Ingestion

A arquitetura usa a ingestão unificada para saves FC26 e o Storage V2 H como destino operacional. A [PR #23](https://github.com/oalangomes/Project_Atlas_Tracker/pull/23) integrou as Fases 1–6 após o aceite em ARGILA. A candidata das Fases 7–8 retira a escrita direta e consolida o procedimento de configuração, checkpoint e recuperação. O [roadmap](../roadmap.md#unified-save-ingestion) acompanha publicação, aprovação e implantação.

| Consulta atual | Documento |
| --- | --- |
| Fluxo, persistência e fronteiras de autoridade | [Arquitetura](architecture.md) · [Premissa de exportação dos dados do save](architecture.md#premissa-de-exportação-dos-dados-do-save) |
| Ativação após aprovação, operação e recuperação | [Guia operacional](save-ingestion-operations.md) |
| Inventário de responsabilidades e riscos | [Aposentadoria do escritor](legacy-retirement-inventory.md) |
| Manifesto, JSONL, validação e identidades | [Contrato do pacote](extraction-package-contract.md) |
| Domínios persistidos e exclusões | [Matriz do FC26](domain-migration-matrix.md) |
| Compatibilidade e homologação de futuros jogos | [Guia de adapters](game-adapter-architecture.md) |
| Decisão de arquitetura e antecedentes | [Decisões](architecture-decisions.md) |

## Registros históricos

- Fase 1 — [Discovery](unified-ingestion-discovery-report.md), [arquitetura do leitor original](current-save-reader-architecture.md), [inventário de origem](reader-inventory.md) e [mecanismos reutilizáveis](reusable-ingestion-mechanisms.md).
- Fases 2 e 3 — [Extração de posse](possession-extraction-pilot.md), [bancada de importação de posse](possession-import-lab.md), [restauração do diário e transferência](possession-journal-handoff.md) e [desenho inicial de importação](canonical-import-architecture.md).
- Fases 4 e 5 — [Estratégia de migração](migration-strategy.md), [desenho do ciclo de vida](ingestion-lifecycle.md) e [qualificação integrada em H](integrated-qualification.md).
- Fase 6 — [Plano histórico de cutover](operational-cutover-plan.md) e [estabilização aceita, cortes 176 e 179](post-cutover-stabilization.md).

Os contratos de [arquitetura de dados](../data-architecture/README.md), [linhagem](../data-architecture/source-lineage.md), [qualidade](../data-architecture/data-quality-contracts.md), [ingestão incremental](../incremental-ingestion.md) e [Storage V2](../storage-v2.md) continuam referências das demais fontes.
