# Roadmap do Atlas

Estado documental em 17/12/2026, sobre a base `4d8e437`. O
[backlog consolidado](backlog-consolidado.md) preserva IDs, trabalhos residuais e
a sequência histórica. O estado das frentes abaixo segue as evidências de
cada recorte.

## Concluído no recorte registrado

| Marco | Aceite registrado |
| --- | --- |
| Integridade do ARGILA | Recuperação seletiva aplicada e verificada no corte 157 em A. [ARG-157](evidence-index.md#operação-no-workspace) |
| Engenharia e homologação do Storage V2 | H gravável, checkpoint de identidade, paridade A/H, testes de admissão e reversão em cópia. A qualificação e o preflight congelado antecederam a publicação. [Qualificação](atlas-storage-v2-qualification.md#qualificação-em-cópia) · [H-166](evidence-index.md#operação-no-workspace) |
| Migração operacional | H publicado na época 2 com retomada do launcher e watcher e prova de gravação em H. [H-PUB-2 e H-RUNTIME](evidence-index.md#operação-no-workspace) |
| Primeira partida natural em H | Recibo e MatchStats da fixture 468344 foram vinculados, seguidos do snapshot completo com corte 168 persistido e diagnóstico `complete`. [H-168](evidence-index.md#operação-no-workspace) |
| Retenção e limpeza seletiva | PR #15 integrou a limpeza do repositório. O acervo dos 44 blobs e a rechecagem de bancadas e cópias pós-virada têm registros próprios. As remoções já realizadas restringem os pontos disponíveis para recuperar. [PR15 e H-RET](evidence-index.md#operação-no-workspace) |
| Consolidação documental pós-Storage V2 | Índice, arquitetura, pipeline, referência técnica, guia operacional e trilha de auditoria reunidos sobre a base pós-PR #15. [Índice](README.md) · [auditoria](documentation-audit.md) |

## Próximas frentes

| Ordem | Frente | Estado, dependências e objetivo |
| --- | --- | --- |
| 1 | **OpenCode — Runtime Agêntico** | Planejado para integração. Bancadas anteriores exercitaram stdio/ACP. Reutilizar o Sports MCP v1 com sessão isolada, escopo de workspace/carreira/corte, modelo e permissões explícitos. Aceite exige traço reproduzível, provas verificáveis e teste dos limites de rede, escrita e cruzamento de escopo. |
| 2 | **ai-memory — Memória Longitudinal** | Planejado para integração após a fronteira do runtime. O piloto examinou continuidade e revisão temporal. Aceite exige recuperação por corte, carreira e revisão, rastreabilidade da hipótese e evidência, controle da captura de sessões e política de retenção. |
| 3 | **Comissão Técnica Agêntica** | Planejada após runtime e memória. A Comissão nativa segue como superfície funcional e referência de fatos, qualidade e publicação. Avaliar propostas em amostras pareadas, com validação de evidência, escopo e revisão humana antes de integrar às superfícies de relatório. |

[Experimentos, resultados e critérios](atlas-agentic-intelligence.md) · [Comissão nativa](comissao-tecnica-atlas.md)

Continuam em acompanhamento a abertura fria do Perfil, a ampliação dos
recortes operacionais e a recuperação integral e reversão pós-gravação em
janela autorizada. As alternativas de representação dos ciclos de bancada e
o piloto A/B/C permanecem experimentais. As publicações híbridas de bancada
aposentadas constam da [decisão de retenção de 11/12](atlas-storage-retirement.md).
