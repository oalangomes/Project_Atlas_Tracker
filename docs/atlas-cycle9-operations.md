# Atlas · Ciclo 9 · Preparação para adoção

> Registro de bancada e decisões preparatórias. Para a operação após a
> virada, consulte o [guia vigente](atlas-storage-v2-qualification.md).
> Os caminhos privados citados identificam artefatos da época.

10/12/2026, horário de São Paulo. Branch `feat/atlas-audit-evolution`. Baseline
`8f2e4ba4761408a7d0b86d33a3ed715573ad66d7`. O Ciclo 8 foi consolidado nos commits
locais `881259b3ecbd87b4dfebbd5720ba741516da5d3b` e
`e7eeb5ecbbbaf217ed35b56627d9a98a5d3511cd`. O último é o HEAD atual.
[Evidências e gates do Ciclo 8](atlas-cycle8-operations.md).

## Espaço, retenção e recuperação integral

O manifesto incremental (`artifacts/atlas-cycle9-2026-12-10/manifesto-retencao.json`)
reconcilia a lista original com a limpeza executada. Confirmamos a ausência dos
181 caminhos do registro e dos 27 candidatos anteriores. A limpeza mediu
**40.869.036.032 bytes liberados em C:** e 12.860.323.400 bytes alocados em
`artifacts/` ao final. O potencial remanescente dos 27 caminhos é zero.

A nova lista contém cinco arquivos temporários e 2.110.570.496 bytes
alocados em C:. Cada arquivo teve caminho, hash, alocação NTFS e abertura
exclusiva conferidos. Os dois bancos de Scouting vieram das origens retidas
do Ciclo 6. Os três arquivos de estágio da publicação foram produzidos durante
a troca validada. A lista de retenção inclui o registro, os bancos das gerações,
o arquivo de desfazer e os relatórios de ambas as bancadas.

O ARGILA permanece com 147 cortes, maior ID 148, 20 comprovantes de mundo e
20 de dinâmica. A leitura imutável conferiu o tamanho do checkpoint e a ausência
de WAL com dados antes e depois. O reset exige 80.609.710.489 bytes livres
após a cópia de 26.003.132.416 bytes, totalizando **106.612.842.905 bytes**
no destino antes da cópia. O backup da origem atual precisa de capacidade
independente em outro dispositivo.

| Volume | Disco Windows | Livre na retomada | Déficit para o destino isolado |
| --- | ---: | ---: | ---: |
| A: | 3 | 60,868 GB | 45,745 GB |
| C: | 1 | 50,726 GB | 55,886 GB |
| D: | 0 | 82,997 GB | 23,616 GB |
| F: | 2 | 65,477 GB | 41,136 GB |

E: está indisponível. D: contém o backup histórico independente. A: possui a
restauração histórica retida. O reset armazena o backup do alvo junto ao banco
e faz substituição e rollback nesse volume. A possibilidade de separar volumes
do arquivo de desfazer dos derivados pertence a um procedimento distinto,
com preflight próprio. A restauração integral segue bloqueada por capacidade.
[Reset](../atlas/career_reset.py) · [Recuperação de derivados](../atlas/derived_recovery_execution.py).

## ARM-05 · Autoridade entre processos

A bancada usa um registro SQLite local com WAL, `synchronous=FULL` e uma linha
por geração. `BEGIN IMMEDIATE` no registro arbitra a admissão de escritores e
a publicação. O escritor segura a vaga até encerrar suas conexões. O
publicador prepara e valida a candidata sob a mesma exclusão, reconfere a
revisão do SQLite de origem e publica a nova época em uma transação. Conexões
abertas fora da admissão ficam em somente leitura. As novas instâncias abrem
o caminho da época ativa. [Protocolo](../scripts/atlas_cycle9_authority.py).

| Componente | Evidência e condição de adoção |
| --- | --- |
| Importador, watcher, MatchStats e Hub | O importador da bancada usa o guard. O watcher reabriu a geração selecionada em novo processo. MatchStats e Hub executaram com recibos nativos retidos. |
| Geração, comprovantes e Comissão | Geração e recibos usam transações. A Comissão prepara e publica sob o guard, com inferência fora da vaga de escrita. Uma publicação iniciada na geração antiga foi recusada após a troca. |
| HTTP, cache e outros workers | Sete respostas HTTP comparadas após H → A. A integração operacional de HTTP, arranque e workers precisa reabrir referências pela época ativa. |
| Backup, reset e reparos | Os caminhos que abrem SQLite diretamente precisam passar pela admissão antes de escrever. O contrato de bancada é cooperativo. |
| Sports MCP | O leitor teria de reabrir a geração publicada em eventual integração. Pesquisa suspensa no ciclo. |

Os testes com subprocessos verificaram espera pela vaga, recusa de escritor
aposentado, preservação do leitor anterior e encerramento forçado antes
e depois do commit do registro. Encerrar um escritor antes do commit reverteu
a alteração e liberou a vaga. Uma candidata com a origem modificada foi recusada.
[Testes de processos](../tests/test_atlas_cycle9_authority.py).

