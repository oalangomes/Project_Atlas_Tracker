# ARGILA · Preparação da recuperação seletiva no corte 157

## Estado operacional em 14/12/2026

O Atlas usa SQLite A, workspace `ws_f5151a33099c`, carreira 1,
Plymouth Argyle. O corte 157 corresponde a 01/11/2026 na carreira,
com sequência de importação 156, 156 snapshots e 40 comprovantes
armazenados. O pacote original foi validado no diretório de importados,
ID `20261214T145941Z-c9f10f011e6bfff3`, SHA-256
`8246aba2e5d519876cb7d255ed55fdaf7bffc7355d10d2292135fe4c885d6e4c`.

O watcher estava ativo e avançou nas sondagens, com fila `ready` vazia.
O JavaScript servido correspondeu ao arquivo do checkout. A consulta
da Comissão para a fixture 468240 no corte 148 devolveu um relatório
publicado com estado `ready`. O status contabilizou 88 exports MatchStats,
dos quais 83 vinculados e cinco pendentes.

A limpeza de 11/12 recuperou **19.504.705.536 bytes em C:**,
medidos antes e depois, pela remoção dos 61.345 arquivos e 3.284
diretórios vazios autorizados. Os dois arquivos de proveniência MatchStats
e os três saves selecionados permanecem em seus caminhos. O ZIP privado
abriu com índice e CRC válidos, e seu SHA-256 coincidiu com o registro da
limpeza. Os cinco arquivos retidos, o backup independente do corte 151
e os três arquivos de reversão anteriores tiveram seus SHA-256 reconferidos.
As configurações dos workspaces, o watcher e a Comissão passaram
pela inspeção. Os dois caminhos ativos de proveniência que apontam para
`artifacts/` ainda resolvem para os arquivos preservados.

A configuração de recuperação está em
`backups/atlas-storage-retirement-2026-12-11/argila-settings.json`.
Seus bytes coincidem com a configuração original do corte 148 no ZIP,
SHA-256 `38947a5c33a4a9db37c2637e88c6f86ab6db83a14226081c0e4cc670bccea561`.
O reparo de identidade usa `backups/player-identity-repair` como destino
padrão para novas execuções. Referências históricas a evidências ficam
resolvíveis pelo índice do acervo. A retirada de registros de descoberta
das bancadas permanece registrada no acervo de retenção, junto do índice
de proveniência e do manifesto executado.

## Prévia e capacidade

Duas prévias em transações somente leitura produziram o mesmo hash lógico
`56139a487e756276d43b37cdc8264482647fe9db21c4c15b5cb30da25357404a`,
com zero dependentes armazenados fora do plano.

| Família | Cortes em ordem causal |
| --- | --- |
| Mundo | 128, 129, 140, 141, 149, 150, 151, 153, 152, 154, 155, 156, 157 |
| Dinâmica | 128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 143, 140, 141, 142, 144, 145, 146, 147, 148, 149, 150, 151, 153, 152, 154, 155, 156, 157 |

A reversão cobre 450.891 estados dinâmicos, 2.412 linhas de liga,
60.575 linhas de estatísticas simuladas, quatro registros mundiais,
três comprovantes de mundo e vinte de dinâmica. A reserva para o banco
de 26.594.013.184 bytes é de 55.847.427.686 bytes em C: e
29.253.414.502 bytes em F:. Na segunda coleta, os saldos livres foram
67.957.809.152 em C:, 80.151.052.288 em D: e 58.326.560.768 em F:.
O Windows confirmou discos físicos distintos para origem, backup, undo e
bancada, respectivamente C: no disco 1, D: no disco 0, F: no disco 2
e A: no disco 3. Reconfirmar saldos na janela.

Os registros privados ficam em
`backups/atlas-storage-retirement-2026-12-11/recovery-current/`,
incluindo `preview-157.json` e `recheck-157.json`. O registro privado
`agentic-resumption/retention-check-157.json` reúne a verificação dos
arquivos preservados, do manifesto, do ZIP e do watcher. A homologação
persistente anterior foi verificada no corte 151.

## Backup independente do corte 157

A SQLite Backup API produziu o arquivo de 26.594.013.184 bytes
`D:/Atlas-ARGILA-Operational-Recovery-2026-12-11/argila-before-recovery-cut-157.sqlite3`,
SHA-256 `64a3dfafca36c8877537053f45e1d077e2d5f7495a1d083f1191254db3e28181`.
O ensaio reutilizou o arquivo de trabalho em A: com autorização do
operador. A igualdade byte a byte permitiu validar o backup no disco
de bancada antes de selar D:. O SQLite retornou `integrity_check = ok`
e zero referências inválidas. O backup 151 em D: continua disponível.

As 20 evidências publicadas no registro do Sports MCP v1 foram
rematerializadas nesse backup com as mesmas referências e revisões de
fonte. [Consultas esportivas](evidence/atlas-sports-mcp-v1-argila-157.json).

A comparação com o ARGILA confirmou igualdade das dez consultas
protegidas, incluindo exports MatchStats, resultados e acumulados do
Hub e relatórios originais. O preflight de 13:25 BRT confirmou o corte,
o pacote, o backup selado e o caminho de undo operacional livre.
Registrou margens de 11.510.432.154 bytes em C: e 28.771.156.378 bytes
em F:. Os resultados privados ficam em `operational-cross-check-157.json`
e `operational-final-gates-157.json`.

## Homologação persistente em A:

A aplicação isolada do plano levou 26 min 16 s e verificou os 60 nós
da cadeia, com zero dependentes invalidados fora do escopo. O novo
arquivo de reversão em F: registrou `committed`. A prévia de reversão
retornou `restore_ready` em 4 min 37 s.

