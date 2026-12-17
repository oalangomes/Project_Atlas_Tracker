# Atlas · Ciclo 10 · Integridade temporal e autoridade operacional

> Registro de bancada. Para o perfil H publicado, consulte o
> [guia operacional vigente](atlas-storage-v2-qualification.md).
> Os caminhos privados citados identificam artefatos da época.

10/12/2026, horário de São Paulo. Branch `feat/atlas-audit-evolution`. O HEAD
inicial foi `e7eeb5ecbbbaf217ed35b56627d9a98a5d3511cd`. A baseline do ciclo
inclui `e0d847cdc857c872c085998c6212e10770872dc5` (ensaios do Ciclo 9) e
`61c9d82a6d5c3b76507cd1e99f23d789d6492b88` (documentação do Ciclo 9). A busca
sanitizada encontrou zero correspondências nos nove arquivos dos commits.
[Ciclo 9](atlas-cycle9-operations.md).

## DAD / ARM-05 · Evidência histórica

O hash de entrada do mundo inclui a linha completa de `snapshots`. Uma inserção
altera `import_sequence` e, em alguns casos, `same_day_sequence` dos cortes que
a sucedem. O importador compartilhado invalidava dinâmica, mas a simulação de
mundo aceitava o marcador só pela versão do modelo e pelo contexto de visibilidade.
Uma nova dinâmica podia, assim, referenciar um hash de mundo com a saída original
e entradas históricas divergentes. A usa o mesmo resequenciamento do híbrido.

