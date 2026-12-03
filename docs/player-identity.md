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

Regressões executáveis:

```powershell
python -m unittest tests.test_player_identity tests.test_youth_development_report tests.test_youth_development_plans tests.test_player_attribute_reports tests.test_monthly_reports -q
```

Os testes usam dados isolados: troca de pessoa, homônimos, campos ausentes,
ausência intermediária, acentos, corte anterior/importações no mesmo dia,
perfil e estatísticas, atributos, relatórios e proteção do plano manual.
Após atualizar o código, reiniciar o processo do Atlas carrega as novas regras.
