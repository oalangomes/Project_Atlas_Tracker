# Parecer da descoberta arquitetural

> Registro histórico do parecer da Fase 1. O comportamento atual está na [arquitetura consolidada](architecture.md) e no [guia operacional](save-ingestion-operations.md).

**ARQUITETURA DEFINIDA COM RESSALVAS.** Recomenda-se separar aquisição verificada, extração versionada, pacote verificável e importação sob autoridade. O primeiro contrato usa manifesto JSON e registros JSONL, com um piloto de posse em A/H descartáveis. A escolha de formato é proporcional ao volume da posse e permite medir partições futuras. Os pontos que condicionam adoção são recibo durável, paridade das provas de vínculo e conflitos, custo de I/O e propriedade da âncora compartilhada com os demais domínios. [Contrato](extraction-package-contract.md) · [Alternativas](architecture-decisions.md) · [Piloto](migration-strategy.md)

## Fase 3 no PR #23

**Homologada em cópias reais descartáveis.** As cópias integrais A/H do corte 166 e o save natural de Southampton 0 × 1 Plymouth comprovaram a restauração do diário com intenção e com recibo e a transferência reversível do escritor da âncora. A prova preferida passou a apontar para o snapshot 162. O importador preservou a âncora histórica 161 ao detectar a divergência. Em uma ausência controlada da linha nas cópias, o retorno ao legado produziu a mesma âncora 162 comprovada pelo importador e preservou as outras 27 âncoras. [Procedimento e resultados](possession-journal-handoff.md)

As 99 tabelas canônicas coincidiram na comparação integral. A checagem global SQLite de uma publicação A→H foi interrompida. O ensaio de posse seguiu sob autoridade privada separada nas cópias e a regressão selecionada aprovou 74 testes. A coordenação de backup do banco com o diário e a transferência no runtime permanecem decisões de adoção.

## Fase 2B no PR #23

**Aprovada no recorte de bancada.** O mesmo parser alimenta o pacote e a prova de vínculo compartilhada com o legado. A aplicação do pacote acontece só em cópias sintéticas descartáveis, com autoridade isolada e proteção exclusiva da âncora de posse. [Implementação, resultados e reprodução](possession-import-lab.md)

| Prova | Resultado observado |
| --- | --- |
| Commit e recibo | Em A e H, o encerramento do subprocesso após o commit deixou uma intenção sem recibo. A nova execução verificou a linha e registrou o efeito existente. O teste antes do commit demonstrou rollback e nova inserção. |
| Escritor único | O processo com o legado foi recusado na mesma cópia. Duas tentativas concorrentes do fluxo permitido produziram uma inserção e uma confirmação do efeito. Em H o contador avançou uma única vez. |
| Paridade | A e H coincidiram com a projeção de posse do controle legado no corpus sintético. Prova integral, Hub confirmado, ausência de prova, placar divergente, conflito e ambiguidade foram exercitados. |

A regressão selecionada executou 114 testes no Windows, com 113 aprovados e um cenário privado de Norwich pulado. Foram conferidos nove diagramas Mermaid e 272 links internos. Os testes abriram somente bancos de laboratório e não carregaram a configuração operacional do workspace.

A janela entre commit e diário conserva a atribuição causal como indeterminada ao recuperar uma intenção. As provas da bancada não homologam o uso nos bancos operacionais. Ficam para a próxima decisão a transferência de propriedade da âncora no runtime, o ciclo de backup/restauração do diário e a cobertura em cópias reais autorizadas.

## Fase 2A no PR #23

