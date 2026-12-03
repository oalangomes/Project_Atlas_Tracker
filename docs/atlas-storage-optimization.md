# Auditoria de armazenamento do Atlas

O protótipo e os resultados das seções 1–5 permanecem evidências de 16/11.
A seção 6 registra o inventário operacional de 03/12. A decisão sobre codec e
deduplicação segue ARM-01/02 do [backlog consolidado](backlog-consolidado.md).
Nenhuma migração de produção é declarada entregue.

Data da medição: 2026-11-16. Escopo: código desta árvore e banco da carreira em
`%LOCALAPPDATA%/ProjectAtlasTracker/workspaces/ws_f5151a33099c/atlas_tracker.sqlite3`.
Não foi encontrado `AGENTS.md` nesta árvore. O SQLite original foi aberto apenas
com `mode=ro` e `PRAGMA query_only=ON`. Não houve migração, `VACUUM` nem mudança
no esquema de produção. As alterações neste repositório são somente o protótipo,
seus testes e este relatório.

A [medição das consultas interativas](atlas-read-performance.md) cobre o Elenco,
a Análise e a Comissão Técnica no workspace ativo em 26/11/2026.

## 1. Fluxo confirmado pelo código

| Etapa | Implementação e efeito |
| --- | --- |
| Entrada | `HotFolderWatcher.scan_once` identifica pacotes prontos e chama `SnapshotImporter.import_ready_root` (`atlas/watcher.py:43-70`, `atlas/importer.py:124-148`). |
| Validação e transação | `SnapshotImporter.import_validated` rejeita `external_snapshot_id` ou `content_hash` já importado e, numa transação, cria o snapshot, importa arquivos e recalcula a sequência (`atlas/importer.py:159-188`). O hash impede reimportação do *pacote inteiro*, não reutiliza linhas iguais entre pacotes. |
| Fato importado | `_import_core_files` lê todos os `players.csv`, grava `player_states` por snapshot, inclusive colunas extraídas e `raw_json` completo (`atlas/importer.py:326-358`). A chave é `(snapshot_id, ea_player_id)` (`atlas/db.py:101-120`). |
| Simulação mundial | `WorldSimulationService.ensure_snapshot` retorna se há execução com `MODEL_ID`; caso contrário apaga os resultados daquele snapshot, lê jogadores/elencos/tabelas e grava `atlas_simulated_player_stats` e `atlas_world_simulation_runs` (`atlas/world_simulation.py:559-590`, `atlas/world_simulation.py:843-922`). Chave dos resultados: `(snapshot_id, player_ea_id, league_ea_id)` (`atlas/db.py:1006-1030`). |
| Estado dinâmico | `PlayerDynamicsService.ensure_snapshot` primeiro garante a simulação mundial, depois garante recursivamente o snapshot anterior da mesma temporada, consulta fatos e simulações e grava um `player_dynamic_states` para cada jogador (`atlas/player_dynamics.py:595-680`, `atlas/player_dynamics.py:683-735`, `atlas/player_dynamics.py:967-974`). A chave é `(snapshot_id, player_ea_id)` (`atlas/db.py:945-969`). |
| Leitura | `analyze` lê o estado dinâmico e decodifica os dois JSONs (`atlas/player_dynamics.py:976-1005`). `scouting_board` lê os estados ordenados e decodifica `stats_json` de cada candidato, além de `breakdown_json` dos itens exibidos (`atlas/player_dynamics.py:1021-1086`). A análise financeira chama `analyze` (`atlas/player_finance.py:244-252`). |
| Endpoints | Perfil do jogador e clube chamam `ensure_snapshot` e consultam `player_states` e estatísticas simuladas; rotas em `atlas/server_http.py:336-355`, consultas em `atlas/server_query_entities.py:392-447` e `atlas/server_query_entities.py:732-782`. Competições chamam `simulated_leagues` (`atlas/server_query_competitions.py:141-148`); a liga chama `league_table` (`atlas/server_http.py:353-355`, `atlas/world_simulation.py:955-998`). |

