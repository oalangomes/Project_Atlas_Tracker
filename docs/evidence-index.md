# Índice de evidências, retenção e recuperação

## Política de acervo

| Material | Local e regra de recuperação |
| --- | --- |
| Documentação permanente, contratos e testes | Git. Preserve procedimentos reproduzíveis, versionamento, decisões, fixtures sintéticas e resumos datados. |
| Evidência privada e dados de carreira | Acervo local ignorado. Preserve o original e o manifesto com identificador, caminho relativo à raiz do acervo, data e contexto de geração, tamanho e SHA-256. Para substanciar uma afirmação, conserve também os vínculos com carreira, corte, formato e época quando aplicáveis. |
| Snapshot, export e relatório individual | Retenha o pacote original e a proveniência. Registre ID externo ou ID de captura, corte, arquivo de origem, hash de conteúdo e o conjunto de arquivos pertinente. O relatório publicado pela aplicação e o documento Markdown baixado têm identidades diferentes. |
| Backup operacional | Preserve checkpoint independente, selo, formato, identidade do workspace, corte, inventário de comprovantes e verificação de integridade. Guarde o caminho físico no manifesto privado. A reabertura em isolamento e a promoção operacional têm verificações próprias. |
| Logs temporários e saída de bancada | Preserve os logs necessários à reprodução dentro do acervo privado. Para referências antigas sem localização confirmada, mantenha o caminho citado como pista histórica. |

Os nomes abreviados abaixo resolvem caminhos **relativos ao checkout** para
metadados privados. Os próprios metadados registram os caminhos dos originais
quando aplicável. Confira com `Get-FileHash -Algorithm SHA256 -LiteralPath $arquivo`
e compare o selo indicado. As somas da tabela identificam os arquivos de
evidência. O hash de um pacote ou de um banco vem de seu registro próprio.
Esta auditoria conferiu metadados e arquivos do acervo em 17/12/2026.

| Identificador | Pasta privada |
| --- | --- |
| `OP` | `artifacts/atlas-storage-v2-operational-cutover/` |
| `INV` | `artifacts/atlas-storage-v2-inventario-pos-cutover-2026-12-16/` |
| `PR15` | `artifacts/repository-cleanup/2026-12-16/` |
| `ARG` | `backups/atlas-storage-retirement-2026-12-11/recovery-current/` |

