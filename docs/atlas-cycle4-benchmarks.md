# Atlas · Evidências e decisão do Ciclo 4

A bancada partiu de `edfefa06` em `feat/atlas-audit-evolution`. Os dados esportivos vieram da cópia consistente PERF-01 e de seis pacotes nativos arquivados da mesma carreira. Os resultados brutos estão em `artifacts/atlas-cycle4-2026-12-09/`. Esta bancada conserva os limites do [Ciclo 3](atlas-cycle3-benchmarks.md): escrita isolada até 1,25 × A, leitura aquecida p95 até o maior entre 1,20 × A e A + 50 ms, paridade completa e zero publicação parcial. Os percentis com quatro observações descrevem a amostra. As transferências de I/O são contadores do processo, incluindo o cache do host.

## ARM-02 · Escrita incremental

O perfil de cinco cortes mediu 106.720 hashes. A função de hash consumiu 2,25 s acumulados, incluindo 1,64 s de serialização JSON e 0,23 s na primitiva SHA-256. A leitura e a resolução de identidade consumiram 3,65 s incluindo extração e conversão. O SQLite recebeu 164.499 chamadas `execute` no perfil completo, com 2,83 s acumulados. Os commits consumiram 0,80 s. Igualdade de tuplas na resolução de versões e no reaproveitamento existe nos dois caminhos. A nova bancada reaproveita a última versão confirmada por carreira, encarnação e EA ID, elimina a serialização nas linhas exatamente iguais, escreve referências em lotes de 512 e agrupa versões novas quando a tabela está vazia. Uma mudança de linha ainda exige hash e comparação integral com os candidatos de mesmo digest. Cada corte usa uma transação e um checkpoint.

| Materialização dos seis cortes nativos | Parede por rodada | CPU por rodada | Pico WAL | I/O escrito por rodada |
| --- | ---: | ---: | ---: | ---: |
| A, TEXT por corte | 8,19–9,77 s | 4,22–5,45 s | 46,17 MB | 554,86 MB |
| B original | 12,95–13,63 s | 10,81–10,97 s | 51,07 MB | 364,82 MB |
| B incremental | 9,14–9,79 s | 7,52–7,78 s | 51,07 MB | 368,39 MB |

A mediana de B caiu de 13,29 s para 9,47 s (28,8%). A mediana de A foi 8,98 s, e a razão agregada B/A foi 1,05. A primeira transação de B ainda levou 1,67–1,68 s, com zero consultas de versão e 21.358 inserções, ante 1,01–1,08 s em A. A virada real levou 2,75–2,82 s ante 1,18–1,49 s. Nessas duas classes a margem de 1,25 × segue excedida. O corte com 971 versões novas evitou 20.390 hashes e ocupou 4,52 MB adicionais em B ante 45,54 MB em A. Com mais de 21 mil versões novas, B cresceu 48,22 MB ante 45,76 MB de A. O RSS de pico chegou a cerca de 181 MB e é cumulativo no processo das seis rodadas. O limite de escrita agregada já era o do Ciclo 3. Os tempos por classe expõem uma limitação para operação incremental.

O `SnapshotImporter` real aceitou quatro cortes da temporada 1 e dois da temporada 2. A projeção B independente recebeu os seis cortes logo após os commits do produtor. O caso de chegada histórica reordenou quatro cortes em uma transação de 5,51 s e chegou a 106,58 MB de WAL. O leitor com uma transação prévia conservou o corte anterior durante o commit. O controle com um segundo escritor SQLite bloqueou a aquisição e o retry após a liberação fez zero escritas. A espera pelo lock nas importações não contenciosas ficou abaixo de 1 ms. A amplificação de WAL na chegada histórica vem da reconstrução do sufixo e dos índices, sem indicar contenção no percurso observado.

O reset privado reteve 106.910 linhas, a reimportação atribuiu novo ID ao corte e restaurou as 128.381 observações. Houve duplicado sem escrita na projeção, falha após escrever parte do lote, reabertura em novo objeto, rollback SQL e reconferência integral de bytes, encarnações, integridade e chaves estrangeiras. Reutilização de EA ID, promoção, transferência, salário/validade e colisão forçada têm controles dirigidos com o produtor e SQLite. A transição de temporada tem evidência nativa. Os casos de identidade e movimentação dirigidos usam fixture.