**Outros consumidores diretos de `player_states`:** comparação e histórico
(`atlas/server_query_history.py:26-35`, `atlas/server_query_history.py:420-428`),
análise e dashboard (`atlas/server_query_analysis.py:170-176`,
`atlas/server_query_dashboard.py:185-198`), comissão técnica
(`atlas/commission.py:669-670`, `atlas/commission.py:1223-1226`), dados financeiros
e manuais (`atlas/financial.py:342-354`, `atlas/manual_data.py:182-190`),
MatchStats (`atlas/match_stats.py:460-463`, `atlas/match_stats_importer.py:446-449`),
força da equipe (`atlas/team_strength.py:18-39`) e filtros de apresentação
(`atlas/settings.py:169-174`). A tabela também é consultada por
`atlas/dynamic_revenue.py:604-608`, `atlas/media_sources.py:407-407`,
`atlas/server_query_management.py:28-30` e
`atlas/server_query_matches.py:139-142`. `match_competitive_context` verifica a
existência da tabela (`atlas/match_competitive_context.py:60-65`). Por isso uma eventual
normalização de `player_states` exigirá compatibilidade ampla de consultas.

**Consumidores diretos de `atlas_simulated_player_stats`:** agregação para o
modelo dinâmico (`atlas/player_dynamics.py:153-199`), perfil e líderes de clube
(`atlas/server_query_entities.py:407-410`, `atlas/server_query_entities.py:762-782`),
liga e consulta de estatísticas simuladas (`atlas/world_simulation.py:982-998`,
`atlas/world_simulation.py:1120-1130`). `player_dynamic_states` é produzido e
lido diretamente em `atlas/player_dynamics.py:595-1086`; os endpoints o alcançam
pelos serviços, especialmente `atlas/server_query_entities.py:392-393` e
`atlas/player_finance.py:244-252`.

## 2. Tempo, aleatoriedade e invalidação

- **Dependência temporal confirmada:** o modelo dinâmico encontra o snapshot
  anterior por `import_sequence` dentro da temporada e o calcula primeiro;
  usa `dynamic_delta` e `breakdown_json` anteriores para suavização e
  recuperação (`atlas/player_dynamics.py:597-619`,
  `atlas/player_dynamics.py:653-679`, `atlas/player_dynamics.py:814-818`,
  `atlas/player_dynamics.py:888-915`). Não é seguro descartar um estado histórico
  só porque o `players.csv` atual é igual.
- **Aleatoriedade determinística confirmada:** a camada dinâmica usa SHA-256
  com `NOISE_SEED_ID`, `external_snapshot_id`, jogador e canal
  (`atlas/player_dynamics.py:18-19`, `atlas/player_dynamics.py:108-111`,
  `atlas/player_dynamics.py:683-683`). A simulação mundial usa SHA-256 e
  `random.Random` com `MODEL_ID` e sementes de carreira/temporada/liga/equipe,
  entre outras (`atlas/world_simulation.py:18-32`,
  `atlas/world_simulation.py:776-776`, `atlas/world_simulation.py:874-874`). Mesmo
  quando os fatos atuais coincidem, a trajetória dinâmica pode mudar.
- **Versionamento confirmado:** os identificadores atuais são
  `atlas-dynamic-performance-v12` e `atlas-world-simulation-v6`
  (`atlas/player_dynamics.py:18-19`, `atlas/world_simulation.py:18-18`). A camada
  mundial valida apenas `model_version` na tabela de execução, e a dinâmica
  verifica contagem de jogadores com o modelo vigente
  (`atlas/world_simulation.py:559-570`, `atlas/player_dynamics.py:600-610`). Não há
  impressão digital de todas as entradas nessa decisão.
