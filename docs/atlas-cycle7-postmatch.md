# Atlas · Ciclo 7 · Pós-jogo de 09/12/2026

Branch `feat/atlas-audit-evolution`, base do Ciclo 7 em `2ce06d3db13eb857896d35b6f7bb2516ce25c381`. A pasta `scouting-2026-27/` e a auditoria de retenção preexistente foram preservadas.

## Linha do tempo

Horários de São Paulo. Carreira 1, ARGILA, Plymouth Argyle, fingerprint `fc26v2-e7050151`. Fixture `468194`, chave `824:20260912:1947:1929:5:1423`, Wrexham 0–3 Plymouth, Championship, data esportiva 12/09/2026. Captura `pmc_20261209_105935_ddb16731`, export MatchStats `79`, job `b46a7e0e3f4058a167f880d0bc5a0018`.

| Horário | Evidência |
| --- | --- |
| 09:36:41 e 10:59:37 | O monitor registrou AutoCapture 1.1.14, Snapshot 1.1.1, MatchStats 1.1.3 e Live Editor v26.3.5. A segunda armação pertence à captura investigada. |
| 10:59:35 → 10:59:42 | Publicação inicial e importação do corte 139. Manifesto `20261209T135923Z-2fecf2ea48f1d8ce`, nove partidas concluídas e capture ID vazio. |
| 11:24:23 → 11:24:24 | MatchStats finalizado com 28 participantes e duas equipes. O export 79 entrou no SQLite cerca de 1 s depois. |
| 11:25:19 | O Hub confirmou o 0–3 para a captura em curso. O snapshot integral entrou na fila Lua, com espera `screen_loading`. |
| 11:25:22 | Nova captura armada, 73 linhas de acumulados oficiais publicadas para a captura anterior e launcher do Atlas solicitado. O export 79 ficou `hub_fixture_verified` no corte 139. |
| 11:26:42 | O job terminou em `failed`, três tentativas, claim liberado, cache vazio para a partida. |
| 11:29:19 → 11:29:33 | O log do Ollama v0.40.8 registrou inicialização na porta 11434, descoberta da GPU e resposta às primeiras sondagens locais. |
| 12:38:49 | Requisição registrada da ficha da partida no corte 139. A instância Atlas iniciada às 10:59:36 registrou parada às 12:55:50. O watcher estava ativo na instância verificada durante o diagnóstico. |

