# Atlas · Ciclo 8 · Consolidação operacional

10/12/2026, horário de São Paulo. Branch `feat/atlas-audit-evolution`. HEAD inicial `8f2e4ba4761408a7d0b86d33a3ed715573ad66d7`, conferido com `git ls-remote`. A auditoria de retenção de 09/12 e os sete scripts locais de `scouting-2026-27/` já estavam na árvore de trabalho. O workspace em operação é ARGILA (`ws_f5151a33099c`), servido em `127.0.0.1:8765`. As cópias de bancada ficam em `artifacts/`. [Ciclo 7](atlas-cycle7-postmatch.md) · [Ciclo 6](atlas-cycle6-benchmarks.md) · [Ciclo 5](atlas-cycle5-benchmarks.md) · [Auditoria de retenção anterior](auditoria-retencao-artifacts-2026-12-09.md).

## Artefatos e limpeza

### Limpeza urgente posterior

Com C: em 10,00 GB livres, o operador autorizou uma lista única de 181 arquivos. A remoção liberou **40.869.036.032 bytes medidos no volume**. C: passou de 9.997.471.744 para 50.866.507.776 bytes livres na janela da operação. O inventário posterior mediu 12.860.323.400 bytes alocados em `artifacts/`. Candidatos, hashes de origem, verificação e lista de exclusões ficam em `artifacts/atlas-cycle8-2026-12-10/limpeza-urgente/`. As verificações usaram leitura SQLite, comparação de hashes e amostras reproduzidas em memória.

A cópia de bancada PERF-01 de 22,26 GB em C: era idêntica por SHA-256 ao backup retido em `D:/Atlas-Cycle3-2026-12-09-Backup-02/atlas-consistent.sqlite3`. Em `A:/Atlas-Cycle3-2026-12-09-Recovery/atlas_tracker.sqlite3`, a cópia já restaurada tem o mesmo hash normalizado de páginas, 126 cortes e 1.695 relatórios. Para reprodução, ajustar o parâmetro de origem da receita conforme o volume disponível e abrir o backup em leitura. Os manifestos e caminhos históricos foram preservados como evidência. A variante B completa, o híbrido gravável do Ciclo 6, o par final de reconciliação do Ciclo 8 e os arquivos de reversão distintos de PERF-04 permanecem disponíveis.

Após a limpeza, a API confirmou watcher ativo, 147 cortes, fila de importação vazia e o mesmo banco operacional. O checkpoint mede 26.003.132.416 bytes e contém 40 comprovantes. O ensaio integral requer 106.612.842.905 bytes livres no destino e o déficit medido em C: ainda é de cerca de 55,74 GB. As atividades de alto consumo do Ciclo 9 continuam suspensas até haver capacidade no destino isolado.

### Medição inicial do Ciclo 8

O inventário anterior à limpeza encontrou 60.877 arquivos em 148 entradas de primeiro nível. Somou 49.464.263.537 bytes lógicos e 49.577.254.672 bytes alocados. A auditoria precedente registrava 77.252.942.692 bytes lógicos. A maior parte da diferença observada está na cópia de trabalho PERF-02 e nos bancos experimentais dos Ciclos 4 e 5. A diferença entre inventários antecede a limpeza autorizada neste ciclo e sua origem exata permanece sem comprovação. `atlas-cycle4-2026-12-09/atlas-profile-browser-sablbr4b/roster.sqlite3` (1.004.777.472 bytes no inventário anterior) e a cópia de 22,26 GB da PERF-02 estavam ausentes nos caminhos históricos.

| Retenção | Arquivos | Bytes lógicos | Bytes alocados |
| --- | ---: | ---: | ---: |
| R1 · Operacional protegido | 0 | 0 | 0 |
| R2 · Recuperação protegida | 271 | 611.671.762 | 612.090.136 |
| R3 · Evidência essencial | 11.674 | 903.580.621 | 924.639.688 |
| R4 · Bancada e conjuntos aguardando identificação | 48.905 | 34.098.467.180 | 34.189.970.480 |
| R5 · Saída reproduzível ou candidata condicionada | 27 | 13.850.543.974 | 13.850.554.368 |
| R6 · Temporário confirmado | 0 | 0 | 0 |