A reversão persistente foi concluída em 9 min 41 s. Foram confirmados
os hashes das consultas observadas, o escopo original das tabelas
revertidas e os comprovantes anteriores à aplicação. O SQLite retornou
`integrity_check = ok` e zero violações de chaves estrangeiras.
O arquivo `F:/Atlas-ARGILA-Cycle11-Undo/argila-rehearsal-cut-157-undo.sqlite3`
registra `restored`, com SHA-256
`0a5b99a08d066ef7cb386d691ef491f51b780c2be2d01ba48af3c608799fcd2d`.
O resultado completo está em `rehearsal-157.json` no acervo privado.

## Janela operacional condicionada ao aceite

```powershell
$AtlasSource = Join-Path $env:LOCALAPPDATA 'ProjectAtlasTracker/workspaces/ws_f5151a33099c/atlas_tracker.sqlite3'
$AtlasSettings = 'backups/atlas-storage-retirement-2026-12-11/argila-settings.json'
$AtlasUndo = 'F:/Atlas-ARGILA-Cycle11-Undo/argila-operational-through-157-undo.sqlite3'
$AtlasPlanSHA256 = '56139a487e756276d43b37cdc8264482647fe9db21c4c15b5cb30da25357404a'
python -B -m scripts.recover_derived_states --database $AtlasSource --career-id 1 --snapshot-id 157 --settings $AtlasSettings --archive $AtlasUndo
```

1. Exigir prévia e ensaio alinhados ao corte vigente, backup independente
   validado, espaço para trabalho e undo e autorização explícita para o
   ARGILA. Registrar o listener, a identidade do arquivo, as filas, fontes de
   importação e relatórios originais. Confirmar que o novo caminho de undo
   está livre.
2. Na janela autorizada, parar o Atlas e os demais escritores pelo
   procedimento operacional. Confirmar a ausência do listener, verificar
   journals e repetir a prévia acima. Qualquer mudança de corte, identidade,
   insumos, configuração ou hash exige rever o plano.
3. Aplicar com o mesmo comando acrescido de
   `--apply --expected-plan-sha256 $AtlasPlanSHA256`. Conferir todos os
   comprovantes do escopo, zero dependentes fora do plano, `integrity_check`,
   chaves estrangeiras e igualdade de dados observados e relatórios originais.
   Reter separadamente eventuais revisões de relatórios com fontes alteradas.
4. Se for preciso reverter, manter os escritores parados e usar o comando
   com `--restore`. Com `restore_ready`, repetir com `--restore --apply`.
   Confirmar `restored` e a igualdade com os hashes e observações anteriores.
   Se houver recusa, preservar banco, evidências e arquivo de undo para
   inspeção. Uma restauração integral exige autorização própria.
5. Após o aceite, reabrir o Atlas e conferir workspace, corte, watcher,
   importação, Perfil, Comparação, Elenco, MatchStats e relatório publicado
   da Comissão. No checkout operacional, usar o interpretador confirmado
   `C:/Python312/python.exe` com
   `-B run.py --workspace ws_f5151a33099c --port 8765 --no-browser`.
   Confirmar PID novo e avanço do watcher em `/api/status`. Sondar o
   Perfil em `/api/snapshots/140/players/266886?derived=stored`,
   a Comparação em
   `/api/snapshots/140/player-comparison?first=266886&second=259677`,
   e o Elenco em `/api/snapshots/157/squad?view=roster`. Usar a fixture
   468294 para conferir placar e MatchStats e a fixture 468240,
   corte 148, para reabrir o relatório publicado da Comissão.
   [Procedimento operacional anterior](atlas-cycle11-operations.md#homologação-operacional-do-argila-no-corte-149).

## Aplicação autorizada no ARGILA

Em 14/12/2026, o operador autorizou a janela do corte 157 com o hash
registrado. Depois da homologação, uma nova prévia confirmou o corte e o
mesmo hash. O listener do Atlas foi encerrado antes da prévia offline, com
zero snapshots em `ready` e nenhuma análise automática em execução ou
enfileirada. A fila automática tinha oito resultados prontos e quatro
falhas preexistentes.

A aplicação seletiva terminou às 15:05 BRT e levou 36 min 54 s,
com os 60 nós verificados e zero dependentes invalidados fora do plano.
O arquivo `F:/Atlas-ARGILA-Cycle11-Undo/argila-operational-through-157-undo.sqlite3`
registrou `committed`. Os artefatos privados da execução incluem
`operational-offline-preview-157.json` e `operational-applied-157.json`.

Às 15:31 BRT, a validação offline confirmou o escopo aplicado, a igualdade
das dez consultas protegidas, `integrity_check = ok` e zero violações de
chaves estrangeiras. O banco ficou com 156 snapshots e 60 comprovantes.
O undo operacional tem SHA-256
`7dd59ca23a258d082c51299228ef200eac303feca33477488a633298406aaec7`.
O Atlas reabriu às 15:31 BRT com o PID 4836, no ARGILA e no corte 157.
As evidências estão em `operational-verified-157.json` e
`operational-restarted-157.json`.

O watcher avançou após a reabertura e a fila de snapshots `ready`
permaneceu vazia. O Perfil de Lorent Tolaj no corte 140 voltou a publicar
mundo e dinâmica `ready` com evidência `verified`, preservando overall
observado 73 e potencial 77. A Comparação dos dois jogadores e o Elenco
de 31 jogadores responderam. A lista de partidas no corte 157 manteve
Plymouth 2–0 Middlesbrough com MatchStats detalhado, e a Comissão
entregou o relatório publicado da fixture 468240. O JavaScript servido
manteve o SHA-256 anterior. As provas de consumidor estão em
`operational-consumers-157.json`.
