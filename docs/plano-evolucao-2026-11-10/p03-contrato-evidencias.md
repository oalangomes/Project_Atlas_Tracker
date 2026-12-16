# P03 — Contrato de evidências e verificação

## Contrato implementado

`atlas/metric_evidence.py` produz o mesmo objeto `evidence` para o detalhe da
partida, a cobertura do snapshot e os fatos de partida da Comissão Técnica.
O contrato `atlas-match-evidence-v1` é calculado sob consulta; nenhuma tabela
nova ou migração de dados foi necessária.

| Campo | Significado |
| --- | --- |
| `careerId`, `snapshotId`, `seasonIndex`, `fixtureId` | Identidade e recorte selecionados |
| `period`, `eventDate` | Partida e data registrada do evento, se presente |
| `selectedSnapshotCareerDate` | Data do estado de carreira escolhido |
| `source.sourceSnapshotId` | Snapshot que recebeu o MatchStats |
| `source.exportId`, `importedAt`, `captureId` | Registro de importação e captura, quando disponíveis |
| `state`, `reason` | `complete`, `partial`, `unlinked` ou `absent` e motivo |
| `teams[].indicators[]` | Valor, unidade, origem, fórmula, entradas e ausência por equipe |
| `positions[]` | Posição observada com fonte e snapshot de origem; posição natural separada |

Uma exportação é elegível somente se pertence à carreira e temporada,
foi importada até a sequência do snapshot selecionado, está vinculada e tem
status de participantes completo. Duas linhas de equipe são exigidas para
publicar o detalhe. A consulta do painel de snapshots abrange todas as
partidas concluídas do time no estado selecionado; um Top-N não é usado como
denominador de cobertura. A lista e o detalhe de partidas seguem a mesma
regra. Um export substituído por correção futura continua elegível no snapshot
anterior à correção. Campos ausentes permanecem `null`; zero registrado é
disponível.

## Dicionário inicial de indicadores de partida

| Chave | Origem | Unidade | Regra |
| --- | --- | --- | --- |
| `npk_expected_goals` | FC26 direto | gols esperados sem pênalti | Não equivale a xG total |
| `expected_goals_derived` | Atlas derivado | gols esperados | NPK-xG + 0,7 × pênaltis cometidos pelo adversário, apenas com ambas as entradas |
| `expected_assists` | FC26 direto | assistências esperadas | xA do MatchStats; não reconciliar com outra fonte sem mesmo recorte e definição |
| `shots`, `shots_on_target` | FC26 direto | chutes | Sem preenchimento de ausentes |
| `key_passes` | FC26 direto | passes | Sem preenchimento de ausentes |
| `tracker_completed_through_passes_including_lobbed` | FC26 direto | passes | Inclui passes em profundidade pelo alto |
| `passes`, `passes_completed` | FC26 direto | passes | Taxa apenas com numerador e denominador comparáveis |

Os agregadores expõem `metricCoverage` com jogos cobertos por campo. Médias
por partida dividem pelo número de jogos com o campo. Taxas que exigem duas
ou mais entradas são bloqueadas quando as entradas não cobrem a mesma amostra
completa. Taxas por 90 minutos exigem minutos conhecidos em todos os jogos
que contribuíram para o numerador. A Comissão Técnica expõe
`metric_coverage` para seu perfil de equipe e calcula precisão de passes
somente com pares observados na mesma partida. `METRIC_VERSION=4` e
`REPORT_VERSION=35` invalidam resultados antigos com semântica diferente.
Na interface, o idioma selecionado define separadores numéricos e monetários;
contagens aparecem sem casas decimais e NPK-xG, xG derivado e xA exibem três.

## Reconciliação e limites

- GER, POT e salário preservam os dois valores importados e só geram delta
  quando ambos existem. A resposta de comparação inclui `delta_source`
  com carreira e snapshots de origem e destino.
- O xA identificado neste corte tem origem direta em MatchStats. Não foi
  encontrada uma segunda fonte xA comprovadamente equivalente para comparar
  numericamente. Valores de outros modelos, como `xg_sheffield`, ficam
  separados até definição e período serem validados.
- O manifesto por partida informa posição jogada apenas quando há fonte
  confiável da partida; `primary_position` nunca substitui observação.
- `eventDate`, `captureId` e `importedAt` têm significados distintos. Ausência
  do identificador de captura não autoriza inferir sua data.
- O contrato cobre os indicadores listados e o perfil MatchStats. O inventário
  de indicadores automáticos e modelos atuais recebeu a extensão DAD-01 de
  02/12 no [catálogo de indicadores e fontes](../indicator-catalog.md),
  com matriz por consumidor e modelos. O escopo é esportivo automático, sem
  exigir catálogo manual. Cobertura real por carreira e consumidor continua
  em DAD-05; as definições não comprovam disponibilidade dos valores.

## Verificação e reversão

Na branch `codex/p03-qualidade-evidencias`: `py -3 -m unittest discover -s
tests -q` (160 testes) e `npm run build` passaram; `git diff --check` passou. Testes
novos cobrem exportação completa, parcial e ausente; carreira e importação
futura; correção posterior; zero versus ausência; denominadores, posição e
deltas GER/POT.
Não houve medição de desempenho nem inspeção visual sistemática automatizada.
O usuário inspecionou o Match Center e aprovou o visual em 18/11/2026; os
demais cenários não foram confirmados visualmente nessa revisão. Reverter os
commits restaura o contrato anterior; não há migração
para desfazer. Caches anteriores perdem elegibilidade pela versão.

## Investigação de campos ainda fora do MatchStats — 26/11/2026

Foram conferidos 59 pacotes em `MatchStats/imported` com `MATCH_READY` e
status `complete_participant_export`. Todos usaram `production_clean` com
70 contadores nomeados de MatchAnalysis, dois valores `float` e dois contadores
do MatchEventTracker. Os CSVs de participantes tinham 99 colunas e os de equipes
90. Nenhum pacote reteve linhas brutas. A posse disponível se limita às
contagens `possession_won` e `possession_lost`. O histórico consultado não cobre
percentual de posse, tempo de recuperação, cronologia, distâncias ou mapas.

