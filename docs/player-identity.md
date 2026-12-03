# Identidade de jogadores e IDs reutilizados

O FC26 pode reutilizar o ID EA de um jovem dispensado. Esse número identifica
um registro do jogo; não comprova que todas as observações da carreira pertencem
à mesma pessoa. `entities` também conserva essa chave técnica histórica.

## Regra de leitura

`atlas/player_identity.py::player_identities` resolve, em lote, a identidade de
cada ID no snapshot escolhido. Lê `player_states` e `youth_player_states` da
mesma carreira, ordenados por `import_sequence,id`, incluindo somente os cortes
até o snapshot selecionado. Uma contradição no nome normalizado, nascimento
(`birthdate_raw`) ou nacionalidade inicia um novo período de identidade.

A chave exposta em `identity.key` combina carreira, ID EA e primeiro snapshot
desse período. Os campos `firstSnapshotId`, `firstCareerDate` e `reusedEaId`
explicam a origem e a separação. IDs EA nos links e exports permanecem iguais;
é o snapshot do link que determina a pessoa consultada.

- Acentos, caixa e espaços do nome são normalizados.
- Ausência em um snapshot, mudança de clube, promoção, posição, GER ou POT
  não inicia outra identidade.
- Campo ausente não apaga evidência anterior. Um registro incompleto não une
  duas datas de nascimento diferentes.
- A comparação é conservadora: uma alteração substantiva de nome ou
  nacionalidade também separa períodos. Identidades com todos os campos
  exportados iguais continuam indistinguíveis; não há identificação inventada.
- A data inicial é a primeira observação da nova identidade, não uma data
  presumida de nascimento no jogo ou de contratação.

## Consumidores protegidos

- **Base:** os dois checkpoints diários são escolhidos depois de separar a
  identidade. A primeira partida profissional também exige nome compatível e,
  quando o ID foi reutilizado, data igual ou posterior à primeira observação.
- **Relatório de desenvolvimento da base:** perfil e trajetória usam somente
  o período selecionado. A identidade integra os fatos que determinam o cache
  do relatório, invalidando a reutilização de análises com fatos antigos.
- **Perfil:** evolução importada, estatísticas históricas e MatchStats detalhado
  respeitam esse período. Partidas carregadas de datas anteriores são excluídas;
  movimentos na fronteira da troca de identidade não viram transferências do
  novo jogador. Overlays manuais legados sem snapshot de origem ficam fora do
  perfil de IDs reciclados porque sua atribuição seria ambígua.
- **Evolução de atributos:** comparações e detalhes mensais começam na primeira
  observação da pessoa selecionada; o ocupante anterior não vira baseline.
  No grupo da temporada, uma linha por ID representa a última identidade
  observada até o corte; o histórico anterior continua consultável em seu corte.
- **Relatórios mensais:** cada mês resolve sua identidade e reinicia a comparação
  quando a pessoa muda, mantendo os nomes históricos dos meses anteriores.
- **Plano manual da base:** aparece apenas quando seu snapshot de origem pertence
  à identidade consultada. O esquema legado tem um plano por carreira/ID; tentar
  substituir o plano de outra pessoa é recusado e preserva suas revisões. Criar
  planos independentes para ambos exigiria evolução desse contrato.

Os snapshots e exports não são reescritos. Não é necessário reimportar ou
apagar a carreira. Esta proteção não migra a chave técnica `entities`.
Um consumidor novo que atravesse snapshots deve aplicar a mesma resolução,
em vez de assumir identidade estável por `ea_player_id` ou `entity_id`.

## Estimativas derivadas e recálculo

`PlayerDynamicsService` também separa identidades: a nova pessoa não recebe o
delta anterior, lesão ou recuperação do antigo ocupante do ID. Evidências de
partidas e minutos anteriores ao período da nova identidade ficam fora do
cálculo. O estado seguinte da mesma pessoa pode usar o delta já corrigido.
Valor de mercado e salário estimado são calculados por `PlayerFinanceService`
a partir desse estado; não existe um segundo cache persistido de valores a
apagar. Salários importados de contratos continuam sendo observações.

Os estados corrigidos guardam `identity` e
`identityVersion=recycled-player-estimates-v1` em `breakdown_json`. O cache de
desempenho detecta estados reciclados sem essa revisão e refaz apenas essas
linhas, em ordem cronológica. O identificador global e as sementes do modelo
permanecem iguais, preservando as estimativas dos outros jogadores.

Para revisar todos os estados persistidos afetados de uma carreira:

```powershell
python scripts/recalculate_reused_estimates.py --database "CAMINHO_DO_BANCO_ATIVO" --career-id 1
```

