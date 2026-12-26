# Roadmap do Atlas

Linha de base de 17/12/2026, sobre a implementação em `4d8e437` e a
documentação de referência em `87e5ffe`. **O ciclo anterior está encerrado
para fins de desenvolvimento.**
A [auditoria de fechamento](backlog-closure-audit.md) preserva a classificação
individual e os aceites de evidência. O [backlog consolidado](backlog-consolidado.md#estado-vigente)
é a fila priorizada.

## Concluído no recorte registrado

| Marco | Aceite registrado |
| --- | --- |
| Integridade do ARGILA | Recuperação seletiva aplicada e verificada no corte 157 em A. [ARG-157](evidence-index.md#operação-no-workspace) |
| Engenharia e homologação do Storage V2 | H gravável, checkpoint de identidade, paridade A/H e admissão de escrita por época. A qualificação em cópia antecedeu a publicação. [Qualificação](atlas-storage-v2-qualification.md#qualificação-em-cópia) · [H-PUB-2](evidence-index.md#operação-no-workspace) |
| Migração operacional | H publicado na época 2 com retomada do launcher e watcher e prova de gravação em H. [H-PUB-2 e H-RUNTIME](evidence-index.md#operação-no-workspace) |
| Primeira partida natural em H | Recibo Hub e MatchStats da fixture 468344 foram vinculados à mesma captura. [H-168-MS](evidence-index.md#operação-no-workspace) |
| Snapshot pós-jogo e pipeline incremental em operação | O watcher e o worker persistiram o snapshot completo 168 na época 2. O vínculo foi promovido e o diagnóstico retornou `complete` no corte. [Pipeline](incremental-ingestion.md) · [H-168](evidence-index.md#operação-no-workspace) |
| Fase 6 da Unified Save Ingestion em ARGILA | `62c9398` ativo em modo `cohort` em H, época 2. Plymouth 3–0 Leeds no corte 176, com recibo conferido e MatchStats completo. Checkpoint independente do corte 174 reaberto. [Registro operacional](unified-ingestion/post-cutover-stabilization.md#cortes-primeira-captura-e-consumidores) |
| Estabilização da Unified Save Ingestion em ARGILA | Aceite aprovado com a captura natural completa de Nottingham Forest 2–5 Plymouth no corte 179. Vínculo, recibos, consumidores e Sports MCP verificados. [Aceite](unified-ingestion/post-cutover-stabilization.md#critérios-de-estabilidade-e-revisão-da-pr) |
| Sports MCP v1 em H | Seis ferramentas por stdio com origem e escopo explícitos. [Contrato](atlas-agentic-intelligence.md#atlas-sports-mcp-v1--14122026) · [H-MCP](evidence-index.md#operação-no-workspace) |
| Limpeza de bancadas e cópias redundantes | PR #15 integrou a limpeza do repositório. O acervo dos 44 blobs e a rechecagem de bancadas e cópias pós-virada têm registros próprios. [PR15 e H-RET](evidence-index.md#operação-no-workspace) |
| Consolidação documental pós-Storage V2 | Índice, arquitetura, pipeline, referência técnica, guia operacional e trilha de auditoria reunidos sobre a base pós-PR #15. [Índice](README.md) · [revisão PR #19](documentation-review-pr19.md) |

A revisão da arquitetura e a correção de identidade dos totais Hub foram verificadas na candidata à PR #22 em A e H descartáveis. O contrato de proveniência apoia o piloto local do OpenCode. Uma ocorrência natural com runtime atualizado e fontes de outros jogos têm aceites independentes. [Fechamento](data-architecture/architecture-discovery-report.md)

## Próximas frentes

**Atlas Intelligence · planejamento da implementação.** A [Comissão Técnica agêntica](atlas-intelligence-architecture.md) é a direção principal do Atlas Intelligence. Ela reúne as competências esportivas em uma conversa com investigação sob demanda. A Comissão nativa continua em operação como padrão do Atlas e referência para comparação.

A arquitetura, os [casos de uso e critérios de aceite](atlas-intelligence-use-cases.md) e o [plano de implementação por etapas](atlas-intelligence-implementation-plan.md) foram aprovados. A [Etapa 1](atlas-intelligence-stage-1.md) registra o contexto por edição e os controles para o fechamento da janela de transferências, primeira avaliação integrada prevista. A [Etapa 2](atlas-intelligence-stage-2.md) disponibiliza relatórios nativos pelo Sports MCP e registra a validação local de CT-03. A [Etapa 3](atlas-intelligence-stage-3.md) habilita investigação sob demanda pelo serviço local. O formato das respostas dos modelos ainda varia. A conversa na interface e o aceite integrado da janela pertencem à Etapa 4.

### Marcos históricos e componentes reutilizáveis

| Referência | Frente | Estado, dependências e objetivo à época |
| --- | --- | --- |
| 1 | **Player Analyst · Marco 1** · BASE-14/15 | Integração local em bancada comprovada com OpenCode CLI, Sports MCP e ai-memory. [Homologação](atlas-intelligence-m1.md#homologação) |
| 2 | **Player Analyst · Marco 2** · BASE-16 | Qualificação metodológica em bancada, comparação com a Comissão e revisão esportiva humana pendente. [Rubrica e evidências](atlas-agentic-intelligence.md#marco-2--qualificação-do-player-analyst) |
| 3 | **Sports MCP Evolution** | Camada de conhecimento compartilhada v2. O PR #28 depende dos contratos v1 e do Player Analyst existentes no #27. [Homologação](sports-mcp/evolution-qualification.md) · [Parecer de integração](sports-mcp/evolution-integration-review.md) |
| 4 | **Metodologia do Player Analyst** | Perfil v2 experimental com procedimento investigativo, competências, revisão e ensaio pareado em H. [Metodologia e evidências](player-analyst-methodology.md) |
| 5 | **Dossiê de Inteligência Individual** | Primeiro produto analítico. Especificação e exemplar factual de Alex Robertson em H/179 disponíveis para revisão. [Especificação](atlas-intelligence-dossier.md) · [Exemplar](dossie-alex-robertson-h179.md) · [Consolidação e plano de comparação](atlas-intelligence-consolidation.md) |
| 6 | **Match Analyst · Marco 3** | Agente planejado, pausado até decisão de retomada e aceite dos critérios de evidência do pós-jogo. [Roadmap MCP](sports-mcp/implementation-roadmap.md#execução-evolution) |

[Dependências para OpenCode](backlog-closure-audit.md#dependências-para-opencode) · [Experimentos e critérios](atlas-agentic-intelligence.md) · [Comissão nativa](comissao-tecnica-atlas.md)

## Unified Save Ingestion

O [PR #23](https://github.com/oalangomes/Project_Atlas_Tracker/pull/23) reúne o discovery e o contrato mínimo v1 com o [produtor explícito de posse FC26](unified-ingestion/possession-extraction-pilot.md). A [Fase 2B](unified-ingestion/possession-import-lab.md) validou recuperação após commit, escritor único e paridade A/H em cópias sintéticas descartáveis. A [Fase 3](unified-ingestion/possession-journal-handoff.md) estende o ensaio ao backup e à restauração do diário, com troca de escritor nas cópias reais. A Fase 4 migrou os domínios persistidos pelo scan e preparou o modo explícito de coortes sobre H. A Fase 5 compara legado e pacotes sobre H, com paridade em 99 relações nos cortes 166 e 167, recuperação de recibo em cópia integral e provas de concorrência. A homologação integrada foi aprovada com ressalvas, com integridade confirmada nas cópias, inclusive a restauração do corte 167. As limitações de corpus, desempenho e primeira jornada operacional constam na evidência. [Migração](unified-ingestion/domain-migration-matrix.md) · [Homologação](unified-ingestion/integrated-qualification.md) · [Plano de ativação](unified-ingestion/operational-cutover-plan.md)

A Fase 6 registrou o cutover e o aceite operacional em ARGILA/H, época 2. A PR #23 foi integrada à `master` em `56a7787`. As Fases 7 e 8 foram integradas na PR #24 em `9e909cd`. O reinício em produção e a recuperação coordenada de H foram aceitos no BASE-03. [Estabilização operacional](unified-ingestion/post-cutover-stabilization.md)

| Fase | Estado |
| --- | --- |
| 1 · Discovery | Concluída e integrada na PR #23. |
| 2 · Contrato e produtor | Concluída e integrada na PR #23. |
| 3 · Importador e piloto de posse | Concluída e integrada na PR #23. |
| 4 · Migração dos domínios | Concluída e integrada na PR #23. |
| 5 · Homologação integrada | Concluída no escopo aprovado. Evidência no H descartável e limitações registradas na PR #23. |
| 6 · Cutover e estabilização | Ativada e aceita no ARGILA. A PR #23 integrou após esse aceite. |
| 7 · Aposentadoria do escritor direto | Integrada na PR #24. O ARGILA usa exclusivamente H com ingestão unificada. Reinício e recuperação coordenada aceitos no BASE-03. |
| 8 · Consolidação | Arquitetura, contratos, guia e procedimentos integrados na PR #24. |

[Inventário das Fases 7 e 8](unified-ingestion/legacy-retirement-inventory.md) · [Arquitetura consolidada](unified-ingestion/architecture.md) · [Operação e recuperação](unified-ingestion/save-ingestion-operations.md)

## Storage V2 e Layout A

Os dois workspaces da instalação local estão em H. O ARGILA passou no aceite operacional de `463a585` e o LA-08 foi concluído nesse escopo. A compatibilidade de migração e o `quick_check` histórico inconclusivo permanecem registrados em LA-05. [Aceite operacional](atlas-storage-retirement.md#aceite-operacional-do-la-08) · [Backlog de aposentadoria](backlog-consolidado.md#aposentadoria-do-layout-a)

## Outros estados com evidência

| Item | Estado e recorte |
| --- | --- |
| Amplitude da captura · BASE-02 | **IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE**. A captura ponta a ponta do Norwich está concluída no caso registrado. A atualização visual e os novos cenários mantêm aceites próprios. [Evidência operacional](evidence-index.md#operação-no-workspace) |
| Recuperação de ARGILA · BASE-03 | **CONCLUÍDO**. Reinício em `cohort` e restauração isolada de H/179 com 34 âncoras, 10 recibos e replay idempotente. H/179 é o único checkpoint validado desta consolidação. [Aceite](unified-ingestion/save-ingestion-operations.md#aceite-do-base-03-em-argila) |
| Perfil em H | **IMPLEMENTADO — HOMOLOGAÇÃO PENDENTE** para a abrangência da abertura fria, BASE-04. H-RUNTIME registra acesso. [Medições](atlas-read-performance.md) |
| Pilotos ACP, memória mediada e fundamentação | **CONCLUÍDO** no recorte experimental. Integração e comparação A/B/C equivalente têm aceites em BASE-14/15/16. [Ensaios agênticos](atlas-agentic-intelligence.md) |
| Publicações de bancada retiradas | **DESCONTINUADO** para os registros isolados aposentados em 11/12. O registro do H operacional pertence ao workspace. [Histórico de retenção](atlas-storage-retirement.md) |