- **Risco de invalidação confirmado pelo código, impacto ainda não testado:**
  mudar a visibilidade apaga `atlas_world_simulation_runs`
  (`atlas/settings.py:94-108`); a próxima leitura refaz a simulação mundial,
  enquanto `ensure_snapshot` dinâmico pode retornar pela contagem/modelo já
  existente (`atlas/player_dynamics.py:595-610`). Uma futura reutilização de
  cache exigirá versionar também entradas, configuração e dependências anteriores.

## 3. Problemas comprovados no SQLite original

`PRAGMA page_size=4096`, `page_count=3427154`, `freelist_count=0` e
`journal_mode=wal` na leitura. Arquivo principal: **14.037.622.784 bytes
(13,07 GiB)**; 80 snapshots importados, até 2026-01-02. Não havia WAL lateral
no diretório no momento da inspeção. `dbstat` foi executado por APSW 3.54.1.0
em modo somente leitura, porque o `sqlite3` do Python instalado não inclui
`ENABLE_DBSTAT_VTAB`.

Consultas de auditoria reproduzíveis numa conexão somente leitura (a última
requer `dbstat`):

```sql
PRAGMA page_size;
PRAGMA page_count;
PRAGMA freelist_count;
PRAGMA journal_mode;
SELECT name, SUM(pgsize) AS bytes FROM dbstat GROUP BY name ORDER BY bytes DESC;
SELECT name, pagetype, COUNT(*) AS pages, SUM(unused) AS unused_bytes
FROM dbstat
WHERE name IN ('player_dynamic_states', 'player_states', 'atlas_simulated_player_stats')
GROUP BY name, pagetype;
```

| Objeto `dbstat` | Bytes | % do arquivo | Linhas |
| --- | ---: | ---: | ---: |
| `player_dynamic_states` | 6.841.069.568 | 48,7% | 1.665.990 |
| `player_states` | 3.508.260.864 | 25,0% | 1.708.714 |
| `atlas_simulated_player_stats` | 1.895.157.760 | 13,5% | 1.384.567 |

As três tabelas somam **87,2%** do arquivo, sem contar seus índices. Em suas
páginas folha, `dbstat.unused` soma **3.921.572.093 bytes**; a tabela dinâmica
usa 1.665.990 páginas folha para 1.665.990 linhas. Esse `unused` é folga
*dentro de páginas ocupadas*, diferente de `freelist_count`. Um `VACUUM` com a
mesma página e o mesmo layout não tem redução equivalente garantida.

Comparação completa das colunas semânticas de snapshots adjacentes, excluindo
`snapshot_id` e, para derivados, identificador interno e timestamps:

| Tabela | 81 contra 80 | 80 contra 79 |
| --- | ---: | ---: |
| `player_states` | 21.373 / 21.373 iguais | 20.927 / 21.373 iguais |
| `atlas_simulated_player_stats` | 17.728 / 17.728 iguais | 17.479 / 17.728 iguais |
| `player_dynamic_states` | 5.880 / 21.373 iguais | 5.444 / 21.373 iguais |

Isso comprova potencial de reutilização de fatos e resultados mundiais, mas
também mostra por que **reutilização automática dos estados dinâmicos com base
apenas em `player_states` seria incorreta**. O banco pode mudar após esta
medição; estes números descrevem somente o arquivo observado nesta data.

## 4. Protótipo isolado: compactação sem perda dos JSONs dinâmicos

`scripts/storage_codec_prototype.py` abre a origem com `mode=ro` e copia por
lotes somente os snapshots selecionados para dois SQLite temporários. Ambos
mantêm as colunas e os dois índices relevantes de `player_dynamic_states`;
um armazena os JSONs em `TEXT`, o outro em `BLOB` com zlib nível 6. O protótipo
não altera consultas nem esquema do Atlas: representa o custo potencial de
uma futura camada de codec. Não replica FKs externas nem o restante do banco.

