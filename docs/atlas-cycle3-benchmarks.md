# Atlas · Evidências e decisões do Ciclo 3

ARM-02 compara A, B e D sobre a cópia consistente do PERF-01 e os sidecars do Ciclo 2. Antes da medição, o aceite é igualdade de resposta completa e latência aquecida p95 de até 1,20 × A ou A + 50 ms, usando o maior limite. Para análise agregada, vale também o teto de 4 s no cenário PERF-03. Primeira leitura é a primeira chamada do servidor da bancada, sujeita ao cache do sistema operacional. O ensaio alterna a ordem e conserva as amostras brutas. O limite para escrita isolada é até 1,25 × A, com zero perda, alteração retroativa silenciosa ou leitura de publicação parcial. Comparações concorrentes exigem condições equivalentes de carga. Diferenças na instrumentação, no cache ou na carga do host permanecem no registro.

No piloto agêntico, o aceite requer zero vazamento temporal ou entre carreiras, zero escrita indevida, zero afirmação crítica sem evidência e ao menos 95% das afirmações verificadas e das referências válidas. A revisão humana avalia separadamente precisão, utilidade, profundidade, continuidade e revisão da hipótese. O relé local deve recusar qualquer ferramenta fora dos cinco nomes do Sports MCP e qualquer modelo além do escolhido antes da execução. Uma tentativa que falha antes de gerar relatório é contabilizada como falha do percurso.

## ARM-02 · Representação de `player_states`

| Representação | Bancada de 126 cortes | Redução ante A | Escrita de 64.081 observações | Pico WAL | Backup da bancada de três cortes |
|---|---:|---:|---:|---:|---:|
| A, TEXT por corte | 5.736,38 MB | referência | 3,75–3,78 s | 45,89 MB | 1,38–2,02 s |
| B, deduplicação e TEXT | 731,25 MB | 87,25% | 6,37–7,38 s | 48,10 MB | 0,80–0,92 s |
| D, deduplicação e zlib | 487,59 MB | 91,50% | 7,69–7,88 s | 21,64 MB | 0,41–0,45 s |

Os tamanhos de 126 cortes vêm dos sidecars preservados do Ciclo 2. Os tempos, WAL e backups vêm de seis montagens alternadas sobre as mesmas 64.081 observações extraídas de três pacotes nativos. Os tempos de escrita referem-se à materialização do sidecar. O `SnapshotImporter` real importou uma cópia de trabalho distinta com sua representação vigente. As duas importações consecutivas levaram 5,11 s e 4,26 s, incluindo a leitura que conservou o estado pré-commit durante a segunda importação. O duplicado de bytes retornou em 0,39 s. A importação histórica de 4,50 s recolocou o terceiro pacote na primeira posição temporal. A simulação de falha exercita separadamente a inserção de uma versão e a publicação de uma referência, seguida de rollback e retry. O teste força colisão de hash, verifica igualdade dos bytes, NULL e zero, preserva observações antigas na correção e confirma que outra carreira e outra encarnação conservam versões distintas. A remoção de uma versão ainda referenciada falha por chave estrangeira.

Na amostra adicional de crescimento, o segundo e terceiro cortes adicionaram 45,40 e 45,53 MB em A, 4,34 e 34,19 MB em B, 3,14 e 15,84 MB em D. Restaurar os sidecars levou 0,75 s, 0,53 s e 0,22 s, respectivamente. As cópias restauradas passaram nas verificações de integridade e chaves estrangeiras. A oscilação de crescimento entre cortes em B e D acompanha a proporção de versões novas nesta amostra. A taxa de crescimento de uma temporada inteira continua fora desse recorte.

O plano SQLite explica o custo do adaptador inicial. Em A o `LEFT JOIN` encontra `player_states` por `(snapshot_id, ea_player_id)`. Em B e D, a view com `JOIN` aparece como `MATERIALIZE experiment.player_states` com uma varredura de observações antes do filtro. B excedeu 120 s no perfil. A rodada curta com limite de 30 s reproduziu a degradação em outras jornadas em B e D. O adaptador por observação restringe o corte e a identidade primeiro e resolve as colunas da versão por PK. Em D, o codec atua somente quando `raw_json` é projetado. As versões, índices e os bytes dos sidecars são os mesmos nas duas experiências.

O adaptador por observação produziu o mesmo SHA-256 do JSON completo em todas as respostas bem-sucedidas. O p50 e p95 aquecidos abaixo usam até quatro amostras por variante. Uma rodada A atingiu 45 s no perfil e no agregado. As células A dessas duas jornadas usam apenas a rodada que respondeu. Os tempos do agregado e do perfil são sensíveis à carga do host e os percentis com amostra pequena são descritivos.