O acervo de encerramento dos ciclos está em
`backups/atlas-storage-retirement-2026-12-11/evidence.zip`, SHA-256
`aa427ac4bf2cafa28dc7e967fab85652bb0bb5b5052f6e9e959d9dce1722b28d`.
Busque o caminho original no `path-index.json` dentro do ZIP, localize
`archiveMember` e confira `sha256`. Nos quatro relatórios históricos
ajustados nesta revisão, 4 das 59 referências privadas resolvem diretamente
e 55 resolvem pelo índice e pelo SHA-256 do membro no ZIP. Essas 55 referências
correspondem a 51 caminhos únicos. [Procedimento histórico de extração](atlas-storage-retirement.md#acervo-e-reprodução)

## Operação no workspace

| ID e contexto | Registro confirmado no acervo | SHA-256 do registro |
| --- | --- | --- |
| **ARG-157** · integridade operacional em A | `ARG/operational-verified-157.json`. Encerramento da recuperação seletiva, com corte, comprovantes e verificações. O manifesto `ARG/backup-157.json` é histórico e a rechecagem pós-virada registra a perda do ponto pré-reparo no caminho cadastrado. | `a1998f9085c1573727e8b216666b2ba6765652601127675b6a14506fb979b46d` |
| **H-166** · preflight e backup | `OP/preflight.json`, campos `backup`, `inventory`, `parityTables` e `sha256`. Backup independente identificado por `backup.Path` e `backup.SHA256`, localizado por metadados do arquivo nesta auditoria. O registro anterior informa 165 snapshots, 65 comprovantes, corte 166 e zero violações FK no backup. | `8947300094f09ee9e2de64e6c60df10636c384cc5611d81f11b6bf1c9c75fd46` |
| **H-PUB-2** · paridade e publicação | `OP/publication-audit.json` registra a paridade das 99 tabelas canônicas no corte congelado. `OP/launcher-before-writers.json` confirma a reabertura na época 2, em H, com corte 166 e 65 comprovantes. | `d3442e4e65293a1e3aed889a289f850bbcc40f7771f8b6cc42fb4ebcc2ed7010` (paridade) · `1572073f34b4a16d2ba555a569e7e521aa364a23e296b627a0a8850bdc33ab28` (launcher) |
| **H-RUNTIME** · launcher e gravação da Comissão | `OP/operational-verification.json`. Verificação de autoridade, watcher, hash de A e gravação controlada em H. `OP/consumers.json` registra ainda as respostas HTTP de Comissão, Partida, Perfil, Elenco, Competições e cobertura. | `447deab43eb0b6a7a0ae18668566dd8e65c66960e4305c893526175b85dfd8fb` |
| **H-MCP** · Sports MCP da época 2 | `OP/sports-mcp.json`. Sessão com origem H e escopo explícito, cinco consultas e `verify_evidence`. | `f41a4cbef3c9c05165c7ae7f586b17e039d9ea9d4a22a22a7a180a01d471bdb7` |
| **H-168** · primeira partida natural verificada em H | `OP/full-snapshot-pmc_20261216_084927_8f7d7c86.json`. O caminho do pacote integral está em `package.path`. O validador abriu o pacote original com `READY` e recalculou o hash. O ID externo e o hash coincidem com os valores registrados no acervo para o pacote e para o SQLite. | `53adf473eafbf021004156f74945a81410ee29bc03fbda67aaa5c3ddc74c8a60` |
| **H-168-MS** · Hub e detalhe antes do snapshot integral | `OP/live-match-pmc_20261216_084927_8f7d7c86.json`. O caminho de MatchStats está em `package.imported`. O `99_summary.txt` localizado registra zero erros e tem SHA-256 `d754ff047e24730b2dfe1bc74ce8f760639217861733afd71f34c38863278210`. | `ef2d7ae023cf4dc73dd4a5e04ee3dd52871417218547f1838a48e8b3848eb83d` |
| **H-RET** · inventário após a virada | `INV/sha256-bancos.json` e `INV/adendo-confirmacao-remocoes.md`. O `intake.sqlite3` crítico consta do inventário e foi localizado por metadados. A rechecagem e o adendo registram os caminhos ausentes e a comunicação da remoção. | `feed0f5f9af42857183ad100f8c25ee5d5d9f983459d36e53af926b13d2bd996` (inventário) |
| **PR15** · consolidação anterior e limpeza seletiva | `PR15/manifest.json`. Os 44 arquivos, total de 1.514.833 bytes, coincidiram com o tamanho, SHA-256 e blob Git indicados em cada entrada. | `fda2e340f4ba08eaa38d477f19bf79425b58084432d3f8a7e47ff3150c5ab0ed` |

Em **H-168**, H está na época 2, o snapshot interno é **168** e sua sequência
na carreira é **167**. O Plymouth Argyle venceu o Norwich City por 3 a 0 na
fixture **468344**. O recibo Hub no corte **167** e o export **95** têm a mesma
captura. O export foi promovido ao corte 168 com `pipeline_capture_verified`,
29 participantes, duas equipes e zero erros registrados. O diagnóstico HTTP
registrado para esse corte retornou `complete`. É uma validação observada na
operação de 16/12, restrita a esse fluxo e a esse recorte. [Como o vínculo funciona](incremental-ingestion.md)

O snapshot 168 ficou `degraded` por 78 valores de `Profitability = 0`. O
registro histórico da comparação entre A e H, no relatório removido da árvore
pela PR #15 e rastreável pelo manifesto de acervo, já identificava o mesmo
aviso nos 165 snapshots retidos em A. `INV/pacotes-e-equivalencias.json`
confirma os 78 zeros no pacote 168. O [validador](../atlas/manifest.py)
preserva os valores e sinaliza a faixa inválida. O [controle salarial EA](../atlas/financial.py)
fica indisponível para o índice fora da faixa. O [Perfil financeiro](../atlas/player_finance.py)
pode usar contrato ou estimativa própria com origem explícita. A cobertura
registrada de MatchStats permaneceu completa para a fixture.

Nesta auditoria, os arquivos grandes de backup foram localizados por
metadados e associados aos selos históricos. A integridade física e a
restauração desses arquivos precisam ser verificadas na janela de recuperação.
O conjunto consultado documenta os checkpoints anteriores à virada e o H
em operação. A existência de um backup independente de H abrangendo o corte
168 permanece sem confirmação nesta revisão.

## Qualificação, testes e experimentos

| Evidência | Onde recuperar e como interpretar |
| --- | --- |
| Qualificação de H e reversão em cópia | [Procedimento e fases](atlas-storage-v2-qualification.md#qualificação-em-cópia) · [testes de autoridade e reconciliação](../tests/test_atlas_cycle9_authority.py). Preserva os contratos A/H e as verificações de bateria isolada. |
| Regressões de launcher e consumidores | [Autoridade operacional em fixture](../tests/test_atlas_operational_authority.py), [MatchStats](../tests/test_match_stats_pipeline_linkage.py), [publicação da Comissão](../tests/test_commission_report_publication.py), [backup e recuperação](../tests/test_operational_recovery.py), [Sports MCP](../tests/test_atlas_sports_mcp.py). A palavra “operacional” no nome do teste se refere ao entry point exercitado na fixture. |
| Medições e pilotos | [Ciclos 3–11](documentation-audit.md), [estratégia](atlas-long-term-storage-strategy.md) e [pilotos agênticos](atlas-agentic-intelligence.md). Referências históricas a arquivos ignorados são localizadores de investigação. Confirme disponibilidade caso a reprodução exija o original. |

### Pilotos arquivados na PR #15

Para os pilotos abaixo, use o identificador **PR15** e pesquise o caminho
original em `PR15/manifest.json`. A entrada registra `ref`, `bytes` e
`sha256`. Nesta revisão, os três arquivos privados nos caminhos relativos
ao acervo coincidiram com o SHA-256 do manifesto. A revisão Git registrada
permite localizar o código no checkout histórico do ensaio.

| Caminho em PR15 | Registro que usa o piloto |
| --- | --- |
| `scripts/atlas_sports_evidence_pilot.py` | [Ciclo 3, casos do Sports MCP](atlas-cycle3-benchmarks.md#ia-02-e-sports-mcp--piloto-local) |
| `scripts/atlas_commission_local_pilot.py` | [Ciclo 3, Comissão nativa sob amostra local](atlas-cycle3-benchmarks.md#ia-02-e-sports-mcp--piloto-local) |
| `scripts/atlas_cycle5_grounding.py` | [Ciclo 5](atlas-cycle5-benchmarks.md#ia-02--fundamentação-e-hipótese-anterior) e [Ciclo 6, auditoria dos casos](atlas-cycle6-benchmarks.md#ia-02--auditoria-dos-quatro-casos-e-hipótese-longitudinal) |
