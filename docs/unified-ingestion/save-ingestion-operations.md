# Operação e recuperação da ingestão de saves

ARGILA usa o Storage V2 H, época 2, como única geração operacional e a ingestão unificada em `cohort`. O reinício e a recuperação coordenada foram aceitos no BASE-03. [Registro da Fase 6](post-cutover-stabilization.md) · [Aceite do BASE-03](#aceite-do-base-03-em-argila)

## Inicialização e configuração

Em H previamente admitido, os atalhos Windows e `python run.py --workspace <workspace_id> --no-browser` iniciam o produtor de pacotes. A seleção usa a única carreira com snapshots visíveis. Havendo várias, crie `save-ingestion/career.json` junto ao registro de autoridade, com o ID Atlas da carreira. Exemplo com ID fictício: `{"careerId": 1}`. O arquivo cobre também a reinicialização pelo Hub. Para uma execução explícita, use `--save-career-id <id>`, que precisa coincidir com a configuração persistente quando ela existir. O ID precisa ter um corte visível.

`--save-reader cohort` é aceito com aviso, para compatibilidade com os launchers da Fase 6. `--save-reader legacy` é recusado antes de abrir o workspace. Um H sem os gates opera com snapshots e MatchStats, com `saveIngestion.state=inactive`. Um workspace existente em A requer migração offline antes de abrir. [Storage V2](../storage-v2.md#publicação-e-recuperação) Quando pedida explicitamente, a ingestão de save exige admissão H. Gates incompletos, ausência da testemunha ou carreira ambígua produzem erro no startup. A admissão inicial de um H é uma operação administrativa explícita sob a guarda daquela geração. `admit_save_writer` cria testemunha e triggers em transação, em sentido único. Em ARGILA as triggers foram instaladas no cutover.

`/api/status` registra o estado `idle`, `pending`, `confirmed` ou `superseded` da seleção ativa, seu escopo, o número de pacotes da seleção e a quantidade de pacotes retidos com READY. `workspaceReceiptCount` conta as testemunhas SQL. Pacotes retidos continuam disponíveis para auditoria e replay após a confirmação. As filas de snapshots e MatchStats têm contagens próprias. O log registra falhas, e `--scan` retorna erro quando uma tentativa explícita falha. O encerramento normal espera o watcher sair. O startup rearma a seleção pendente e verifica a fonte atual.

## Checkpoint único e testes de ARGILA

- Mantenha um único checkpoint operacional validado. A referência atual é **H/179**. O checkpoint reúne a geração H, a autoridade, os pacotes e o diário da mesma fronteira.
- Para diagnóstico, conferência de recibos e testes de leitura, use o status e as evidências já registradas. Quando for preciso consultar SQLite, abra o H autorizado ou o checkpoint em modo somente leitura. Para testes unitários e de regressão que escrevem dados, use fixtures pequenas ou bancos em memória.
- Reserve uma restauração integral para ensaio explícito de recuperação ou investigação que exija o estado real. Parta do checkpoint validado, use um único destino isolado por ensaio e registre os resultados antes de descartar a cópia de trabalho.
- Gere um novo checkpoint operacional apenas em uma janela de recuperação ou quando houver motivo concreto para atualizar a fronteira. Valide o substituto antes de aposentar o anterior. Registre o novo corte e o manifesto no aceite operacional.

## Checkpoint coordenado e ensaio isolado

Use este procedimento para substituir o ponto de recuperação ou executar um ensaio autorizado.

1. Identifique workspace, caminho do registro, geração H, época, carreira e corte. Registre o SHA aprovado e a configuração empregada. Encerre o runtime normalmente e suspenda outros processos ou automações autorizados a usar o registro durante a janela. Aguarde o término do watcher e dos escritores; preserve os pacotes retidos e observe se há seleção pendente.
2. Em destino independente, vazio e com espaço, execute `python -m scripts.atlas_save_checkpoint capture <diretório_da_autoridade> <destino_novo>`. O comando usa o slot de admissão e o backup SQLite para copiar o H vigente e o registro da mesma fronteira. Inclui o `save-ingestion/` inteiro. A publicação só ocorre após verificar hashes, integridade e chaves estrangeiras, testemunhos, recibos, intenções e pacotes referenciados. O manifesto registra o escopo e os cortes.
3. Execute `python -m scripts.atlas_save_checkpoint verify <checkpoint>`. Preserve o checkpoint selado. Para um ensaio que exija replay ou escrita, use `python -m scripts.atlas_save_checkpoint restore <checkpoint> <destino_novo>` para preparar uma autoridade isolada, com WAL reabilitado nas duas bases. O registro mantém os caminhos relativos da geração ativa e a mesma época. Use ambiente e binding próprios. Para testar o entrypoint com `--authority-lab`, a cópia precisa estar dentro de `artifacts/` do checkout de ensaio. A ferramenta preserva a geração H ativa. Backups históricos de outras gerações e pastas externas de snapshots, MatchStats, mídias e fontes binárias têm retenção própria.
4. O comando de restauração verifica as cópias antes de reabilitar WAL. Guarde o manifesto e o resultado dessa verificação. Inicie o runtime isolado ou use o ensaio de coortes. Compare a seleção e o recibo por `import_id`, verifique a testemunha SQLite e reexecute o scan. Registre integridade, âncoras, corte, ausência de duplicidade e uma amostra de consumidores. Após o primeiro replay a cópia passa a representar outro estado. Descarte o destino isolado depois de guardar a prova do ensaio. O checkpoint selado é a referência da fronteira.
5. Para restauração do serviço, preserve integralmente o estado à frente do checkpoint e inventarie quais importações e fontes seriam afetadas. Só redirecione um binding operacional após autorizar a janela, comprovar o replay das evidências posteriores ou aprovar os limites da recuperação. Preserve H, sua época e seus gates. Compare os consumidores e assegure que apenas um runtime usa a fronteira promovida.

## Regressão de software

Drene e encerre a candidata preservando H, autoridade e toda a pasta de ingestão. Se a integridade e os contratos permitirem, retome a partir da revisão unificada anterior aprovada, com as opções explícitas de `cohort` que a revisão exigir. Retome sobre a mesma fronteira e compare recibos, âncoras e pacote pendente. Alterações no banco exigem validação de compatibilidade numa cópia antes de publicar a revisão recuperada. Se houver corrupção, use o procedimento de checkpoint e replay. O registro da época e os gates continuam aplicados em ambos os casos.

## Evidências e limite operacional

As Fases 4–6 registraram paridade de 99 relações canônicas e consumidores nos cortes 176 e 179. O checkpoint H/174 foi reaberto antes da transferência. O ensaio das Fases 7–8 sela uma nova fronteira em H descartável já admitido, reabre H e autoridade, remove o save de origem e recupera seleções antes da transação e após o commit. O pacote, a intenção, a testemunha e o recibo coincidem. A reexecução não duplica a âncora e conexões comuns continuam sem permissão para alterá-la. [Homologação histórica](integrated-qualification.md)

## Aceite do BASE-03 em ARGILA

**Concluído em 18/12/2026.** O runtime `9e909cd` encerrou normalmente e reiniciou em `cohort` na mesma geração H, época 2. O watcher voltou a varrer, a seleção permaneceu `confirmed` e a fila de snapshots estava vazia. Os 10 recibos continuaram conciliados com o banco e as 34 âncoras permaneceram iguais no corte 179.

O checkpoint foi criado após a transferência de autoridade e restaurado em ambiente isolado. `quick_check` retornou `ok` e `foreign_key_check` retornou zero violações. O replay reutilizou o recibo existente sem duplicar fatos. As seis operações do Sports MCP responderam na cópia restaurada, com evidência verificada.

O único checkpoint validado retido nesta janela está em `A:/Atlas-ARGILA-base03-20261218T192015Z/checkpoint/`. O manifesto é `save-checkpoint.json`. A evidência local em `A:/Atlas-ARGILA-base03-20261218T192015Z/evidence/` inclui `before-shutdown.json`, `after-restart.json`, `isolated-replay.json` e `isolated-consumers.json`. O descarte da cópia do ensaio e dos oito bancos antigos autorizados somou 121,36 GiB. `discarded-copies.json` e `retired-backups.jsonl` registram a limpeza. [Backlog](../backlog-consolidado.md#estado-vigente)