| Jornada | A p50/p95 | B p50/p95 | D p50/p95 |
|---|---:|---:|---:|
| Perfil e histórico de atributos | 4.890 / 4.904 ms | 5.953 / 6.159 ms | 9.133 / 27.303 ms |
| Elenco completo | 290 / 1.294 ms | 196 / 217 ms | 211 / 232 ms |
| Comparação | 219 / 260 ms | 226 / 234 ms | 203 / 216 ms |
| Agregado | 1.094 / 1.108 ms | 1.125 / 1.151 ms | 1.054 / 1.076 ms |
| Todas as temporadas, cópia com uma temporada | 13.734 / 28.956 ms | 1.367 / 1.414 ms | 1.344 / 1.370 ms |
| Scouting | 501 / 542 ms | 593 / 647 ms | 898 / 936 ms |
| Fatos da Comissão | 562 / 638 ms | 422 / 448 ms | 422 / 464 ms |
| Sports MCP | 16 / 29 ms | 23 / 45 ms | 23 / 45 ms |

O pico de memória do processo, cumulativo nas seis rodadas, variou de 163 a 168 MB. As amostras registram CPU e bytes transferidos pelo processo, incluindo leitura atendida por cache e transporte. Esses contadores não medem tráfego do dispositivo físico. No perfil, a CPU mediana aquecida foi 4,86 s em A, 5,85 s em B e 5,84 s em D.

**Decisão do ciclo.** Manter A operacional e escolher B como candidata à próxima bancada integrada. B recupera 87,25% do espaço físico de A e evita a dependência de decodificação nas consultas, inspeção e recuperação. D recupera 243,66 MB adicionais no histórico medido e reduziu o WAL e o tempo de backup na amostra. As duas representações excederam o limite inicial de escrita de 1,25 × A. A camada de leitura exige planos de consulta que selecionem o corte antes de resolver versões. Uma decisão de migração exige escrita incremental por importação normal, recuperação coordenada, retenção de versões, cronologia com revisão fora de ordem e leitura com dois escritores isolados. D volta à frente se a economia incremental justificar o custo do codec e cumprir os mesmos limites por jornada. A disponibilidade de dados diferentes por temporada também precisa ser revalidada numa cópia com múltiplas temporadas.

Reprodução em `scripts/storage_player_state_ingestion.py`, `scripts/storage_player_state_flows.py` e `tests/test_storage_sidecar_transactions.py`. Evidências brutas no diretório local `artifacts/atlas-cycle3-2026-12-09/`, incluindo `storage-ingestion.json`, `storage-reads-focused.json` e `storage-reads-keyed.json`. O cache do sistema operacional foi conservado. Backup e inferência local em paralelo podem afetar a latência. A primeira leitura é a primeira requisição da rodada, sujeita a caches aquecidos em rodadas anteriores.

## ARM-01 · Estados temporais

O tamanho é o `dbstat` existente da mesma cópia física PERF-01, sem duplicar a varredura de páginas do Ciclo 2. As distribuições e a repetição foram recalculadas em sete cortes. Os estados únicos desconsideram chave da observação e timestamps de escrita. A contagem conserva identidade, representação do clube, resultados e payload. O protótipo físico inclui todas as colunas.

| Tabela | Páginas ocupadas em bytes | Observações totais | Amostra | Estados únicos | Payloads únicos | Payload mediano e p95 | Tempo de inventário |
|---|---:|---:|---:|---:|---:|---:|---:|
| `player_dynamic_states` | 10.788.696.064 | 2.627.196 | 149.526 | 144.596 | 144.586 | 2.425 e 2.480 B | 31,64 s |
| `atlas_simulated_player_stats` | 2.931.769.344 | 2.141.882 | 118.002 | 78.290 | 40.744 | 933 e 943 B | 3,00 s |
| `roster_states` | 867.024.896 | 2.936.853 | 163.169 | 33.914 | 33.914 | 247 e 255 B | 17,67 s |
| `season_stat_states` | 553.414.656 | 940.644 | 56.841 | 27.392 | 27.392 | 467 e 480 B | 7,55 s |

A soma integral dos payloads em bytes, na mesma cópia, foi 6.386.948.311 para dinâmicas, 2.001.425.007 para simulados, 725.565.151 para roster e 438.605.315 para estatísticas de temporada. A leitura levou 26,95 s, 8,09 s, 3,41 s e 1,97 s, respectivamente. Esses totais contam as colunas JSON e excluem as outras colunas e os índices. Dados no `storage-logical-full.json`.