A correção registra os cortes com geração anterior que efetivamente mudaram de
sequência. A marca e a nova ordem são atômicas com a importação. Comprovantes,
saídas, sequência anterior e modelo ficam disponíveis para auditoria. A leitura
passiva distingue `stale`, `dependencies_unverified`, `incompatible` e `missing`,
com `recoveryStatus: pending` quando há marca histórica. Perfil armazenado
devolve `recovery_pending` sem estimativas. Uma requisição que exige o modelo
responde HTTP 409. A mesma guarda corre dentro da transação do gerador e verifica
o predecessor antes de usá-lo. A recuperação explícita arquiva as linhas
originais, limpa a marca apenas para o escopo planejado e valida os novos
comprovantes antes do commit. A reversão restaura também a marca original.
[Importação](../atlas/importer.py) · [Verificação](../atlas/derived_receipt_verification.py) · [Recuperação transacional](atlas-read-performance.md#perf-04--recuperação-transacional-e-reversão-dos-derivados--04122026).

### Reprodução e recuperação isoladas

O ensaio nativo reutilizou os pacotes do Ciclo 9. Em A, na época 3, o corte 7
entrou entre 4 e 5, na temporada 2. A transação preservou os 12 comprovantes
anteriores e 128.493 estados dinâmicos. A leitura detectou o mundo desatualizado
em 5 e 6 e a ausência de comprovantes no novo corte 7. A recuperação explícita
gerou 7 → 5 → 6 e aprovou 14 comprovantes para sete cortes. O banco terminou
com 149.964 estados dinâmicos e manteve MatchStats, Hub e relatório de controle.
Uma edição em andamento causou erro de carregamento no processo final de
conferência. Após a correção, o ensaio retomou o checkpoint e concluiu a
validação sem repetir publicação nem importação.
Execução (`artifacts/atlas-cycle9-2026-12-10/cycle10-native/cutover.json`) · Plano conferido (`artifacts/atlas-cycle9-2026-12-10/cycle10-native/historical-derivation-preview.json`).

A regressão falhou antes da correção em A e H porque o importador eliminava os
comprovantes dinâmicos. Depois verificou inserção entre cortes, temporada
anterior, predecessor, isolamento por carreira, rollback após invalidação,
reabertura, verificação passiva, cópia híbrida reconciliada, recusa de
publicação durante uma reconciliação interrompida e recuperação com reversão.
[Regressão A/H](../tests/test_historical_derived_receipts.py) · [Corrida na geração](../tests/test_dynamics_generation_races.py).

### Workspace ARGILA

O checkpoint imutável de 26.003.132.416 bytes tinha 147 cortes, último ID 148,
WAL sem dados e 40 comprovantes. Tamanho, mtime e WAL coincidiram antes e depois.
Os 40 payloads conferiram com seu SHA-256. Dois dos 19 comprovantes de mundo
do contrato atual divergiram no componente `snapshot`. Um comprovante de
mundo tem contrato incompatível. A verificação detalhada dos dois cortes
confirmou que o hash de saída ainda confere.

| Corte | Temporada | Sequência assinada → atual | Predecessor atual | Mundo | Dinâmica |
| --- | ---: | --- | ---: | --- | --- |
| 140 | 2 | 139 → 140 | 143 | `stale` | `dependencies_unverified` |
| 141 | 2 | 140 → 141 | 140 | `stale` | `dependencies_unverified` |

O corte 143, importado após 142, entrou na posição temporal 139 e passou a
preceder 140. A sequência no comprovante antigo foi reproduzida recalculando
apenas o componente `snapshot` com a ordem anterior. A dinâmica de 140
também depende do comprovante dinâmico de 143, já classificado como
`dependencies_unverified`. A evidência ativa precede a nova guarda e
continua sujeita a recuperação autorizada.

Na prévia de leitura até 141, o plano exigiu regenerar mundo em 128, 129, 140
e 141 e dinâmica em 15 cortes. A substituição alcançaria 450.891 linhas
dinâmicas, incluindo seis cortes posteriores que ficariam sem os derivados
gravados. A prévia até 148 incluiu esses seis cortes na geração. Ela prevê
regenerar dinâmica em 21 cortes e mundo nos mesmos quatro, sem dependentes
armazenados fora do plano. A janela operacional deve reconferir essa prévia
na cópia consistente, com configuração explícita e escopo atualizado.
Aplicar primeiro na cópia com arquivo de reversão novo, hash do plano
revisado e verificação de integridade. Qualquer
aplicação no ARGILA requer autorização específica, janela com Atlas parado,
backup consistente e conferência antes da reabertura.
Prévia até 141 (`artifacts/atlas-cycle10-2026-12-10/argila-recovery-preview-scope.json`) · Prévia até 148 (`artifacts/atlas-cycle10-2026-12-10/argila-recovery-preview-148-scope.json`) · [Auditor](../scripts/audit_derived_states.py) · [Executor de recuperação](../scripts/recover_derived_states.py).

## ARM-05 · Cobertura operacional isolada

`run.py --authority-lab <diretório>` inicia o runtime real com a geração
publicada sob `artifacts/`, perfis isolados e hot folder próprio. A instância
fixa a época durante sua vida. Após troca, leitores já abertos continuam na
época antiga, escritas obtêm HTTP 409 e o status sinaliza reabertura. O watcher
mantém a admissão durante importação, MatchStats, Hub, sinalização da fila
e movimentação dos arquivos. A rodada seguinte abre a nova geração ao
reiniciar. A Comissão mantém inferência fora da vaga e volta a validar a
autoridade antes de publicar. A transação de escrita ocorre sob a vaga do
mesmo registro SQLite que confirma a troca. A publicação espera a saída dos
escritores admitidos, reconfere a revisão da origem e protege os dois arquivos
contra escrita durante a comparação lógica. Só publica após validar a
paridade de esquema, linhas, tipos e integridade.

| Escritor / entrada | Limite transacional e alcance |
| --- | --- |
| `run.py --import-snapshot`, `--scan`, watcher e `/api/import/scan` | A ou H conforme a época. Importador confirma fatos, ordem e fila. A admissão do watcher também cobre arquivamento e importação de recibos associados. |
| MatchStats, reconciliação, Hub e acumulados | Importações e promoções usam `Database.transaction()`. A varredura usa a vaga externa até concluir o tratamento de arquivos no hot folder. |
| Mundo, dinâmica, estimativas financeiras e comprovantes | Geradores gravam sob guarda. Comprovante confirma junto à saída. Comparação persistida e verificador têm caminhos somente leitura. |
| Comissão, caches, replay e trabalhos automáticos | Preparação e publicação readquirem a vaga. Inferência fica fora. A fila SQLite registra claim e resultado condicionado no caminho de publicação. Ativação/reabertura reapresenta claims interrompidos. |
| Financeiro, diário, ClubName, mídia, configuração de credenciais e referência | Serviços com `transaction()` ou `write_guard()` usam a mesma vaga. A inicialização de credenciais do `AppState` passou a ter admissão explícita. |
| Backup, reset e recuperação de derivados | Backup e reset A mantêm a vaga até terminar a operação. CLI de recuperação aceita `--authority-lab` para prévia/aplicação em A. Reset e recuperação direta em H exigem reconciliação para A. |
| Inicialização, schema, topologia e manutenção | O runtime abre apenas geração preparada, sem DDL de migração na reabertura. Preparação/migração pertencem à candidata. Configuração de pasta e topologia no runtime isolado são fixas. Scripts que abrem SQLite por caminho e ferramentas externas ainda exigem execução offline sob controle do operador. |

O teste de runtime iniciou duas instâncias sucessivas de `run.py` em A e H,
com a mesma pasta de laboratório. A troca esperou o importador que já havia
gravado fatos dentro de uma transação ainda aberta. Depois do commit, os
dois cortes sobreviveram à publicação. A instância aposentada continuou
servindo esse recorte, recusou nova varredura e preservou o pacote `READY`.
O reinício em H importou o pacote e conservou os dois cortes. O ensaio nativo
confirmou A → H → A, recusa de escritor e relatório antigos, MatchStats,
Hub, acumulados, relatório de controle, 12 comprovantes na reconciliação
e sete jornadas HTTP equivalentes. Os testes isolados de autoridade ainda
forçam encerramento antes e depois da publicação, esperam pela vaga,
rejeitam alteração concorrente da origem e verificam rollback.
Uma corrida adicional fez a troca esperar a confirmação dos comprovantes
e preservou seus hashes em H. Um produtor do Hub iniciou a leitura antes da
troca, perdeu a época antes de gravar e foi recusado. A mesma entrada oficial
foi publicada uma única vez ao retomar na geração autorizada.
[Runtime e watcher](../tests/test_atlas_operational_authority.py) · [Testes de processos](../tests/test_atlas_cycle9_authority.py).

## PERF-03 · Casos residuais do Scouting e SLOs

Cinco pares A/H por consulta, ordem alternada, conteúdo e ordenação iguais.
O importador estático rodou em outro processo e cada rodada teve sobreposição
medida com a leitura. A transação de teste da importação reverteu ao final.
A busca textual durante importação já tinha controle equivalente no Ciclo 9
e ficou fora desta coleta.

| Consulta | Corte | p50 A / H | Intervalo A / H | H/A |
| --- | ---: | ---: | ---: | ---: |
| Padrão temporada 1 | 2 | 53,99 / 57,76 ms | 50,75–66,24 / 49,92–83,71 ms | 1,0698× |
| Padrão temporada 2 | 4 | 57,27 / 54,92 ms | 48,15–70,04 / 50,32–85,46 ms | 0,9591× |
| Delta ascendente, limite 200 | 4 | 45,05 / 40,00 ms | 38,34–46,82 / 36,59–73,99 ms | 0,8878× |
| Plymouth, meio-campo, simulado, overall dinâmico, limite 50 | 4 | 536,06 / 643,62 ms | 506,44–656,57 / 635,37–784,56 ms | **1,2006×** |

Nos filtros compostos, H gastou 109,38 ms a mais de CPU mediana na thread
leitora e 130,28 ms a mais nas chamadas e cursores SQL. A resolução de
versões e a ordenação temporária aparecem no plano. Para manter as contagens
do recorte, o leitor percorreu 21.471 candidatos e H decodificou 21.473
envelopes, com mediana de 145,46 ms. A transferência de bytes lida pelo
processo foi 234,55 MB em A e 199,74 MB em H. A serialização ficou abaixo de
1 ms. Os contadores de processo incluem cache e temporários, então o ensaio
mede o custo de decodificação e SQL sem atribuir toda a diferença ao disco.
A diferença de p50 foi de 107,55 ms, com H 0,34 ms acima do limite calculado
pela razão. A margem permanece reprovada.

Os casos residuais anteriores em repouso foram padrão da temporada 2
(33,35 / 43,82 ms), texto (707,65 / 869,92 ms) e composto (549,58 / 805,52 ms).
Sob geração dinâmica, permaneceram acima padrão da temporada 2
(39,67 / 49,36 ms), texto (1.283,86 / 1.665,71 ms) e composto
(935,36 / 1.214,20 ms). São medições do Ciclo 9 nas condições originais.
O serviço medido foi chamado pela rota de bancada. A frequência em produção
segue desconhecida. As contagens e a ordenação exigem preservar o prefixo
inspecionado, inclusive quando o filtro encontra poucos jogadores. Um índice
ou campo persistente exigiria medir custo de ingestão e manter concordância
com a cobertura gravada no JSON. A decisão desta rodada foi manter a
instrumentação e a separação dos processos sem mudar o formato ou os filtros.

Os gates continuam em 1,20× para leitura e 1,25× para escrita. O resultado
histórico de 1,25098× na importação pós-virada segue acima da margem. Os SLOs
absolutos e o p95 por classe continuam como proposta do Ciclo 9. Cinco pares
sustentam o diagnóstico, com amostra insuficiente para homologar o p95.
Medições e planos (`artifacts/atlas-cycle9-2026-12-10/cycle10-scouting/scouting-residual.json`) · [Instrumentação](../scripts/atlas_cycle9_scouting.py) · [Proposta de SLOs](atlas-cycle9-operations.md#proposta-de-slos-operacionais).

## OPS-02 · Recuperação integral e discos

Reset calcula `3 × tamanho lógico + margem` depois da cópia inicial. O alvo,
backup de reset e cópia de trabalho usam o diretório do destino. A publicação
usa SQLite Backup API e precisa de espaço para journal/WAL no destino. O
backup independente em D: é de 22.259.601.408 bytes para o recorte anterior
de 126 cortes. A: conserva uma restauração desse recorte.

| Volume | Disco Windows | Livre após limpeza, antes dos novos ensaios | Déficit |
| --- | ---: | ---: | ---: |
| A: | 3 | 60,767 GB | 45,845 GB |
| C: | 1 | 47,439 GB | 59,174 GB |
| D: | 0 | 82,997 GB | 23,616 GB |
| F: | 2 | 65,477 GB | 41,136 GB |

Após as bancadas, C: tinha 42,461 GB livres e déficit de 64,152 GB.
Na última leitura A: tinha 60,734 GB livres, com déficit de 45,879 GB.
D: e F: mantiveram o valor anterior.

O requisito é **106.612.842.905 bytes no destino**, antes da cópia, mais
capacidade independente para um backup atualizado. A associação física foi
consultada no Windows. E: ficou fora. O protocolo atual concentra toda a
reserva no destino e sua substituição/rollback dependem do backup de reset.
Separar arquivos exigiria alterar o contrato de localização, a contabilização
de picos e a recuperação após interrupção. Somar os volumes disponíveis não
aprova o ensaio integral. A recuperação seletiva de derivados já aceita o
arquivo de reversão em outro volume com seu próprio preflight. Isso não muda
o gate do reset integral.
[Reset](../atlas/career_reset.py) · [Capacidade de recuperação seletiva](../atlas/derived_recovery_execution.py).

Para os derivados do ARGILA, a estimativa do executor é de 80.609.710.489
bytes livres com banco e arquivo de reversão no mesmo volume. Com volumes
distintos, o preflight pede 54.606.578.073 bytes no volume do banco e
28.603.445.657 no volume do arquivo. C: ficou abaixo do requisito do banco
mesmo nessa configuração. Em cópia isolada, acrescentar o custo da cópia
inicial ao orçamento do volume de trabalho.

## Retenção

Os cinco temporários autorizados somavam 2.110.570.496 bytes alocados, cada
um com um único link. O descarte reconferiu caminho sem redirecionamento,
hash e abertura exclusiva, sem journals pendentes. A medição em C: passou
de 45.333.217.280 a 47.443.722.240 bytes livres, aumento líquido de
**2.110.504.960 bytes**. Os dez arquivos retidos passaram por comparação
SHA-256 antes e depois. A API permaneceu ativa com 147 cortes. A diferença
de 65.536 bytes entre alocação e espaço livre é a variação observada no volume.
Lista aprovada (`artifacts/atlas-cycle9-2026-12-10/manifesto-retencao.json`).

Para cada nova bancada, registrar finalidade, diretório, pico estimado,
reprodução, saídas obrigatórias e candidatos a descarte antes de copiar.
Preservar manifesto e evidências finais; validar caminho real, alocação,
links, handles e dependências antes de nova autorização. O inventário
NTFS do Ciclo 8 fornece alocação por handle, reutilizada aqui com uma lista
explícita de candidatos e abertura exclusiva em dry-run. O inventário SQLite existente continua adequado
para tamanho de tabelas e índices. Nenhum deles precisa de exclusão irrestrita.
O inventário identificou mais 2.110.578.704 bytes em intermediários do
Ciclo 10. Os arquivos dessa rodada permanecem registrados para futura revisão.
Manifesto das bancadas (`artifacts/atlas-cycle10-2026-12-10/manifesto-bancadas.json`) · [Inventário SQLite](../scripts/storage_inventory.py).

## EXT-01, SEG-01 e IA-02

A API e o watcher do ARGILA responderam após o descarte. Na inspeção não
apareceu partida natural do FC 26 com a janela do Atlas aberta. O aceite
visual, rearme e retorno dos workers a ociosos aguardam esse evento. Em
Hub ocioso, a visibilidade depende de um callback elegível do Live Editor.
Rotação da possível credencial legada e segunda conta Windows dependem do
operador. OpenCode, Sports MCP, ai-memory e demais experimentos de IA
permanecem suspensos. O ensaio da Comissão usou os gravadores reais com
resposta de inferência controlada.

## Verificações

- Suíte Python no Windows. 898 testes registrados, 875 aprovados e 23
  pulados por falta de Lua na execução. Após os últimos ajustes na troca
  e recuperação, 38 testes dirigidos passaram. A rodada final de runtime
  aprovou também a nova corrida de comprovantes e Hub. Sem mudança de Lua.
- Frontend. 179 testes aprovados e a compilação TypeScript estrita
  coincidiu com o bundle distribuído.
- Banco isolado. Sete jornadas HTTP equivalentes, sete cortes com
  14 comprovantes verificados e um arquivo de reversão retido. A prévia
  pela CLI na época 3 confirmou `no_recovery_needed` no corte recuperado.
- Git. `git diff --check` nos arquivos rastreados e checagem de whitespace
  nos novos arquivos do ciclo. Busca sanitizada por padrões de credenciais
  nas alterações incluídas no escopo da entrega.

## Decisão de encerramento

| Bloqueador | Classificação |
| --- | --- |
| Integridade de novas importações históricas em A/H | Resolvido em bancada, com recuperação e reversão explícitas. |
| Comprovantes históricos de ARGILA | Bloqueado pelo operador. Recuperação sujeita a autorização e preflight próprio. |
| Autoridade de runtime, watcher e Comissão | Resolvido em bancada nas jornadas verificadas. |
| Manutenção fora do runtime isolado e reset/recuperação diretamente em H | Bloqueado tecnicamente. A cobertura exige a entrada com autoridade ou reconciliação para A, conforme o fluxo. |
| Scouting e importação pós-virada | Bloqueado tecnicamente pelos gates vigentes. |
| OPS-02 | Bloqueado por capacidade no destino atual. |
| EXT-01 | Aguardando homologação na próxima partida natural autorizada. |
| SEG-01 | Bloqueado pelo operador. |
| Descarte dos cinco temporários do Ciclo 9 | Resolvido. |

O Atlas Storage v2 está **apto a experimentos**. Os caminhos verificados em
isolamento permitem continuar a validação de autoridade e integridade. A
recuperação integral e os gates pendentes de desempenho condicionam
qualquer aprovação para migração supervisionada.