Ensaio executado com todos os estados dinâmicos dos snapshots **1, 40 e 81**
(início, meio e fim dos dados disponíveis), `page_size=4096`. Todos os
**64.082 registros** foram comparados coluna por coluna após descompactação;
ambas as bases temporárias passaram em `PRAGMA quick_check`.

| Medida executada | Texto, layout atual | JSONs compactados | Diferença |
| --- | ---: | ---: | ---: |
| Arquivo temporário, com índices | 266.973.184 B | 96.575.488 B | **−63,83%** |
| Carga dos três snapshots, uma execução | 6,906 s | 6,318 s | −0,588 s |
| 300 buscas pontuais + parse JSON, mediana de 5 | 26,196 ms | 30,869 ms | +4,673 ms |
| Leitura/parse de todo o snapshot anterior, mediana de 5 | 509,233 ms | 694,608 ms | +185,375 ms |
| 300 linhas ordenadas de quadro + parse, mediana de 5 | 6,513 ms | 9,950 ms | +3,437 ms |

As consultas temporárias reproduzem os padrões essenciais de ponto, estado
anterior e quadro de `atlas/player_dynamics.py:669-679`,
`atlas/player_dynamics.py:976-990` e `atlas/player_dynamics.py:1021-1050`.
**Não são medições ponta a ponta dos endpoints**: não incluem joins com
`player_states`, cálculos do modelo, rede ou renderização. O quadro temporário
limita o SQL a 300 linhas, enquanto o método atual busca todas antes de
selecionar até 300 (`atlas/player_dynamics.py:1033-1059`). A carga foi medida
uma vez, sujeita à variação de cache de disco. As leituras tiveram aquecimento
e cinco repetições; o aumento de 185 ms na varredura completa precisa ser
avaliado no fluxo real antes de qualquer adoção.

Para reproduzir o ensaio, com o caminho da carreira desejada:

```powershell
py -3 -m unittest tests.test_storage_codec_prototype -v
py -3 scripts/storage_codec_prototype.py --database "<caminho-do-atlas_tracker.sqlite3>" --snapshots 1 40 81
```

As bases de comparação ficam em um diretório temporário e são removidas ao
fim. O código lê no máximo 500 linhas da origem por lote; nunca copia nem
carrega os 13 GiB completos em memória.

## 5. Recomendação e limites

**Recomendação arquitetural:** estudar um codec versionado e sem perda para
`stats_json`/`breakdown_json` de `player_dynamic_states`, preservando todas as
linhas e chaves de snapshots, as colunas numéricas indexadas e a versão do
modelo. O protótipo demonstra redução expressiva nesse recorte sem perda de
dados. A implementação de produção precisaria de leitura retrocompatível,
tratamento explícito de BLOBs inválidos e migração reversível a partir de
backup consistente. Nada disso foi aplicado aqui.

**Hipóteses não validadas:** economia percentual no banco completo ou em dez
temporadas; impacto ponta a ponta na UI; benefício de páginas de 8/16 KiB;
vantagem de zstd ou outro codec; economia de normalização temporal de
`player_states` e `atlas_simulated_player_stats`. A repetição observada torna
essas opções candidatas, mas exige ensaios próprios. O esquema de versões
precisaria reconstruir exatamente o estado de qualquer `snapshot_id` e cobrir
todos os consumidores SQL listados acima. Não se deve descartar ou regenerar
estados dinâmicos históricos com uma chave de cache que ignore o snapshot
anterior, as sementes, as configurações e o `MODEL_ID`.

## 6. Inventário operacional de armazenamento — ARM-03

`scripts/storage_inventory.py` transforma as consultas da auditoria em um JSON
reproduzível. Abre somente o arquivo existente indicado com `mode=ro`,
`query_only=ON` e uma transação explícita de leitura. Não inicializa os serviços
do Atlas, não cria banco ausente nem executa backup, checkpoint, reset, limpeza,
retenção ou `VACUUM`.