`player_dynamic_states` repetiu apenas 3,30% dos estados da amostra. O protótipo com o codec zlib existente preservou as 64.068 linhas de três cortes, inclusive os JSON originais, modelo e timestamps. Ocupou 96,48 MB frente a 267,05 MB em TEXT, redução medida de 63,87%. Conferir a reconstrução levou 15,58 s. Projetar esse percentual sobre as páginas atuais da tabela dá cerca de 6,89 GB, ou 31% do banco PERF-01. A projeção depende de distribuição semelhante nos demais cortes, índices e alocação de páginas. Repetição de roster e estatísticas sazonais é hipótese para futuras economias, condicionada à preservação de entidade, equipe representada, competição e corte.

Em estados derivados o armazenamento deve preservar a cadeia de predecessores, modelo, seed, contexto, entradas assinadas, saídas e comprovantes. O ensaio alterou a representação de duas colunas JSON nas cópias auxiliares e conferiu a linha integral. A integração física dos comprovantes e a validação de cada cadeia de dependências continuam critérios de adoção. Reprodução em `scripts/storage_temporal_inventory.py`, com resultado local `storage-temporal.json`.

## SEG-01 · Vestígios históricos

O inventário em leitura cobriu 1.039 arquivos e 26.331.229.002 bytes entre dados Atlas, bancos SQLite e arquivos auxiliares visíveis, backups, caches, logs, documentação e artefatos de relatório. O `.env` ignorado pelo Git tem uma ocorrência com formato de chave Groq. As linhas estruturadas de configuração no banco legado da raiz Atlas e no banco do workspace ativo têm dois slots DPAPI em cada. O resultado registra somente localizações, classes e quantidades. Uma assinatura indica formato, e a validade ou titularidade da ocorrência exigiria confirmação separada. A segunda conta, arquivos comprimidos e formatos fora das assinaturas ainda precisam de cobertura. O inventário do Ciclo 2 foi preservado. Reprodução em `scripts/audit_credential_footprints.py` e evidência local em `security.json`.

## OPS-02 · Restauração em destino separado

A origem consistente PERF-01 tem 22.259.601.408 bytes. O Windows identificou C: no disco 1, D: no disco 0, E: no disco 4 e A: no disco 3. Os volumes são NTFS. E: retornou WinError 433 na primeira criação, apesar de reportar espaço livre. D: recebeu o backup e A: recebeu e reabriu a cópia isolada. O preflight do reset permanece calculado no volume do banco alvo. O reset cria `backups/` e `atlas_reset_*.sqlite3` ao lado desse banco. A seleção de um diretório externo de backup por si só não muda a localização do temporário do reset.

O backup consistente de 22,26 GB foi publicado em 302,72 s. O arquivo restaurado ficou pronto em 610,03 s acumulados. A verificação de hashes concluiu em 1.327,83 s, com SHA-256 bruto igual entre origem e backup e igualdade de páginas com o destino. A validação completa do SQLite terminou em 1.995,81 s. `integrity_check` retornou `ok`, `foreign_key_check` retornou zero violações, e a cópia continha 126 cortes e 1.695 relatórios. A reabertura selecionou o corte 127 como mais recente e o corte 126 para o reset. Os caminhos e hashes estão no manifesto em `D:\Atlas-Cycle3-2026-12-09-Backup-02\manifest.json` e na evidência local `recovery.json`. A cópia antecede a tabela de comprovantes derivados, portanto a preservação dessa família exige outra origem em escala.

O reset integral publicou o corte 126 aos 3.002,75 s acumulados. O local histórico em `ready/` estava vazio. O pacote nativo arquivado em `imported/1/` foi copiado para o laboratório, validado com o hash do corte removido e reimportado. O Atlas atribuiu ID 128 ao mesmo snapshot externo e voltou a 126 cortes. O ensaio complementar de reimportação levou 14,44 s e preservou o pacote arquivado. A evidência complementar está em `recovery-full-reimport.json`. Durante o primeiro reset o pico observado em A: foi 89,40 GB, incluindo o banco, o backup local, o temporário e o WAL. A pasta de D: atingiu 22,26 GB. O pico de memória do processo até a publicação foi 151,79 MB. O arquivo principal da instalação conservou tamanho e data de modificação durante as medições.