A validação repetida dos seis pacotes arquivados encontrou o mesmo ID e hash de conteúdo registrado pelo produtor no laboratório.

Reprodução em [protótipo A/B](../scripts/storage_player_states_prototype.py), [importação incremental](../scripts/storage_player_state_incremental.py) e [regressões](../tests/test_storage_cycle4.py). Evidência em `write-baseline.txt`, `incremental-write.json`, `native-balanced-write.json`, `native.json` e `writer-contention-control.json`.

## ARM-01 · Compactação dinâmica e composição com B

A série de 14 cortes, distribuídos pela temporada histórica, conferiu 277.666 linhas com todos os campos, bytes JSON, versão de modelo e timestamps. O sidecar TEXT ficou em 1.157,35 MB e o zlib em 418,00 MB, redução de 63,88%. A escrita levou 53,25/83,24 s e o confronto linha a linha levou 55,23 s. A composição física medida juntou os sidecars completos de estáticos A/B aos sidecars dinâmicos de 14 cortes. Os dois conjuntos ocuparam 6.893,72 MB e 1.149,25 MB, redução de 83,33% no perímetro desses arquivos.

A extensão exportou e reconferiu 2.627.196 linhas em todos os 123 cortes com estado dinâmico da cópia de 126 cortes. A escrita acumulada levou 866,40 s e a comparação com o original, 105,39 s. A cópia zlib ocupou 3.957.194.752 B ante 10.788.696.064 B de páginas da tabela e seus índices na origem, queda de 63,32%. A soma física das duas famílias na série passou de 16,53 GB com A e dinâmicos em TEXT para 4,69 GB com B e dinâmicos em zlib, queda de 71,63%. Os GETs comparados continuam restritos à seleção representativa de 14 cortes.

A validação completa de SQLite terminou após o confronto das linhas. O SQLite do Python no Windows falhou ao buscar a métrica `dbstat`. O SHA-256 atual da origem coincidiu com o manifesto do Ciclo 3, o que confirmou que a métrica física já medida pertencia ao mesmo arquivo byte a byte. O fechamento reutilizou esse valor e encerrou a varredura redundante iniciada no WSL. A regressão de portabilidade verifica o percurso em builds com e sem `dbstat`.

| Jornada HTTP, quatro GETs aquecidos por representação | A/TEXT p50 / p95 | B/zlib p50 / p95 |
| --- | ---: | ---: |
| Perfil e histórico de atributos | 4.938 / 6.221 ms | 4.907 / 7.238 ms |
| Comparação e finanças | 188 / 201 ms | 195 / 217 ms |
| Scouting | 493 / 529 ms | 547 / 561 ms |
| Preparação de fatos da Comissão | 554 / 563 ms | 430 / 453 ms |

Os quatro JSONs completos coincidiram e os quatro p95 ficaram dentro dos limites desta rodada. O Perfil ficou próximo do limite. Uma leitura seletiva de 300 linhas custou 28,25/42,03 ms, a busca de 300 linhas do scouting 10,52/14,45 ms e a leitura integral do predecessor 622,68/991,52 ms. Os controles de geração com predecessor comprimido mantiveram igualdade de saídas na fixture existente e exercitaram rollback por corrupção. Os recibos e vínculos originais ficam na origem; a geração experimental em fixture invalida os recibos afetados e evita criar um comprovante operacional para BLOBs. O custo de geração com dois escritores e a preservação da cadeia de comprovantes após uma migração física continuam gates da arquitetura.

Reprodução em [comparação HTTP](../scripts/atlas_cycle4_read_bench.py) com `--hybrid` e [inventário físico](../scripts/storage_temporal_inventory.py) com `--physical-all`. Evidências em `hybrid.json`, `dynamic-full-progress.json` e `dynamic-full.json`.

## ARM-05 · Publicação e reversão em bancada

