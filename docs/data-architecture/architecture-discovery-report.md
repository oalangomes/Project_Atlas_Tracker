# Parecer executivo

**ARQUITETURA MAPEADA COM LACUNAS.** O Atlas tem identidade e cronologia de carreira, observações persistidas por corte, autoridade de armazenamento, reconciliação de captura e contratos esportivos em partes do produto. Ainda falta ligar sistematicamente cada valor à unidade, natureza, revisão do leitor e evidência bruta. A independência de formatos do jogo fica parcial enquanto regras FC26 são interpretadas em JSONs e leitores que chegam aos consumidores. [Inventário](database-inventory.md) · [Linhagem](source-lineage.md) · [Dependências](consumer-dependencies.md)

O registro de ARGILA indicou **H na época 2** e foram catalogadas **104 tabelas físicas**, incluindo controle interno SQLite. A rechecagem encontrou **170 snapshots**. O novo snapshot 171 entrou em data de jogo anterior à do corte 170, que continuou como último da cronologia. No caso Norwich, o resultado provisório do Hub no snapshot 167, o export 95 e a confirmação no 168 coexistem. Esses marcos ajudam o consumidor a localizar a observação que fundamenta cada resposta. [Coleta física](database-inventory.md#bancos-arquivos-e-escopos) · [Percurso verificado](source-lineage.md#exemplo-verificado-do-arquivo-ao-consumidor)

## Estado das capacidades

| Capacidade | Classificação | Evidência ou lacuna |
| --- | --- | --- |
| Storage V2, esquema, epoch e pipeline incremental | **IMPLEMENTADO** | H verificado em leitura e inventariado. Testes existentes documentam rollback de transação, admissão e virada. [Storage](../storage-v2.md) · [Pipeline](ingestion-pipeline-map.md) |
| Entidades, dicionário e catálogo semântico | **IMPLEMENTADO PARCIALMENTE** | Modelo lógico por corte, definições esportivas e documentação de campo. JSON, enums nativos e campos de runtime ainda carecem de contratos sistemáticos e homologação. [Dicionário](data-dictionary.md) |
| Linhagem de snapshot, export, captura e análise | **IMPLEMENTADO PARCIALMENTE** | IDs, hashes e vínculos por artefato e item. O mapa por campo é manual, com parser/contrato registrados de forma desigual. [Linhagem](source-lineage.md) |
| Lote transversal de proveniência | **NÃO IMPLEMENTADO** | A transação é por snapshot e as fontes complementares têm identidades próprias. Um ID transversal exigiria problema concreto de coordenação que os IDs atuais não cubram. [Pipelines](ingestion-pipeline-map.md) |
| Qualidade e distinção de estimativas | **IMPLEMENTADO PARCIALMENTE** | Estados de cobertura, alguns ranges e denominadores, versões e fontes. Motivo de ausência, natureza e unidade precisam ser propagados uniformemente nos dados destinados ao agente. [Qualidade](data-quality-contracts.md) |
| Enriquecimento de nomes e clubes no overlay Hub em H | **IMPLEMENTADO E VERIFICADO EM REPLAY** | A reprodução anterior perdeu 86 nomes e isolou o fallback em um controle. A candidata resolve os 86 nomes no leitor lógico, separa os clubes e passa nos testes de rotas A/H. Homologação com o runtime publicado em uma ocorrência natural segue pendente. [Evidência inicial](source-lineage.md#overlay-ativo-de-totais-em-h) · [Correção](hub-overlay-identity-contract.md) |
| Produção operacional de pulso de transferências, cobertura de scouting e fonte esportiva externa | **NÃO VERIFICADO** | Tabelas, referências e leitores existentes cobrem partes desses domínios. Uma execução natural e o mapa de todos os campos precisam de evidência própria. [Pipelines](ingestion-pipeline-map.md) · [Dicionário](data-dictionary.md) |
| Modelo canônico independente do jogo e adapters para outros títulos | **NÃO IMPLEMENTADO** | Há normalização e separação parcial do layout SQLite. Sem adapters de outras gerações demonstrados. [Modelo](canonical-data-model.md) · [Versões](version-compatibility.md) |
| Compatibilidade FC24, FC25, FIFA anterior e futuros | **NÃO VERIFICADO** | A base analisada comprova capacidades do FC26 no recorte disponível. [Matriz de homologação](version-compatibility.md) |
| Sports MCP | **IMPLEMENTADO** para seis tools locais e **IMPLEMENTADO PARCIALMENTE** para uma interface de proveniência geral | Escopo, leitura restrita, referência e revisão por resposta. Vínculo do arquivo a autoridade publicada e detalhes de parser/qualidade por valor ainda precisam de contrato de sessão ou exposição complementar. [Sports MCP](consumer-dependencies.md#sports-mcp-e-opencode) |
| Integração OpenCode, ai-memory e Comissão agêntica | **NÃO IMPLEMENTADO** como fluxo operacional deste ciclo | Roadmap de integração, com experimentos anteriores e consumidor stdio disponível. [Roadmap](../roadmap.md#próximas-frentes) |
| Migração de banco ou novo armazenamento | **NÃO NECESSÁRIO NO MOMENTO** | Os casos prioritários pedem contrato, evidência e validação de fonte. SQLite H já sustenta a leitura por corte e dispõe de caminho de reversão testado em qualificação. [Storage](../storage-v2.md) |

## Ordem recomendada

| Ordem | Prioridade | Problema e critério de conclusão |
| --- | --- | --- |
| 1 | **P0**, qualidade e autoridade na leitura | Contratar campos críticos de identidade, placar, minutagem, nota, xG, potencial e contrato. A regressão do overlay usa o lote original do Hub. A matriz de nomes, clube atual, clube representado e contadores foi verificada. Definir casos de zero, falta, reconstrução parcial, estimativa, supersessão e corte futuro. Fixar no piloto a geração publicada, workspace, carreira, época, teto e permissões. |
| 2 | **P0**, OpenCode local com Sports MCP existente | Validar um conjunto de perguntas com provas, revisão, limites e lacunas de campo. O piloto precisa preservar natureza observada/estimada e revalidar referências. Priorizar discrepâncias encontradas antes de estender ferramenta ou roteamento. |
| 3 | **P1**, contrato de normalização e adapter piloto | Consolidar os mapeamentos realmente comuns e validar uma segunda família/build/título em amostras com arquivos brutos disponíveis. Se dois formatos entregam medidas diferentes, as capacidades devem expressar a divergência no contrato. |
| 4 | **P2**, proveniência mais granular e memória longitudinal | Melhorar locators, retenção, aliases e dependências nos campos usados pelo agente. Validar recuperação de memória com prova, corte, revisão e supersessão, com autorização própria para captura de sessões. |
| 5 | **P2**, Comissão agêntica apoiada na evidência | Medir fundamentação de afirmações, cobertura e comportamento na falta de dados antes de publicar análises. Reusar a validação de fatos e a Comissão existente. |
| 6 | **P3**, pesquisa de versões e sinais adicionais | Investigar compatibilidade de FIFA legado e novas versões, layouts binários e campos de scouting, de acordo com a evidência disponível e a utilidade concreta para consumidores. |

## Verificação e limites

A coleta usou SQLite `mode=ro&immutable=1` para os arquivos observados, depois de confirmar WAL e journal sem conteúdo pendente. A estrutura física foi comparada com as duas views temporárias do leitor lógico. Arquivos arquivados do Norwich foram lidos com o validador e funções de hash existentes. O HTTP do caso Norwich está documentado no acervo. As seis ferramentas foram exercitadas diretamente por `SportsTools`, com evidência do resultado verificada. A execução dos testes históricos e uma nova homologação de captura, publicação ou provedor ficaram fora desta descoberta.

As verificações de entrega cobrem links e âncoras internas, presença de tabelas/índices/triggers no catálogo, correspondência das FKs do ER, sintaxe dos três diagramas com a gramática Mermaid local e `git diff --check`. O patch preexistente fora do índice coincide com o estado inicial. A rechecagem por presença, tamanho e modificação detectou atividade operacional no H durante a auditoria, consistente com a entrada retroativa do snapshot 171 e o avanço do contador de escrita de 987 a 1006. O schema SQLite e o registro de época permaneceram iguais. As conexões da auditoria foram abertas em leitura e as duas coletas de schema ficaram estáveis durante suas próprias janelas.

## Fechamento da auditoria e da correção

**APROVADO COM RESSALVAS.** A candidata corrige a projeção de identidade e mantém a equivalência A/H no recorte. A série histórica e o contrato mínimo de proveniência estão publicados para revisão. A validação ocorreu com evidência real arquivada e bancos descartáveis, com a instância operacional fora da janela de overlay ativo. Falta uma ocorrência natural com runtime atualizado para homologação em operação.

| Documento da PR inicial | Verificação e ajuste |
| --- | --- |
| `docs/README.md` | Entrada no índice e links do contrato. |
| `README.md` em arquitetura de dados | Escopo, recortes 167/168 e encaminhamento para a decisão. |
| `architecture-discovery-report.md` | Estado histórico e evidência pós-correção separados. |
| `canonical-data-model.md` | Fronteira de projeção implementada diferenciada do modelo canônico futuro. |
| `consumer-dependencies.md` | Impacto por consumidor, campos de identidade e ranking. |
| `data-dictionary.md` | Chave da observação e distinção de clube atual e representado. |
| `data-quality-contracts.md` | FieldObservation, metadados disponíveis e contrato da sessão de leitura. |
| `database-inventory.md` | DDL preservado, objetos físicos e FKs do ER conferidos, novas views temporárias registradas. |
| `ingestion-pipeline-map.md` | Gates de ingestão revisados e responsabilidade de enriquecimento na leitura. |
| `source-lineage.md` | Hash, escopo e medidas da reprodução histórica, com link para a verificação da candidata. |
| `version-compatibility.md` | Paridade de armazenamento distinguida da homologação com outro jogo. |

A revisão começou no commit `7d3d34f` da [PR #22](https://github.com/oalangomes/Project_Atlas_Tracker/pull/22), base `master` em `466d5cd`. A implementação foi registrada em `82bd51d`. A sequência de commits de fechamento permanece na mesma branch autorizada, `codex/atlas-data-architecture-audit`, para permitir revisão conjunta de implementação, testes e documentação. O histórico da PR fornece as revisões, o diff e o estado de publicação.

| Entrega | Evidência |
| --- | --- |
| Projeção compartilhada e preservação física | As duas views temporárias resolvem o estado profissional no corte. O texto completo de `SCHEMA_SQL` coincide com a base da PR. [Implementação](../../atlas/db.py#L70) |
| Consumidores e ranking | Dashboard distingue o rótulo do overlay dos demais acumulados e mantém uma linha por jogador no recorte Hub. Competições usa a observação do overlay para apresentação e EA ID crescente apenas após empate esportivo completo. Perfil preserva a semântica do cabeçalho e do clube representado. [Dashboard](../../atlas/server_query_dashboard.py#L47) · [Competições](../../atlas/server_query_competitions.py#L193) · [Ranking](../../atlas/competition_leaders.py#L64) |
| Evidência real A/H | O hash do CSV conferiu com o original e o lote persistido. As 86 partições e os 30 jogadores coincidiram em A e H, com mesmos nomes, clubes, contadores, médias e ordem. Lorent Tolaj aparece com 20 gols na competição 824. |
| Leitura real com overlay inativo | O leitor lógico e a view persistente devolveram exatamente as mesmas 10.060 linhas do snapshot 172 de H e 9.130 linhas do checkpoint A no snapshot 166, em leitura imutável. O registro permaneceu em H, época 2. |
| Controles sintéticos | Cobrem clube distinto, ausência de observação ou clube, nome em branco, transferência, encarnação reutilizada, linha histórica sem observação no corte, aposentadoria do overlay, falta de mistura de identidades, cardinalidade e contratos das três rotas. [Regressões](../../tests/test_hub_overlay_identity.py) |
| Verificações executadas | Backend em Python 3.12: 932 testes contabilizados, 909 aprovados e 23 pulados, incluindo o teste real de Norwich entre os aprovados. Frontend: 186 testes aprovados, TypeScript estrito e bundle idêntico. Revisão documental: 406 referências internas, 22 relacionamentos do ER, três diagramas Mermaid e patch sem erros de whitespace. |
| Proveniência e decisão | Contrato de campo por fonte, escopo, transformação e qualidade. A decisão arquitetural registra alternativas e mantém a persistência existente. [Proveniência](data-quality-contracts.md#fieldobservation-e-metadados-existentes) · [Decisão](hub-overlay-identity-contract.md) |
| Limites e riscos | A leitura por SQL físico qualificado continua a acessar as views históricas. A correção precisa chegar ao runtime operacional após revisão e publicação autorizadas. Compatibilidade FC24/FC25 e demais jogos continua sem prova. As seis ferramentas MCP preservam o contrato atual. |

**Decisão de revisão.** A PR está tecnicamente pronta para revisão, com o inventário consolidado e as três rotas validadas. A projeção aceita os layouts A e H. Um adapter de outra versão do jogo ainda exige homologação de identidade, unidades e campos. O piloto OpenCode pode avançar na fronteira local somente leitura e com validação explícita de geração, carreira, corte, revisão e permissões. [Condições do piloto](data-quality-contracts.md#exposição-gradual-no-sports-mcp-e-opencode)
