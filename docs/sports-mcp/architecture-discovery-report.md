# Parecer executivo

O Sports MCP v1 oferece seis ferramentas locais de leitura e verificação de evidência. A expansão deve partir de **Layout H como único layout operacional**, com contexto comprovado da geração publicada, consultas fundamentais e regras comuns de qualidade. O desenho mantém o Atlas como fonte factual, reutiliza seus leitores e permite que OpenCode, Sheffield Hub e aplicações futuras consumam projeções adequadas ao seu escopo.

## O que já temos

`career_context`, `data_coverage`, `match_stats`, `player_progress`, `recent_form` e `verify_evidence` funcionam em stdio. O servidor vincula uma carreira e um teto de snapshots a uma origem configurada. As ferramentas leem o estado lógico em H e aplicam regras de visibilidade do Hub, vínculo de MatchStats e identidade temporal. A unidade da prova é o item no escopo da consulta. Os 11 testes existentes passaram, e uma sonda em H descartável verificou as seis ferramentas por stdio, cinco referências, zero observado, isolamento entre carreiras e proibição de DDL. [Arquitetura](current-state.md) · [Contratos v1](tool-inventory.md) · [Evidência dos testes](testing-strategy.md).

## O que falta

O v1 recebe um caminho e um rótulo de workspace, mas a origem publicada e a época de H dependem da seleção do operador. Faltam catálogo de snapshots acessíveis, revisão de geração verificável, filtros esportivos e cobertura por campo e denominação. A maioria das famílias já tem persistência ou cálculo no Tracker. Finanças privadas, planos e publicações exigem políticas de autorização e projeção. A evidência de orçamento real do jogo e a integração completa à pauta agêntica continuam abertas. [Matriz de fontes](data-source-matrix.md) · [38 capacidades](capability-matrix.md).

## O que expandir

Entregar primeiro contexto, partidas, jogadores, qualidade e proveniência. Implementar consultas agregadas sobre o mesmo corte e revisão, começando por histórico de atributos, perfil longitudinal e comparações de partidas e períodos. Elenco e competição ganham valor com projeções que explicam população, folha, posição e dados ausentes. Custo, filtros, paginação e evidência por consulta estão no desenho técnico. [Agregações](aggregated-tools-design.md) · [Contrato](response-contract.md).

## O que excluir do desenho

SQL arbitrário, comandos, filesystem livre e mutações no SQLite pertencem fora da fronteira do Sports MCP. Geração de relatório por LLM e memória de agentes ficam com os consumidores. Operações sobrepostas de elenco, ficha, atributos, desempenho e tendências podem compartilhar seções e leitores. Publicação externa usa acervo aprovado e projeções de audiência. Estas restrições evitam acoplar a interface esportiva à ferramenta de agente, duplicar fórmulas e liberar dados operacionais por extensão do catálogo. [Governança](security-and-governance.md) · [Consolidações](capability-matrix.md#operações-a-consolidar).

## Dez primeiras operações prioritárias

1. `get_career_context`
2. `list_available_snapshots`
3. `list_matches`
4. `get_match_details`
5. `get_match_statistics`
6. `search_players`
7. `get_player_profile`
8. `get_player_performance`
9. `get_data_provenance`
10. `get_data_quality_report`

Proveniência e qualidade entram no primeiro contrato e evoluem junto das consultas. Os nomes são candidatos, sujeitos à consolidação de seções onde a separação não reduz carga ou complexidade. [Entregas iniciais](implementation-roadmap.md#primeiras-dez-operações-a-especificar).

## Como preparar OpenCode e ai-memory

O host do OpenCode seleciona a geração H e escopo, oferece a allowlist de operações e verifica afirmações tipadas contra fontes autorizadas. A integração de memória pode consumir os mesmos fatos e referências, com mediação no host, corte obrigatório, supersessão e revalidação na recuperação. O piloto documentado exercitou transporte e uma recuperação pontual. A qualidade de afirmações, o benefício longitudinal e o adaptador da Comissão permanecem gates separados. [Consumidores e pilotos](consumer-integration.md#opencode-e-ai-memory).

## Como manter compatibilidade com o Sheffield Hub

O Sheffield já usa logs de admissão, recibos, catálogo e JSON próprios, com busca por recorte materializado e validação de hash. Introduzir crosswalk e leitura sombra para provar a correspondência de contexto, placar, MatchStats, minutos/nota e evolução. Manter provas do Universe lado a lado com as do Atlas e preservar a Web estática, o Knowledge Hub e o fluxo offline. A adoção pode ocorrer por projeção e fase, nos dois repositórios já existentes. [Código e contrato do consumidor](consumer-integration.md#sheffield-hub-no-checkout-inspecionado).

## Sequência de menor risco

Começar por contrato aditivo e operações fundamentais, com uma suíte de compatibilidade v1/v2 em H. Em seguida, implementar longitudinal e comparações, inteligência coletiva, competições, domínios avançados e publicações. Antes de cada fase, fechar as regras de cobertura e revisão necessárias, medir consultas caras com cópias H e integrar um consumidor de cada vez. [Fases, critérios e riscos](implementation-roadmap.md).

## Escopo verificado

- Repositório `Project_Atlas_Tracker_v1.2.7`, branch `master`, HEAD inicial `b37b1bf4f58e371f5cafcdad1a5aa94e83da59e3`. Na entrada havia dez arquivos modificados no worktree, sem staging ou arquivos não rastreados. Os caminhos eram `atlas/match_competitive_context.py`, `atlas/pre_match_selection.py`, `atlas/server_query_matches.py`, `atlas/static/app.js`, `docs/comissao-tecnica-atlas.md`, `frontend/src/views_matches.ts`, `frontend/tests/selection.test.cjs`, `tests/test_pre_match_evidence.py`, `tests/test_pre_match_history.py` e `tests/test_pre_match_selection.py`.
- Durante a leitura, o HEAD observado passou a `11e15e017941df952ff7475cceaf9935a509f718` por trabalho paralelo, absorvendo os dez caminhos preexistentes. A diferença foi conferida. As fontes de partidas foram lidas após essa atualização. As alterações desta auditoria estão em `docs/sports-mcp/` e no índice `docs/README.md`.
- A auditoria usou o código, documentação e testes do Atlas, mais a inspeção estática local do Sheffield. As evidências dos pilotos e da sonda operacional histórica foram consultadas como registros. Os testes desta auditoria rodaram em fixtures descartáveis. Cobertura, desempenho e autoridade da geração atualmente publicada, runtime OpenCode/ai-memory atuais e publicação Web ficaram sem revalidação operacional nesta etapa.