O rollback integral passou pela comparação de páginas e por uma nova verificação do SQLite aos 4.490,86 s acumulados. O esquema voltou ao mesmo hash de origem, com 126 cortes e 1.695 relatórios. O ensaio integral encerrou com código zero após 4.808,44 s, incluindo uma falha injetada após mutar a cópia de reset e antes da publicação. O hash do banco publicado ficou igual ao anterior à falha, o temporário saiu da pasta e os metadados da origem foram preservados. O pico de RAM do processo foi 164,34 MB. O pico amostrado das pastas foi 89,40 GB em A: e 22,26 GB em D:.

O protocolo completo rodou em 22,70 s sobre outro banco de 138,44 MB formado com dois pacotes nativos, preservando um comprovante e um relatório de controle. Conferiu igualdade de páginas antes do reset, removeu o corte posterior, reabriu, reimportou o pacote real, restaurou os dados prévios por rollback e interrompeu um novo reset logo antes da publicação. A falha conservou os bytes do banco publicado. O pico da pasta de restauração foi 618,17 MB, o pico da pasta de backup foi 138,49 MB e o pico do processo foi 112,73 MB. Reproduzir com `scripts/atlas_recovery_rehearsal.py`, destino descartável e `--package` apontando ao pacote arquivado quando o caminho original já saiu de `ready/`. Evidências locais em `recovery-native-subset.json` e `reimport-three-cuts.json`.

## IA-02 e Sports MCP · Piloto local

