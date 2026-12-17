# Modelo canônico atual e arquitetura de referência

O Atlas já tem um núcleo lógico por carreira, corte, entidades e fixtures. Preserva observações históricas, associa exports com provas, e apresenta projeções lógicas compatíveis em dois layouts SQLite. O nome canônico usado na documentação de indicadores e o envelope de evidência do MCP já ajudam a separar produtores e consumidores. As colunas `*_ea_id`, as chaves de fixture, os nomes de arquivo no código, as máscaras FC26 e os JSONs com vocabulário dos produtores demonstram dependência de origem no domínio consultado. [Inventário](database-inventory.md) · [Catálogo](../indicator-catalog.md) · [Dependências](consumer-dependencies.md)

```mermaid
flowchart LR
    Raw["Bruto com locator e hash"] --> Normal["Observação normalizada com versão do leitor"]
    Normal --> Core["Identidade, observação e evento canônicos"]
    Core --> Derive["Derivação com fórmula e dependências"]
    Core --> Infer["Estimativa ou inferência com método e incerteza"]
    Core --> Read["Projeções de consumidores"]
    Derive --> Read
    Infer --> Read
    Read --> Agent["HTTP, relatórios e contratos de agente"]
```

| Camada de referência | O que existe | Contrato que faltaria explicitar |
| --- | --- | --- |
| Bruto | Manifesto, CSV, ZIP/diretório, recibos e save de vida útil própria, com trilha de acervo. | Identificador estável de artefato e arquivo, hash, revisão do formato, política de retenção, locator de campo e registro quando reproduzível. |
| Normalizado | Importadores por família, colunas tipadas e JSON. Validação de ranges em alguns produtores. | Resultado de parsing normativo com motivo de ausência, escala original, unidade e versão do normalizador. Evidência de conversão irreversível. |
| Canônico | Carreira/corte, fixtures, catálogo de entidades, estado/observação e granularidade de participante. | Identidades internas estáveis, aliases de origem por jogo, escopo e família. Integração entre observado no jogo, observado pelo usuário e cadastrado no Atlas. |
| Derivado | Catálogo de indicadores, cálculos por amostra, modelos versionados e recibos de mundo/dinâmica. | Dependências por valor ou agregado, fórmula/versionamento e comportamento quando uma observação é corrigida. |
| Inferido | Formação estimada, wage/valor de mercado, simulações e análise por IA. | Proveniência do método, evidências usadas, plausibilidade/confiança quando calibrada e natureza explícita no valor entregue. |
| Projeção | Views H e Hub, HTTP, exports de relatório e envelope de item MCP. | Serviços semânticos comuns para que uma projeção respeite seleção, qualidade e cobertura, mantendo diferenças funcionais justificadas de universo. |

O recorte mínimo de referência é uma observação com `subject_id`, `field_id`, escopo da carreira e corte, timestamps de jogo e de aquisição, referência de registro/artefato, produtor/versão e unidade. Cada valor preserva a identidade nativa sob namespace da fonte. Eventos usam uma identidade canônica e referências de evidência independentes, de modo que fixture, recibo e captura possam ser vinculados com regra explícita. Versões de armazenamento, produtor e contrato evoluem separadamente. [Identidade existente](../player-identity.md) · [Linhagem](source-lineage.md) · [Contratos](data-quality-contracts.md)

Três marcas temporais ajudam a explicar resultados no passado. Data efetiva da observação, momento em que a observação ficou disponível e revisão da leitura. Uma atualização pode superseder evidência e manter o original. A linhagem deve poder expressar uma faixa de datas em transferências e ausência de informação em taxas e métricas. [Cronologia](../incremental-ingestion.md) · [Versionamento e supersessão](../../atlas/match_stats_importer.py#L391)

O overlay Hub é um exemplo implementado da fronteira de projeção. A camada de leitura resolve a observação do corte em A ou H e entrega o mesmo contrato ao consumidor. A [decisão](hub-overlay-identity-contract.md) e o [envelope conceitual](data-quality-contracts.md#fieldobservation-e-metadados-existentes) atribuem identidade e origem separadamente a nome, clube atual e total representado.