```powershell
python scripts/storage_inventory.py --database "CAMINHO_DO_SQLITE" > inventario-01.json
python scripts/storage_inventory.py --database "CAMINHO_DO_SQLITE" --dbstat --top 10 > inventario-com-tabelas.json
python scripts/storage_inventory.py --database "CAMINHO_DO_SQLITE" --previous-report inventario-01.json > inventario-02.json
python scripts/storage_inventory.py --database "CAMINHO_DO_SQLITE" --backup-manifest "artifacts/perf01-2026-12-03/isolated/manifest.json" > inventario-com-backup.json
```

Usar destinos de relatório distintos: o redirecionamento do shell pode
sobrescrever um arquivo antes da execução. Não direcionar saída ao SQLite,
manifesto ou relatório usado como entrada. O programa só emite JSON em stdout.

O inventário registra:

- Tamanho físico do arquivo principal, WAL e SHM antes/depois da consulta;
  arquivo lateral ausente fica `null`, diferente de um arquivo existente vazio.
- Páginas/tamanho lógico, modo de journal e freelist, observados no mesmo corte
  SQLite que os totais por carreira e os objetos `dbstat`.
- Por carreira: número de snapshots, primeira/última data da carreira, última
  sequência de importação e número de temporadas; inclui carreira sem snapshot.
- Capacidade livre/usada/total do volume após a coleta, sem reserva de espaço.
- Com `--dbstat`, maiores objetos e folga interna, incluindo índices. É uma
  varredura opcional de todas as páginas, que pode demorar em bancos grandes;
  `--top` limita a lista exibida, não o trabalho de leitura. Limite de 1 a 100.
- Com `--previous-report`, diferenças de tamanho lógico/físico e snapshots
  apenas no mesmo caminho resolvido e formato. Carreiras adicionadas/removidas
  ficam explícitas. Deltas negativos podem refletir reset/substituição; não há
  previsão linear nem atribuição causal de crescimento por snapshot.
- Com `--backup-manifest`, tempo e tamanho registrados na preparação isolada
  existente, exigindo versão conhecida e vínculo entre o banco consultado e a
  origem/cópia do manifesto. Arquivos da cópia são observados novamente, mas
  isso não executa novo backup, valida restauração ou mede pico de disco.

O tamanho de objetos é do **banco inteiro**: não é rateado pelo número de
snapshots de cada carreira. Bytes em freelist são páginas livres; `dbstat.unused`
é folga dentro de páginas ocupadas. Nenhum dos dois é economia garantida de
`VACUUM`. Arquivos e espaço livre são observações do filesystem, separadas da
transação SQLite, e podem mudar durante importação concorrente. O tempo de
coleta não é tempo de abertura do Atlas.

Manifestos e comparação de relatórios usam caminhos resolvidos no ambiente da
coleta. Para manifesto criado com caminhos Windows, usar o Python Windows;
uma coleta `dbstat` no WSL pode usar o caminho `/mnt/c/...` separadamente,
sem fingir igualdade textual entre ambientes. Encerrar a instância da cópia
antes de consultá-la por outro sistema operacional; não compartilhar uma
sessão SQLite com writers Windows e leitores WSL sobre os mesmos arquivos WAL.

Se o SQLite usado não oferece `dbstat`, a seção retorna `unavailable` com motivo
e os demais indicadores continuam disponíveis. Nenhuma dependência é instalada
automaticamente. Um erro diferente de indisponibilidade não é ocultado.

### Evidência de 03/12/2026

Cinco regressões cobrem WAL confirmado sem checkpoint, carreira vazia, ausência
de escrita na origem, entrada inexistente, limites, comparação entre inventários,
vínculo do manifesto e distinção de freelist/folga interna. Passaram **388 testes
Windows**, **382 Linux e seis skips esperados** na suíte integrada.

