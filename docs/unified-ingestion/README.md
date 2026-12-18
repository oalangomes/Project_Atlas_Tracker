# Unified Save Ingestion

Projeto técnico da Fase 1 do Atlas, em 17/12/2026. A descoberta toma como referência a `master` remota após a integração da [PR #22](https://github.com/oalangomes/Project_Atlas_Tracker/pull/22). A Fase 2A acrescenta o contrato v1 executável e a extração explícita de posse. A Fase 2B acrescenta o importador de posse em cópias de bancada A/H. A [Fase 3](possession-journal-handoff.md) amplia a bancada para restauração do diário e transferência de escritor com evidência real. A adoção operacional mantém aceites próprios.

| Consulta | Documento |
| --- | --- |
| Ativação e aceite operacional em ARGILA/H, com evidências dos cortes 176 e 179 | [Estabilização operacional](post-cutover-stabilization.md) |
| Resultado, lacunas e condições para avançar | [Parecer executivo](unified-ingestion-discovery-report.md) |
| Entrada, validação, vínculo, escrita e recuperação atuais | [Arquitetura atual](current-save-reader-architecture.md) |
| Decodificadores, auxiliares e saídas por domínio | [Inventário](reader-inventory.md) |
| Proteções existentes e fronteiras de reúso | [Mecanismos reutilizáveis](reusable-ingestion-mechanisms.md) |
| Manifesto, conteúdo, integridade e identidades | [Contrato do pacote](extraction-package-contract.md) |
| Como gerar, validar e comparar os pacotes de posse | [Piloto de extração](possession-extraction-pilot.md) |
| Estados, retry, quarentena e retenção | [Ciclo de vida](ingestion-lifecycle.md) |
| Importadores, Storage V2 e consumidores | [Importação canônica](canonical-import-architecture.md) |
| Recuperação, escritor único e paridade A/H | [Bancada de importação de posse](possession-import-lab.md) |
| Backup, restauração e transferência do escritor | [Homologação em cópias reais](possession-journal-handoff.md) |
| Compatibilidade semântica e homologação por versão | [Adapters por jogo](game-adapter-architecture.md) |
| Piloto de posse e transição | [Migração](migration-strategy.md) |
| Comparação de alternativas e registros de decisão | [Decisões arquiteturais](architecture-decisions.md) |
| Contratos, recursos e ordem de migração | [Matriz de coortes em H](domain-migration-matrix.md) |
| Provas, medições e pendências da homologação | [Qualificação integrada H](integrated-qualification.md) |
| Procedimento de ativação, retorno e retenção | [Plano de cutover](operational-cutover-plan.md) |

**Fato comprovado** identifica comportamento sustentado pelo código ou pelo contrato da base examinada. **Observado** identifica resultado medido nesta fase. **Hipótese** exige evidência adicional. **Proposta** descreve um desenho para validação. **Decisão pendente** identifica o que depende de evidência ou aprovação posterior.

Os contratos existentes de [arquitetura de dados](../data-architecture/README.md), [linhagem](../data-architecture/source-lineage.md), [qualidade](../data-architecture/data-quality-contracts.md), [ingestão incremental](../incremental-ingestion.md) e [Storage V2](../storage-v2.md) são referências normativas para o desenho.