A prévia é somente leitura. Para aplicar, encerrar o Atlas e repetir com
`--apply`. O script salva primeiro um JSON com todas as colunas dos registros
originais em `artifacts/player-identity-repair/`, valida essa cópia e executa o
recálculo em uma única transação. Triggers temporários restringem os pares
snapshot/jogador permitidos; um authorizer impede alterações em outras tabelas
de dados. Uma tentativa fora do escopo ou identidade divergente causa rollback.
Também recusa sobrescrever registros que mudaram desde a prévia. A cópia JSON
é uma recuperação dos registros alterados, não um backup integral do banco.

Esse recálculo usa as entradas contextuais já existentes no corte. Não gera
temporadas, ligas ou estatísticas mundiais para preencher caches históricos
ausentes. No ARGILA auditado, os 17 IDs reciclados não tinham linhas em
`atlas_simulated_player_stats`; o recálculo necessário era dos estados de
desempenho e condição. O JSON de resultado informa quais valores numéricos
mudaram e quais foram recalculados sem mudança; repetir a prévia após a
correção deve retornar zero pendências. Reiniciar o Atlas carrega a proteção
para os próximos snapshots.

## Evidência e verificação

Em 02/12/2026, consulta somente leitura ao workspace ARGILA, carreira 1,
snapshot 127 (data do jogo 28/06/2026), encontrou 11 IDs reciclados entre os
16 jovens atuais. Exemplo: `460011` era Gabriel Simpson no snapshot 56
(30/10/2025, GER 56/POT 59, nascimento bruto 155436, nacionalidade 198) e
agora é Raúl Vargas (GER 60/POT 85, nascimento 155770, nacionalidade 83).

Executando as consultas corrigidas no banco real, Raúl retornou apenas o
checkpoint 127, trajetória da Comissão com uma observação e baseline de
atributos no próprio snapshot 127, com delta ausente. Consultar o corte 56
continuou retornando Gabriel e seus checkpoints históricos. Foi uma execução
direta do código novo, sem reiniciar ou alterar o servidor em execução.

No recálculo autorizado em seguida, foram corrigidos 522 registros persistidos
de 17 IDs reutilizados, em 68 snapshots: 57 registros tiveram mudança numérica
e os demais mantiveram os números após novo cálculo. A operação levou 612,413 s
e salvou todas as linhas anteriores em
`artifacts/player-identity-repair/reused-estimates-20261202T225815547352Z-before.json`.
O authorizer e os guards limitaram as escritas à tabela de estados derivados
e aos pares previamente listados. A auditoria posterior conferiu as identidades
dos 522 registros e encontrou zero pendências. Os primeiros estados de novas
identidades não tinham `previousDelta` herdado.

O Atlas foi reiniciado no workspace ARGILA e as APIs da Base e do perfil de
Raúl foram conferidas no servidor atualizado, incluindo a identidade do estado
usado pelo cálculo financeiro. As avaliações dos 11 jovens atuais também foram
recalculadas: valores de mercado e salários arredondados permaneceram iguais.
O comparativo completo fica em `artifacts/player-identity-repair/verification.json`
e o resultado por registro em
`artifacts/player-identity-repair/reused-estimates-20261202T225815547352Z-result.json`.
Na árvore verificada, a suíte completa passou com 340 testes.

Regressões executáveis:

```powershell
python -m unittest tests.test_reused_estimate_repair tests.test_player_identity tests.test_squad_finance tests.test_youth_development_report tests.test_youth_development_plans tests.test_player_attribute_reports tests.test_monthly_reports -q
```

Os testes usam dados isolados: troca de pessoa, homônimos, campos ausentes,
ausência intermediária, acentos, corte anterior/importações no mesmo dia,
perfil e estatísticas, atributos, relatórios, proteção do plano manual, recálculo
sem herdar lesão/delta, cadeia temporal corrigida, idempotência, preservação de
jogadores alheios, cópia de recuperação e rollback em escrita fora do escopo.
Após atualizar o código, reiniciar o processo do Atlas carrega as novas regras.

## Reconciliação de histórico e movimentos — DAD-04

O perfil passa a mesma `import_sequence` selecionada às opções de temporada,
transferências e empréstimos. Data da carreira sozinha não basta: duas
importações do mesmo dia podem trazer movimentos diferentes. O caminho
automático exclui overlays manuais, mantém acordos observados distintos de
mudanças de clube derivadas e conserva fonte/status. Não reescreve snapshots.