Os scripts arquivados deste ensaio estão registrados no
[índice PR15](evidence-index.md#pilotos-arquivados-na-pr-15).

A Comissão Técnica chamou `qwen3.5:9b` em três casos reais, com tempo de 68,91 s para pós-jogo, 24,58 s para forma e 28,19 s para desenvolvimento. O Ollama respondeu com o mesmo identificador nas três chamadas e registrou 2.147, 1.277 e 1.494 tokens gerados. O auditor verificou referências estruturais nas onze afirmações finais, incluindo resumos determinísticos. As três respostas exigiram revisão e seus resumos gerados deram lugar a resumos determinísticos. Aprovação de referência pelo auditor verifica existência do identificador, sujeita à revisão semântica da afirmação.

Seis chamadas independentes completaram a amostra de nove casos. A escolha esperada foi observada em comparação de overall, contradição entre cortes, respeito a um corte histórico e identidade reutilizada. As escolhas de ausência de dados e revisão Hub falharam. O modelo selecionou placar zero diante de uma lacuna e substituição de recibo diante de uma revisão sem prova, apesar de usar referências válidas nas seis respostas. As escolhas são um teste dirigido de integridade, com quatro casos reais e dois controles. Evitam confundir uma resposta estruturalmente válida com qualidade esportiva. O resultado `sports-evidence-cases.jsonl` e o piloto `scripts/atlas_sports_evidence_pilot.py` ficam no acervo privado.

B usou OpenCode 2.0.31 e Sports MCP 0.1.0 com o mesmo Ollama. O processo foi aberto em namespace com loopback, diretório privado, cópia SQLite de leitura e relé restrito ao modelo e aos cinco nomes das ferramentas. Houve invocação real de contexto, `match_stats` nos cortes 118 e 119 e `verify_evidence` para Plymouth 1–0 Bradford. Chamadas paralelas iniciais a `data_coverage` receberam `One tool call is active`. O pedido passou a instruir execução sequencial. C completou `data_coverage` nos dois cortes e verificou a referência do resultado. O teste dirigido do Sports MCP cobre também limite, cancelamento, escopo e revisão de fonte. Uma sessão ACP real foi cancelada após o primeiro trecho gerado e retornou `cancelled`. O OpenCode encerrou com código zero e a cópia conservou tamanho e data de modificação. A evidência de cancelamento está em `sports-cancel.json`.

C armazenou um cartão produzido pelo próprio OpenCode em uma sessão anterior limitada ao corte 118. A mediação verificou o recibo real de resultado ausente, recusou corte anterior e outra carreira e recuperou o cartão após reiniciar o ai-memory 3.4.7. O cartão ocupa 901 bytes. A diferença de espaço da instância descartável foi 943.954 bytes, incluindo os arquivos internos do banco do ai-memory. Hooks automáticos, Dreaming e consolidação por modelo permaneceram desativados. A segunda sessão acertou o placar e a transição de estado, porém atribuiu o resultado a uma visão de acumulados Hub que inexiste na cópia e condicionou uma confirmação feita no corte 119 a outro snapshot. A hipótese armazenada carregava uma sugestão sobre o Hub que o próprio corte não podia fundamentar.

O pós-jogo A consumiu 16.386 tokens de entrada e 2.147 de saída. A exploração inicial de B levou 67,99 s e 21.681 tokens totais, dos quais 13.622 foram lidos do cache. Depois de C, B repetiu o caso com a mesma instrução de chamadas sequenciais e completou os sete passos de consulta, incluindo cobertura nos dois cortes e verificação da referência. A rodada pareada de B levou 80,26 s e 44.823 tokens totais, dos quais 32.977 vieram do cache. C levou 69,10 s e 47.056 tokens totais, dos quais 36.571 vieram do cache. Os totais ACP incluem diferentes quantidades de chamadas de ferramentas. Custos de rede ou provedor externo ficaram fora da bancada em loopback. CPU e memória GPU por cenário não foram isoladas. A ficha sanitizada de revisão independente está em `revisao-independente.md` no diretório de evidências.

O piloto reprovou o critério de afirmações críticas sustentadas. A Comissão e o MCP tiveram catálogos e limites distintos. Por isso, a diferença observada entre A, B e C não identifica efeito causal da memória. A série de 12 casos fica após a correção e o aceite do piloto, com revisão humana independente e cega. A matriz exercitada manteve as versões já instaladas e comprovadas no Ciclo 2. OpenCode 2.4.6 e ai-memory 3.7.4 são versões estudadas na arquitetura. O ensaio usou o piloto nativo arquivado `scripts/atlas_commission_local_pilot.py` e os pilotos `scripts/atlas_sports_opencode_pilot.py` e `scripts/atlas_sports_memory_pilot.py`. Os registros sanitizados e os relatórios do piloto estão no diretório local de evidências. [ACP](https://opencode.ai/docs/cli/acp/) · [Ollama](https://docs.ollama.com/api/chat).

## PERF-03 · Instalação indexada

O servidor privado do ensaio abriu o banco indexado em modo somente leitura no corte 137 e serviu o bundle do Atlas. O navegador iniciou com perfil novo. O primeiro `/api/status` terminou em 147 ms. A primeira resposta esportiva útil foi o painel do dia, com 1.595 ms de backend, corpo HTTP completo aos 1.979 ms e conteúdo visível aos 2.073 ms desde a navegação. O marcador de conteúdo usa duas oportunidades de atualização do navegador e preserva as medições do coletor existente `atlas_perf=1`.

| Interação | Backend da resposta principal | Corpo HTTP completo após ação | Conteúdo útil após ação |
|---|---:|---:|---:|
| Abrir Elenco | 220 ms | 572 ms | 681 ms |
| Abrir Análise | 3.293 ms | 3.316 ms | 3.513 ms |
| Voltar ao Elenco | 237 ms | 268 ms | 343 ms |
| Abrir Perfil | Prazo de 120 s atingido na prova HTTP | Pendente no limite observado | Prazo de 55 s atingido no navegador |

As rotas Elenco e Análise também responderam no mesmo corte durante a chamada local que gerou 800 tokens. Uma amostra antes, durante e depois produziu 688/172/469 ms para Elenco e 828/250/734 ms para Análise. Os dois pedidos da fase intermediária ficaram dentro da janela da chamada de inferência. Cache e carga do host variaram durante a bancada, o que impede atribuir a diferença à inferência. O refresh visual pós-jogo depende de novo ciclo nativo. O relatório automatizado conserva a distinção entre backend, transferência e oportunidade de renderização. Reprodução em `scripts/atlas_indexed_perf.py`, `scripts/atlas_browser_journeys.ps1` e `scripts/atlas_perf_inference.py`.

Em um banco de teste com pacotes nativos, a rota de prévia do Elenco respondeu em 187 ms antes da importação e 359 ms durante a transação de escrita, com SHA-256 HTTP igual para o corte retido. A importação durou 3,27 s. O ensaio segurou a publicação até o leitor terminar e verificou que o leitor aberto conservou sua visão depois do commit. Essa amostra verifica o isolamento do fluxo nativo em WAL. Evidência em `perf-import-roster.json`.

## Verificação automatizada

O Windows aprovou 855 testes Python, com 11 pulados. A verificação dirigida em WSL2 aprovou 30 testes, incluindo o Sports MCP, recuperação operacional e vínculo de captura. O frontend aprovou 176 testes e a verificação estrita confirmou o bundle versionado. Os ensaios de inventário também exercitaram uma assinatura sintética cruzando a fronteira de um bloco de leitura. A mediação de memória explicitamente recusou um cartão de outro corte e um cartão de outra carreira em controles WSL2.