O CSV privado `artifacts/atlas-cycle8-2026-12-10/inventario-classificado.csv` contém caminho relativo, datas NTFS, tamanho lógico, alocação e classe. `inventario-fisico.jsonl` também registra diretórios. `manifesto-retencao.json` agrega grupos, referências literais em código, scripts, testes e documentação, caminhos dos candidatos, riscos, dependências e constatações verificadas. A coleta usou `FileStandardInfo`, deduplicação por ID de arquivo/volume quando necessário e recusa de reparse points na navegação. Observou zero hard links, reparse points e erros. Os totais cobrem alocação reportada de arquivos, sem overhead do volume ou espaço de diretórios. A coleta antecedeu as saídas deste ciclo. O banco, exports e watcher operacionais e o backup de D: estão fora da soma. As referências são estáticas e o uso por processos foi testado individualmente nos quatro arquivos autorizados.

| Grupo de ação | Evidência e ordem de revisão |
| --- | --- |
| Baixo risco | Quatro duplicados autorizados e removidos. Registro dos caminhos e SHA-256 logo abaixo. |
| Limpeza condicionada | 17 sidecars de 11.816.644.608 bytes. Reter `full-4KiB-B`. Refazer a conferência de origem, versão da bancada e parâmetros da variante antes de retirar cada saída, mantendo a PERF-01, os manifestos e resultados finais. |
| Consolidação | Seis bancos A/H de 2.032.263.168 bytes em `atlas-cycle6-2026-12-09/write`. Os seis pacotes, scripts e `write.json` estão presentes. Conferir hashes dos pacotes e executar uma reprodução representativa antes de descartar os bancos de cada rodada. |
| Arquivamento | Oito saídas de teste avulsas e relatórios antigos com cobertura documentada. Aplicar arquivamento lossless depois de conferir a evidência substituta. |
| Retenção obrigatória | PERF-01, B, híbrido gravável do Ciclo 6 e cópias para comparação, backup independente, material de restauração, recibos, relatórios de carreira e evidências pequenas das decisões. |
| Inconclusiva | Árvores `candidate-tree`, `reference-tree` e `baseline-tree`. Confirmar arquivos, patches, exceções e insumos exclusivos contra o manifesto e o ancestral Git de cada conjunto. |

Restam **13.848.907.776 bytes alocados** na lista condicionada e de consolidação. O potencial depende de reprodução, seleção de retenção e liberação de handles. O espaço adicional confirmado para limpeza segura é zero no momento. O backup independente `D:/Atlas-Cycle3-2026-12-09-Backup-02/atlas-consistent.sqlite3` foi relido e seu SHA-256 coincidiu com o manifesto, assim como os 22.259.601.408 bytes. Ele cobre o recorte histórico de 126 cortes. Em C:, a origem A da PERF-01 permanece presente.

Foram removidos apenas os caminhos a seguir. O SHA-256 de cada arquivo foi comparado com a cópia preservada em `artifacts/capture-regression-2026-12-08/`. Os caminhos foram conferidos em `artifacts/` e a abertura exclusiva foi repetida antes da exclusão. `api-131-468168.json` diverge entre os grupos e as duas versões foram preservadas. O registro privado `limpeza-executada.json` contém o delta e o hash completo dos quatro arquivos.

- `artifacts/historical-match-enrichment-2026-12-08/api-130-474171.json`
- `artifacts/historical-match-enrichment-2026-12-08/api-130-474175.json`
- `artifacts/historical-match-enrichment-2026-12-08/api-131-468148.json`
- `artifacts/historical-match-enrichment-2026-12-08/api-131-478789.json`

Foram removidos **1.636.198 bytes lógicos**. O espaço livre em C: passou de 14.664.843.264 para 14.666.489.856 bytes na janela da limpeza, diferença de **1.646.592 bytes**. A API respondeu depois da operação com watcher ativo. O manifesto de D: e a bancada híbrida retida estavam acessíveis.

Em novos ensaios, gravar junto da saída o commit, o comando, a versão de dependências, as entradas e hashes, os volumes, o tamanho medido, a classificação e o gate do qual a bancada ainda depende. Ao concluir, preservar saídas finais, manifesto e insumos insubstituíveis. Reavaliar cópias grandes na próxima operação que as usaria, com reprodução conferida e autorização para qualquer descarte. Se um ensaio falhar, registrar a fase e a utilidade do banco resultante antes de criar outra cópia.

## EXT-01 · Captura e Comissão