O SQLite 3.43.1 do Windows não inclui `dbstat`, e essa ausência foi reportada
explicitamente. Consulta somente leitura à origem ARGILA: 22.259.601.408 bytes,
5.434.473 páginas de 4.096 bytes, freelist zero, 126 snapshots entre 01/07/2025 e
28/06/2026, uma temporada, última sequência 126. Coleta leve em 0,020 s;
46.095.716.352 bytes livres no volume naquele instante. O acesso fora do
workspace precisou da execução aprovada pelo sandbox; não houve alteração de
permissões ou uso de modo de escrita no SQLite.

A cópia consistente exibiu os mesmos totais e uma segunda coleta no mesmo
caminho registrou deltas zero de páginas, arquivo e snapshots. O manifesto
existente registrou backup online de 22.259.601.408 bytes em 261,021 s, com 126
snapshots; a validação prévia `quick_check` levou 615 s. Esses tempos descrevem
backup/integridade e não foram substituídos por uma simulação nova.

Artefatos privados locais: `artifacts/perf01-2026-12-03/storage-inventory-production.json`,
`isolated/storage-inventory-windows.json` e `isolated/storage-inventory-repeat.json`.
Os relatórios podem conter caminhos e nomes da carreira; permanecem locais e
ignorados pelo Git.

A varredura completa com SQLite 3.45.1 no Linux/WSL terminou em **1.115,580 s**
na cópia offline sobre `/mnt/c`, inventariando **225 objetos**. Não havia
instância servindo essa cópia durante a leitura. Antes/depois: arquivo principal
de 22.259.601.408 bytes, WAL de zero bytes e SHM de 32.768 bytes. Página/corte e
126 snapshots coincidem com o inventário Windows. O tempo inclui as condições
de I/O desse ambiente; não extrapolar para disco nativo ou outra instalação.

| Maior objeto | Bytes de páginas ocupadas | Folga interna dessas páginas |
| --- | ---: | ---: |
| `player_dynamic_states` | 10.788.696.064 | 3.954.698.818 |
| `player_states` | 5.525.979.136 | 1.600.953.982 |
| `atlas_simulated_player_stats` | 2.931.769.344 | 610.173.389 |
| `roster_states` | 867.024.896 | 22.157.356 |
| `season_stat_states` | 553.414.656 | 29.925.731 |

O total dos 225 objetos é 22.259.597.312 bytes, com 6.382.050.832 bytes de
folga interna; freelist continua zero. A lista exportada contém os dez maiores
objetos e sinaliza truncamento, mas os totais incluem todos. O volume tinha
44.998.684.672 bytes livres ao terminar, uma observação distinta da coleta
Windows. Evidência: `isolated/storage-inventory-linux.json`.

ARM-03 fica entregue neste recorte: inventário, comparação entre coletas e
custo histórico de backup são reproduzíveis, sem mudança de esquema ou dados.
ARM-01/02 continuam pesquisas próprias; estes números não autorizam migração,
compactação, retenção ou alegação de ganho em produção. Restauração operacional
continua em OPS-02.


## 7. Corte de MatchStats no recálculo dinâmico · 03/12/2026

A preparação de PERF-02 encontrou uma dependência de correção: o produtor
`PlayerDynamicsService._detailed_match_evidence` v12 agregava os exports da
carreira/temporada sem limitar sua sequência ao snapshot recalculado. Também
não aplicava a elegibilidade de export completo/vinculado da ficha da partida.
Essa evidência participa do score de temporada, do peso de mistura e da
confiança; portanto não era somente um problema de rótulo ou cobertura.

Na cópia real existente, o leitor anterior retornou 52 partidas de Conor Hazard
mesmo para uma chamada que preparava o corte 1, quando nenhum export estava
disponível. O estado v12 **já salvo** do corte 1 não continha evidência detalhada.
O defeito estava no recálculo com imports posteriores presentes; não foi
concluído que todos os estados históricos salvos estão contaminados.