O ensaio nativo A → H preservou quatro cortes, 85.551 estados de cada família
e oito comprovantes. Em H, dois pacotes nativos e o MatchStats verificaram
28 participantes, duas equipes, Hub, 80 linhas de acumulados e
`pipeline_capture_verified`. A Comissão usou o gravador real com inferência
de controle. No retorno H → A, o ensaio verificou 92 tabelas, seis cortes,
12 comprovantes e as respostas HTTP de Perfil, Elenco, Comparação, Análise geral,
Temporadas, Scouting e preparação de fatos da Comissão.
[Ensaio e reprodução](../scripts/atlas_cycle9_cutover.py).

A nova instância do watcher em A inseriu o sétimo corte entre os cortes 4
e 5 na ordem temporal. O importador invalidou as derivações dinâmicas posteriores.
A geração normal produziu novos estados dinâmicos, mas o cache de mundo ainda
correspondia à versão do modelo e conservou o componente `snapshot` desatualizado
após a mudança de `import_sequence`. O verificador recusou a dependência
dinâmica associada. [Resequenciamento](../atlas/importer.py) · [Fingerprint](../atlas/derived_inputs.py).

A recuperação seletiva existente reviu apenas os cortes 5 e 6, sob a admissão
de escrita da época 3. Reservou 4.835.258.368 bytes pelo preflight e guardou
o arquivo de desfazer antes de aplicar. A conferência final aprovou **14
comprovantes em sete cortes**, com 149.964 estados de cada família e MatchStats,
Hub e relatório de controle presentes. A convergência automática após
inserção histórica continua como condição de adoção.
Prévia e arquivo de desfazer (`artifacts/atlas-cycle9-2026-12-10/cutover/historical-derivation-preview.json`).

## PERF-03 · Scouting sob concorrência

Cinco pares por consulta alternaram A/H, com o mesmo corte, filtros, pacote de
importação e hardware. A escrita estática usou o importador real. O ensaio
dinâmico recalculou um grupo fixo de 1.024 jogadores com o gerador real.
As transações de medição reverteram ao final de cada passagem. Todos os hashes
das cinco consultas permaneceram iguais. O tempo inclui a serialização JSON.

| Consulta | Ocioso A/H p50 | Escrita estática A/H p50 | Geração dinâmica A/H p50 |
| --- | ---: | ---: | ---: |
| Padrão temporada 1 | 35/41 ms | 55/114 ms | — |
| Padrão temporada 2 | 33/44 ms | 49/109 ms | 40/49 ms |
| Ordem crescente | 25/30 ms | 38/80 ms | — |
| Texto | 708/870 ms | 800/2.349 ms | 1.284/1.666 ms |
| Filtros compostos | 550/806 ms | 632/2.234 ms | 935/1.214 ms |

Na busca textual com escrita estática no mesmo processo, a mediana do tempo acumulado
de chamadas e cursores SQL foi de 680 ms em A e 2.204 ms em H. Em H, a abertura
de 21.504 envelopes ocupou 663 ms dentro desse intervalo. O plano do híbrido
também resolve versões por chave. As variantes percorreram 21.471 candidatos,
com serialização abaixo de 1 ms. A CPU mediana da thread leitora foi de
719/1.438 ms, e a admissão do escritor levou poucos milissegundos. Os registros
explicitam quanto de cada leitura coincidiu com a fase estática.

Um controle alternado da busca textual trocou apenas o isolamento do escritor.
No mesmo processo, A/H levou 897/2.316 ms. Com escritor em outro processo,
levou **840/965 ms**, razão de 1,15× no p50. A API devolveu o mesmo conteúdo.
A redução mensurada aponta para contenção no interpretador compartilhado.
O custo residual do codec e da resolução de versões segue visível no perfil.
Esta amostra sustenta validar importador separado em uma futura operação.
O controle cobre uma consulta e cinco pares, com sobreposição variável.
O gate de 1,20× permanece excedido em outros cenários. Publicação em paralelo,
inferência real e renderização ainda carecem de medições comparáveis.
[Receita e instrumentação](../scripts/atlas_cycle9_scouting.py).

## Proposta de SLOs operacionais

Medir por classe de carga e corte, do pacote pronto ao corte consultável pelo
watcher, com relógio separado para o importador e da resposta HTTP ao quadro
útil. Registrar espera, CPU, memória privada, WAL e ocorrências de `SQLITE_BUSY`.
Adotar p95 por classe após pelo menos 100 observações independentes por variante,
com ordem alternada. Separar abertura inicial, repouso e concorrência.
Comparar razões antes do arredondamento.

