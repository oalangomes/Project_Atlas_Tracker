# Roadmap do Atlas

Estado documental em 17/12/2026, sobre a base de implementação `4d8e437`.
O [backlog consolidado](backlog-consolidado.md#estado-vigente) registra IDs,
trabalhos residuais e histórico. O estado de cada frente segue a evidência
do recorte declarado.

| Estado | Critério |
| --- | --- |
| **CONCLUÍDO** | A implementação tem a evidência exigida no recorte indicado. Homologação em cópia, operação em H e entrega documental têm aceites próprios. |
| **IMPLEMENTADO, AGUARDANDO VALIDAÇÃO** | O caminho existe e resta uma verificação específica de comportamento ou abrangência. |
| **EM ANDAMENTO** | Há execução de desenvolvimento comprovada e aceite aberto. Nenhuma das três próximas integrações aparece nesse estado neste corte. |
| **PLANEJADO** | Objetivo e sequência de trabalho definidos. |
| **EXPERIMENTAL** | Ensaio ou protótipo de escopo isolado. |
| **DESCONTINUADO** | Caminho retirado de uso, com registro histórico preservado. |

## Concluído no recorte registrado

| Marco | Aceite registrado |
| --- | --- |
| Integridade do ARGILA | Recuperação seletiva aplicada e verificada no corte 157 em A. [ARG-157](evidence-index.md#operação-no-workspace) |
| Engenharia e homologação do Storage V2 | H gravável, checkpoint de identidade, paridade A/H e admissão de escrita por época. A qualificação em cópia antecedeu a publicação. [Qualificação](atlas-storage-v2-qualification.md#qualificação-em-cópia) · [H-PUB-2](evidence-index.md#operação-no-workspace) |
| Migração operacional | H publicado na época 2 com retomada do launcher e watcher e prova de gravação em H. [H-PUB-2 e H-RUNTIME](evidence-index.md#operação-no-workspace) |
| Primeira partida natural em H | Recibo Hub e MatchStats da fixture 468344 foram vinculados à mesma captura. [H-168-MS](evidence-index.md#operação-no-workspace) |
| Snapshot pós-jogo e pipeline incremental em operação | O watcher e o worker persistiram o snapshot completo 168 na época 2. O vínculo foi promovido e o diagnóstico retornou `complete` no corte. [Pipeline](incremental-ingestion.md) · [H-168](evidence-index.md#operação-no-workspace) |
| Sports MCP v1 em H | Seis ferramentas por stdio com origem e escopo explícitos. [Contrato](atlas-agentic-intelligence.md#atlas-sports-mcp-v1--14122026) · [H-MCP](evidence-index.md#operação-no-workspace) |
| Limpeza de bancadas e cópias redundantes | PR #15 integrou a limpeza do repositório. O acervo dos 44 blobs e a rechecagem de bancadas e cópias pós-virada têm registros próprios. [PR15 e H-RET](evidence-index.md#operação-no-workspace) |
| Consolidação documental pós-Storage V2 | Índice, arquitetura, pipeline, referência técnica, guia operacional e trilha de auditoria reunidos sobre a base pós-PR #15. [Índice](README.md) · [auditoria](documentation-audit.md) |

## Próximas frentes

| Ordem | Frente | Estado, dependências e objetivo |
| --- | --- | --- |
| 1 | **OpenCode — Runtime Agêntico** | **PLANEJADO**, próxima frente de desenvolvimento. Integrar ferramentas, permissões, contexto e rastreabilidade. Reutilizar o Sports MCP v1 com sessão isolada, escopo de workspace/carreira/corte e modelo explícito. Bancadas anteriores exercitaram stdio/ACP. |
| 2 | **ai-memory — Memória Longitudinal** | **PLANEJADO**, após a fronteira do runtime. Dar continuidade contextual com recuperação por corte, carreira e revisão, rastreabilidade da hipótese e evidência e controle da captura de sessões. |
| 3 | **Comissão Técnica Agêntica** | **PLANEJADO**, objetivo final após runtime e memória. Integrar dados, ferramentas, memória e raciocínio para executar análises e atividades autorizadas. A Comissão nativa oferece a referência de fatos e publicação. O aceite prevê evidência, escopo controlado, amostras pareadas e revisão humana. |

[Experimentos, resultados e critérios](atlas-agentic-intelligence.md) · [Comissão nativa](comissao-tecnica-atlas.md)

## Outros estados com evidência

| Item | Estado e recorte |
| --- | --- |
| Perfil em H | **IMPLEMENTADO, AGUARDANDO VALIDAÇÃO** para a abrangência da medição de abertura fria. O acesso ao Perfil em H já consta de H-RUNTIME. [Evidência operacional](evidence-index.md#operação-no-workspace) |
| ACP, memória mediada e comparação A/B/C | **EXPERIMENTAL**. Os pilotos sustentam decisões nas três integrações planejadas. [Ensaios agênticos](atlas-agentic-intelligence.md) |
| Publicações de bancada retiradas | **DESCONTINUADO** para os registros isolados aposentados em 11/12. O registro do H operacional pertence ao workspace. [Histórico de retenção](atlas-storage-retirement.md) |