O [migrador](../scripts/storage_player_state_migration.py) usa origem checkpointada com SHA-256, manifesto versionado, diretório de staging independente, checkpoints SQL por corte e verificação integral antes da publicação por substituição atômica de manifesto. O sidecar permanece indisponível para o leitor guardado antes da certificação. Uma interrupção antes de gravar metadados preserva a etapa parcial em um diretório separado. Uma mudança de origem impede retomada e leitura pela publicação. O leitor valida a identidade dos dois arquivos na admissão, com custo linear no tamanho deles; essa verificação fica fora de cada requisição.

As falhas antes do staging, durante um lote e depois da validação retornaram sem publicação. A quarta falha foi injetada após a publicação e a nova abertura reconheceu o destino validado. O destino de seis cortes passou em integridade e chaves estrangeiras e recompôs 128.381 linhas. A rota nativa de elenco em A e B retornou o mesmo SHA-256 em três GETs por representação. A reversão retirou a publicação, deixou os arquivos do laboratório disponíveis e conservou o hash da origem. Os pacotes arquivados são insumos e a rotina de migração trabalha apenas com SQLite. Os resultados estão em `migration.json`.

Em outra rodada, o processo foi encerrado à força após o primeiro checkpoint commitado. A publicação ficou indisponível. A retomada gravou as 107.023 linhas restantes, verificou as 128.381 e reverteu a publicação. Evidência em `migration-process-crash.json`.

Uma publicação operacional precisaria juntar importador, watcher, fila automática, demais escritores e leitores em torno de uma revisão comum. A guarda em processo atual protege os escritores participantes; entre processos ainda seriam necessários congelamento ou bloqueio cooperativo, drenagem das escritas em curso, reconferência da origem e reabertura dos pools após publicar ou reverter. Um leitor já aberto pode concluir no corte anterior, desde que não misture arquivos de gerações diferentes. A projeção assíncrona de bancada deixa uma janela entre o commit de A e a disponibilidade de B. A transição e a chegada histórica ainda exigem um orçamento de escrita a partir de medições nativas concorrentes de ponta a ponta.

## OPS-02 · Capacidade e comprovantes

O preflight do reset verifica espaço livre adicional no volume alvo. O pico histórico contabilizou todos os arquivos dentro de A:, incluindo o banco restaurado já presente quando o reset começou.

| Componente | Bytes | Volume e interpretação |
| --- | ---: | --- |
| Origem consistente | 22.259.601.408 | C:, ocupação prévia |
| Backup independente e manifesto, pico amostrado | 22.259.634.784 | D:, criado pelo ensaio |
| Banco restaurado antes do reset | 22.259.601.408 | A:, base já alocada |
| Pasta de restauração, pico amostrado | 89.401.282.776 | A:, base, backup local, cópia temporária, WAL e auxiliares |
| Pico incremental sobre a restauração | 67.141.681.368 | A:, diferença entre as duas linhas anteriores |
| Preflight | 69.004.764.364 | A:, três vezes o banco e margem de 10% |

A diferença de 1.863.082.996 B ficou dentro da margem. As amostras antigas registraram totais da pasta e permitem reconciliar a grandeza. A repartição exata entre WAL, temporário, backup local e auxiliares no instante de pico exige instrumentação por arquivo. O ensaio agora registra essa repartição. Na bancada descartável, espaço zero e espaço um byte abaixo do limite foram recusados antes do backup e preservaram o banco e os pacotes. O erro de dispositivo WinError 433 em E: ocorreu na criação do destino apesar de espaço indicado. O backup em D: continua em disco físico separado de C: e A:.

O inventário atual em leitura encontrou 136 cortes e 18 comprovantes, nove de dinâmicas e nove de mundo. O [ensaio de recuperação](../scripts/atlas_recovery_rehearsal.py) passou a exigir igualdade do SHA-256 das linhas ordenadas dos comprovantes entre a origem e a restauração, além do rollback já validado. No tamanho atual o preflight pediria 74.610.970.624 B livres no volume do banco alvo. A cópia D: de 22,26 GB antecede a tabela. O ensaio da restauração completa com os 18 comprovantes ainda precisa de uma nova origem consistente.

## IA-02 · Fundamentação e memória