O monitor registra AutoCapture 1.1.17 em execução com Live Editor v26.3.5. A cópia 1.1.15 ainda presente no diretório `lua/scripts` não identifica por si só o runtime da sessão. No último corte operacional (148), o export 84 permanece `pipeline_capture_verified` e contém 28 participantes, duas equipes e capture ID `pmc_20261210_105920_4a65dbea`. O monitor registra confirmação do Hub, 80 acumulados oficiais, rearme, nova preparação de save e extração depois do prazo de estabilização. O mesmo job, aberto no corte 147, tem relatório publicado no 148. A API respondeu `ready` e `complete=true`. A leitura do checkpoint encontrou sete jobs `ready`, nenhuma fila pendente e uma entrada de cache correspondente à revisão publicada por job. [Linha do tempo nativa](atlas-cycle7-postmatch.md#p02--snapshot-completo) · [Procedimento do exportador](exporter-operations.md).

| Fixture | Corte publicado | Afirmações aceitas | Afirmações rejeitadas |
| --- | ---: | ---: | ---: |
| 468193 | 137 | 1 | 12 |
| 468194 | 139 | 7 | 7 |
| 468217 | 144 | 4 | 5 |
| 468219 | 144 | 4 | 5 |
| 489844 | 144 | 6 | 4 |
| 468244 | 146 | 7 | 6 |
| 468240 | 148 | 9 | 5 |

As sete revisões armazenadas foram produzidas pelo Ollama e pedem revisão. As 44 rejeições em 82 afirmações medem o filtro do Atlas nesses relatórios. No Wolverhampton, os motivos envolvem atribuição do indicador à equipe, origem do placar ou métrica e interpretação de xG. A pontuação esportiva independente continua pendente. A API atual retornou `missing` para Wrexham (139), Stoke (144) e Charlton (146). Nos três cortes, os placares ficaram apenas no recibo Hub. A visão histórica hoje mostra as partidas como incompletas nesses cortes e o GET exige placar concluído equivalente para reaproveitar o relatório. Jobs e entradas de cache com `source_hash` correspondente seguem presentes. No corte 148, a própria observação confirma 1–5. [Guarda de relatório salvo](../atlas/automatic_match_reports.py).

### Hub ocioso

A documentação oficial e a instalação v26.3.5 registram eventos de inicialização e callbacks de carreira disparados por funções do jogo. A documentação não oferece um callback periódico garantido no Hub ou um contrato de acesso à carreira disparado em segundo plano. A API HTTP devolve a resposta na própria chamada. O atalho introduzido na 26.3.6 depende do operador. A busca nas bibliotecas locais não identificou um agendador documentado. A captura do Wolverhampton passou após novo callback 26; o callback 67 que chegou após o prazo foi recusado pela guarda. O caso Charlton documentou a espera sem publicação automática naquele retorno. A estratégia por eventos permanece adequada ao contrato comprovado. Uma sonda de relógio só é aplicável quando o mantenedor expuser um mecanismo com contexto e cancelamento suportados. [Eventos oficiais](https://github.com/xAranaktu/FC-26-Live-Editor/wiki/LUA-API-v2-Events) · [HTTP Lua](https://github.com/xAranaktu/FC-26-Live-Editor/wiki/LUA-API-v2-HTTP-Requests) · [Changelog](https://github.com/xAranaktu/FC-26-Live-Editor/blob/main/changelog.txt).

O FC26 estava encerrado durante a conferência e o último monitor trazia rearmamentos de reload depois do corte 148. A próxima partida natural ainda deve demonstrar atualização visual automática de ficha, elenco, acumulados e Comissão, reutilização do processo e saída da fila. Os cenários de vitória, empate, derrota, copa e casos especiais continuam dependendo da ocorrência natural. As regressões da fila exercitam indisponibilidade, timeout, mudança de revisão e publicação durante geração com provedor controlado.

## SEG-01 · Armazenamento de credenciais

O `.env` é ignorado pelo Git e ainda contém uma ocorrência com formato compatível com chave Groq. O ACL é herdado e concede `Modify` ao grupo local `CodexSandboxUsers` e a duas entradas SID adicionais, além do proprietário, SYSTEM e Administradores. A análise atual examinou a presença do padrão sem exibir valores. Em 11 logs Atlas modificados desde 09/12, zero arquivos continham o padrão pesquisado. A auditoria precedente de 2.149 blobs e do backup segue como referência de exposição histórica.

Para a Comissão, o código lê `llm_config` do SQLite e resolve as chaves do armazenamento protegido. O launcher e o código inspecionado não carregam `.env` para as chaves Groq/Gemini. O checkpoint operacional tem valores serializados com prefixo `dpapi:` para os dois provedores, sem validar a chave criptograficamente nesta auditoria. A seleção salva era Gemini com consentimentos configurados. A fila automática consultada foi executada no Ollama. A API de configuração devolve estado, pista mascarada de até quatro caracteres e estado bloqueado quando o DPAPI falha. O teste HTTP/DPAPI sintético aprovou migração, falha de proteção, recarga no mesmo usuário e sanitização do log. [Credenciais](../atlas/llm_credentials.py) · [Resolução do provedor](../atlas/commission.py).

Para concluir, o operador precisa decidir sobre rotação da ocorrência legada e sobre restrição e retirada da cópia legada depois de conferir seus consumidores externos. A homologação de isolamento e a revisão visual nativa estão pendentes. A enumeração de contas locais encontrou contas habilitadas, sem uma segunda conta de teste autorizada no chat. A avaliação da autorização/validade do token externo fica fora do ensaio local.

## OPS-02 · Capacidade de recuperação

O checkpoint de ARGILA tem **26.003.132.416 bytes**, 147 cortes (maior ID 148), 40 comprovantes (20 de mundo e 20 de dinâmica) e 1.717 relatórios em cache. O WAL estava ausente na coleta. A abertura convencional somente leitura falhou no Windows nesse arranjo, então a consulta ao checkpoint usou `immutable=1` com checagem de WAL ausente ou vazio e tamanho/mtime constantes antes e depois. O volume de destino precisa acomodar a cópia inicial e, em seguida, o preflight `3 × origem + max(1 GiB, 10% da origem)`. Esse orçamento reserva uma cópia de backup do alvo, uma cópia temporária e WAL de restauração de até o tamanho lógico da origem, mais margem. O rollback reutiliza o backup do alvo retido. Manter capacidade à parte para um backup independente da origem atual. [Preflight de reset](../atlas/career_reset.py) · [Ensaio de recuperação](../scripts/atlas_recovery_rehearsal.py).

| Volume | Espaço livre no início do ciclo | Espaço após alocar a cópia | Déficit para cópia + preflight |
| --- | ---: | ---: | ---: |
| A: | 60,90 GB | 34,90 GB | 45,71 GB |
| C: | 14,82 GB | Cópia excede o livre | 91,79 GB |
| D: | 83,00 GB | 56,99 GB | **23,62 GB** |
| F: | 65,48 GB | 39,47 GB | **41,14 GB** |

O preflight atual é **80.609.710.489 bytes após alocar a cópia**, ou **106.612.842.905 bytes no destino antes de alocá-la**, sem contar um backup em outro volume. Em C:, a limpeza confirmou +1.646.592 bytes; a medição depois das bancadas registrou cerca de 10,01 GB disponíveis. Se todos os outros candidatos listados forem liberados, a projeção de C: é de cerca de 23,86 GB livres. A: e F: são destinos a reavaliar com capacidade ampliada e identidade física confirmada. D: deve acomodar o backup antigo e pode ser avaliado como armazenamento independente para um backup atual. E: não apareceu entre os volumes acessíveis e tem histórico de `WinError 433`. O reset, o rollback e a reimportação integral da origem atual aguardam um destino com capacidade. A restauração histórica e os 19 testes dirigidos de recuperação continuam sendo as provas dos recortes anteriores.

## ARM-05 · Reconciliação híbrida

O [ensaio isolado](../scripts/atlas_cycle8_reconciliation.py) usa o SQLite híbrido gravado do Ciclo 6 como fonte de autoridade. O backup consistente traz tabelas e metadados completos, incluindo revisões, fila, relatórios, MatchStats, Hub, configuração, identidade e sequência dos cortes. Em uma cópia, materializa as observações B no esquema de A e decodifica os dois JSONs dinâmicos pelo codec existente, sem recalcular as derivações. Remove apenas o catálogo específico do formato híbrido dentro da mesma transação. Compara esquema e linhas lógicas, inclusive tipos, bytes TEXT/BLOB, recibos e chaves, tabela por tabela. O procedimento não depende de recuperar no export bruto a informação escrita depois da publicação.

O primeiro ensaio aprovado recuperou quatro cortes e oito comprovantes, com 446.759 linhas confrontadas em 92 tabelas. As 85.551 observações estáticas e os 85.551 estados dinâmicos do híbrido reapareceram em A. O relatório de controle foi publicado pelo gravador real da Comissão com geração sintética. Uma falha após inserir as linhas estáticas fez rollback; a repetição concluiu a conversão. Uma transação de leitura híbrida manteve seu recorte enquanto o candidato era preparado. A reabertura em A e a importação de um pacote nativo distinto elevaram a contagem para cinco cortes e preservaram o relatório. O recorte de quatro cortes não continha MatchStats, Hub ou acumulados. Evidência em `artifacts/atlas-cycle8-2026-12-10/reconciliacao-v2/reconciliation.json`.

O segundo ensaio aprovado adicionou o predecessor 147, o MatchStats 84 e os recibos nativos antes do pacote 148, na mesma sequência da operação. O export recebeu `hub_fixture_verified` e após a importação do par passou a `pipeline_capture_verified`. Em A, foram conferidas **653.052 linhas em 92 tabelas**, seis cortes e **12 comprovantes**. Foram preservados 128.493 estados de cada família, 28 participantes, duas equipes, um recibo Hub, 80 linhas de acumulados e o relatório sintético. A leitura concorrente manteve suas 128.493 observações. A primeira tentativa de trazer apenas o corte pareado deixou o vínculo pendente porque vários jogos novos separavam os pacotes. Conservar o predecessor na receita é parte do aceite de identidade. Em A, uma nova importação nativa levou a sete cortes. A repetição foi identificada como `duplicate` e preservou os totais. Um controle pequeno preservou configuração sintética e detectou divergência provocada no valor. Evidências em `reconciliacao-captura/reconciliation.json` e `controle-reconciliacao/controls.json`, dentro da pasta privada do ciclo.

Para reproduzir, usar `py -3 -B scripts/atlas_cycle8_reconciliation.py --help`. `--origin` é o `direct.sqlite3` retido do Ciclo 6. `--lab` aponta para uma subpasta nova da pasta privada do Ciclo 8. `--package` recebe o pacote nativo `snapshot_20261207_174659_6032c096` para a importação após reabrir A. Os argumentos adicionais `--predecessor`, `--paired`, `--match-export` e `--hub-dir` recebem respectivamente os pacotes 147, 148, a pasta do export 84 e a pasta dos dois recibos do mesmo capture ID. O ensaio copia os pacotes para a bancada. As duas tentativas sem conclusão ficaram em `reconciliacao` e `reconciliacao-matchstats`, com cerca de 0,98 GB lógicos somados. A reavaliação de descarte desses intermediários deve conservar este diagnóstico, os pacotes originais e a execução final.

Para adoção, o protocolo precisa drenar escritores globalmente, registrar a identidade e a revisão da autoridade no início e imediatamente antes da troca, manter o destino de A fechado a novas escritas até sua validação, e trocar o apontador da geração de forma durável. O manifesto precisa permitir retomar a fase após interrupção sem perder a última autoridade. `hybrid_writes.epoch` é uma observação da bancada e não cobre sozinho todas as escritas com `connect()` direto ou processos externos. Preservar a recusa de rollback do controlador existente até validar a troca concorrente. O ensaio seleciona um caminho A novo depois da verificação. A reversão coordenada do workspace permanece pendente.

## ARM-01/02 · Proposta de SLOs

O critério de escrita de **1,25× A** continua vigente em todos os cenários avaliados. A referência é a mediana pareada do Ciclo 6 (três rodadas). Proposta para aceite futuro em hardware fixado, mesmas entradas, ordem alternada e p95 por classe. A janela ponta a ponta começa na detecção do pacote pronto e termina quando o corte é consultável. Medir também a latência do importador completo para preservar comparabilidade com o Ciclo 6. Derivação e relatório, quando necessários à jornada, precisam ter seus relógios registrados separadamente.

| Cenário | Frequência em 138 cortes | A/H importador | Resultado do gate original | SLO candidato para o importador |
| --- | ---: | ---: | --- | --- |
| Incrementais | 131 · 94,9% | 4,76/5,17 s comum; 4,18/4,57 s poucas; 4,88/5,04 s muitas mudanças | Fim a fim ≤ 1,09× nos três. Estático chegou a 2,97×. | p95 ≤ 1,25× A e ≤ 6 s. Publicar distribuição de CPU e de duração sob lock. |
| Incremental imediatamente pós-virada | Subconjunto dos 131, frequência isolada sem medição | 3,84/4,81 s | Fim a fim 1,2510× e transação 1,26×. | Mesmo orçamento de incremental até comprovar que há uma classe recorrente com impacto distinto. |
| Primeiro corte | 1 · 0,7% | 5,08/5,46 s | 1,07× fim a fim e 2,33× estático. | p95 ≤ 1,25× A e ≤ 8 s. |
| Virada | 1 · 0,7% | 5,97/6,44 s | 1,08× fim a fim e 2,39× estático. | p95 ≤ 1,25× A e ≤ 8 s. |
| Histórico | 5 · 3,6% | Sem amostra comparável de duração | Paridade funcional aprovada no recorte. | Medir por tamanho do sufixo. Limite provisório de 1,25× A até obter p95 pareado e propor prazo absoluto. |

Para o primeiro corte e a virada, medir orçamento interno de **até 1,2 s adicionais** na gravação estática e **até 1 s adicional** de espera do escritor concorrente, além dos limites ponta a ponta. Em cada classe, proposta de p95 de até 1,25× A em CPU e pico de RSS privado, com orçamento absoluto de +256 MiB em RSS, e espera adicional de leitor p95 ≤ 100 ms. Registrar bytes no WAL, quantidade/duração de locks e eventuais erros `SQLITE_BUSY`; exigir zero novas falhas de leitura comparado a A. As amostras anteriores não mediram essas garantias. Os valores são hipóteses de aceite sujeitas à decisão explícita do operador. [Medições de origem](atlas-cycle6-benchmarks.md#arm-02--escrita-e-distribuição-observada).

## PERF-03 · Scouting e Perfil

Benchmark pareado da implementação atual em A e na base híbrida gravável retida, cortes 2 e 4 em duas temporadas. Cada cenário alternou ordem A/H em 13 passagens, com uma primeira observação e 12 aquecidas. A latência inclui serviço e serialização, excluindo rede e renderização. A primeira chamada é observação por cenário/conexão; o cache do sistema não foi limpo. O p95 de posto mais próximo com 12 amostras equivale ao máximo das passagens aquecidas. O hash do JSON foi igual em todas as passagens e variantes.

| Consulta | Primeira A/H | p50 A/H | p95 A/H | CPU p50 A/H |
| --- | ---: | ---: | ---: | ---: |
| Padrão temporada 1 | 38/53 ms | 38/45 ms | 60/71 ms | 31/47 ms |
| Padrão temporada 2 | 167/42 ms | 34/41 ms | 43/46 ms | 31/47 ms |
| Ordem crescente, limite 200 | 91/28 ms | 24/30 ms | 35/47 ms | 31/31 ms |
| Busca textual, limite 100 | 5.030/800 ms | 607/882 ms | 871/1.366 ms | 602/883 ms |
| Texto, posição, origem e ordenação, limite 50 | 459/695 ms | 423/610 ms | 448/689 ms | 422/609 ms |

O gate 1,20× continua excedido para ordem crescente, padrão da temporada 2, busca textual e filtros compostos no p50. O custo residual de CPU acompanha as consultas filtradas. A primeira busca de A teve um pico fora do perfil aquecido e o desenho não isola a causa. A proposta para leitura padrão e ordenação é p95 ≤ 1,20× A **ou** simultaneamente p95 ≤ 100 ms e diferença ≤ 20 ms. O serviço medido recebe `limit`; o ensaio não instrumentou paginação na interface. As comparações entre temporadas foram chamadas independentes. A evidência detalhada por amostra fica em `artifacts/atlas-cycle8-2026-12-10/scouting-residual.json`.

Com uma importação nativa concorrente por variante, as respostas do corte retido continuaram idênticas. Para A/H, a mediana padrão foi 44/65 ms e a textual 892/1.700 ms, com duas leituras sobrepostas por consulta em A e quatro em H. O pico de memória residente do processo leitor/escritor foi 109/190 MiB. Do início da persistência de jogadores até o retorno do importador, o escritor levou 1,31/5,96 s nessa passagem. A amostra é insuficiente para qualificar p95 de contenção ou usar o pico como SLO de memória privada. Ela mostra impacto material da busca textual durante escrita. Repetir em série com duração de locks, CPU de cada thread, RSS privado, HTTP e renderização antes de propor exceção para texto/filtros. Evidência em `scouting-concorrencia.json`. [Contador de memória do Windows](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters).

O Perfil expõe `derived=stored` para consultas que devem permanecer passivas. Candidatos são visualizações de auditoria histórica e comparações que explicitamente aceitem derivados ausentes, obsoletos ou incompatíveis. O cliente atual não envia o parâmetro de forma geral. A adoção requer verificar os textos de estado e a comparação de cortes históricos na jornada escolhida. [Perfil armazenado](atlas-cycle6-benchmarks.md#perf-03--scouting-e-leitura-persistida) · [Rota](../atlas/server_http.py).

## IA-02 · Evidência e continuidade

O piloto anterior segue em três aprovações entre seis. Os três casos restantes têm falhas distintas nos rastros existentes. Evolução individual perdeu a data obrigatória em ambas as tentativas. A revisão longitudinal passou as provas dos cortes 118/119, mas marcou `limited` mesmo com a mudança de disponibilidade comprovada. O caso de uso do placar no corte 118 confundiu ausência de prova com refutação. São lacunas de contrato e fundamentação/decisão distintas da disponibilidade do modelo e da publicação da Comissão. A contribuição demonstrada do cartão de memória continua restrita à afirmação sobre execução anterior. A próxima hipótese dentro do piloto existente é explicitar o formato da data e julgar a decisão de disponibilidade em cortes inéditos.

As sondas, rastros ACP, casos pareados, versões e digests estão preservados em `atlas-cycle2-2026-12-08`, `atlas-cycle3-2026-12-09` e `atlas-cycle6-2026-12-09`. O inventário local encontrou evidências e scripts, sem comprovar uma reinstalação offline das versões exatas do OpenCode ou do ai-memory. Reter os materiais atuais até fechar a disponibilidade da versão fixada e dos insumos. Nenhum braço A/B/C foi repetido. [IA agêntica](atlas-agentic-intelligence.md) · [Piloto e revisão](atlas-cycle6-benchmarks.md#ia-02--auditoria-dos-quatro-casos-e-hipótese-longitudinal).

## Verificação e decisões pendentes

- Windows/Python, regressões dirigidas de captura, fila, credenciais e híbrido. 40 casos, 17 aprovados e 23 pulados por indisponibilidade de Lua neste Windows. O WSL recusou enumeração à conta da sessão. O ensaio de HTTP/DPAPI e os dois testes híbridos também passaram individualmente.
- Recuperação operacional. 19 testes Windows aprovados. Frontend. 179 testes Node aprovados. As últimas validações direcionadas do controlador Lua continuam documentadas no Ciclo 7.
- Verificação nativa em leitura. Monitor e checkpoint/API confirmaram o corte 148, o MatchStats, Hub, acumulados, o relatório da revisão atual e watcher ativo. O SHA-256 do backup independente coincidiu com seu manifesto.
- [Backlog atualizado](backlog-consolidado.md) com gates vigentes e dependências de aceite. Nenhuma mudança de SLO foi aplicada. HEAD final local igual ao inicial.

| Frente | Estado | Próxima condição objetiva |
| --- | --- | --- |
| Atlas Capture Stable | Primeiro ciclo nativo confirmado | Próxima partida natural com atualização visual e avaliação da elegibilidade das revisões históricas. O cenário de Hub sem callbacks depende de suporte do host. |
| Atlas Storage v2 | Bancada, reconciliação lógica demonstrada | Troca coordenada com exclusividade entre processos, regressão de decisões de SLO e aceite de jornada de Scouting. |
| Atlas Agentic Intelligence | Pesquisa, 3/6 no piloto | Fechar os três casos com o mesmo método e versão antes de comparar braços. |
| Recuperação operacional | Backup histórico íntegro, recuperação atual sem capacidade | Volume isolado com pelo menos 106,61 GB livres na medida atual, mais o espaço do backup independente. |
| Segurança | Proteção DPAPI e HTTP nativo sintético verificados; P0 aberto | Decisão sobre ocorrência legada e conta autorizada para teste cruzado. |
| Sustentabilidade dos artefatos | Inventário, classificação e primeira limpeza comprovados | Fechar reprodução dos candidatos grandes e reduzir novas cópias de bancada por fase. |
