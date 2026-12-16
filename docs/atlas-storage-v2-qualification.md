# Storage v2 — autoridade, qualificação e reversão

H mantém observações estáticas deduplicadas e estados dinâmicos em ATJ/zlib
no SQLite. O launcher ativa H por workspace, através do registro de autoridade.
A Comissão nativa e os demais consumidores usam a geração publicada.

## Autoridade e consumidores

O launcher normal lê a vinculação opt-in `storage-authority.json` no diretório de dados do workspace e confere o mesmo ID no registro SQLite de autoridade. O manifesto contém `workspaceId` e o caminho absoluto `directory` do registro. Cada geração usa um arquivo próprio no mesmo volume local do registro. O workspace, a identidade de carreira e os caminhos de exportação continuam no perfil do Atlas. `/api/status` identifica a época anexada, a publicada e a necessidade de reiniciar.

O watcher de H importa snapshots em processo separado, com a mesma admissão por época e um importador persistente. H conserva um checkpoint das identidades na mesma transação do corte. O reinício reutiliza esse estado quando a sequência de cortes e hashes coincide. Uma inserção retroativa recompõe a sequência afetada. MatchStats, Hub e a Comissão permanecem no runtime do workspace. O Sports MCP usa as projeções lógicas de H em cada conexão privada em leitura, antes de bloquear alterações no SQLite. A origem do MCP continua explícita e vinculada ao escopo. Passe a geração publicada da mesma época e abra uma sessão nova após mudar de geração.

As transformações físicas A ↔ H preservam a revisão da auditoria de derivados legados na mesma transação da troca de representação. As triggers continuam invalidando a revisão quando as entradas ou saídas são gravadas pelo runtime. A comparação integral inclui a revisão e exige o mesmo conteúdo lógico nos dois arquivos.

Reset e clonagem de H exigem reconciliação para A. Ferramentas diretas de manutenção operam offline sobre A identificado. Uma cópia física de H representa o mesmo formato e precisa da mesma projeção. Arquive gerações aposentadas somente após validar as retenções e a restauração. O registro preserva os caminhos históricos e impede a reutilização desses nomes.

A verificação de uso compartilhado de exports consulta a geração publicada de cada workspace, inclusive os arquivados. Workspaces sem vínculo continuam usando o caminho legado. Se um vínculo não puder ser conferido ou a geração mudar durante a consulta, a rotina preserva os pacotes brutos.

## Qualificação em cópia

Os comandos abaixo usam `python -B -m scripts.atlas_storage_v2`. A bancada foi
desenvolvida para o checkpoint qualificado do ARGILA. `prepare` exige o
histórico reparado com pelo menos 60 comprovantes e `sync-frozen-a` valida a
identidade do arquivo A operacional desse perfil. Avalie esses contratos antes
de adaptar a ferramenta a outro workspace.

1. Rode `budget <origem>` e confira o espaço por volume, incluindo trabalho,
   estágios e temporários do SQLite. `--checkpoint-estimate` considera apenas
   as páginas estáveis quando não houver acesso em leitura ao WAL.
2. Use `backup <origem> <destino-novo>` para selar um checkpoint independente
   em outro volume. Confira o SHA-256, a integridade, as chaves estrangeiras
   e o inventário de comprovantes. Preserve o checkpoint anterior ao reparo.
3. Rode `prepare <backup> <trabalho-novo> <estágios-novos> <configuração.json>`.
   O trabalho usa um único A restaurado como controle e preserva o H limpo.
   Uma cópia de ensaio recebe as gravações. Compare os bytes alocados depois
   de fechar os arquivos e registre o menor saldo por fase.
4. Rode `consumers <trabalho>` em perfil isolado para comparar ferramentas
   Sports MCP, referências, jornadas HTTP e uma publicação controlada da
   Comissão. Valide paridade lógica, tipos, comprovantes e verificações do
   SQLite. A aprovação de p95 exige amostra operacional suficiente.
5. Com os escritores da bancada parados, rode `reconcile <trabalho>
   <qualification-settings.json>`. Confira a volta a A pelo launcher e a
   preservação do relatório gravado em H.

`qualify` encadeia conversão, consumidores e reversão. Se a execução parar,
`--resume-static` reaproveita o estágio estático antes da primeira conversão.
`resume-converted <trabalho>` verifica uma conversão já fechada e
`resume-publication <trabalho>` reaproveita a candidata validada antes da
publicação. `reconcile --resume` retoma o A em materialização, preservando o
checkpoint e as verificações cujos arquivos e selos ainda coincidem.