A reprodução sanitizada reúne as chamadas MCP reais arquivadas, os argumentos, as revisões, o cartão recuperado, o prompt reconstruído do código, a resposta final e a avaliação semântica. No corte 118 faltava o placar. No 119, o snapshot registrou Bradford 0–1 Plymouth. O catálogo verificou a referência do resultado, enquanto a resposta atribuiu sua disponibilidade à visão de acumulados Hub ausente na cópia. A referência válida, usada sem vincular o conteúdo da afirmação, permitia a atribuição incorreta. O cartão anterior também mencionava o Hub; o registro original sozinho deixa a contribuição do cartão indeterminada.

O [contrato experimental](../scripts/atlas_sports_grounding.py) verifica a linha rematerializada pelo catálogo, a evidência no corte alegado e a igualdade tipada da projeção. Vincula tipo, entidade, métrica e versão, valor, unidade, escopo, origem, revisão, denominador, cobertura, natureza e referência. As regressões recusam fonte ou valor errado, identidade ou corte divergente, evidência futura, revisão obsoleta, hipótese tratada como prova, confusão entre observação e derivação e interpretação incompatível de uma referência válida. A publicação experimental se limita às afirmações estruturadas que passam. Texto livre requer revisão própria.

| Controle | Resultado |
| --- | --- |
| A, Comissão nativa do Ciclo 3 | Três relatórios reais arquivados, com revisão e resumos determinísticos. |
| B/C arquivados, OpenCode 2.0.31 e Sports MCP | Chamadas reais de ferramentas. C preservou o placar, com atribuição incorreta à visão Hub. |
| B/C diagnósticos, replay fixo de respostas MCP e Ollama local | B citou corretamente a limitação do Hub e manteve uma exigência infundada de confirmação futura. Em C reapareceu a exigência de esperar a publicação no Hub. |
| D, estrutural, primeira execução local | Resultado e origem corretos. Duas afirmações recusadas porque o modelo confundiu natureza com estado de finalização. |
| D, revisão dirigida | Duas confirmações aceitas após explicitar o vocabulário `observed/derived`. |

O [diagnóstico local](../scripts/atlas_sports_grounding_pilot.py) fixou qwen3.5:9b, seed 1723, temperatura 0, piso factual MCP idêntico e teto de 900 tokens. As respostas do MCP foram executadas e apresentadas ao modelo como dados. A sessão original OpenCode permanece reproduzível a partir do traço registrado; o controle novo usou a API local do Ollama. Uma pergunta, duas afirmações e uma revisão verificaram a correção no recorte, sem medir a precisão longitudinal ou o efeito de trocar de modelo. O aceite para ampliar A/B/C e homologar recomendações continua pendente.

Em três sessões distintas, o ai-memory 3.4.7 em instância privada preservou a hipótese, recebeu uma revisão ligada à evidência posterior e recuperou sua linhagem. O mediador selecionou a revisão anterior no corte 118, a posterior no 119 e recusou carreira cruzada, evidência futura, revisão obsoleta e elo inválido. A observação de que o placar passou a existir no 119 revisa o estado da hipótese, preservando o conhecimento válido no 118. O formato admite nota observada, hipótese, decisão e recomendação não executada. O catálogo Atlas continua responsável pela evidência esportiva primária. As operações usaram o ai-memory local, com captura e Dreaming desativados. Evidências em `grounding-reproduction.json`, `grounding-pilot.json`, `grounding-pilot-revision.json` e `memory-governance.json`.

## PERF-03 · Perfil individual

O SQLite restringia o jogador e o corte em `player_states`, mas usava apenas `snapshot_id` no índice de elenco, varrendo as inscrições de cada corte no histórico. O índice experimental de 51,31 MB em `(snapshot_id, player_ea_id, team_ea_id)` fez a junção usar as duas chaves de busca. A primeira variante do índice trocou a ordem de inscrições simultâneas de clube e seleção. A consulta passou a ordenar explicitamente a inscrição pelo time e preservou o JSON original de 899.936 B, incluindo as duas inscrições históricas. O índice foi criado no sidecar da bancada.

| Armazenamento | Mediana aquecida antes / depois | Primeiro GET antes / depois |
| --- | ---: | ---: |
| A | 4.938 / 3.407 ms | 8.047 / 3.344 ms |
| B | 5.046 / 3.312 ms | 6.765 / 3.344 ms |

