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
   da Comissão. [Procedimento operacional anterior](atlas-cycle11-operations.md#homologação-operacional-do-argila-no-corte-149).