| Jornada | Gate vigente | Limite absoluto e condição propostos |
| --- | --- | --- |
| Importação incremental, incluindo pós-virada | H ≤ 1,25× A por cenário | p95 do importador ≤ 6 s. A razão histórica 1,25098× no pós-virada continua acima da margem. |
| Primeiro corte e virada | H ≤ 1,25× A | p95 do importador ≤ 8 s. Orçamentos de diagnóstico de +1,2 s para estática e +1 s de espera do escritor. |
| Importação histórica | H ≤ 1,25× A no caso comparável | Estratificar pelo número de cortes afetados, medir conclusão dos derivados e verificar todos os comprovantes. |
| Scouting padrão e ordem crescente | H ≤ 1,20× A | Proposta combinada de p95 de serviço ≤ 100 ms e diferença ≤ 20 ms. Manter a razão vigente até decisão explícita de revisão. |
| Scouting textual e filtros | H ≤ 1,20× A | Medir serviço e quadro útil em repouso e durante escrita. Fixar valor absoluto a partir da jornada observada. |
| Contenção | Zero regressão de disponibilidade e integridade | p95 de espera adicional do leitor ≤ 100 ms. CPU e pico de memória privada p95 ≤ 1,25× A, com até 256 MiB de memória adicional. |
| Troca e recuperação | Zero cortes confirmados perdidos | Exigir continuidade das leituras fixadas e verificação de todos os comprovantes. Fixar tempo de recuperação com o ensaio integral da origem atual. |

A proposta conserva as reprovações históricas. O inventário de 138 cortes
do Ciclo 6 descreve a proporção dos tipos de corte. Frequência de acesso e
espera percebida precisam de observação operacional.
[Proposta anterior](atlas-cycle8-operations.md#arm-0102--proposta-de-slos).

## EXT-01, SEG-01 e pesquisa

O monitor manteve o último rearme às 15:19:46, e a API retornou 147 cortes
com watcher ativo. A inspeção de janelas não encontrou a interface do Atlas
nem o jogo abertos para observação. O aceite visual continua pendente da
próxima partida natural com a mesma janela já aberta. Correlacionar o capture
ID com MatchStats, Hub, acumulados, snapshot, promoção, Comissão, rearme, PID
da instância e primeiro quadro com os dados. Registrar a espera em Hub ocioso
e o próximo callback elegível, quando houver. O frontend acompanha o status
por leitura a cada cinco segundos e tem uma consulta própria para a revisão
da Comissão na ficha visível. [Atualização de status](../frontend/src/bindings.ts)
· [Ficha e revisão](../frontend/src/views_matches.ts).

O procedimento de SEG-01 agora detalha origem, troca, verificação sanitizada
e retirada autorizada da configuração legada. Rotação da possível credencial
Groq e segunda conta Windows dependem do operador. OpenCode, Sports MCP e
ai-memory permanecem com pesquisa adiada e evidências retidas.
[Procedimento SEG-01](plano-evolucao-2026-11-10/entrega-0-estabilizacao-seguranca-contratos.md#armazenamento-protegido-e-rotação-sob-controle-do-operador--09122026).

## Reprodução e verificações

- Ciclo 8. 23 regressões Lua aprovadas com Lua 5.4.6 já retido no Ubuntu-A2.
  179 testes Node e compilação TypeScript estrita com paridade do bundle.
  O diff selecionado passou por `git diff --check` e busca sanitizada por
  padrões de credencial.
- Python no Windows. 22 testes dirigidos de recuperação, híbrido e credenciais
  passaram na consolidação. A rodada do Ciclo 9 aprovou 28 testes de autoridade,
  híbrido, transações de sidecar e recuperação operacional.
- Autoridade. `py -3 -B -m scripts.atlas_cycle9_cutover artifacts/atlas-cycle9-2026-12-10/cutover-repro`.
  Previsão de 7.155.104.882 bytes para cópias, estágio e journals. Entradas,
  PIDs, épocas, contagens e hashes de API em `cutover/cutover.json`.
- Scouting. `py -3 -B -m scripts.atlas_cycle9_scouting <laboratório> <pacote>`.
  Usar o pacote `snapshot_20261207_174659_6032c096` da `reconciliacao-captura`
  do Ciclo 8. A reserva inicial foi de 4.852.170.752 bytes. `--dynamic` e
  `--separate` reutilizam o mesmo par. Dados e planos em `scouting/scouting*.json`.

## Decisão de adoção

| Frente | Estado ao encerrar |
| --- | --- |
| Consolidação do Ciclo 8 | Concluída com dois commits locais. |
| ARM-05 | Apta a próxima homologação isolada dos serviços. A adoção requer integrar todos os escritores, renovar conexões operacionais e tratar a invalidação de mundo por inserção histórica. |
| PERF-03 | Diagnóstico do principal custo concluído. H ainda excede a margem em cenários pareados. A investigação aponta para separar o importador do leitor e medir novamente toda a matriz. |
| SLOs | Proposta concluída, sujeita à decisão do operador. |
| OPS-02 | Bloqueada por capacidade. D: tem o menor déficit e abriga o backup independente. |
| EXT-01 | Bloqueada pela próxima partida natural com a interface aberta. |
| SEG-01 | Procedimento concluído. Rotação da credencial legada e teste cruzado dependem do operador. |
| Retenção | Pendência de autorização para os cinco arquivos temporários verificados em C:. |
| OpenCode, Sports MCP e ai-memory | Pesquisa adiada. |

Manter Atlas Storage v2 em bancada. A evidência atual permite decidir sobre
a próxima homologação operacional, com os gates vigentes de desempenho,
recuperação e autoridade integral.
