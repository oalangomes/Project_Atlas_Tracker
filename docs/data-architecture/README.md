# Arquitetura de dados do Atlas

Auditoria de descoberta de 17/12/2026, no checkout `codex/atlas-storage-v2-docs`, base Git `87e5ffe`. A coleta inicial abriu o workspace ARGILA, carreira interna 1, H na época 2. O corte cronológico 170 tinha sequência 169. Na rechecagem, o snapshot 171 apareceu retroativamente e a sequência do corte 170 passou a 170, com o mesmo schema e a mesma época. A fixture Norwich do corte 168 serve como exemplo histórico de ponta a ponta. A correção e a comparação A/H do overlay no corte-base 167 têm validação própria.

| Consulta | Documento |
| --- | --- |
| Bancos, tabelas, chaves, colunas, views, índices e entidades | [Inventário físico e lógico](database-inventory.md) |
| Campos, fontes, transformações, unidades e disponibilidade | [Dicionário](data-dictionary.md) |
| Evidência, hashes, revisões e exemplos rastreados | [Linhagem](source-lineage.md) |
| Da captura à publicação | [Pipelines](ingestion-pipeline-map.md) |
| Dependências de HTTP, interface, relatórios e agentes | [Consumidores](consumer-dependencies.md) |
| Separação de camadas e identidade canônica | [Modelo canônico](canonical-data-model.md) |
| Limites de compatibilidade e fronteira de adapters | [Versões do jogo](version-compatibility.md) |
| Identidade e acumulados Hub em A/H | [Decisão, contrato e regressão](hub-overlay-identity-contract.md) |
| Qualidade esportiva e contrato de leitura para agentes | [Contratos de qualidade](data-quality-contracts.md) |
| Parecer, prioridades e verificação | [Relatório executivo](architecture-discovery-report.md) |

Os rótulos **IMPLEMENTADO**, **IMPLEMENTADO PARCIALMENTE**, **NÃO IMPLEMENTADO**, **NÃO VERIFICADO** e **NÃO NECESSÁRIO NO MOMENTO** descrevem cada capacidade no relatório. Evidência em código ou teste existente demonstra uma regra ou cenário. Coleta em SQLite demonstra a estrutura ou o registro inspecionado. Evidência operacional histórica conserva o corte e as condições da sua janela. [Índice do acervo](../evidence-index.md)