**APROVADO COM RESSALVAS.** O contrato mínimo v1 e o produtor explícito de posse foram implementados na mesma branch, com base no commit documental `fc70169`. O PR conserva o discovery e o merge fica sob revisão. O pacote tem manifesto JSON, `possession.jsonl` e READY, com validação de esquema, contagens, hashes e semântica antes da publicação. [Contrato implementado](extraction-package-contract.md) · [Uso do piloto](possession-extraction-pilot.md) · [PR #23](https://github.com/oalangomes/Project_Atlas_Tracker/pull/23)

A aquisição estável e o gate de posse agora são compartilhados. O watcher continua orquestrando o scan legado e o importador atual conserva cache, reconciliação, dedup e transações. A CLI roda sem carregar o SQLite. Os dados de workspace, carreira, época, corte, snapshot e revisão ficam nulos no manifesto do piloto. [Arquitetura atualizada](current-save-reader-architecture.md) · [Mecanismos](reusable-ingestion-mechanisms.md)

Em ambiente descartável, a paridade confirmou uma última partida e dois registros por save, com placar, lados, IDs, slots, percentuais e hash MXIF equivalentes ao legado para 34, 36, 40 e 42 slots. Os offsets foram conferidos nos bytes de origem e os casos de 0%, 100% e slots repetidos conservaram seu significado. A validação completa executou 104 testes, com 103 aprovados e um skip da evidência privada Norwich. [Testes do piloto](../../tests/test_fc26_possession_extraction.py) · [Regressão legada](../../tests/test_fc26_save_possession.py) · [Isolamento](../../tests/test_atlas_cycle9_authority.py)

A revisão da documentação conferiu 237 links internos e oito diagramas no parser Mermaid 11.12.0. Os arquivos operacionais foram inspecionados só por metadados. O A de recuperação e o arquivo de autoridade conservaram tamanho e mtime. O H ativo variou de mtime durante a janela e seus sidecars reapareceram. A igualdade de bytes do H ao longo da sessão ficou não verificada. A CLI e os testes escreveram exclusivamente em diretórios e bancos descartáveis.

Na entrega da Fase 2A, a paridade era somente de extração em fixtures sintéticas. As provas de importação foram tratadas depois na Fase 2B. [Gates da migração](migration-strategy.md) · [Proposta de importação](canonical-import-architecture.md)

## Base e preservação da Fase 1

| Checagem inicial | Resultado observado |
| --- | --- |
| PR #22 e master remota | A busca de PRs mescladas em `master` retornou a #22, com merge em 17/12/2026 às 18:42:49 UTC. `git ls-remote origin refs/heads/master` e o log de primeiro pai da cópia temporária apontaram para `05534ea21df30aac4e95b6ce2084e378251d6a1e`, o commit de merge. [PR #22](https://github.com/oalangomes/Project_Atlas_Tracker/pull/22) |
| Checkout ativo | `codex/atlas-storage-v2-docs`, HEAD `87e5ffe4c3a1da8244404f3d96b017f4b49f2ce2`, no mesmo commit que sua referência remota local. `master` local em `4d8e4375e900cbcfe5c56356ddf22a0e810201c3`, `origin/master` local em `466d5cdd1c888743ea214907f182f8e12b06540d`. Investigação e testes usam cópia temporária da ponta remota. Links relativos de código apontam para os módulos do checkout. A correção da identidade do Hub é referenciada pela revisão confirmada da master |
| Working tree e staging | Staging vazio. Alterações prévias em `atlas/fc26_save_possession.py`, `atlas/fc26_save_transfer_fees.py`, `tests/test_fc26_save_transfer_fees.py`, `docs/README.md`, `docs/backlog-consolidado.md`, `docs/documentation-audit.md`, `docs/player-identity.md` e `docs/roadmap.md`. `docs/backlog-closure-audit.md` e `docs/data-architecture/` já estavam sem tracking |
| Branches e worktrees | A listagem inclui `codex/atlas-storage-v2-main`, `codex/atlas-repository-cleanup`, `codex/atlas-squad-role-pt-br`, `codex/plymouth-auditoria-esportiva` e `feat/p4-retroactive-report-runner` com registros de worktree, além de branches locais de reconciliação, captura, relatórios e evolução. Há registros antigos com paths indisponíveis no Windows. A inspeção preservou os registros, staging e refs do checkout |

## Conclusões e rastreabilidade

| Pergunta de aceite | Resposta do desenho |
| --- | --- |
| 1. Funcionamento dos leitores | O scan automático começa em `CmMgr` e converge com provas de snapshot ou Hub. PlayStyles sob demanda e auditorias são caminhos de leitura próprios. [Fluxo](current-save-reader-architecture.md) · [Matriz](reader-inventory.md) |
| 2 e 3. Reúso e desacoplamento | Preservar notificação Win32, invariantes dos decodificadores, leitores lógicos, guardas/transações e unicidade. Desacoplar aquisição, cache e versão de parsing da revisão de vínculo, SQL e publicação. Taxas exigem tratar parsing dirigido pelo histórico de movimentos. [Mecanismos](reusable-ingestion-mechanisms.md) · [Adapters](game-adapter-architecture.md) |
| 4 e 5. Fronteira e formato | Adapter produz evidência fiel ao save. Importador resolve semântica canônica, identidade, corte e escrita. Manifesto JSON mais JSONL por domínio dá framing incremental e evidência comparável. [Importação](canonical-import-architecture.md) · [Contrato](extraction-package-contract.md) |
| 6 e 7. Versões, hashes e evidências | Distinguir revisão de layout, adapter, domínio e importer, bytes de fonte, hashes de artefato, identidade da execução e ID de pacote. Preservar natureza, unidades, locators e cobertura. [Contrato](extraction-package-contract.md) |
| 8 e 9. Idempotência e replay | Fila durável, chave de consumo, dedup de domínio, reconferência após falha, versão da prova e reimportação do mesmo pacote. Mudança de parser implica nova extração quando a interpretação requer bytes originais. [Ciclo de vida](ingestion-lifecycle.md) |
| 10 e 11. Storage V2 e gerações | Guardas, transações A/H e recortes atuais seguem como contratos. Compatibilidade por layout e significado é homologada por adapter. Sem evidência suficiente, a capacidade fica indisponível no estado apropriado. [Storage e MCP](canonical-import-architecture.md) · [Matriz semântica](game-adapter-architecture.md) |
| 12 e 13. Transição e validação | Sombra sem escrita operacional, clones independentes, comparação dos dez critérios e troca por escritor único após aprovação. [Estratégia e gates](migration-strategy.md) |
| 14. Riscos | Atribuição do commit ao pacote, mudança de prova sem mudança da assinatura, volume/custo, taxas dirigidas por movimento, idempotência sob conflito e precedência dos dependentes da posse. [Decisões](architecture-decisions.md) · [Fronteira transacional](canonical-import-architecture.md) |

Persistência direta permanece como caminho vigente e controle de paridade. SQLite intermediário adia benefício até haver carga que justifique consulta indexada no artefato. Codecs múltiplos ampliam a superfície de validação e ficam condicionados à medição de volumes representativos. A hipótese de que compartilhar aquisição reduz leitura redundante precisa de instrumentação, especialmente quando o cache por metadados já evita releituras. [Alternativas e trade-offs](architecture-decisions.md)

## Liberação da próxima fase

**Proposta.** Autorizar primeiro especificação executável e bancada descartável, após confirmar o corpus e sua retenção, as regras de hash e o protocolo de staging e recuperação. A ordem é aquisição e adaptador de posse em sombra, contrato e validador, importador com projeção atual, matriz de falhas e paridade A/H. Adoção depende de preservar o recibo em backup e restauração, garantir exclusividade de escrita da âncora e provar compatibilidade das leituras existentes. A escolha entre aceite de efeito verificável em diário externo e recibo transacional de produção permanece pendente. [Escopo e critérios do piloto](migration-strategy.md) · [Recibo](canonical-import-architecture.md)

## Verificação do discovery da Fase 1

- **Observado.** Na cópia descartável da `master` remota, Python 3.12 executou 94 testes existentes. Foram 93 aprovados e um skip da reprodução Norwich com evidência privada opt-in. Os módulos cobrem posse, taxas, prova Hub, watcher Win32, PlayStyles, paridade, xG, inventário de gestão, autoridade, seis ferramentas do Sports MCP e identidade do Hub. O primeiro comando usou um caminho de imports incompleto para três módulos de teste. A reexecução incluiu a raiz e `tests` no `PYTHONPATH` e isolou perfil e temporários. O teste de reversão/qualificação usou os bancos de fixture criados pela suíte. [Casos de posse](../../tests/test_fc26_save_possession.py) · [Notificações](../../tests/test_save_directory_notifications.py) · [Autoridade](../../tests/test_atlas_cycle9_authority.py) · [Sports MCP](../../tests/test_atlas_sports_mcp.py) · [Opt-in Norwich](https://github.com/oalangomes/Project_Atlas_Tracker/blob/05534ea21df30aac4e95b6ce2084e378251d6a1e/tests/test_hub_overlay_identity.py#L209)
- **Observado.** Os 11 documentos novos e o índice foram verificados em 209 links internos, incluindo 120 referências a código e 58 âncoras de linha. Os sete diagramas passaram no parser Mermaid 11.12.0. Os 590 arquivos materializados para a análise correspondem aos blobs Git do commit remoto, com normalização de fim de linha conforme necessário. `git diff --check` passou, com checagem separada dos Markdown sem tracking. A comparação com a coleta inicial confirmou o mesmo índice Git e os mesmos hashes dos arquivos preexistentes. No índice documental, retirar a linha adicionada recupera exatamente os bytes anteriores.
- **Observado.** Nenhum banco operacional foi aberto como SQLite pela descoberta. A inspeção de arquivos do perfil foi somente leitura para presença, tamanho, mtime e SHA-256. `authority.sqlite3`, o vínculo `storage-authority.json` e o `atlas_core.sqlite3` do perfil coincidiram por SHA-256. O A de recuperação foi conferido por tamanho e mtime. No H ativo, o tamanho coincidiu, mas o mtime avançou durante a segunda leitura para hash. Os sidecars H e os do registro presentes na primeira coleta estavam ausentes na rechecagem. A igualdade byte a byte do H entre as duas coletas ficou **não verificada**, com atividade externa simultânea à inspeção. Os testes só abriram bancos descartáveis.
- **Fora do ensaio desta fase.** À época, piloto de posse, replay de pacotes e medição de desempenho dependiam de implementação futura. Os testes acima estabelecem regressões da linha de base examinada.
