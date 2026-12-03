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