### Contrato do produtor v13

- O recálculo fornece obrigatoriamente `as_of_import_sequence` do próprio
  snapshot, preservando carreira e índice da temporada.
- A seleção em lote `linked_match_exports` compartilha as cláusulas de
  `linked_match_export`: export vinculado e completo, fonte até o corte e
  supersessão avaliada naquele corte. Um sucessor futuro não apaga o export
  anterior que ainda era elegível.
- Há um export por fixture, escolhido pela maior sequência e depois pelo ID
  do export. Parcial, pendente e duplicata não elevam a amostra. O lote e a
  leitura individual escolhem os mesmos IDs; não há consulta por jogador.
- A guarda de identidade reutilizada permanece aplicada ao agregar os
  participantes. Modelagem, limiares e semente aleatória permanecem iguais.
  `MODEL_ID` passa a `atlas-dynamic-performance-v13`; `NOISE_SEED_ID` continua
  `atlas-dynamic-performance-v3`.

A revisão de modelo é necessária: estados v12 não comprovam que foram
calculados com o novo corte. A geração normal considera v12 pendente e
reconstrói os anteriores necessários antes de aplicar a suavização do corte
solicitado. **Não houve recálculo do acervo real nem abertura de perfil que
ativasse essa geração nesta etapa.** Leituras que reutilizam estados persistidos
sem gerar podem conservar a versão antiga até o recálculo; não se deve rotular
esse acervo como integralmente reparado. O custo dessa passagem para v13 entra
no ensaio isolado de PERF-02; não aplicar um lote no banco ativo como bancada.

### Evidência real somente leitura

| Corte | Evidência retornada pelo leitor anterior para Hazard | Evidência v13 no corte | Fixtures elegíveis do lote | Evidência já salva v12 de Hazard |
| --- | ---: | ---: | ---: | ---: |
| 1 · sequência 1 | 52 | 0 | 0 | 0 |
| 7 · sequência 7 | 52 | 1 | 1 | 1 |
| 120 · sequência 119 | 52 | 45 | 53 | 45 |
| 127 · sequência 126 | 52 | 51 | 63 | 52 |

No corte 127, o export 61 da fixture 423357, snapshot 123/sequência 122, está
`linked` com status `partial_save_recovery`. O leitor anterior o contava como
MatchStats completo; v13 o exclui desse indicador. O registro parcial e seus
valores permanecem preservados em suas fontes; não houve exclusão nem
promoção de recuperação parcial a export completo.

A conferência abriu a cópia com `mode=ro`, `query_only` e uma transação de
leitura, comparou o produtor extraído do HEAD anterior com o novo e verificou
cada ID do lote contra o seletor individual nos quatro cortes. Os estados
persistidos de Hazard nesses cortes ficaram idênticos; não se mediu latência
de geração. Artefatos privados:
`artifacts/perf02-2026-12-03/temporal-source-audit.json` e
`excluded-legacy-exports.json`.

Cinco regressões novas com schema completo exercitam import/correção futura,
parcial, pendente, duplicidade, carreira/temporada, invalidação de v12 e uma
cadeia de dois cortes pendentes aberta em ordens opostas. Todos os campos dos
estados gerados são iguais entre as ordens, exceto o ID substituto do SQLite
que muda após reinserção. `previousDelta` usa o estado anterior correto.
A matriz do catálogo foi regenerada para os IDs v13 e a elegibilidade foi
atualizada, mantendo 483 definições e o contrato v4 do catálogo.

Essa entrega fecha a dependência de corte do produtor; não encerra PERF-02,
não mede a rodada real de um/vários cortes pendentes e não resolve sozinha a
invalidação por mudança de configuração ou simulação tratada em PERF-04.

Validação final: **448 testes Windows aprovados; 442 Linux aprovados e seis skips
esperados**. A checagem da matriz gerada também passou; o frontend não mudou.