A API pública do Live Editor documenta a leitura genérica de memória e os
eventos da carreira. `GetPlayersStats()` devolve acumulados de temporada. A
issue sobre exportação de estatísticas trata do CSV de temporada. Nenhuma das
referências consultadas fornece um mapeamento Lua da posse percentual ou dos
minutos da tela de eventos. [API de memória do Live Editor](https://github.com/xAranaktu/FC-26-Live-Editor/wiki/LUA-API-v2-MEMORY) · [Eventos](https://github.com/xAranaktu/FC-26-Live-Editor/wiki/LUA-API-v2-Events#careermodeevent) · [API de temporada](https://github.com/xAranaktu/FC-26-Live-Editor/wiki/LUA-API#getplayersstats) · [Issue 22](https://github.com/xAranaktu/FC-26-Live-Editor/issues/22).

O post público de apresentação do Atlas menciona posse. O ZIP local de
distribuição `Project_Atlas_Tracker_v1.2.7.zip` confirma `possession_won` e
`possession_lost` como os únicos campos de posse nos dois scripts de captura.
[Publicação do Atlas no r/FifaCareers](https://www.reddit.com/r/FifaCareers/comments/1wkqlmq/project_atlas_tracker_and_automatic_match_stats/).

Uma inspeção somente de leitura do `FC26.exe` instalado (versão de produto
`26.0.9129885.0`) encontrou as seguintes superfícies do jogo. Os nomes vêm do
executável. A disponibilidade efetiva de valores via Lua ainda requer prova
durante o jogo.

| Candidato | Evidência no FC 26 | Como validar a leitura |
| --- | --- | --- |
| Percentual de posse e tempo de recuperação da bola, por equipe | `MF_SUMMARY_POSSESSION`, `HOME_TEAM_POSSESSION_PCT`, `AWAY_TEAM_POSSESSION_PCT`, `MF_SUMMARY_BALL_RECOVERY_TIME` e `MatchAnalysisMatchFactsData` | Comparar os dois lados com Match Facts da mesma partida. Confirmar unidade do tempo de recuperação e verificar a definição de posse quando há bola disputada, a partir dos campos `HomePossessionWithoutContested`, `AwayPossessionWithoutContested` e `ContestedPossession`. |
| Minuto, tipo e jogadores dos eventos principais | `MatchAnalysisKeyEventsData`, `ListEventTime`, `ListHomePlayerId`, `ListAwayPlayerId`, `ListHomeEventType`, `ListAwayEventType` e campos de jogador que saiu. O Live Editor também lista `MatchJournalInterface`, `MatchEventsDB` e `MatchStatesDB`. | Confrontar gols, cartões e substituições com a tela. Confirmar identidade de quem entra e sai, lado, acréscimos e quais tipos o registro efetivamente retém. |
| xG total segundo o jogo | `MF_SUMMARY_EXPECTED_GOALS`, `HomeXG` e `AwayXG`. O Atlas já importa `npk_expected_goals` e calcula uma estimativa de xG total. | Comparar o valor exibido com a leitura em partidas com e sem pênaltis. Manter a origem do xG direto distinta da estimativa do Atlas. |
| Distância por jogador | `DISTANCE_TRAVELED`, `DISTANCE_SPRINTED` e `PP_POSSESSION_DISTANCE_DRIBBLED` | Comparar total, sprint e condução com Player Performance. Determinar a escala e repetir com titulares e reservas antes de definir unidade e cobertura. |
| Passes que quebram linhas, tipo de passe e tipo de chute | `MF_SUMMARY_LINEBREAK_DF_*`, `PP_PASSING_TYPE_*` e `PP_SHOOTING_TYPE_*`. Há rótulos para romper a linha defensiva por dentro, por fora e por cima, além do total de tentativas. | Testar ações diferenciáveis em jogo. Verificar se os tipos são contagens ou subgrupos e se a unidade é tentativa ou acerto. O Atlas já captura o total agregado de passes em profundidade completos, incluindo os pelo alto. |
| Mapas de chutes, passes e calor | `HomeMapData`, `AwayMapData`, `HomeHeatMapData`, `AwayHeatMapData`, `MF_PITCH_SHOOTING_*` e `MF_PITCH_PASSING_*` | Verificar se a superfície expõe registros com coordenadas ou apenas dados de visualização. Conferir a orientação por lado e tempo e testar alguns lances conhecidos antes de importar. |

O [AutoCapture](../../exporter/FC26_AutoCapture_v1.1.1.lua) já lê valores
MatchAnalysis entre as chaves `0` e `174`. Dessas 175 posições, 105 ficam fora
das colunas diretas e podem incluir lacunas, duplicatas ou outros tipos. Os
pontos de escrita de `06_team_getter_values.csv`, `07_player_getter_values.csv`
e `10_tracker_nested_key_values.csv` servem de referência para a sonda.
`open_diagnostic_csv` devolve um destino nulo na versão instalada, portanto
mudar apenas `EXPORT_DIAGNOSTICS` não recupera esses CSVs. O MatchEventTracker
lido pelo exportador contém contagens por jogador e chave. Para a cronologia,
investigar os dados de eventos principais do jogo. O
[Match Center](../../atlas/match_stats.py) hoje constrói eventos a partir das
contagens e deixa o minuto ausente.

O primeiro ensaio pode rodar em uma partida de teste, com os dados diagnósticos
limitados ao intervalo e ao pós-jogo, antes da volta ao Hub. Começar por posse
e recuperação, registrar os valores de Match Facts e confirmar a associação de
mandante e visitante. Para os campos que passarem na comparação em mais de uma
partida, registrar fonte, unidade, recorte da partida e cobertura no contrato de
evidências. Nesta investigação a sessão aberta estava na Central da carreira,
sem evidência numérica pós-jogo para a comparação.

### Posse persistida no save da carreira

O Sheffield Hub lê o bloco `BNRY/mxif` do save `CmMgr`. A posse é o `uint32`
little-endian do slot 3 de cada equipe (`mxif + 0x1D` para o mandante e
`mxif + 0xDD` para o visitante). O contrato foi calibrado no Hub com três
partidas e a tela do jogo. A porcentagem permanece no save até outra partida
concluída substituir o registro. [Especificação do Hub](https://github.com/oalangomes/ea-fc-sheffield-hub/blob/master/docs/fc26-mxif-reverse-spec.md).

O mesmo campo retornou **46% Plymouth Argyle e 54% Stevenage** em um save
local. A data `2026-03-17` e os IDs de mandante `1929` e visitante `361`
no fim do bloco correspondem à partida `1774` do snapshot Atlas. Os 16 IDs
dos jogadores do Plymouth desse jogo apareceram no lado mandante do bloco.
O bloco de Plymouth mede `6341` bytes com 36 registros de jogadores, enquanto
o layout de Sheffield documentado mede `6925` com 40. A posição das estatísticas
coletivas se manteve. O leitor inteiro do Hub usa o deslocamento fixo do
segundo layout para os dados finais e não devolveu a identidade da partida
na variante mais curta. Para essa variante, os 677 bytes finais preservam a
data duplicada e os dois IDs de equipe.

O [watcher do Atlas](../../atlas/watcher.py) lê automaticamente os arquivos
`CmMgr*` de `%LOCALAPPDATA%/EA SPORTS FC 26/settings` durante a varredura
normal e no `--scan`. O [leitor](../../atlas/fc26_save_match.py) recebe os bytes
de um arquivo estável e confere o layout, as duas datas do `mxif` e os IDs e o
placar da partida mais recente no `mham`. O [importador](../../atlas/fc26_save_possession.py)
vincula uma única partida candidata na base com pelo menos 11 jogadores com
minutos registrados no snapshot Atlas.
Saves simultâneos com percentuais conflitantes para a mesma partida ficam sem
importação. Leituras repetidas não substituem uma evidência já registrada.

O comparativo da partida mostra a posse sempre que houver evidência válida do
save. A API expõe `savePossession` e o indicador `possession_pct` com origem
`fc26_save_mxif`, o hash do bloco e o snapshot usado no vínculo. A evidência
aparece desde o snapshot que identificou a partida e nos posteriores da mesma
temporada. O estado de cobertura do MatchStats continua descrevendo aquele
export. O `mxif` fornece o último jogo de cada save ainda disponível. Confira o
comparativo depois de salvar a carreira e importar o snapshot do jogo.

### Cobertura do extrator Sheffield e substituição do Live Editor

A conferência de Plymouth–Stevenage (fixture Atlas `1707`, export `53`) usou
dados binários do `CmMgr` e o MatchStats da mesma partida como controle. Com
a quantidade de slots do `mxif` lida do cabeçalho, os 30 participantes do
MatchStats foram encontrados no save. xG, chutes, chutes no alvo, passes,
passes certos, desarmes, passes-chave e faltas coincidiram para os 30 jogadores.
Essa partida não estabelece equivalência entre o xG do save e o NPK-xG em
jogos com pênaltis. O save também detalhou as enfiadas completas do Plymouth
em 32 por baixo e 3 por cima, além de 4 passes que romperam linhas, 4 pela
ponta e 6 tentativas de tabela.

O extrator do Hub gerou 66 tabelas em cada save. A execução completa terminou
no Sheffield e parou no `mflp` do Plymouth. O bloco Plymouth declara 30
registros, enquanto o Sheffield atual da amostra declara 36. O leitor original
assume 33. No primeiro par consecutivo do Sheffield, respeitar a contagem do
cabeçalho recuperou 11 titularidades e 16 aparições, diante de 9 e 14 com o
leitor fixo. No segundo par, o delta de titularidade não identificou titulares
mesmo com a contagem ajustada. A integração precisa validar os estados e os
deltas por partida, com `mham` comprovando a sequência.

Os próximos campos de alto valor são a decomposição dos passes e o estado de
participação do `mflp`. As tabelas de tática gravada, histórico do técnico,
lesão, pré-contrato e academia podem alimentar outras áreas após normalização
dos campos. Para substituir o snapshot Lua, falta materializar e reconciliar
os contratos do Atlas, em particular calendário global e estatísticas de
temporada por competição. Para substituir MatchStats, falta uma leitura
persistida validada de xA, pré-assistências, passes sob pressão, perdas de
posse, cartões e outros contadores avançados. A primeira migração pode usar o
save como fonte principal dos campos com paridade e conservar MatchStats como
fonte complementar. [Extrator do Hub](https://github.com/oalangomes/ea-fc-sheffield-hub/blob/master/scripts/fc26_save_extract.py) · [Contrato Atlas](../../schemas/FC26_CareerTracker_Snapshot_Contract_v1.2.0.json).

### Passes detalhados do save no Match Center

O [leitor de partidas do Atlas](../../atlas/fc26_save_match.py) reaproveita os
mapeamentos `mxif` e `mham` do Hub na revisão
`325481c596e05cca5cee15049012a216af16618d` sob a
[Unlicense](../../atlas/fc26_save_match.UNLICENSE). A revisão emitida em novos
registros é `atlas-fc26-match-v1`.

A quantidade de registros declarada nos dois blocos determina onde ficam os
jogadores, a identidade da partida e o limite de cada bloco. Os marcadores
seguintes confirmam os limites calculados. O leitor aceita outras contagens
quando os bytes seguem a estrutura conhecida, incluindo a divisão igual dos
slots de jogadores entre mandante e visitante. Os offsets de cada campo e os
tamanhos dos registros pertencem à versão do formato. Uma estrutura diferente
ou com evidência inconsistente fica indisponível. A seleção do jogo usa a
data, os clubes, o placar e os participantes lidos de cada carreira.

| Campo da API | Comparativo da partida |
| --- | --- |
| `through_passes_attempted`, `lobbed_through_passes_attempted` | Tentativas de enfiada rasteira e pelo alto |
| `through_passes_completed` | Enfiadas rasteiras completas |
| `lobbed_through_passes_completed` | Enfiadas pelo alto completas |
| `line_breaking_passes` | Passes que rompem linhas |
| `wing_passes` | Passes pela ponta |
| `one_two_attempted` | Tentativas de tabela |
| `one_two_completed`, `one_two_success_pct` | Tabelas completas e taxa de acerto |
| `lobbed_passes_attempted`, `lobbed_passes_completed` | Passes pelo alto tentados e completos |
| `set_piece_passes_attempted`, `set_piece_passes_completed` | Passes de bola parada tentados e completos |

Para enfiadas rasteiras e pelo alto, passes pelo alto e passes de bola parada,
o comparativo exibe a taxa `100 × completos ÷ tentados`, com uma casa decimal.
A API e a área **Cobertura e proveniência** registram a taxa como derivada,
com os dois campos de origem. A API mantém a taxa ausente quando faltam
tentativas, acertos ou um denominador positivo. Nas linhas exibidas do
comparativo, a interface mostra 0% para o lado sem valor. Zero acertos em
tentativas registradas produz 0% também na API.

O detalhe da partida expõe `savePasses.home` e `savePasses.away` e mostra a
decomposição de passes no comparativo normal de **Estatísticas da partida**.
O comparativo funciona também com dados exclusivamente do save. A origem é
identificada em **Cobertura e proveniência**. A API registra a revisão do leitor,
o hash `mxif` e o snapshot do vínculo. Totais gerais, precisão, passes-chave
e cruzamentos continuam no contrato já existente do MatchStats. Zero
publicado indica um valor lido no save. Valores inválidos ou indisponíveis
permanecem ausentes.

O Atlas publica tabelas completas quando o valor é menor ou igual ao de
tentativas e a porcentagem inteira gravada no save corresponde à divisão
truncada de acertos por tentativas. A taxa da ficha usa uma casa decimal.
Nos saves reais consultados, todas as tentativas observadas resultaram em
acertos. A regressão de quatro acertos em seis tentativas usa dados sintéticos.

Na primeira varredura da versão atualizada, `fc26_save_passes` recebe os
campos ligados à posse. Uma posse já gravada ganha os passes quando o mesmo
bloco `mxif` ainda estiver disponível. Saves que divergem nos passes da mesma
partida ficam sem nova publicação desses campos. A releitura do mesmo bloco
acrescenta campos novos às observações históricas e é idempotente. A cobertura
depende dos saves disponíveis localmente, pois cada `mxif` fornece uma partida
concluída.

Em 27/11/2026, o leitor foi executado nos saves reais de Plymouth e Sheffield.
Em base isolada, o endpoint e o navegador exibiram os passes de Plymouth–
Huddersfield com o save real e sem MatchStats. Da esquerda para a direita,
o comparativo mostrou 30–30 nas enfiadas rasteiras, 3–3 pelo alto, 5–3 nos
passes que rompem linhas, 11–4 nos passes pela ponta e 1–0 nas tentativas de
tabela. O caso Plymouth–Stevenage é coberto por regressão sintética com os
valores registrados na investigação anterior.

#### Tipos de passe por jogador

A ficha expansível de cada jogador nas **Atuações** exibe, em **Passes e
criação**, enfiadas rasteiras e pelo alto completas, passes pelo alto
completos, passes de bola parada completos e passes rasteiros completos.
O contador de passes rasteiros segue o campo do save. O Atlas testa seu
limite pelo total individual de passes completos e pela conciliação desse total
com a equipe. A relação entre rasteiros e enfiadas segue sem validação de
abrangência. Os dois campos são apresentados separadamente.
O leitor fornece os campos por ID EA. Para os demais recortes, o Atlas valida
cada métrica
pela soma dos jogadores da equipe e só a associa a uma atuação confirmada
com o mesmo lado da partida. Nos passes pelo alto e de bola parada completos,
a publicação dos valores coletivos e individuais também exige que o total de
passes completos dos jogadores coincida com o da equipe. A confirmação de
atuação pode vir dos minutos registrados
no snapshot do clube gerenciado ou dos participantes do MatchStats. Assim,
os jogadores com atuação confirmada podem receber os campos mesmo quando
o MatchStats estiver ausente. Uma posição no banco do save sozinha não gera
uma atuação.

O detalhe da partida retorna `performances[].savePasses` para atuações
elegíveis. A fonte inclui revisão, hash `mxif` e snapshot do vínculo. O
valor zero permanece distinguível de um campo indisponível. A tabela
`fc26_save_player_passes` é preenchida na varredura normal, inclusive para
partidas com passes coletivos já importados quando o bloco de origem ainda
estiver disponível.

#### Comparação opcional com o Live Editor

`ATLAS_SAVE_PASSING_COMPARISON=1` no processo do Atlas ativa a coleta de
campos que já têm equivalente no MatchStats. A opção começa desativada.
Ela pode ser habilitada em uma sessão PowerShell com
`$env:ATLAS_SAVE_PASSING_COMPARISON = '1'` antes de iniciar o Atlas. Para voltar
ao padrão, retire a variável dessa sessão e reinicie o Atlas.

A leitura inclui passes tentados e completos, passes-chave, cruzamentos,
passes interceptados, passes para impedimento e enfiadas completas agregadas.
As taxas usam o mesmo cálculo de acertos sobre tentativas do MatchStats.
Os cruzamentos por jogador e os cruzamentos completos por equipe exigem
conciliação com os registros individuais. Interceptações de passe e passes
para impedimento por equipe são a soma dos jogadores quando os totais de passe
da equipe conciliam. Campo sem evidência suficiente fica ausente.

A conclusão de uma varredura com a opção ligada pode acrescentar evidência à
tabela `fc26_save_passing_comparison` enquanto o bloco de origem estiver
disponível. `GET /api/snapshots/{snapshotId}/matches/{fixtureId}` expõe
`savePassingComparison` com os valores `careerFile` e `liveEditor` lado a lado.
A ficha mostra esses mesmos valores em **Cobertura e proveniência → Comparação
de fontes dos passes**, com as duas equipes e a lista expansível de jogadores.
A comparação individual exige o mesmo ID e o mesmo clube no MatchStats
vinculado. Com a opção desligada, o comparativo fica fora da API e a coleta
para. O MatchStats segue como fonte das métricas normais da aplicação.

Em uma instância isolada, Wycombe–Plymouth (fixture `357224`, export `55`)
forneceu as dez métricas pelos dois lados, todas com os mesmos valores, e 28
jogadores com vínculo individual. A conferência cobriu a API antes de ativar,
com a opção ativa e depois de desativar. O resultado coletivo vale para essa
partida e serve de referência para novas comparações.

#### Comparação opcional de finalizações e defesa

`ATLAS_SAVE_SHOOTING_DEFENDING_COMPARISON=1` no processo do Atlas ativa a
coleta adicional. Ela começa desligada e pode ser usada independentemente
da comparação de passes. A ficha mostra os valores em **Cobertura e
proveniência → Comparação de finalizações e defesa** quando houver evidência.
A API de detalhe expõe `saveShootingDefendingComparison` com os campos
`careerFile` e `liveEditor` por equipe e por jogador vinculado ao mesmo lado.

| Recorte | Campos |
| --- | --- |
| Equipe | Finalizações, finalizações no alvo, bloqueios defensivos, cortes, duelos aéreos ganhos e defesas do goleiro |
| Jogador | Finalizações, finalizações no alvo, finalizações para fora, finalizações bloqueadas, bloqueios defensivos, cortes e duelos aéreos disputados e ganhos |

Finalizações bloqueadas por jogador são calculadas com `total − no alvo −
para fora`, quando os três contadores do `mxif` são coerentes. Um campo
indisponível permanece ausente para a origem correspondente. A coleta
acrescenta um grupo ao JSON da linha de auditoria já existente, na tabela
`fc26_save_passing_comparison`, sem exigir outra tabela. A adição exige
o mesmo bloco `mxif` que validou a partida e preserva o conteúdo de passes
já gravado. O comparativo é de auditoria. Os indicadores normais e o xG
continuam nos contratos preexistentes.

Na validação isolada de Wycombe–Plymouth (fixture `357224`, export `55`), os
seis valores de cada equipe e os oito valores de cada um dos 28 jogadores
vinculados coincidiram. Na ficha, o Plymouth mostrou 17 finalizações nas
duas fontes. Owen Oseni mostrou duas finalizações, ambas no alvo, nas duas
fontes. O resultado descreve apenas essa partida.

#### Preenchimento opcional de finalizações e defesa pelo arquivo da carreira

`ATLAS_SAVE_SHOOTING_DEFENDING_FALLBACK=1` no processo do Atlas ativa esse
preenchimento na ficha de partidas sem MatchStats elegível. A opção começa
desligada e independe dos comparativos de auditoria. Ela reutiliza a mesma
linha de evidência do `mxif`, inclusive quando a varredura ainda precisa
importar os campos. Um MatchStats elegível segue como fonte principal e
preenche a ficha por inteiro assim que chega.

O preenchimento inclui finalizações, finalizações no alvo, bloqueios
defensivos, cortes e duelos aéreos ganhos. Para cada lado e métrica, o total
registrado pela equipe deve coincidir com a soma dos jogadores do save.
Finalizações no alvo exigem também a conciliação das finalizações totais.
As linhas individuais exigem atuação, minutos e lado confirmados no snapshot
do clube gerenciado. A API de detalhe expõe `saveShootingDefendingFallback`
para os times e `performances[].saveShootingDefending` para os jogadores
elegíveis, com a origem do dado. O cálculo de xG, a cobertura histórica e
os agregados de temporada conservam o contrato atual.

Na conferência binária, os cinco campos conciliaram nos 14 lados de sete
saves distintos. Só Wycombe–Plymouth também tinha MatchStats vinculado.
Defesas do goleiro permaneceram na auditoria, pois a comparação entre defesas,
chutes no alvo e gols foi inconclusiva em quatro lados da amostra.

Em uma instância isolada de Wycombe–Plymouth, o navegador mostrou 2 a 17
finalizações por equipe e `2/2` na linha de Owen Oseni, com a origem do
arquivo da carreira. Após importar o MatchStats real na base de teste, a
API voltou a usar o export vinculado e recolheu o preenchimento opcional.

#### Participação do clube gerenciado

O [leitor de participação](../../atlas/fc26_save_participation.py) usa a
contagem declarada no `mflp` e confirma o limite do bloco pelo marcador
`mglp`. O bloco registra a equipe gerenciada, a condição de titular ou
reserva utilizado, a posição, os minutos internos e o minuto interno de
entrada. O Atlas verifica o lado no `mxif`, os 11 titulares e a coincidência
do conjunto completo de IDs e minutos com a observação do jogo no snapshot.
Quando houver posição confirmada do último jogo no snapshot, o leitor também
exige que as duas posições coincidam. Um código desconhecido ou um vínculo
inconsistente mantém essa evidência indisponível.

As atuações elegíveis trazem `performances[].saveParticipation` com a origem
`fc26_save_mflp`, os hashes dos blocos e o snapshot do vínculo. Na ficha, a
seção **Participação na partida** mostra o papel e os minutos internos do
atleta. Um pareamento de substituição exige um único jogador de entrada e
um único de saída na mesma posição registrada e no mesmo minuto interno.
O vínculo é uma derivação dos registros e a tela identifica o seu método.
Contadores de carreira, como titularidades acumuladas e assistências, ainda
dependem de uma sequência comprovada de dois saves.

Em Wycombe–Plymouth, o arquivo real e o snapshot vinculado conciliam os 16
jogadores do Plymouth, com 11 titulares e cinco reservas utilizados. Os cinco
pareamentos por posição e minuto aparecem na API. O navegador exibiu a taxa
de bola parada de 0% a 50%, a atuação de Owen Oseni e a comparação das fontes.

#### Feed da carreira na Linha do tempo

O [leitor do feed](../../atlas/fc26_save_feed.py) adapta o mapeamento do Hub
em `af13616bf3f4e0d98cb17f95cf21edcc46420e69`. A leitura registra as chaves
de notícias e publicações no `mcos` e de conversas no `mvlp`. A
**Linha do tempo → Feed da carreira** mostra as categorias, a contagem de
ocorrências e os códigos do jogo. As ocorrências são chaves, incluindo
partes de mensagens e opções de resposta.

Uma partida vinculada identifica a carreira do arquivo. A varredura escolhe
o arquivo elegível mais recente pela última partida e pela modificação do
arquivo. O registro se torna visível a partir do snapshot mais recente da
carreira no momento em que o Atlas o observa. O snapshot indica o recorte
de leitura. Os códigos ficam fora dos eventos datados da Linha do tempo.
O Atlas guarda uma linha por snapshot em `fc26_save_career_feed` e expõe o
registro mais recente elegível em `saveCareerFeed` no endpoint da cronologia.

A verificação em uma instância isolada usou dois saves reais e vínculos
montados a partir dos registros de partida. O navegador exibiu cinco passes
rasteiros completos para Bradley Ibrahim contra o Bradford City, três tabelas
completas e 100% de acerto para o Sheffield United contra o Crystal Palace e
135 chaves no feed do Plymouth (9 de notícias, 25 de publicações e 101 de
conversas). Uma taxa de 66,7% com quatro acertos em seis tentativas foi
verificada por teste automatizado. Os saves da amostra tinham 100% de acerto
sempre que havia tentativas de tabela.

#### Tática gravada e limite da leitura de torneios da base

A identidade histórica de jovens deve respeitar a
[regra de IDs EA reutilizados](../player-identity.md): compartilhar o número EA
não permite herdar trajetória, atributos ou checkpoints de outro jogador.

O [leitor da carreira](../../atlas/fc26_save_career_setup.py) usa o diretório
e os campos das tabelas embutidas no save. Ele adapta o mecanismo de leitura
do Hub em `325481c596e05cca5cee15049012a216af16618d`. Uma partida concluída
vinculada pelo importador identifica a carreira e o snapshot. O clube
gerenciado gravado em `mPrV` precisa coincidir com o clube do snapshot.
Uma linha em `fc26_save_career_setup` registra a tática. A leitura do
painel exige o snapshot exato, sem carregar o estado
gravado para outros cortes. Dois arquivos empatados por modificação e com
conteúdo divergente ficam fora da importação daquele corte.

- **Elenco → Escalações e táticas gravadas**, abaixo da lista de jogadores,
  abre na folha padrão quando o save identifica uma única favorita.
  Trocar de escalação atualiza a
  lista de táticas da folha e seleciona seu único preset ativo ou, se
  houver ambiguidade, o primeiro preset salvo. Os jogadores, as funções e
  as atribuições acompanham o preset selecionado. As vagas fixas da folha
  ficam disponíveis no mesmo painel, incluindo o XI da escalação quando
  a tática muda jogadores ou posições.
- As folhas vêm de `cm_teamsheets` (`zdMM`). As
  primeiras 11 vagas trazem o XI da folha. O Atlas recupera as posições
  dos presets com o mesmo XI em ordem e exibe apenas as posições em que
  os presets candidatos concordam. Para a folha padrão, o slot do
  jogador no elenco do snapshot pode suprir uma posição ausente.
  A quantidade de vagas do banco vem do elenco capturado e é aplicada às
  demais folhas quando o XI e o bloco de banco da folha padrão coincidem
  com a captura e o restante da folha coincide com as reservas. Sem essa
  evidência, a vaga de suplente das demais folhas aparece como “Fora do XI”.
- O seletor de tática mostra os presets de `cm_mentalities`
  (`emmj`) por clube e folha. Cada preset tem formação, construção de
  jogo, altura da linha defensiva e, por posição, jogador, função e
  atribuição (foco). A formação vem do código calibrado da formação,
  independentemente do nome livre do preset. O selo “Ativa” exige
  exatamente um preset marcado na folha. Jogadores ausentes do elenco
  aparecem pelo ID EA e campos sem calibração ficam indisponíveis.

Os nomes de campos seguem o [descritor do FC 26](https://github.com/ViniMacacari/eafc-db-kit/blob/main/templates/FC%2026/fifa_ng_db-meta.xml).
Os códigos de função/foco, formação e construção de jogo foram cruzados
com os códigos de compartilhamento dos saves locais usando o
[TacticDB](https://www.fctacticdb.com/) como referência, em leitura local.
No Plymouth, `pos5role=18306` no RDM de “Padrão PLYMOUTH” corresponde a
Volante Oportunista com foco Equilíbrio. O campo de profundidade começa
em 1 e foi conferido com a altura do código de compartilhamento.
As [faixas de altura da linha](https://fifauteam.com/fc-26-tactics/)
classificam 1–30 como baixa, 31–60 como equilibrada, 61–90 como alta e
91–100 como agressiva.

O endpoint completo de Elenco e o preview `?view=roster` usam o mesmo
`saveTactics.sheets`. Registros anteriores ainda exibem os presets e
posições disponíveis e usam o elenco capturado para a escalação. A
importação normal enriquece o registro anterior ao reencontrar a mesma
partida, hora de modificação e conteúdo tático anterior. Isso permite
reprocessar um save já visto de forma idempotente. A configuração é
aquela salva no corte. A participação efetiva fica nos dados de partida.

No save vinculado ao Bradford City–Plymouth em 28/03/2026, o leitor retornou
duas escalações e dez presets.

O Atlas não usa `TcEm` como fonte de resultados da base. No corte de
29/03/2026, os números de `TcEm` coincidem com o bloco `mflp` profissional
do mesmo save e com os totais da EFL League One e da Vertu Trophy no Atlas.
Alisson Bueno soma 9 jogos e 6 gols, Flávio Brandao 7 jogos e 1 gol, e
Miloš Stepanović 1 jogo e 0 gols. O teste controlado do Hub em um torneio
5x5 também observou que `TcEm` permaneceu igual antes e depois da partida.
O leitor de tática ignora contadores que versões anteriores possam ter
gravado no mesmo registro. [Teste do torneio no Hub](https://github.com/oalangomes/ea-fc-sheffield-hub/blob/325481c596e05cca5cee15049012a216af16618d/docs/fc26-youth-5x5-reverse-checkpoint-2026-08-22.md#embedded-db-changes)

## Diagnóstico de capturas — EXT-02

`GET /api/careers/{career_id}/capture-diagnostics?snapshot_id={id}` explica a
cobertura dos dados já importados. Exige exatamente um corte positivo da
carreira indicada. Abre o banco em `mode=ro`; o produtor
`atlas/capture_diagnostics.py` usa um savepoint de leitura consistente, preserva
a transação e o `row_factory` do consumidor e não reconcilia nem importa dados.

O contrato separa dois universos:

- **Partidas no corte:** reutiliza `snapshot_fixture_evidence`, com as regras
  existentes de carreira, temporada, sequência e supersessão. Expõe estado,
  motivo, origem do detalhe e indicadores disponíveis com valor, unidade e fonte
  por campo, inclusive quando vêm do save sem MatchStats elegível. Placar de
  `fixture_observations` e contagens dos registros de minutos/notas em
  `player_match_performances` continuam identificados por snapshot, mesmo sem
  MatchStats utilizável. Zero de placar não vira ausência. Essas contagens não
  são titularidade, minutos acumulados nem uma média de notas.
- **Operação atual:** até 100 exports da carreira selecionada ou ainda sem
  carreira no workspace, priorizando os sem vínculo, e 50 falhas recentes de
  importação do workspace. Expõe status, captura, substituto, origem, contagens
  de linhas e elegibilidade no corte. Tem `asOfSnapshot=false`: não é histórico
  esportivo. Um export substituído atualmente pode continuar sendo o elegível
  de um corte anterior. Pacote sem carreira não é atribuído por proximidade.

Arquivos rejeitados pela validação de participantes completos continuam nos
eventos de erro. O diagnóstico não transforma seu conteúdo em MatchStats
completo, nem inventa números a partir de arquivos inválidos. O subconjunto
confirmado no snapshot permanece consultável. A reconciliação automática e a
revarredura usam o importador existente; não há novo vínculo manual.

Regressões com schema real cobrem ausência/parcialidade/zero, sucessor futuro,
carreira errada, conexão somente leitura, transação do chamador, limites e
prioridade de pacote antigo sem vínculo. O fluxo existente de importação foi
ampliado com conferências antes/depois de chegar o snapshot: reexport semântico,
revarredura idempotente e vínculo posterior não contaminam o corte anterior.

Consulta na cópia consistente da carreira ARGILA, corte 127, em 03/12/2026:
69 partidas (63 completas, uma parcial e cinco ausentes), 69 exports na lista
operacional (quatro sem carreira e um substituído) e uma falha registrada.
Tempo pontual: 0,531 s, sem controle de cache e sem alegação de benchmark.
Artefato local: `artifacts/perf01-2026-12-03/isolated/capture-diagnostics-127.json`.
A abertura normal das telas não dispara o diagnóstico; a interface o consulta
por ação explícita em Importações, com exportação JSON do mesmo corte.

Na validação integrada de 03/12, passaram 377 testes Windows, 371 Linux com seis
skips esperados e 46 testes frontend. Build TypeScript e paridade aprovados. As
quatro regressões de interface cobrem PT/EN/ES, zero/ausência, consulta sob demanda,
download, repetição após falha e descarte de resposta de outro corte ou rota.
A inspeção real em navegador integrado abriu Dados → Importações na cópia
isolada, confirmou o corte 127 e acionou Diagnosticar capturas. Conferiu os
estados 63/1/0/5, os quatro pacotes sem carreira, pendência/ambiguidade e o
export 43 substituído pelo 44. A separação entre operação atual e histórico
ficou explícita. A tabela preservou Rotherham (1–1, oito registros), Stevenage
(1–3, quatro) e Huddersfield (4–0, seis), apesar da ausência de MatchStats.
Luton em 12/04/2026 manteve 5–0 e 16 registros com detalhe parcial. Os rótulos
finais dizem “com minutos/com nota” para essas contagens e “Situação atual”
para o status operacional. Não houve erro no console.

O botão Baixar diagnóstico JSON produziu `atlas-capturas-1-snapshot-127.json`,
871.009 bytes, com schema v1 e carreira/corte conferidos. Evidência local:
`artifacts/perf01-2026-12-03/isolated/capture-diagnostics-browser-127.json`.
Duas revarreduras sem arquivos novos na cópia mantiveram os 69 exports e seus
vínculos, sem notificações novas. A suíte integrada protege também chegada
posterior de snapshot e reexport semântico.

O Atlas normal foi encerrado graciosamente e iniciado pelo mesmo lançador
`run.py --desktop --workspace ws_f5151a33099c`. PID 32856, API em 8765, watcher
ativo e 126 snapshots; o diagnóstico real confirmou as mesmas 69 partidas.
Hashes do registro de workspaces, configurações globais e caminho do exportador
permaneceram iguais. Log e resultado em `artifacts/perf01-2026-12-03/`.
Isso encerra EXT-02 no recorte descrito, sem produzir os exports ausentes, alterar
regras de vínculo ou encerrar os cenários nativos de EXT-01/03 e DAD-02.


## Inventário de gestão — EXT-04 · 04/12/2026

O produtor [management_inventory](../../atlas/management_inventory.py) e a CLI
[inventory_management.py](../../scripts/inventory_management.py) conferem a
persistência de um corte sem importar saves, inicializar o banco ou gerar
modelos. O resultado JSON `atlas-management-inventory-v1` tem carreira, snapshot,
data, temporada, sequência, estado e origem por bloco, campos/unidades e lacunas.
O Markdown é outra representação desse mesmo resultado.

```powershell
python scripts/inventory_management.py --database CAMINHO_DO_BANCO --career-id 1 --snapshot-id 127 --output artifacts/gestao.json --markdown artifacts/gestao.md
# Opcional: repetir --save CAMINHO_DO_SAVE para anexar layouts sem vínculo temporal.
```

O banco abre em `mode=ro` e `query_only=ON`; a leitura usa um savepoint e conserva
a transação e a fábrica de linhas do chamador, inclusive em erro. O snapshot
precisa pertencer à carreira. A ferramenta protege banco, WAL/SHM/journal e
saves contra sobrescrita por JSON/Markdown, inclusive por aliases existentes.
Verifica tamanho, mtime e identidade do arquivo durante a leitura de cada save.
Arquivos de até 64 MiB são lidos; layouts inválidos/ambíguos recebem estado
explícito, sem publicar campos parciais ou converter valores.

### Fontes normalizadas e unidades comprovadas

| Bloco | Campos/identidade | Unidade e regra de corte |
| --- | --- | --- |
| Lesões | `roster_states.player_ea_id`, `team_ea_id`, `injury` | IDs EA observados e **código bruto**; somente o clube gerenciado no snapshot exato. Distribuição conserva null, zero e outros códigos. Não produz diagnóstico, início, duração ou previsão de retorno; código zero não comprova disponibilidade física completa. |
| Academia | `youth_player_states.player_ea_id`, `overall`, `potential` | ID EA e ratings importados no snapshot exato. `registeredRows` conta registros do cadastro exportado, que pode incluir promovidos; não é o total de jovens ainda na academia. Não mede partidas juvenis nem prova identidade histórica. Reutilizar [identidade](../player-identity.md) e [FUT-03](p09-base-transicao.md) para trajetória e fase. |
| Tática | `tactics[].name`, `presets[].name`, `players[].playerId`, `players[].position` | Textos, ID EA e posição da vaga **gravada**. Reutiliza `snapshot_save_career_setup` no snapshot exato; não busca um preset antigo quando o corte não tem registro e não afirma execução em partida. |
| Feed | `records[].category`, `key`, `count` | Categoria, chave de conteúdo e ocorrências. Reutiliza `snapshot_save_career_feed`, com último registro elegível por carreira/sequência/ID e sua data de observação explícita. Não é texto de notícia, data do evento ou interlocutor. |
| Histórico do técnico | Sem família normalizada importada | `not_imported`; não inferir histórico a partir de nomes de clube, fixtures ou resultados do Atlas. |
| Pré-contratos | Sem família normalizada importada | `not_imported`; contrato atual e `precontract_months` da configuração Atlas não comprovam uma contratação futura no jogo. |

Estados: `available` para os leitores existentes, `partial` para códigos de
lesão, `observed_registration` para cadastro da base, `not_imported` para as
famílias sem normalização, `no_rows` quando não há linhas e `missing_schema`
quando falta a tabela. Ausência de linhas não é comprovação de estado vazio
no jogo. Payload persistido inválido fica `invalid_persisted_payload`, não
silenciosamente ausente. O catálogo esportivo DAD-01 mantém suas próprias
483 definições; este inventário não adiciona indicadores ou consumidores à API.

### Layouts brutos: IDs conhecidos, significados ainda não calibrados

A descoberta reutiliza o diretório limitado de `fc26_save_career_setup` e os
nomes operacionais do catálogo do Hub, revisão
`325481c596e05cca5cee15049012a216af16618d`, consultado na cópia local. Os nomes
herdados são pistas para investigação. Não comprovam o significado dos campos
FC26: `fvtG` é chamado de `career_playerlastgrowth`, e não prova por si uma
família de lesões; `TcEm` já coincidiu com contadores profissionais.

Cada save anexado conserva nome e SHA-256, com **`snapshotId=null` e
`temporalBinding=unverified`**. Não é associado ao corte por mtime, clube ou
última partida. Para cada campo o relatório registra ID, tipo, bit inicial e
largura, mas **`meaning`, `unit` e `identityTransform` ficam null**. Não aplica
`+1`/`-1`, época de data, moeda, salário semanal ou duração a valores desconhecidos.
Tabelas presentes com zero registros ficam `empty_table`, diferentes de
`missing_table`; com registros válidos, `layout_only`. Layout não vira fato
histórico, mesmo quando o save tem uma partida conhecida.

Nos sete saves indicados em `EA SPORTS FC 26/settings`, os layouts das cinco
tabelas foram estáveis. São **62 campos** no total; a lista de IDs abaixo é
mecânica e todas as unidades/transformações continuam não mapeadas:

| Tabela | IDs dos campos |
| --- | --- |
| `fvtG` | moUA, mrDQ, MyTm, ykFq, jZjq |
| `zgrE` | HBwC, jpwC, vSuE, EBvI, cxMK, vojK, tyaM, npBO, NouO, uQOP, zjtP, aQrQ, XBwS, edBU, BOIU, NJUU, FHUc, JMld, mCXg, XjNj, EwYk, Yyym, JkVn, zhaq, aiyv, IoBz, VnHz |
| `gllz` | aebA, gtzA, AmgE, AinI, kroL, bmPU, MnnZ, gkLa, dcdd, TzCf, eaff, Synf, mCXg, nrPh, Jhti, pSzm, EpLn, KhTp, ykFq, Ijhr, bptr, SHDu |
| `IOmq` | SLEA, vYeO, Ihti, ykFq, Otjv |
| `TcEm` | MERA, nVWT, ykFq |

No arquivo mais recente, os registros declarados foram 21.471 em `fvtG`, dois
em `zgrE`, zero em `gllz`, 16 em `IOmq` e sete em `TcEm`. Entre os sete arquivos,
`gllz` variou de zero a 65 e `TcEm` de zero a oito; tabelas vazias foram observadas
realmente, sem afirmar ausência universal de pré-contratos ou jogos juvenis.

### Aceite observado e lacunas restantes

Cópia consistente já existente de 22,26 GB, carreira 1; nenhuma nova cópia do
banco ou reimportação foi necessária:

| Corte | Linhas do elenco gerenciado / código observado | Cadastro juvenil importado | Tática | Feed elegível |
| --- | --- | --- | --- | --- |
| 7 | 28 / zero em todas | 8 | Sem registro exato | Sem registro |
| 119 | 32 / zero em todas | 14 | Duas escalações, dez presets no próprio corte | 135 ocorrências, 86 chaves; observado no 119 |
| 127 | 33 / zero em todas | 16 | Sem registro exato | 121 ocorrências, 67 chaves; observado no 126, em 01/05/2026 |

A candidata reproduziu os três JSONs integrais e os Markdown, com os sete
layouts anexados ao último relatório. Sete novas regressões cobrem isolamento
de carreira/corte/clube, null/zero, feed anterior sem tática emprestada, transação
e fábrica de linhas, payload inválido, layout truncado/ambíguo, tabela vazia,
limites de campo e proteção dos arquivos de entrada. Passaram **494 testes
Windows** e **488 Linux com seis skips esperados**. Os sete saves conservaram
SHA/tamanho/mtime; tamanho/mtime do banco e as 1.695 entradas do cache da Comissão
na cópia também permaneceram iguais. Sem novas chamadas IA, geração de modelos,
interface ou ciclo nativo no jogo alegados.

Artefatos privados: `artifacts/ext04-2026-12-04/`, com `candidate-cut-{7,119,127}.json`
e `.md`, descoberta de layouts, preservação, validação real e logs. O inventário
é utilizável; **EXT-04 continua como pesquisa condicionada** para semântica,
IDs, unidades e estados dos campos novos. Precisam ser comprovados diagnóstico
e datas de lesão, identidade/datas do técnico, jogador/destino/datas/moeda e
estado dos pré-contratos, além da fonte real de resultados da academia. Não
publicar esses significados em produto nem ativar inferências pela presença de
um cabeçalho. DAD-02 mantém os cinco pares reais faltantes e não bloqueia este
inventário.


## Conferência por campo entre save e MatchStats — EXT-03 · 04/12/2026

A CLI [audit_save_fields.py](../../scripts/audit_save_fields.py) usa
[save_field_parity](../../atlas/save_field_parity.py) para gerar JSON
`atlas-save-field-parity-v1` e Markdown com valores, unidades, cobertura,
diferenças e motivos por campo. O relatório é de auditoria, sem substituir
as fontes esportivas da aplicação.

```powershell
python scripts/audit_save_fields.py --database CAMINHO_DO_BANCO --career-id 1 --snapshot-id 14 --save CAMINHO_DO_SAVE --output artifacts/paridade.json --markdown artifacts/paridade.md
# Repetir --save para outros arquivos da mesma conferência.
```

O banco é explícito: carreira ID 1 no histórico Sheffield não é a carreira
ID 1 do workspace Plymouth. A saída registra o caminho do banco; o snapshot
precisa pertencer à carreira. Um save é vinculado somente quando uma única
fixture concluída observada no corte coincide em data, mandante, visitante e
placar. O export passa por `detailed_match`, com carreira, temporada, sequência
e supersessão avaliadas no corte. IDs de snapshot fora da ordem cronológica
não modificam essa regra.

São reutilizados `read_saved_match`, `decode_save_possession`, os coletores
opcionais de passes/finalizações/defesa e `read_saved_participation`. Os
argumentos explícitos do decoder valem apenas para os valores em memória desta
auditoria. **Não são ativadas** `ATLAS_SAVE_PASSING_COMPARISON`,
`ATLAS_SAVE_SHOOTING_DEFENDING_COMPARISON` ou
`ATLAS_SAVE_SHOOTING_DEFENDING_FALLBACK`; seus estados efetivos no processo da
CLI ficam registrados. Nenhum importador, varredura, provedor ou modelo é
executado. Os indicadores normais e a fórmula de xG permanecem intactos.

### Universo e comparação

| Grupo | Campo e cobertura |
| --- | --- |
| Passes | Dez campos declarados por equipe/jogador: passes, completos, taxa, interceptados, impedimentos, passes-chave, cruzamentos tentados/completos, taxa e enfiadas completas incluindo pelo alto. Reutiliza limites, somas e taxas dos produtores existentes; campo rejeitado não vira zero. |
| Finalizações/defesa | Seis campos por equipe e oito por jogador, reutilizando os cinco campos de fallback e os extras da auditoria. Não significa que o fallback tenha sido ativado. |
| Participação | Estado direto do MFLP, minutos internos, posição gravada e entrada. Não calcula diferenças de acumulados para inventar titularidade, gols ou aparições. Saltos e resets dos totais de titularidade não alteram o resultado. |

A identidade do jogador usa ID EA e **lado observado no export**, não clube
cadastral nem índice zero como sinônimo de mandante. IDs duplicados, equipes
incompatíveis, menos de onze participantes por lado ou participante do export
sem correspondência no lado do save impedem publicar a comparação.
Somente participantes do MatchStats elegível recebem linhas individuais de
passes/finalizações/defesa. Slots adicionais do MXIF ficam em
`unconfirmedSaveSlotIds`, sem virar atuações. O conjunto MFLP é conferido
separadamente: diferenças de participantes ficam explícitas, com a união dos
IDs e ausências por fonte. O relatório não deduz pares de substituição.

Estados por campo: `equal`, `different`, `missing_save`, `missing_matchstats`,
`missing_both` e `invalid_value`. Zero permanece valor. Não finitos ficam
explicitamente inválidos, com origem identificada e JSON serializável, sem
serem promovidos a ausência normal. A diferença numérica usa os valores
fornecidos pelos produtores; para percentuais, a unidade é **pontos
percentuais**, conservando o arredondamento já feito em cada produtor.

Os minutos internos do MFLP não são declarados equivalentes ao relógio do
MatchStats: `comparableDefinition=false`, estado `not_comparable` e motivo
`different_clock_basis`, mantendo ambos os valores e a diferença numérica.
Função e posição gravada ficam `no_counterpart`; posição cadastral não é
substituto de posição de atuação. Entrada não se aplica a titulares
(`not_applicable`). Se o MFLP não for válido ou não corresponder ao clube
selecionado, sua ausência/inconsistência permanece explícita. `save_only`
registra valores coletivos sem export elegível; não prova paridade individual.

### Resultado real, distinto da abrangência das regressões

No banco histórico de 2.243.694.592 bytes, carreira 1/corte 14 em 01/10/2025,
**Sheffield United–Crystal Palace**, fixture **1593**, export **6**, foi o
único par elegível entre os sete saves disponíveis. Arquivo:
`CmMgrC20261111145411197`; MXIF
`f101af61a36d7ef87a886c7cc675f546ad3176e15a1be7ee9889d958ef1316bf`.

| Grupo e recorte | Valores iguais | Indisponíveis nos dois lados |
| --- | --- | --- |
| Passes, duas equipes | 19 | 1 |
| Passes, 24 participantes | 213 | 27 |
| Finalizações/defesa, duas equipes | 12 | 0 |
| Finalizações/defesa, 24 participantes | 192 | 0 |

São **436 valores iguais**, sem divergência nos contadores comparáveis, e
**28 taxas indisponíveis**: 22 de cruzamentos e seis de passes. Não foram
preenchidas com zero. Dezesseis slots do save não foram confirmados como
participantes pelo export. A participação contém onze atletas do Sheffield:
todos com **90 minutos internos no save e 96 no MatchStats**, diferença
numérica −6 sem equivalência de relógio estabelecida. Há onze linhas
`not_comparable`, 22 `no_counterpart` e onze `not_applicable`, totalizando
508 linhas no relatório, sem apresentar 508 comparações equivalentes.

Dos outros seis saves, quatro não têm fixture correspondente nesse corte e
dois não passam pela identidade estrutural de partida. O controle negativo
na cópia Plymouth, carreira 1/corte 127, não associou nenhum dos sete arquivos,
mesmo com o mesmo número de carreira. As três flags estavam desativadas no
processo da conferência; os arquivos de save conservaram SHA/tamanho/mtime,
e ambos os bancos conservaram tamanho/mtime. Nenhuma nova cópia de banco,
reimportação ou alteração do workspace ativo foi necessária.

Nove regressões novas cobrem campo divergente, fonte de um só lado, zero,
taxa indefinida, valores inválidos, troca dos índices das equipes/mando,
identidades, corte/supersessão/temporada, fixture ambígua, transação, saltos e
reset de acumulados ignorados, trocas simultâneas sem par inventado e CLI
JSON/Markdown com proteção das entradas. A regressão preexistente de
participação continua verificando minutos, conjunto completo e pares
ambíguos. Passaram **503 testes Windows** e **497 Linux com seis skips
esperados**, na candidata isolada. A candidata reproduziu integralmente o
JSON real e seu Markdown. Casos sintéticos não são novos pares reais.

Artefatos privados em `artifacts/ext03-2026-12-04/`: relatórios da candidata
histórica e do controle Plymouth, preservação, descoberta e logs das baterias.
**EXT-03 continua em homologação** para outros pares reais, mando fora,
substituições e limites de layout, além de eventual normalização comprovada
dos relógios. As conferências anteriores de Wycombe continuam históricas;
não foram reexecutadas nem somadas como nova amostra. DAD-02 mantém suas
cinco células faltantes: nenhuma equivalência de xG é estabelecida aqui.

## EXT-05 — inventário do contrato de snapshot e fontes do save · 07/12/2026

O [contrato ativo v1.2.0](../../schemas/FC26_CareerTracker_Snapshot_Contract_v1.2.0.json)
e o `SnapshotValidator` foram confrontados com os leitores `fc26_save_*`
existentes. Este é um inventário da implementação: não houve nova extração de
save, criação de pacote, ingestão ou homologação de substituição do Lua.

O mínimo estrutural contém **quatro arquivos obrigatórios e 25 colunas de
cabeçalho**. Esse número não mede cobertura semântica nem quantidade de valores
de negócio recuperados. Nenhum dos leitores revisados produz integralmente um
desses quatro arquivos como snapshot independente.

| Arquivo obrigatório | Colunas | Aproveitamento existente | Lacuna para produzir o arquivo completo |
| --- | --- | --- | --- |
| `career_metadata.csv` | 2: `key`, `value` | A estrutura chave/valor já tem contrato. O vínculo atual dos complementos usa carreira/corte previamente importados. | Decodificação independente dos valores que identificam a carreira, temporada e data atual; escrever dois cabeçalhos não fornece esses valores. |
| `players.csv` | 9 | `fc26_save_playstyles` lê `player_id` pelo campo `ykFq`, máscaras de traits e, quando presentes, nascimento/nacionalidade. | `display_name`, `team_id`, `overall`, `potential`, `primary_position_id`, `primary_position`, `player_join_team_date_raw` e `player_join_team_date` não são fornecidos como linha completa por esse leitor. Traits e identidade parcial não comprovam os atributos atuais. |
| `teams.csv` | 7 | `fc26_save_career_setup` confirma um `team_id` gerenciado, condicionado às equipes da fixture. | Estado global de clubes: `team_name`, `league_id`, `domestic_prestige`, `international_prestige`, `profitability` e `club_worth`, além da população completa de IDs. |
| `rosters.csv` | 7 | Os presets gravados fornecem IDs de jogadores do XI e o clube gerenciado; complementam `player_id`/`team_id` nesse escopo. | Relações globais, `jersey_number`, `teamsheet_slot_raw`, `teamsheet_slot_label`, `primary_position_id` e `primary_position` no contrato do elenco. A posição da vaga tática não deve preencher posição natural nem ser tomada como slot do elenco exportado. |

O manifest exige `schemaVersion`, `snapshotId`, `status`, `career` e `ordering`.
A identidade temporal precisa de `career.fingerprintCandidate`, `seasonIndex`,
`careerDate` e `careerDateSort`; a ordenação exige temporada/data, contagens de
fixtures concluídas gerenciadas/globais, `exportedAtUtc` e `snapshotId`. A data
atual da carreira e a temporada não podem ser deduzidas do último jogo ou do
mtime do save. O instante da exportação pode ser gerado pelo extrator, mas não
substitui a data da carreira. Os leitores revisados ainda não estabelecem esse
conjunto de forma independente do snapshot Lua.

Além do mínimo obrigatório, o contrato espera cinco arquivos de funcionalidades:
`fixtures.csv`, `managed_team_matches.csv`, `season_stats.csv`,
`match_ratings.csv` e `managed_team_match_players.csv`. MXIF/MHAM e os leitores
de participação, posse e comparação recuperam complementos de uma partida;
isso não produz calendário global nem acumulados de temporada por competição.
Contratos/salários/prazos, empréstimos e academia também integram o aceite de
EXT-05, embora seus arquivos sejam opcionais no validador estrutural. Fontes
normalizadas já importadas no Atlas podem servir de controle, mas não de
produtor independente do save. Reutilizar o [inventário EXT-04](#inventário-de-gestão--ext-04--04122026)
para os layouts de gestão ainda sem semântica comprovada.

O próximo incremento depende da calibração dos campos de identidade temporal
e das tabelas de jogadores, clubes e vínculos. Reutilizar `_career_tables`,
leitores delimitados, máscaras/IDs e conferências já existentes; não criar um
segundo parser para os blocos conhecidos. Só materializar famílias cuja
identidade, significado, unidade e população estejam comprovados, sem preencher
ausências com zero, copiar valores do banco para simular a fonte ou reduzir a
versão do contrato. A aprovação estrutural de um pacote não constitui paridade funcional.

O gate de liberação permanece: ingestão genuína em base isolada e comparação
do mesmo recorte entre fontes, cobrindo identidade, calendário, elenco,
contratos, empréstimos, base e temporada por competição, em carreiras e
temporadas distintas. [EXT-03](#conferência-por-campo-entre-save-e-matchstats--ext-03--04122026)
mantém seus próprios pares reais e limites; MatchStats continua complementar.
Nenhuma flag de fonte ou caminho de importação foi alterado nesta etapa.

Conferência documental: lista e contagem das colunas confrontadas com o JSON
do contrato e campos do manifest com o validador; leitores existentes revisados
por responsabilidade. Inventário privado em
`artifacts/ext05-contract-inventory-2026-12-07/contract-inventory.json`, identificado
como inventário de implementação, com `ingestionExecuted=false` e
`replacementReleased=false`. **EXT-05 continua como pesquisa condicionada**:
o inventário obrigatório foi concluído, a decodificação completa e sua paridade
ainda não foram demonstradas.