Em B a consulta histórica consumiu em média 1,71 s antes do índice. Depois da mudança, as duas leituras de MatchStats relacionadas a detalhes e goleiros dominaram os tempos SQL, entre 1,18 e 1,29 s cada. No perfil inicial B, a resolução de identidade consumiu cerca de 86 ms, finanças aproximadamente 122 ms e o bloco analítico com atributos, até 196 ms. Outra amostra atribuiu 13 ms à serialização JSON, 9 ms à camada de apresentação e 11 ms à leitura do corpo HTTP.

O benchmark HTTP usou um `ensure_snapshot` que conferia a presença dos derivados. Na sonda do caminho real em modo somente leitura, a preparação alcançou a primeira tentativa de transação em 6,28 s e a bancada bloqueou a escrita. O corte 126 tinha 21.361 estados do modelo v12 e a versão atual pede v13. O acervo dessa cópia pode acionar geração indireta, separadamente da varredura de elenco. O tempo de geração a frio fica fora da medição do candidato a índice.

Na primeira prova de navegador, o mesmo Perfil de goleiro abriu em 26,61/4,03 s com B, em que o backend até a serialização tomou 26,52/3,92 s, o recebimento do corpo após o primeiro byte levou aproximadamente 1,3 ms e a primeira renderização útil apareceu 65/77 ms após receber o corpo. É uma observação de cada percurso no índice preliminar, com cache do host variável. A paridade da solução final foi conferida no ensaio HTTP.

Evidências em `profile-sql-baseline.json`, `profile-index-stable.json`, `profile-layers.json`, `profile-ensure-detail.json` e `profile-browser-*.json`. Os limites de ingestão e o custo operacional de adicionar o índice permanecem parte do gate de implantação.

## EXT-01 e SEG-01

O último `monitor_started` observado foi 1.1.13 em 08/12 às 17:04:41. A árvore contém 1.1.14. O lance observado de Stoke tem MatchStats vinculado, recibo Hub, rearmamento e snapshot 137 produzido na inicialização, com `capture_id` vazio. O leitor devolveu o relatório automático completo no 137. O recibo não tem lote de acumulados associado. A regressão de `capture_conflict` preserva provas aceitas. Falta um novo ciclo nativo autorizado com 1.1.14 carregada para correlacionar o mesmo identificador com acumulados, snapshot completo, importação, relatório automático e atualização visual.

A ocorrência de formato Groq no `.env` tem metadados desde 09/11 e o caminho continua ignorado pelo Git. A busca de ocorrência exata examinou 2.149 blobs alcançáveis pelas refs locais e 22.259.601.408 B do backup D:, sem correspondência nesses conjuntos. A configuração ativa apresenta dois slots DPAPI. Na busca pelos pontos de entrada do Atlas e do launcher não apareceu carregamento do arquivo. A ACL é herdada e inclui grupos locais além do titular, administradores e sistema. Se o valor corresponder a uma chave real, o operador deve rotacioná-la e tratar o armazenamento pelo mecanismo protegido existente. Verificação de validade, arquivos comprimidos e segunda conta continuam fora da evidência.

## Verificação do código

- Windows, `py -3 -m unittest discover -s tests -q` em duas rodadas. A segunda aprovou 859 testes com 11 skips.
- WSL2, 45 testes dirigidos de armazenamento, recuperação, evidência, perfil e vínculo de MatchStats.
- Windows e WSL2 passaram também no teste de portabilidade do inventário físico completo.
- Frontend, 176 aprovados em `npm --prefix frontend test`. O comando `npm --prefix frontend run check` confirmou paridade do bundle com o TypeScript em modo estrito.
- A revisão estruturada D foi executada novamente com a ordem original dos campos da memória e verificou as mesmas duas afirmações.

## Decisão de integração

**Manter B como candidata de bancada e a migração operacional bloqueada.** Os resultados conservam o formato TEXT, sustentam o ganho de escrita incremental e justificam testar a composição com zlib. O custo da primeira versão, a transição de temporada, o sufixo histórico e a coordenação de publicação ainda limitam a integração operacional. O piloto esportivo sustenta os dois fatos revisados do caso Bradford. A expansão depende de novos casos, revisão humana e ausência de afirmações críticas sem fundamento na saída inteira.