O cruzamento usa `auto_capture_monitor.csv`, `00_progress.log` e o resumo do MatchStats 79, recibo e acumulados do Hub, última pasta importada, log do Live Editor de 09/12, `/api/status`, fila/cache no SQLite e logs Atlas/Ollama. O [Ciclo 6](atlas-cycle6-benchmarks.md#ext-01--captura-nativa) preserva a primeira conferência. O SQLite ativo foi identificado pelo status do Atlas em `127.0.0.1:8765`. A cópia de AutoCapture na pasta `lua/scripts` inspecionada declara 1.1.11. A versão executada em campo vem do log do monitor.

## P0.1 · Comissão automática

**Causa provável das três tentativas.** O job esgotou a janela antes de o Ollama voltar a registrar disponibilidade. O último registro preservado do processo anterior foi às 01:11:49. O SQLite anterior gravava o contador e o instante final, e o worker descartava o motivo das respostas indisponíveis. Os logs preservados não fornecem o horário, a duração, o erro ou uma resposta do provedor por tentativa original. O modelo solicitado na configuração era `qwen3.5:9b`. O modelo efetivamente invocado nessas três tentativas permanece desconhecido.

**Limite comprovado em reprodução.** O modelo instalado tem digest `6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7`. No probe local, a primeira solicitação levou 14,068 s, dos quais 13,910 s de carga. A segunda levou 0,117 s. O modelo ocupou 6,17 GB de VRAM na Radeon RX 7800 XT, com 32.768 tokens de contexto reportados pelo processo. O timeout padrão Atlas é 240 s, com limites de 20 e 300 s para o valor configurado. O prompt anterior da partida levou 29,553 s no Ollama aquecido. O servidor cortou a entrada de 75.395 para 16.386 tokens. O pipeline retornou uma afirmação aceita e seis rejeitadas. Esse limite foi observado na reprodução.

O worker usa uma janela maior apenas para indisponibilidade do provedor. Os intervalos de 15, 60, 120 e 300 s cobrem a janela observada sem aumentar o prazo de inferência. Modelo ausente e configuração recusada encerram a tentativa. Timeout de inferência, resposta inválida e rejeição total de afirmações usam as retentativas de geração. O prompt coletivo local preserva placar, contexto, MatchStats agregado e comparações. Validação, cache e interface usam o catálogo original e o mesmo hash de evidências. Logs registram o motivo das falhas, a espera e o tempo por tentativa. A publicação continua revalidando identidade e revisão na mesma etapa transacional que libera o claim.

**Recuperação em bancada.** Uma cópia temporária de 24.418.607.104 bytes levou 315,516 s. O acionamento seletivo usou `activate_automatic_match_reports(..., local_model="qwen3.5:9b", fixture_id=468194)` e o worker real. Preservou o job original e registrou as três falhas preexistentes no reenfileiramento. O worker recebeu `ready` com uma única entrada de cache em 42,875 s. Ollama respondeu em 40,582 s, com 8.637 tokens de entrada e 1.102 de saída. O relatório tinha MatchStats completo, seis afirmações aceitas, quatro descartadas e revisão indicada. Uma nova passagem do worker não teve trabalho. A revisão publicada foi `139:19988640285319f218b7326c9909f4694d40a30d671cf040d1fba29194968891:qwen3.5:9b`. O banco operacional conservou o mesmo tamanho e horário de modificação durante o ensaio, e a cópia temporária foi removida.

**Recuperação operacional autorizada.** Às 14h04, o PID 24996 encerrou normalmente. O PID 23152 reabriu o ARGILA com o watcher ativo e o mesmo banco. O log registrou o reenfileiramento exclusivo do job original, preservando a contagem anterior de três falhas. O job voltou a `ready` às 14:04:48 após 35,469 s, com MatchStats completo, a mesma revisão e uma única linha de cache. O Ollama local devolveu sete afirmações aceitas e sete descartadas. A ficha sinalizou revisão. O job anterior da fila permaneceu `ready`. Em 10/12, a geração automática foi verificada em um ciclo nativo novo pelo fluxo Hub e MatchStats.

O procedimento seletivo usa o Ollama disponível e a instância anterior encerrada pelo fluxo normal:

```powershell
py -3 run.py --workspace ws_f5151a33099c --desktop --enable-auto-match-analysis qwen3.5:9b --enqueue-auto-match 468194
```

Conferir `/api/careers/1/commission/automatic-matches/468194?snapshot_id=139` e o log do job. O procedimento é de incidente. A geração de partidas novas segue o watcher e a fila ativa.

## P0.2 · Snapshot completo

**Interrupção localizada na espera no Lua.** O último estado registrado foi `snapshot_queued_after_hub` com `wait_reason=screen_loading`. O rearmamento e os acumulados ocorreram três segundos depois. A assinatura da partida e o capture ID já estavam guardados na fila nessa versão. Não houve registro posterior de espera, cancelamento, execução ou falha para a captura, nem pacote parcial, pacote pronto, manifesto ou nova importação que a carregasse. O cenário comprovável é trabalho agendado sem tentativa registrada. É provável que a fila tenha ficado sem um evento elegível depois do Hub. A sequência exata de callbacks depois do Hub é desconhecida.

O AutoCapture 1.1.15 usa o ID do recibo confirmado diretamente no snapshot, inclusive se a captura anterior também ficou sem snapshot completo. A fila atravessa o menu pré-jogo sem exportar nele. Voltar ao Hub abre uma nova janela de estabilização e a extração ainda espera uma tela carregada. Início efetivo de partida e troca de carreira invalidam o contexto anterior. Identidade, assinatura de fixture e intervalo após preparação do save continuam sendo conferidos. Cada trabalho tem limite próprio de três tentativas automáticas, com pelo menos 60 s entre falhas. O log registra captura, guarda, idade e número de tentativas. O manifesto pronto dispara uma solicitação própria ao launcher existente.

**Estado operacional.** Em investigação quanto à ausência do evento nativo, com o ciclo de vida verificado em bancada. A v26.3.5 oferece eventos de inicialização e de carreira. Uma tela ociosa continua sem disparo autônomo comprovado. A retomada excepcional pelo próprio script exige Hub estável e a fila ainda presente na sessão. Um snapshot de outro momento sem prova da captura conserva a lacuna histórica do corte 139. A candidata foi disponibilizada em `lua/scripts/FC26_AutoCapture_v1.1.15.lua` ao lado da cópia anterior. A execução no Hub é confirmada por `monitor_started`. [API de eventos do Live Editor](https://github.com/xAranaktu/FC-26-Live-Editor/wiki/LUA-API-v2-Events)

## Aceite conjunto

Antes da próxima partida autorizada, conferir `monitor_started` da 1.1.15 e MatchStats 1.1.3, o processo Atlas e seu watcher, o modelo `qwen3.5:9b`, os estados da fila e o corte inicial. Depois, correlacionar MatchStats, recibo, acumulados, manifesto com o mesmo ID, importação, promoção, ficha atualizada, revisão validada, rearme e o retorno dos workers à espera. Medir os horários do Lua, do SQLite e da interface. Conferir que a instância Atlas foi reutilizada. A candidata ainda aguarda o primeiro ciclo nativo completo.

O preflight de 09/12 confirmou `monitor_started` da 1.1.15 com MatchStats 1.1.3 às 14:09:35. O watcher da instância 23152 importou o corte inicial 140 às 14:09:34. O manifesto inicial saiu com capture ID vazio. A captura armada para o teste foi `pmc_20261209_140933_4a12d727`. A fila estava sem trabalhos em execução ou em espera. A recuperação da partida 468194 apareceu como `ready` também na consulta pelo corte 140, com a revisão publicada no 139.

**Sessão da noite de 09/12.** Às 20:28:08, o Atlas 7808 importou o snapshot inicial 141 e o AutoCapture 1.1.15 armou `pmc_20261209_202806_d137e7ca`. O MatchStats registrou duas amostras das equipes às 20:30:28 e 20:32:28. O último registro no pacote parcial é de 20:43:16. O operador informou tela azul. No boot seguinte, o Windows registrou o evento Kernel-Power 41 às 23:03:56, com bugcheck `0x154`. A causa da tela azul e o instante em que a partida foi interrompida ficaram indeterminados. A conferência após a reinicialização encontrou só o pacote parcial, sem export final, recibo Hub, acumulados, snapshot pareado ou job para a captura. O Atlas foi restabelecido no PID 26608, com watcher ativo, corte 141 e fila anterior preservada. O fixture 468194 continuou `ready` na revisão do corte 139. O ensaio da noite ficou inconclusivo para os dois P0s.

**Partida de 10/12.** O watcher importou o corte inicial 144 às 08:28:12. O monitor da versão 1.1.15 armou `pmc_20261210_082811_8cbe4543` às 08:28:13. Plymouth venceu Stoke por 2–0, fixture `489844`. O pacote MatchStats com 28 participantes e duas equipes fechou às 08:46:18 e entrou como export 80 às 08:46:21. O Hub confirmou o resultado às 08:47:14. Às 08:47:17, havia rearme e 76 acumulados oficiais. O vínculo `hub_fixture_verified` ficou no corte 144.

O Atlas iniciou o job `76747ae2aee6433a1b4ded709b0047e1` às 08:47:15,980 e publicou às 08:47:57,995, após 42,016 s. A API confirmou `ready`, MatchStats completo, Ollama local `qwen3.5:9b`, seis afirmações aceitas e quatro rejeitadas, com revisão indicada. Havia uma linha de cache para o fixture e nenhum trabalho pendente. O Atlas manteve o PID 18208. A revisão foi `144:3d12e2d26665ff7ee74277b5a74ab48fce6cbb193d1e31be3b0e1e30750de096:qwen3.5:9b`.

Para o snapshot completo, a fila iniciou em `screen_loading` às 08:47:14. O evento 37 abriu o menu pré-jogo às 08:48:03 e mudou a espera para `prematch_menu`, com o mesmo capture ID e zero tentativas. O evento 42, às 08:49:15, cancelou o trabalho com `reason=next_match`, 121 s após a fila ser criada. O corte 144 permaneceu como o mais recente e a consulta por capture ID retornou zero snapshots pareados. O export 80, o recibo, os acumulados e o relatório permaneceram disponíveis. A sessão confirma o fluxo nativo da Comissão e reproduz a lacuna do snapshot integral até o início da partida seguinte.

**Correção candidata 1.1.16.** A sessão de Plymouth–Stoke passou 56 s entre o fechamento do MatchStats e a confirmação no Hub. Outra captura de 10/12 passou 51 s entre esses marcos. A candidata pode publicar já no retorno natural ao Hub nessa sequência, com uma tentativa após a confirmação do recibo, o rearme e os acumulados. A espera de cinco segundos usa a finalização anterior do MatchStats e a preparação de save mais recente. A confirmação do Hub e a reconferência após o rearme verificam a mesma identidade e assinatura. As condições incompletas conservam o caminho anterior de tela estável.

A bancada executou o controlador Lua sem evento de tela. O watcher consumiu um pacote sintético completo e promoveu o mesmo export de `hub_fixture_verified` para `pipeline_capture_verified` no corte importado, com o capture ID e o gatilho conferidos. O jogo deve confirmar que a tentativa no callback pós-Hub é estável e publica `auto_verified_post_match_hub` antes da próxima transição. A candidata está no checkout para carregar antes da próxima partida. [Contrato operacional da candidata](exporter-operations.md#ciclo-7--candidata-autocapture-1116)

Validação da candidata em 10/12. A sintaxe Lua e os 26 testes de controlador e segurança passaram com Lua 5.4.6. Os 38 testes dirigidos de importação, vínculo, fila e launcher passaram no Windows. A suíte Windows registrou 890 casos, com 870 aprovados e 20 casos Lua executados separadamente no WSL.

**Primeira execução da 1.1.16 em 10/12.** O monitor confirmou a versão e o MatchStats 1.1.4 às 09:54:39. O corte 145 veio da inicialização. O processo do Atlas encerrou após o fechamento da janela às 09:54:45 e ficou retendo o lock do launcher. Com o encerramento confirmado e sem WAL pendente, o processo residual foi liberado e o watcher voltou às 09:58 no PID 5108. A captura `pmc_20261210_095437_dcfdfac2` registrou amostras das duas equipes às 10:00:59 e 10:04:28. O FC26 encerrou antes do pacote final e um novo processo abriu às 10:13:46. A captura ficou em `.partial`, sem recibo, tentativa de snapshot ou job. O ensaio parou antes do novo caminho pós-Hub e ficou inconclusivo para o P0.2.

**Partida com a 1.1.16 no Hub em 10/12.** O watcher do PID 5108 importou o corte inicial 146 às 10:33:07. A captura `pmc_20261210_103305_211a3038` foi armada às 10:33:08. Plymouth venceu Charlton por 7–1, fixture `468244`. O MatchStats fechou às 10:57:33 com 30 participantes e duas equipes e entrou como export 83 às 10:57:35. O Hub confirmou o resultado às 10:59:20. O rearme e os 80 acumulados oficiais saíram às 10:59:23. O export ficou `hub_fixture_verified` no corte 146. O relatório automático foi publicado pelo Ollama local às 11:00:07,887, em 45,860 s, com uma única linha de cache e o mesmo PID do Atlas.

A verificação do snapshot no evento 26 registrou `settling` às 10:59:23, com zero tentativas. O pacote MatchStats já estava finalizado havia 110 s. Pela regra da 1.1.16, a guarda é compatível com uma preparação de save recente. O log atual não registra o horário desse evento anterior à criação da fila. A decisão de exportar no próprio Hub foi consumida antes da guarda e a espera dependeu de um evento posterior de tela estável. Até 11:03:13, o monitor não registrou início de exportação, o watcher continuou saudável e o SQLite permaneceu no corte 146, sem snapshot pareado. O caso observou o retorno natural ao Hub com a candidata e reprovou o aceite do P0.2 sem troca adicional de tela.

**Retentativa na candidata 1.1.17.** O controlador passa a consumir a autorização pós-Hub no início da extração. Se houver um novo callback elegível, o prazo de cinco segundos e a identidade da captura são reavaliados. Um segundo preparo de save adiou a liberação no teste. Um callback de outro tipo depois do prazo gerou diagnóstico sem leitura da memória da partida. Duas regressões falharam ao restaurar em bancada o consumo antecipado da 1.1.16 e passaram com a candidata. A sintaxe e os 29 testes do AutoCapture passaram com Lua 5.4.6.

O caso de relógio avançado sem callback conservou o trabalho na fila. A execução Lua na instalação verificada ainda requer um evento do host. A publicação garantida quando o Hub fica ocioso continua aberta. [Operação da 1.1.17](exporter-operations.md#ciclo-7--candidata-autocapture-1117)

**Validação nativa da 1.1.17 em 10/12.** Plymouth venceu Wolverhampton fora por 5–1, fixture `468240`. O MatchStats `pmc_20261210_105920_4a65dbea` fechou com 28 participantes e duas equipes às 14:25:49 e entrou como export 84 às 14:25:50. O Hub confirmou o resultado às 14:47:51. O rearme e os 80 acumulados oficiais saíram às 14:47:54, com vínculo inicial `hub_fixture_verified` no corte 147.

| Horário local | Evidência no monitor |
|---|---|
| 14:47:54 | O evento 26 do Hub encontrou `settling` com zero tentativas e prazo às 14:47:56. |
| 14:47:57 | O evento 67 chegou após o prazo e foi descartado como `unsafe_export_event`, com zero tentativas. |
| 14:48:04 → 14:48:08 | Uma nova preparação de save no evento 28 estendeu o prazo até 14:48:09. O callback 26 seguinte ainda encontrou `settling`. |
| 14:48:17 | Outro callback 26 no Hub liberou a primeira extração, com `previous_wait=settling` e `auto_verified_post_match_hub`, sem evento de nova tela entre os callbacks. |
| 14:48:27 → 14:48:30 | O pacote `snapshot_20261210_144817_3f32c488` saiu com manifesto `complete`. O watcher importou o corte 148 e promoveu o export 84 para `pipeline_capture_verified`. O CSV de metadados e o SQLite confirmaram o mesmo ID da captura. |

A partida confirma a retentativa após `settling`, a proteção de save e a importação pareada no próprio Hub. A garantia de publicação em sessões que deixam de emitir callbacks elegíveis segue aberta.

O job automático da Comissão abriu pelo vínculo do Hub no corte 147. A importação atualizou o corte de detalhe para 148 e reenfileirou o mesmo job. Às 14:49:42, o cache registrou o relatório do Ollama no corte 148. A API retornou `ready` e `complete=true`, com revisão indicada.

### Timer com o Hub ocioso

A inspeção da instalação v26.3.5 e da API pública encontrou eventos de inicialização e de carreira. A interface HTTP retorna a resposta na mesma chamada Lua. O changelog da v26.3.6 registra um atalho de teclado para executar um script, acionado pelo usuário. A retomada automática com o Hub parado ainda depende de um agendador do Live Editor que entregue o callback em um contexto autorizado a ler a carreira. [Eventos Lua](https://github.com/xAranaktu/FC-26-Live-Editor/wiki/LUA-API-v2-Events) · [API HTTP](https://github.com/xAranaktu/FC-26-Live-Editor/wiki/LUA-API-v2-HTTP-Requests) · [Changelog da v26.3.6](https://github.com/xAranaktu/FC-26-Live-Editor/commit/c3bf990)

O primeiro ensaio de um agendador suportado deve registrar apenas o horário do callback com o Hub ocioso e sem intervenção. Se o host confirmar que o callback executa no contexto correto, o controlador pode reavaliar a pendência, o prazo de cinco segundos desde o último preparo de save, a identidade da carreira e a assinatura do fixture. O aceite deve cobrir um novo preparo de save adiando a tentativa, o cancelamento ao carregar outra carreira ou iniciar a próxima partida e a importação com o mesmo capture ID. O disparo não bloqueante e a duração da extração são medições distintas.

Na árvore do commit `f94857f`, a sintaxe do exportador e os 29 testes do AutoCapture passaram com Lua 5.4.6, incluindo a espera em repouso e a extensão do prazo por novo preparo de save. A inspeção não produziu um callback autônomo no jogo.

As [regressões da Comissão](../tests/test_automatic_match_reports.py) exercitam retomada após indisponibilidade além da janela antiga, término imediato para modelo ausente, timeout, JSON inválido, validação, retomada de claim, publicação antes do snapshot e revisão alterada durante geração. O [controlador Lua](../tests/test_autocapture_queue.py) cobre rearme, tela ausente, ordens de eventos, pré-jogo, identidade divergente, duplicatas, capturas consecutivas e limite de tentativas. As [regressões de vínculo](../tests/test_match_stats_pipeline_linkage.py) exercitam promoção e conflito de captura. A [operação do exportador](exporter-operations.md) e o [backlog](backlog-consolidado.md) mantêm os estados de adoção.

- Suíte Windows com `py -3 -B -m unittest discover -s tests -q` registrou 888 casos, 873 executados e 15 pulados por falta de Lua no Windows, sem falhas. Após acrescentar a regressão da promoção durante a inferência, a rodada dirigida final aprovou 50 testes, incluindo essa regressão e reutilização da instância.
- Lua 5.4.6 aprovou a sintaxe da candidata e os 15 testes do controlador com `ATLAS_LUA` em compilação temporária. A bancada usou os eventos simulados descritos nos testes.
- Frontend aprovou 177 testes com `node --preserve-symlinks --preserve-symlinks-main --test frontend/tests/selection.test.cjs`.