A diferença entre clubes não gera transferência quando um empréstimo liga os
dois clubes em qualquer direção nos snapshots comparados: isso cobre tanto a
ida quanto o retorno. Uma contradição de identidade entre os dois registros do
ID também impede confirmar uma transferência. Nome de clube diferente com o
mesmo ID não é movimento. Nome vazio não contradiz o nome conhecido; acentos,
caixa e espaços são normalizados. Mudança substantiva de pessoa continua
conservadora conforme a regra de identidade acima, sem unir homônimos.

Esta conferência de DAD-04 reutiliza também os contratos existentes: promoção
não troca identidade; clube e temporada definem estações, com aliases de nome
compartilhando o ID; estatísticas oficiais usam a última observação por
carreira/temporada/ID de competição/clube representado, sem somar snapshots do
mesmo acumulado. Evolução mensal conserva seus estados históricos. O relatório
de atributos reinicia o baseline de temporada ao mudar `season_index`, sem
transportar o ganho inteiro da temporada anterior para a nova.

Valor de mercado contextual de um movimento usa somente o ponto de evolução
mais recente na data do movimento ou antes dela. Sem ponto anterior, retorna
indisponível; não usa uma observação futura por ser mais próxima. Esse valor
continua uma estimativa contextual, não uma taxa de transferência confirmada.

### Aceite de 02/12/2026

`tests/test_data_history_reconciliation.py` acrescenta quatro cenários integrados
com o schema SQLite real e produtores reais de perfil/identidade/movimentos/
atributos. As dependências de mídia e modelos são dublês explícitos; não são
alegadas como execução real de estimativas. Cobrem jovem → promoção → empréstimo
→ retorno → temporada seguinte, aliases de nomes/competição, mesmo ID de clube,
reuso de ID por outra pessoa, data do movimento e atualização posterior no
mesmo dia. Um movimento só aparece no corte em que foi observado; o retorno
não vira negociação. A amostra inclui dois índices de temporada e regressões
históricas de JSON. Os casos anteriores de promoção, aliases, ID reciclado e
limites de contrato continuam executados.

**357 testes Python Windows aprovados**, além da suíte Linux (351 aprovados e
seis skips esperados de proteção Windows). O frontend não mudou neste item.
No banco real ARGILA, snapshot 127, a consulta somente leitura encontrou **17
movimentos derivados/observados**, **8 empréstimos** e **6 candidatos de sequência
academia/elenco**. Foram resolvidas 22 identidades, uma com ID reciclado; por
isso candidatos não são contados automaticamente como promoções da mesma
pessoa. Nenhum evento consultado usa observação posterior ao corte ou overlay
manual. Evidência local: `artifacts/dad04/live-validation.json`.

O banco ativo contém **126 snapshots, todos da temporada de índice 1**. A
transição de temporada foi validada em fixture integrada, não em uma virada
real do FC26 nesta sessão. Não se afirma recuperação de um evento que o jogo
não exportou. Se empréstimos não estiverem registrados nos dois checkpoints,
a mudança de clube mantém a origem derivada e não comprova preço ou motivo.

### Ampliação para a Comparação — DAD-04

A auditoria posterior encontrou um consumidor ainda fora da proteção: a
Comparação consultava evolução e atuações somente por ID EA. Em fixture com
um ocupante anterior de GER 40 e a pessoa atual de GER 70, publicava duas
observações de evolução; o ganho de 30 pontos não pertencia à pessoa atual.

`player_comparison` agora resolve as duas identidades em lote. O perfil aplica
`identity.includes` antes de calcular deltas. As atuações carregadas de outro
ocupante são excluídas pela identidade do snapshot, data da partida e
compatibilidade dos campos de identidade disponíveis; a consulta de MatchStats
reutiliza o filtro `identity` já existente em `detailed_player_matches`.
`profile.identity` explica o limite. Não há alteração nos atributos atuais ou
na referência de crescimento; suas fontes continuam separadas conforme DAD-06.
A resolução também aceita bases reduzidas sem tabela opcional de jovens, sem
inventar observações de academia.

A regressão integrada inclui um MatchStats antigo com 99 gols e o registro
atual com um: a Comparação conserva somente a atuação atual, uma observação
para a nova pessoa e delta indisponível. Não transforma esse histórico em
crescimento de um único jogador. A suíte completa passou **365 testes Windows**
e **359 Linux + seis skips esperados**; o cenário ampliado de MatchStats também
passou em execução dirigida.

No corte real 127 foram identificados dois profissionais com ID reciclado:
**Issa Mane (460005)** e **Alisson Bueno (460038)**. As consultas da Comparação
foram executadas somente para leitura, com a mesma identidade do resolvedor.
Issa mantém a primeira observação no snapshot 66, em 02/12/2025, e ganho de
GER 59 → 61; o ocupante anterior não participa da evolução ou da amostra.
Evidência: `artifacts/dad-final/comparison-and-catalog.json`.