As metas do ensaio foram 6 s no p95 da importação incremental, 8 s no
primeiro corte ou na virada, 1 s no p95 do Scouting em repouso e 1,75 s sob
escrita ou geração. Registre também a primeira abertura do Perfil e se o cache
do sistema foi preservado. [Medições de referência](atlas-cycle11-operations.md#perf-03--arm-01-e-arm-02--desempenho-consolidado)

## Sincronização e publicação

1. Atualize o H limpo com `catch-up <trabalho> <backup-selado> <raiz-das-capturas>`.
   A atualização inclui as tabelas que recebem gravações fora do importador.
   `catch-up.json` registra paridade, integridade e tamanho depois do commit.
   Após uma interrupção, confirme o corte persistido antes de repetir a etapa.
2. Execute `first-profile <trabalho>` para registrar a abertura de controle e
   `preflight <trabalho> <A-operacional>` para verificar selos e capacidade.
   Recalcule as reservas com os tamanhos atuais. A transferência, o journal,
   os temporários e a reversão podem exigir reservas em volumes distintos.
   Confira a lista `blockers` em `operational-preflight.json`.
3. Na janela autorizada, drene a Comissão e os trabalhos retroativos, suspenda
   as gravações e pare o launcher por `POST /api/shutdown` no loopback.
   Confirme o fim do listener, dos workers e dos escritores externos.
   Verifique os sidecars, o corte selado, os comprovantes e o backup. Se houver
   avanço, use `sync-frozen-a <trabalho> <A-operacional> <raiz-das-capturas>
   --cut <corte> --verified-baseline <backup-da-revisão-em-H>` no perfil
   qualificado. Compare novamente o A e o H. Refaça o preflight com os
   escritores parados e avance para a publicação somente com `blockers` vazio.
4. Com `SingleInstanceLock` e os escritores parados, transfira o H selado para
   um caminho novo no volume do registro operacional com `restore_checkpoint`.
   Confira o hash da cópia. Use `Authority(diretório-do-perfil)` e chame
   `initialize(arquivo_a, workspace_id=id_do_workspace)`. Publique H com
   `authority.switch(authority.current(), lambda _: arquivo_h, verify_audit=prova_da_janela)`.
   Após o commit da época, use
   [`atomic_json`](../scripts/storage_player_state_migration.py) para gravar
   `storage-authority.json` no diretório de dados do workspace, com
   `{"workspaceId": "<id-do-workspace>", "directory": "<diretório-absoluto-do-registro>"}`.
   Preserve o registro de bancada separado e o A anterior. Se a publicação
   parar depois do commit da época, confira a geração registrada e seus selos.
   Se H continuar sendo a geração verificada, retome pela gravação do vínculo
   e pela verificação offline dessa mesma época.
5. Libere o bloqueio da janela com os escritores ainda parados. Execute
   `python -B run.py --workspace <workspace-id> --verify-storage` para conferir
   identidade, formato, caminho, época, corte e comprovantes. Esse verificador
   adquire o próprio bloqueio. Inicie o launcher e confira `/api/status`, o
   watcher e a ausência de reinício pendente. Reabra o Sports MCP e os demais
   leitores que apontavam diretamente para a geração anterior. Configure o
   [Sports MCP](../scripts/atlas_sports_mcp.py) com `--database <H-publicado>`,
   `--workspace <id-do-workspace>`, `--career-id <id-da-carreira>` e
   `--through-snapshot <corte-autorizado>` na leitura normal do H gravável.
6. Na primeira gravação autorizada, confira a escrita no H publicado e a
   estabilidade do A retido. Valide que captura, importação, MatchStats,
   Comissão e Sports MCP resolvem a mesma geração.

## Reversão para SQLite A

Se H ainda conserva os bytes selados e A conserva o corte da virada, pare
o Atlas, arquive o vínculo com um nome novo e reabra A. Preserve o registro,
o manifesto arquivado e os dois bancos para conferência.

Se H já recebeu gravações, drene os escritores e consolide seu WAL com
`checkpoint_existing` sob exclusão de escrita. Registre hash, corte e
comprovantes. Execute `prepare-reversal <H-consolidado> <A-novo>
--estimated-a-bytes <estimativa>` em volume de recuperação com espaço para
o arquivo e seu journal. Confirme a paridade com
`scripts.atlas_cycle8_reconciliation.verify` e verifique a integridade.
Transfira o A fechado para o volume do registro com `restore_checkpoint`,
confira o hash e publique uma nova época com `Authority.switch` a partir de H.
Mantenha o vínculo no mesmo registro. Rode `--verify-storage` antes de retomar
o watcher e compare corte, comprovantes, relatórios e última gravação.

Para recuperar um backup independente, confira o selo e a ausência de WAL
pendente. Use `restore_checkpoint` para um destino novo. Valide identidade,
corte, revisão e comprovantes antes de iniciar um launcher isolado.

## Evidência de implantação

A virada de 16/12/2026 confirmou paridade das 99 tabelas canônicas e economia
física de 55,46% na candidata comparada. O launcher reabriu na época H, a
Comissão gravou no H e o A preservou o hash. Uma captura pós-jogo validou
Hub, MatchStats e a importação completa do snapshot seguinte. A primeira
abertura do Perfil continua em acompanhamento. Os relatórios originais,
selos, amostras da carreira e medições por volume ficam no acervo privado.
