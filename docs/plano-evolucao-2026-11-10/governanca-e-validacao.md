# Governança, validação e execução do plano

> **Revisão de escopo e sequência em 01/12:** consultar o [backlog consolidado](../backlog-consolidado.md). As regras de evidência, backup, limites de validação e reversão abaixo continuam aplicáveis; a sequência P01–P12 e as propostas de entrada manual são históricas. Preservar registros manuais legados não os torna entrada do fluxo esportivo automático.

[Voltar ao índice](README.md).

Base documental original: análise estática de 10/11/2026, commit `8f063cf`. Revisão de 17/11/2026: Atlas `2737b53a8bcfaebd0be813f92250b14ddc3a3969` e Hub `6f235e70746fe014b3a8aa92f1cbba2e7ca7d2d2`. AT-001/002 estão parcialmente implementados, sem aceite integral; AT-020 está adiado. O plano registra decisões futuras, não resultados de homologação ou benchmark.

## Unidade de trabalho e conclusão

Cada corte de implementação deve entregar um comportamento observável, seu contrato, validação pertinente, limites e reversão. Migração, backend, interface e integração podem estar em commits separados; um recurso só deve ser liberado quando o fluxo necessário estiver completo.

Estados sugeridos para acompanhamento: planejado, em implementação, implementado aguardando validação, validado no escopo descrito e aceito. Dependências externas pendentes devem ser identificadas pelo nome e pela evidência ausente. Não transformar testes de contrato em homologação real nem alteração de código em aceite esportivo.

Para cada pacote, registrar no futuro:

| Campo | Conteúdo obrigatório |
| --- | --- |
| Identificação | AT correspondente, PR, commit efetivamente validado |
| Escopo | Comportamento e superfícies alteradas |
| Dependências | Contratos usados e gates pendentes |
| Contexto | Ambiente, carreira, snapshot, período e fixture quando aplicável |
| Evidência | Comandos, resultados, amostra, artefatos e limitações |
| Reversão | Código, migrações, configuração, dados e caches afetados |
| Aceite | Critérios cumpridos, não cumpridos e responsável pela avaliação necessária |

Não preencher esses campos com resultados presumidos. Dados de teste devem preservar separação entre carreiras, fontes e datas. Não reutilizar resultados de um workspace para comprovar comportamento de outro.

## Sequência recomendada de PRs

A sequência vigente é [P01–P12 no plano de execução](plano-execucao-integracao-hub.md#prs-pequenos-propostos), com matriz individual H → AT → componente → PR → teste → aceite. São identificadores de planejamento, sem correspondência automática com PRs existentes. A sequência original de dez PRs, cujo último incluía benchmark AT-020, foi substituída. Os ATs originais permanecem nas seis entregas; AT-024/025 foram acrescidos.

P01/P02 fecham segurança e temporalidade; P03 fixa cobertura e fórmula; P04–P06 podem evoluir em paralelo depois disso. P07 tático só bloqueia alegações que precisam de XI/observação. P12 é homologação externa com uma cópia do save e não impede cálculos determinísticos baseados em dados já disponíveis. AT-004 acompanha cada contrato e teste cloud controlado. AT-020 permanece fora do ciclo.

Cada PR registra IDs H/AT/BL, amostra, diferenças de fórmula e estado dos bloqueios. O fluxo API → tela → Comissão → relatório semestral usa um serviço canônico por métrica, sem gerador Hub paralelo.

## Checklist obrigatório por PR

Estado desta revisão: **nenhum PR funcional novo validado por este documento**. Copiar para cada PR e marcar somente com evidência correspondente.

- [ ] Não modifica o save nem depende de escrita na memória do FC26.
- [ ] Preserva isolamento por carreira, snapshot e período histórico.
- [ ] Reutiliza métricas e serviços existentes antes de criar novos.
- [ ] Possui testes unitários e de integração para os contratos alterados.
- [ ] Distingue fonte extraída, derivação, observação e estimativa.
- [ ] Trata dados ausentes como ausentes, não como zero.
- [ ] Mantém a aplicação funcional sem provedor de IA.
- [ ] Verifica build TypeScript e JavaScript gerado.
- [ ] Documenta limitações e não apresenta hipóteses como fatos.
- [ ] Inclui evidência de validação e estratégia de reversão.

Em PR exclusivamente documental, explicar os itens não aplicáveis sem afirmar execução funcional. O checklist de implementação permanece pendente até a entrega correspondente.

## Camadas de validação

| Camada | O que deve comprovar | O que não comprova sozinha |
| --- | --- | --- |
| Estática | Contratos de código, uso de fontes e superfícies de segredo | Funcionamento no Windows ou estabilidade do jogo |
| Unitária | Regras determinísticas, fronteiras temporais e estados ausentes | Persistência, frontend e provedor real |
| Integração | API, banco de teste, importação, cache e provedores simulados | Quotas reais, qualidade esportiva ou ausência de crash nativo |
| Interface | Fluxo visível, persistência e apresentação da proveniência | Causalidade esportiva ou dados que não foram capturados |
| Execução controlada | Windows/Live Editor e provedores reais no escopo testado | Estabilidade universal ou homologação de outro cenário |
| Avaliação esportiva | Conclusões específicas, rastreáveis e qualificadas | Generalização além das amostras e cenários avaliados |

A CI deve validar o conjunto afetado pelo PR. Workflows específicos do frontend e da Comissão Técnica não substituem regressão do Atlas. Definir comandos reais na implementação, com base na suíte existente, e registrar o SHA dos resultados; não inventar nomes de testes ou comandos neste planejamento.

**Implementação de OPS-01 em 02/12:** os dois workflows foram ampliados para a
suíte Python completa, frontend, TypeScript e paridade do bundle. Comandos,
evidências locais e homologação remota no commit `0db46f4` estão no
[guia de CI](../continuous-integration.md). Os dois workflows concluíram com
sucesso nos três jobs; isso não substitui os gates de jogo e provedor real.

## Contrato transversal de evidência

AT-007 consolida a implementação do catálogo. As demais entregas devem usar a mesma semântica desde o início:

- **Extraído:** valor observado em uma fonte do jogo/importação, com identificação da origem.
- **Derivado:** cálculo determinístico com fórmula, entradas, período e versão.
- **Observação manual:** registro atribuído ao treinador, datado e separado do extraído.
- **Estimado:** hipótese documentada, com evidências, alternativas e sustentação qualitativa.
- **Indisponível:** ausência ou cobertura insuficiente; nunca substituir por zero.

Referências de carreira, snapshot elegível, fixture/período, fonte, unidade e versão devem acompanhar os indicadores. Distinguir data do evento, data de observação e data de registro/importação, especialmente em avaliações históricas. Um registro inserido mais tarde não pode aparecer silenciosamente como informação conhecida na época.

## Reversão e preservação dos dados

Antes de migrações persistentes, confirmar workspace e banco ativo, produzir backup consistente e verificável e definir restauração. Em SQLite ativo com WAL, usar mecanismo consistente de backup; não presumir que copiar apenas o arquivo principal é suficiente.

Migrações devem preservar originais, proveniência e vínculo de identidade. Documentar compatibilidade ao voltar o código. Quando um downgrade não puder consumir o esquema novo, declarar a necessidade de restaurar backup em vez de sugerir reversão parcial insegura.

Credenciais exigem tratamento próprio: não criar cópias legíveis para rollback. Retorno a uma versão que exponha segredos não é estratégia válida de segurança. Preferir desativar cloud e solicitar reconfiguração protegida conforme o plano AT-001.

Alterações em cálculo, contexto ou observações podem invalidar cache. Usar a política/versionamento existente e registrar a necessidade de regeneração, sem reprocessamento histórico completo automático antes dos gates da Entrega 5.

### Recuperação operacional · OPS-02 · 03/12/2026

`Database.create_backup()` usa a API de backup online do SQLite e o mesmo
`write_guard()` dos imports. `CareerResetService` mantém essa guarda durante o
backup, alteração de uma cópia temporária, validação de chaves estrangeiras e
restauração pela API SQLite. Não restaurar um banco ativo copiando apenas o
arquivo principal sobre arquivos WAL/SHM: encerrar os consumidores ou coordenar
os writers e usar o mecanismo consistente existente. A guarda Python coordena
serviços com a mesma instância de `Database`, não processos independentes.

Antes de criar o backup do reset, o serviço confere espaço no volume do banco:
`3 × (page_count × page_size) + max(1 GiB, 10% do tamanho lógico)`. O orçamento
considera coexistência de backup, cópia temporária e WAL da restauração, com
folga; é uma estimativa conservadora, não reserva de disco nem medição de pico.
Usar páginas lógicas inclui crescimento confirmado ainda no WAL. Falta de espaço
recusa a operação antes de iniciar backup, substituição ou tratamento de arquivos.

Clones conservam `source_path` nos fatos imutáveis. O reset agora resolve os
caminhos e só arquiva/exclui fontes dentro da pasta configurada da família
Snapshots, MatchStats ou TransferPulses. A própria raiz é preservada.
Snapshots usa `snapshotRoot`, MatchStats usa `MatchStats` na raiz do exportador
e TransferPulses usa essa raiz compartilhada. Uma origem
externa gera `rawFileWarnings`; se existir uma cópia local em ready/imported,
ela pode ser arquivada após conferir a identidade importada, conforme a proteção
de 04/12 abaixo. O nome sozinho não basta e o original externo permanece intacto.
O resultado e o evento `career_reset` mantêm os avisos. A confirmação da interface
explica esse limite e o toast informa a quantidade de avisos.

Isso não cria cópias independentes de pacotes entre workspaces que compartilham
a mesma raiz do exportador. Antes de homologar reset de uma branch com fontes
reais, conferir essa raiz e separar os pacotes descartáveis. Ausência de pasta
não comprova preservação de um arquivo que existia.

Na rodada de 03/12, oito regressões em `tests/test_operational_recovery.py` executaram o schema completo
e os serviços reais em bancos/pacotes **sintéticos e descartáveis**. Os pacotes
entram na etapa posterior à validação; não se alega validação contratual de um
export nativo do FC26. Foram conferidos:

- backup com WAL confirmado enquanto um leitor conserva o corte anterior;
  restauração em outro arquivo com dump lógico integral idêntico, integridade e
  chaves estrangeiras válidas;
- rollback de importação após inserções parciais e falha injetada depois de
  alterar a cópia do reset, preservando banco, pacotes e backup anterior;
- importação esperando a guarda do reset e sendo confirmada depois dele, sem
  perder o novo snapshot ou alterar a outra carreira; gatilhos imutáveis ativos;
- alvo de outra carreira e capacidade insuficiente recusados antes do backup;
- preservação externa nas três famílias, com arquivamento/exclusão solicitados,
  caminho com `..` e fallback que arquiva apenas a cópia local.

Na cópia real ARGILA, com **126 snapshots e 22.259.601.408 bytes lógicos**, apenas
a checagem de capacidade do serviço foi exercitada por conexão `mode=ro` e
`query_only`: requisito estimado de **69.004.764.364 bytes**, contra cerca de
**44,96 GB livres**, com recusa e zero chamadas de backup. Os sete caminhos dos
snapshots posteriores ao corte 120 foram inventariados; nenhuma dessas pastas
estava presente. Esse inventário não substitui ensaio de arquivos reais existentes.
Não foi realizado reset/restauração desse banco de 22,26 GB nem novo backup dele.

Evidências privadas: `artifacts/ops02-2026-12-03/real-copy-path-check.json` e
`real-capacity-preflight.json`. OPS-02 permanece em homologação: falta o ensaio
em escala, com espaço suficiente, e o aceite de pacotes reais/raiz compartilhada.
Os testes pequenos comprovam os caminhos exercitados, não tempo nem pico de disco
da carreira grande. Não usar reset como limpeza de performance.
Passaram 414 testes Windows, 408 Linux com seis skips esperados, 53 frontend e
build TypeScript estrito/paridade do bundle. A mudança dos avisos da interface
foi compilada e coberta pela suíte existente; não foi executado reset pelo
navegador nesta etapa.

### OPS-02 — identidade dos pacotes e restauração isolada · 04/12/2026

Foi reproduzida uma colisão de nomes: sem a origem antiga disponível, o reset
arquivava uma pasta local com o mesmo nome, mesmo contendo bytes diferentes.
Antes: `preserved=false, moved=1`; depois: `preserved=true, moved=0`, com aviso.
O teste inicialmente falhou contra a implementação anterior.

Antes de mover ou excluir um candidato dentro da raiz configurada, o serviço
confere a identidade que foi persistida na importação:

- Snapshot exige `external_snapshot_id` igual ao `snapshotId` do manifest e
  `content_hash` igual ao cálculo existente de `SnapshotValidator._content_hash`.
  A lista de arquivos deve existir, ter nomes simples e não conter duplicatas,
  travessia de diretório ou referência que resolva para fora do pacote. Manifest
  inválido ou JSON sem objeto resulta em preservação com aviso, sem exceção que
  esconda um reset do banco já concluído.
- MatchStats, em diretório ou ZIP, usa o leitor existente e a função compartilhada
  `matchstats_content_hash`. O cálculo de importação foi apenas extraído para
  reuso: nomes ordenados, separador e bytes permanecem os mesmos. Em diretório,
  os três arquivos também precisam resolver dentro do pacote.
- Hash ausente/inválido, conteúdo diferente ou família sem conferência disponível
  é preservado com `rawFileWarnings`. TransferPulses legados ficam nesse último
  caso; não foi inventado um algoritmo de identidade nem removido seu acervo.
- Um candidato divergente não encerra a busca: uma cópia local posterior com
  identidade correspondente ainda pode ser arquivada. A raiz e as origens
  externas continuam protegidas pelo resolvedor existente.

O reset do banco pode concluir com arquivos preservados e avisos. O retorno e
evento existentes registram esse resultado; não há novo modo destrutivo, mudança
de configuração ou promessa de limpeza integral de artefatos legados.

A árvore final passou **714 testes Windows** e **714 Linux com seis skips**;
catálogo/matriz consistentes. `tests/test_operational_recovery.py` tem **15
regressões**, sete novas: colisão com arquivo/exclusão, hash e ID obrigatórios,
candidato divergente seguido de cópia correta, travessia na lista do manifest,
MatchStats em diretório/ZIP, família legada sem prova e manifest malformado.
A regressão anterior de fallback agora usa identidade de conteúdo correspondente.
Frontend e payload do resultado não mudaram; não houve nova homologação visual.

#### Ensaio com um pacote real e controles explícitos

Foi reutilizado o export de inicialização 1.1.1 de 04/12, pacote
`20261204T121459Z-02b0fb83f28a81fb`, já validado em OPS-03. Seus **24 arquivos**
conservam os hashes anteriores; conteúdo
`af0dff58b53d36ecb368a9abbdf7da17bb0e7508dc66242b5351f28eb71c9e1a`.
O original compartilhado foi lido e uma cópia foi preparada dentro dos artefatos
descartáveis. Não houve reset, importação ou backup do banco ativo.

O banco isolado tem **61.321.216 B** e recebeu esse pacote pelo importador real:
**21.471 jogadores, 23.420 vínculos de elenco, 52 contratos, 3.722 observações de
fixtures e 732 estatísticas de temporada**. O aviso dos 78 valores brutos de
Profitability fora de faixa foi preservado. Dois controles são deliberadamente
sintéticos, posteriores à validação: um prefixo da mesma carreira para servir
de alvo e uma segunda carreira para testar isolamento. Não representam duas
novas capturas nativas nem paridade de temporadas diferentes.

O fluxo executado foi importação → backup consistente → reset ao prefixo →
arquivamento da cópia correspondente → restauração do backup → reposição da
cópia local a partir do arquivo. Foram verificados:

- remoção apenas do snapshot posterior da carreira alvo, com a segunda carreira
  integralmente preservada no reset;
- origem externa intacta e uma pasta sintética de mesmo nome, conteúdo diferente,
  preservada; somente a cópia correta, com os mesmos 24 hashes, foi arquivada;
- backup e banco restaurado com dump lógico integral idêntico ao anterior:
  **77.777 instruções**, SHA-256
  `1757feae58f7f560191bc187c67bbd322745adab405e417cf273f9a6e98279c4`;
- `integrity_check=ok`, ausência de violações de chaves estrangeiras e os mesmos
  24 hashes na cópia local recolocada após a restauração;
- nenhum watcher, provedor, jogo ou interface nativa iniciado pelo ensaio.

Evidências privadas em `artifacts/ops02-package-identity-2026-12-04/`: candidata,
reprodução antes/depois, `exercise-real.py`, `real-verification.json`, hashes do
dump, arquivos de backup/arquivo e logs. A receita usa caminhos resolvidos sob
um diretório próprio e recusa repetir sobre um diretório de ensaio existente.

Esse recorte valida um pacote real existente em raiz isolada. **OPS-02 continua
em homologação**: resta o banco de 22 GB com capacidade suficiente, outros
pacotes/famílias e o compartilhamento entre workspaces. Naquela entrega, o hash
provava identidade, mas o uso exclusivo ainda não era conferido. A proteção de
referências de 07/12 abaixo complementa essa etapa; não certifica escala ou
coordenação com processos externos.
O mutex coordena a mesma instância de Database; não coordena processos externos
que alterem arquivos durante o tratamento. Não houve exclusão do pacote nativo
original, limpeza para obter espaço ou nova cópia integral do acervo.

### OPS-02 — referências de pacotes entre workspaces · 07/12/2026

Uma reprodução com schema real confirmou a lacuna: o reset arquivava um pacote
com ID/hash corretos mesmo quando outro workspace ainda o referenciava. O banco
clonado permanecia íntegro, mas perdia o caminho original do pacote. A identidade
importada continua necessária e agora é complementada pela conferência de uso.

`CareerResetService` mantém backup, guarda de escrita, mutação/validação da cópia
e restauração do banco. Antes da etapa opcional de arquivos, `RawPackageUsage`
lê uma vez os metadados de pacotes no banco já ajustado e nos workspaces do
cadastro, incluindo os arquivados. A leitura usa `mode=ro`, `query_only` e uma
transação por banco; não chama inicialização, migração, reparo do cadastro nem
abertura de outro workspace. São lidos somente hash, caminho e carreira das
famílias envolvidas, sem varrer fatos de jogadores ou seus payloads.

Regras observáveis:

- O caminho deve continuar dentro da raiz permitida e corresponder à identidade
  verificada de 04/12. Em seguida, uma referência retida no workspace atual ou
  em outro workspace preserva o pacote físico, com `rawFileWarnings`. São
  compartilhados os candidatos de localização: origem registrada, ready/imported
  e subpasta da carreira para Snapshots. Isso cobre clones com caminhos imutáveis
  antigos e fallback na raiz compartilhada atual.
- Um caminho ainda referenciado é protegido mesmo se o hash registrado divergir;
  divergência não prova abandono. Hash igual em cópia privada de outro exportador
  não torna o arquivo local compartilhado. A limpeza de uma cópia independente
  continua funcionando. Nomes iguais, por si só, não autorizam remoção.
- Cadastro inválido/indisponível, caminho não canônico de workspace, banco ilegível
  ou localização indeterminada preservam os arquivos afetados e geram aviso.
  Não são tratados como prova de uso exclusivo. O reset do banco atual pode
  concluir normalmente; não repetir o reset presumindo que um aviso de arquivo
  significa falha da restauração. Resultado, evento `career_reset` e contagem de
  avisos no toast reutilizam o contrato existente.
- TransferPulses sem identidade comprovada continuam preservados pela regra
  anterior. A conferência não descobre bancos fora do cadastro, cópias externas
  de backup nem referências futuras. A guarda atual coordena a instância de
  Database; não cria um lock global entre processos e exportadores externos.

Validação na candidata:

- **748 testes Windows**, **748 Linux com seis skips**, matriz do catálogo
  consistente; sete regressões novas e 24 testes operacionais direcionados.
  Reset real de schema controlado, workspace arquivado, arquivar/excluir,
  cópias privadas idênticas, cadastro inválido, banco corrompido, path externo,
  fallback e hash divergente foram exercitados. Bancos alheios mantêm dump
  integral; o pacote compartilhado conserva todos os bytes.
- Reutilizado o export nativo 1.1.1 de 04/12 com **24 arquivos** e os hashes já
  registrados em OPS-03, acompanhado de dois controles explicitamente sintéticos.
  Importação pelo pipeline existente em banco isolado de **61.321.216 B**:
  21.471 jogadores, 23.420 vínculos, 52 contratos, 3.722 observações e 732 fatos
  de temporada. O banco foi clonado para um workspace arquivado da mesma raiz.
- Foram executados dois ciclos de backup → reset → restauração, um pedindo
  arquivamento e outro exclusão. Cada reset removeu somente o snapshot posterior
  da carreira alvo, conservou a outra carreira, manteve os **24 arquivos** e
  retornou zero arquivos movidos/excluídos com aviso de referência ao clone.
  O original externo e a colisão de nome permaneceram intactos; nenhum
  `ResetArchive` foi criado para o pacote compartilhado.
- O clone permaneceu integralmente igual nos dois ciclos. Backups e bancos
  restaurados conferiram **77.777 instruções** de dump, SHA-256
  `fe60e7c75d65531dae3cce1f8048b9559785b289e527cfda9ecf116aa8b47a2c`.
  Integridade e chaves estrangeiras aprovadas. Todos os bancos e operações de
  escrita ficaram sob o diretório próprio do ensaio; nenhum acervo ativo foi
  alterado, nem houve jogo, provedor, watcher ou navegador novo.

Evidências privadas em `artifacts/ops02-shared-packages-2026-12-07/`: reprodução
fixada no código anterior, candidata, regressões, pacote real, backups e dumps.
OPS-02 mantém a escala de 22 GB condicionada à capacidade, demais famílias,
referências fora do cadastro e coordenação entre processos externos. A interface
nativa não foi homologada nesta etapa. O compartilhamento com referências
**registradas e já confirmadas** está protegido no recorte documentado.

### OPS-02 — configuração preservada durante o reset · 07/12/2026

Uma reprodução fixada no código anterior confirmou uma perda de atualização:
depois da cópia inicial do reset, o POST de `/api/llm/config` aceitava uma troca
do modelo, mas a substituição do banco restaurava o valor anterior. O ensaio
usou apenas nomes de modelo controlados em banco descartável, sem credenciais.

GET e POST dessa rota agora adquirem a mesma `Database.write_guard` usada pelo
reset, antes de abrir a conexão. A guarda também é necessária no GET porque a
leitura pode migrar chaves legadas. Assim, a operação aguarda a substituição do
banco e acessa o estado resultante; o POST confirmado depois do reset conserva
a alteração. A resposta pública e o formato de armazenamento permanecem iguais.
Adaptadores leves sem essa guarda mantêm a compatibilidade anterior por
`nullcontext`; essa compatibilidade não oferece coordenação de reset. O limite
da garantia continua sendo a mesma instância de `Database`, sem lock entre
processos ou entre instâncias independentes.

Validação na candidata:

- A regressão em `tests/test_operational_recovery.py` pausa o reset depois da
  cópia e exerce os dois métodos reais do handler. Uma barreira verifica que a
  operação tentou adquirir a guarda e ainda não concluiu; após liberar o reset,
  ambos terminam, o modelo atualizado persiste e integridade/FKs são válidas.
  Esse teste usa o handler diretamente, sem declarar concorrência HTTP nativa.
- **27 testes direcionados**, **752 testes Windows** e **752 Linux com oito
  skips** aprovados. Os skips incluem os casos de proteção nativa do Windows.
- O ensaio HTTP/DPAPI de SEG-01 foi repetido na candidata com a nova guarda:
  quatro respostas HTTP, migração de chave legada, gravação de chave nova,
  leitura por outro processo, log lento sanitizado e blob corrompido recusado.
  Foram usadas somente credenciais sintéticas e caminhos temporários; sem
  leitura de chaves da instalação, chamada a provedor ou validação da UI.

Evidências privadas em `artifacts/ops02-config-writer-2026-12-07/`: reprodução
anterior, candidata, logs das suítes e resumo nativo sem segredos. Este recorte
não homologa o reset de 22 GB, referências fora do cadastro, processos externos
nem a interface nativa. Reutiliza as proteções e limites operacionais anteriores.

### OPS-02 — enfileiramento da Comissão e isolamento de carreira · 07/12/2026

Uma reprodução fixada em `66e3217`, com banco descartável e partida controlada,
confirmou perda de um pedido aceito: após a cópia inicial do reset, o launcher
gravava um job com duas tarefas e respondia `queued`; a restauração descartava
o job e as tabelas de replay criadas naquele intervalo. A submissão ao executor
foi interceptada: não houve relatório, replay ou provedor executado.

`start_retroactive_commission_reports` agora adquire a `Database.write_guard`
antes de abrir a conexão e a conserva até commit/fechamento. Criação de schema,
busca de job retomável, reativação de tarefas e inserção do novo job ficam no
mesmo trecho protegido. A submissão ao executor permanece **depois** do commit
e da liberação da guarda. Um pedido que aguardou o reset usa o snapshot já
retido; estados ligados a snapshots posteriormente removidos continuam sujeitos
à exclusão intencional do reset. Não há promessa de conservar toda fila antiga.

O registro de falha inesperada em `_run_retroactive_commission_reports_guarded`
também espera a guarda antes da leitura/atualização dos metadados. Outra
reprodução confirmou que esse handler atualizava um job de outra carreira
quando a rotina principal rejeitava a combinação carreira/job. Agora SELECT e
UPDATE exigem **job_id e career_id**. Um job ausente ou de outra carreira não
é modificado nem recriado. A geração fica fora dessa nova guarda de metadados;
esta alteração não acrescenta um lock ao redor da chamada ao provedor.

Quatro regressões em `tests/test_commission_write_coordination.py` reutilizam
o schema, importador, reset e backups dos testes operacionais existentes:

- Nova fila aguarda uma barreira depois da cópia do reset; ao submeter ao
  executor interceptado, outro leitor já encontra o job e **duas tarefas**
  no snapshot retido. Uma segunda chamada reutiliza o mesmo job persistido.
- Retomada de job retido conserva a mudança para `queued`, limpa erro/tentativas
  da tarefa falha e ajusta contadores depois do reset.
- Falha de worker simulada aguarda o reset e conserva status/erro persistidos,
  sem executar a função de replay.
- Carreira incorreta conserva o dump integral do banco. O teste falhou antes
  do filtro de carreira e passou depois. Os três casos concorrentes também
  conferem integridade/FKs, snapshot da outra carreira retido e encerramento
  das threads.

**13 testes direcionados**, **763 testes Windows** e **763 Linux com oito
skips** aprovados na candidata final; matriz do catálogo consistente. Evidências privadas em
`artifacts/ops02-replay-enqueue-2026-12-07/`: reprodução anterior com duas tarefas,
controle negativo de carreira, candidata, logs e preservação. Não houve acesso
ao banco ativo, interface nativa, credenciais ou provedores reais. Adaptadores
sem `write_guard` mantêm compatibilidade, sem receber garantia de coordenação.
A garantia continua limitada à mesma instância de `Database`.

**Dependência identificada de OPS-02/IA-03:** os trechos de progresso normal em
`run_retroactive_commission_reports` e a publicação do cache em
`get_commission_report` ainda precisam de conferência própria diante do reset.
Há conexões comuns com escrita e trechos longos de geração; esta varredura
estática e os quatro testes não os certificam. O próximo corte deve separar
metadados/publicação de geração, preservar carreira/corte/fonte e medir espera,
sem segurar a guarda de escrita durante o provedor por conveniência. Não
liberar replay histórico por inferência desta correção. Escala de 22 GB,
capacidade, demais famílias e coordenação externa mantêm os limites anteriores.
Essa pendência de publicação/progresso foi tratada no incremento
[publicação fora da geração](#ops-02--publicação-e-progresso-fora-da-geração--07122026)
abaixo; os demais escritores e aceites externos continuam como revisão própria.

### OPS-02 — tarefas históricas de job removido pelo reset · 07/12/2026

O ensaio de publicação em andamento revelou uma dependência anterior: um job
ancorado no snapshot posterior pode conter tarefas de snapshots antigos. A
passagem genérica do reset apagava o pai pelo `snapshot_id`, mas mantinha essas
tarefas antigas. Como as FKs ficam desativadas na cópia privada durante a
limpeza controlada, a validação seguinte recusava a restauração por órfãos em
`technical_commission_replay_tasks`. O banco original continuava preservado;
essa recusa segura não era um reset concluído.

Antes da passagem genérica, a cópia agora remove explicitamente as tarefas dos
jobs cujos snapshots pais serão removidos. O filtro é pelo job proprietário,
não pela data da tarefa. Jobs retidos e de outra carreira conservam suas linhas
integrais; os snapshots antigos que deram origem às tarefas continuam retidos.
Sem tabelas de replay, a rotina mantém o percurso anterior. Não cria schema,
inicia fila ou modifica a política de integridade.

A regressão com SQLite/importação/reset reais em banco descartável reproduziu
a recusa antes da correção. Depois, o reset concluiu, removeu somente o job
posterior e todos os seus filhos, manteve integralmente dois outros jobs e
tarefas (um da carreira alvo e outro de outra carreira), conservou o snapshot
antigo e passou integridade/FKs. Não houve provedor ou replay executado.

Na candidata isolada desse pré-requisito, **764 testes Windows** e **764 Linux
com oito skips** aprovados; matriz do catálogo consistente. As mudanças de
publicação que estavam em andamento foram preservadas fora deste commit.

Evidências privadas em `artifacts/ops02-replay-parent-reset-2026-12-07/`; a
reprodução inicial está em
`artifacts/ops02-report-publication-2026-12-07/reset-parent-reproduction.log`.
Este é o pré-requisito de limpeza da fila; a publicação/progresso concorrentes
mantêm a conferência separada já registrada. Escala, interface nativa e outros
gates operacionais permanecem abertos.

### OPS-02 — publicação e progresso fora da geração · 07/12/2026

Na reprodução fixada em `daee3b0`, a tarefa de replay abria uma transação de
escrita antes de chamar o gerador; um segundo escritor SQLite era bloqueado
durante a resposta simulada. Outro controle aceitou um relatório para snapshot
retido durante a cópia do reset e depois perdeu sua linha de cache. Os ensaios
usaram banco descartável, fatos controlados e resposta de provedor interceptada.

`get_commission_report_for_database` passa a ser a entrada da aplicação para
relatórios v37, em três etapas:

1. Sob a guarda, abre conexão, confere carreira/identidade do snapshot, prepara
   fatos/escopo/assinatura, resolve configuração e lê o cache; commit e fechamento
   ocorrem antes de liberar a guarda. A preparação privada não expõe chave em repr.
2. Gera/valida em outra conexão com `query_only=ON`, sem a guarda nem transação
   de escrita. A chamada baixa `get_commission_report` conserva compatibilidade
   para conexões de responsabilidade do chamador; o percurso gerenciado suprime
   suas duas publicações internas até a etapa seguinte.
3. Sob nova guarda/conexão, reconfere identidade, escopo e a assinatura existente
   de fatos. Se houver mudança/remoção, retorna `available=false`, `state=stale`,
   `reason=source_changed`, sem relatório antigo nem publicação. A mensagem é
   PT/EN/ES. Fonte válida permite gravar e enriquecer o resultado no mesmo trecho.
   Reuso conserva o modelo/provedor efetivos e o instante antigo de geração.

As rotas síncrona e de jobs, a fila automática e o replay usam essa entrada.
O job assíncrono conserva a instância de banco capturada ao receber o pedido.
Não se alteram fórmulas/prompts, v37, sementes, contratos de entrada de derivados
ou a política de consentimento/provedor. A revalidação refaz o contexto; o custo
da navegação não foi homologado como ganho de performance nesta alteração.

O progresso do replay usa trechos de escrita guardados e reconfirma job,
carreira e identidade da tarefa a cada etapa. `running` é commitado antes da
geração. Publicação de cache também exige que o job/tarefa ainda existam: um
job removido não publica nem quando o snapshot histórico continua retido.
Resultados gerados **e reutilizados** são conferidos novamente antes de contar
conclusão. Fonte alterada mantém a tarefa pendente, zera tentativas e pausa o
job sem novo envio automático. Escopo removido encerra o worker sem recriar a
fila. O pré-requisito de remoção dos filhos históricos está em `ed03f5e`.

Treze regressões novas usam SQLite/reset reais em bancos descartáveis com fatos
e gerador controlados: escritor concorrente admitido durante a geração, espera
da publicação pelo reset, snapshot retido/removido, mudança de fonte nos três
idiomas, reuso/modelo/instante, carreira incorreta, banco capturado pelo handler,
exceção após remoção, pausa sem contagem/retry e job cancelado com fonte retida.
As provas não são geração real, qualidade esportiva aceita ou homologação nativa.

Na candidata final, **777 testes Windows**, **777 Linux com oito skips** e
**147 frontend** aprovados, paridade de bundle e matriz do catálogo consistentes.

Conferência somente leitura na origem isolada de 22.270.554.112 B preparou os
sete casos de IA-02, em cinco modos: contexto, IDs dos fatos, escopo e hash
iguais ao percurso anterior na versão atual. Proibidos provedor, credenciais,
DDL e geração; 1.695 entradas/configuração preservadas. Seis hashes diferem
do manifesto histórico. O leitor salvo atual classificou **cinco stale, um
missing (nenhum resultado elegível) e um ready**. Esses leitores/hashes não mudaram neste recorte;
não reaprovar nem regenerar a amostra histórica por inferência.

Evidências privadas em `artifacts/ops02-report-publication-2026-12-07/` e
`artifacts/ops02-report-publication-final-2026-12-07/`: reproduções, amostras
somente leitura, candidata final e testes. A garantia de coordenação continua
na mesma instância de `Database`. Outros processos, restauração em escala de
22 GB, UI nativa e aceite de IA-02/IA-03 mantêm seus gates. A rota legada
`get_ai_analysis`/`commission/ollama` e outros escritores de famílias distintas
não foram certificados por esses testes; seguem como revisão própria em OPS-02.

### OPS-02 — publicação do cache de métricas da Comissão · 07/12/2026

O GET da Comissão preenchia `technical_commission_cache` fora da guarda do
reset. Em SQLite descartável com schema completo, o handler respondeu e
commitou uma entrada enquanto a cópia do reset estava pronta; a entrada
desapareceu quando essa cópia substituiu o banco. A outra carreira e a
integridade permaneceram corretas: o defeito era perda de publicação aceita.

`get_commission_for_database` agora lê um corte coerente em transação
`query_only`, calcula a resposta fora da guarda e fecha a conexão antiga antes
de aguardar a publicação. Na guarda da mesma instância de `Database`, abre
conexão nova, reconfere identidade do snapshot e a assinatura existente das
fontes de métricas, então publica somente a análise de métricas. Corte removido
ou fonte alterada é recusado sem retornar resposta antiga como atual ou recriar
cache. Mesma assinatura conserva linha e data de geração; mudança válida numa
consulta posterior atualiza a mesma chave. A resposta HTTP sai após o commit.

O contrato dos fatos/versão 5, campos da resposta e chave do cache permanecem.
Os leitores de fatos de jogador e do relatório salvo usam o percurso sem
persistência, inclusive em cache frio/ausente; abrir ou conferir uma leitura não
cria o cache de métricas como efeito indireto. O GET estatístico continua a
preenchê-lo pela publicação coordenada.

A revisão também identificou o comportamento real da rota legada
`commission/ollama`: chama `get_ai_analysis`, determinística e sem geração.
Agora executa em transação `query_only` e fecha a conexão antes de enviar JSON,
com a mesma resposta. O helper `get_ollama_analysis` não é chamado por essa
rota. Helpers legados que recebem conexão, incluindo backfill e o helper de
geração local, mantêm responsabilidade de transação do chamador; não foram
convertidos em nova entrada de geração da aplicação.

Evidência na candidata isolada:

- **787 testes Windows**, **787 Linux com oito skips**, **166 frontend**,
  compilação Python, tipos/bundle e matriz do catálogo aprovados. Dez regressões
  novas cobrem reset real, espera/publicação retida, outra carreira, escritor
  concorrente em WAL durante leitura, fonte alterada, corte removido, identidade,
  cache frio sem escrita, idempotência e handlers atual/legado.
- **Cinco requisições HTTP reais** em servidor temporário com pacotes sintéticos:
  GET explícito e mais recente, relatório salvo frio sem preencher métricas,
  POST legado determinístico e carreira incompatível com 404 sem alteração.
  Serviços reais de nomes/configuração usam banco e configuração descartáveis;
  servidor encerrado e integridade/FKs conferidas.
- **13 respostas integrais reais de leitores** iguais à referência: três
  Comissões, três análises legadas e sete leituras salvas, cortes 113/119/121 e
  recortes fixos de IA-02. Origem de 22.270.554.112 B, tamanho/mtime,
  configuração, **172 entradas de métricas** e **1.695 de relatórios** preservados.
  A referência teve uma tentativa de INSERT de métricas interceptada; a
  candidata não tentou persistir nessa leitura. Banco sempre `mode=ro` e
  `query_only`, sem DDL, credenciais, provedor, job ou geração.

A reconferência tem custo de uma nova leitura das fontes sob guarda. Um probe
somente leitura dos três cortes mediu **0,279–0,304 s** nessa fase e
**0,719–0,873 s** no wrapper completo. Guarda instrumentada e DDL/publicação
interceptados: isso mede custo de leitura/reconferência, não latência de commit
ou disputa do lock em produção. Publicação/reset reais foram exercitados apenas
em bancos descartáveis. Não é nova certificação de performance global.

Artefatos privados: `artifacts/ops02-metric-cache-2026-12-07/`, com reprodução,
referência/candidata, testes, HTTP, comparação e probe. A revisão acima supera
a pendência da rota legada registrada no incremento anterior; coordenação
entre processos, demais famílias/escritores, escala de 22 GB e UI nativa seguem
pendentes. Não libera replay nem os gates reais de IA-02/IA-03 e SEG-02.

### OPS-02 — reconciliação do MatchStats e promoção do Hub · 07/12/2026

O inventário de escritores encontrou duas atualizações de estado de vínculo
em `reconcile_export` usando conexão sem a guarda do reset. A reprodução em
SQLite descartável confirmou `career_required` commitado enquanto a cópia do
reset estava pronta e, após a substituição, retorno a `unlinked`. O export foi
retido; o defeito comprovado é perda do estado de reconciliação, não perda de
pacote ou captura em jogo. O inventário estático foi triagem, não certificação
de todos os escritores e chamadas indiretas da aplicação.

`reconcile_export` agora mantém a guarda da mesma instância de `Database` desde
a seleção das provas até a publicação do vínculo ou de seu estado. Isso cobre
carreira ausente/inválida, token da captura e heurística de participantes,
cadastro e placar. `_promote_hub_links` também protege a escolha da confirmação
posterior e sua publicação, evitando usar um snapshot removido pelo reset.
Os corpos anteriores foram movidos para helpers internos; comparação de AST
confirma regras, limiares, mapeamento de equipes e invalidação inalterados.

A decisão mantém uma operação local coerente, sem criar outro hash de todos
os dados de reconciliação ou uma nova fila. As transações de publicação já
existentes reutilizam o RLock reentrante de `Database`. A guarda é liberada
entre os exports de `reconcile_pending`; varredura, leitura/importação dos
pacotes e restante da fila não são envoltos em uma guarda única. A conferência
do recibo específico do Hub integra a operação protegida e mantém o limite
existente de **4.096 bytes**; isso não define um timeout de I/O nem bloqueia
outros processos que alterem arquivos externos. Não há inferência, provedor
ou espera por jogo nessa operação.

Validação na candidata isolada:

- **Oito regressões novas** com SQLite/reset reais descartáveis: estados de
  carreira preservados, candidato retido vinculado com confiança/método iguais,
  candidato removido não selecionado, export removido não recriado, confirmação
  Hub removida ignorada, guarda liberada entre exports e após exceção. A outra
  carreira continua presente, integridade/FKs aprovadas nas operações de reset.
- **17 testes focados** de coordenação, vínculo com gol contra e invalidação,
  incluindo promoção Hub normal e idempotência. A suíte completa também mantém
  os casos de token compartilhado, snapshot ainda ausente e equipes/placar.
- **809 testes Windows**, **809 Linux com oito skips**, **169 frontend**,
  compilação Python, tipos/bundle e matriz do catálogo aprovados. Sem mudança
  no contrato de status, modelo, exportador ou formato dos pacotes.
- Leitura real de status na origem isolada, sempre `mode=ro/query_only`, com
  JSON completo idêntico: **68 exports, 64 vinculados e quatro pendentes**,
  mesma revisão de atualização e raízes. Tamanho/mtime do banco de
  22.270.554.112 B, configuração e hashes de exports, detalhes de jogador/equipe,
  resultados do Hub, **172 métricas** e **1.695 relatórios** preservados.

Evidências privadas: `artifacts/ops02-other-writers-2026-12-07/`, com inventário,
reprodução, candidata, testes e comparação do status. Não foram executados
`scan_once`, reconciliação ou publicação no acervo real; nenhum watcher, FC26,
Live Editor, provedor ou navegador foi iniciado. A validação de concorrência
é de bancos descartáveis na mesma instância de `Database`; coordenação entre
processos, demais famílias e escala de 22 GB permanecem abertas. EXT-01 mantém
seus ciclos pós-jogo nativos e os gates P0; esta dependência não homologa a
captura ponta a ponta nem libera replay de IA-03.

### Publicação de backup integral — OPS-02 · 08/12/2026

O backup online do SQLite agora escreve no diretório de destino com sufixo
`.partial`. O nome `atlas_core_*.sqlite3` só é publicado por renomeação após
a cópia e o fechamento das conexões. A listagem ignora cópias interrompidas.
Uma falha injetada após escrever parte do destino mostrou o defeito anterior
e agora confirma que o backup já existente continua legível e o novo só aparece
se concluído. O ensaio positivo existente verifica cobertura de commits no WAL,
igualdade da cópia e integridade na restauração; foi reexecutado em temporário.
Um encerramento forçado ainda pode deixar um `.partial` para diagnóstico local.
A restauração em escala segue condicionada à capacidade registrada no
[inventário](../atlas-long-term-storage-strategy.md#medição-da-série-isolada--08122026).

### Ciclo 2 — concorrência de backup e dispositivo alternativo

Durante o backup online em bancada, outra conexão SQLite sem a guarda Python
gravou dois valores na mesma transação WAL. A listagem ficou vazia durante a
cópia, o backup final passou em `integrity_check` e observou os registros como
uma unidade. O ensaio usa duas conexões no mesmo processo e ambiente isolado.

O volume C tinha 25,88 GB livres antes da bancada. O limiar documentado para
a cópia de 22,26 GB é 69,00 GB. D: (disco 0, NTFS, 109,19 GB livres) e
E: (disco 4, NTFS, 116,93 GB livres) são candidatos em dispositivos diferentes
do C: (disco 1). O futuro ensaio deve configurar uma raiz dedicada no
dispositivo escolhido, medir o espaço no destino imediatamente antes da
operação, usar backup consistente, restaurar em destino separado, validar
integridade e paridade e só então exercitar reversão. A restauração integral
ainda requer autorização e uma janela operacional.

## Liberação e limites externos

Testes reais cloud precisam de provedor configurado, escopo controlado e consentimento aplicável ao envio. Sem chave ou conexão, executar a cobertura simulada e registrar o teste real pendente; manter modo offline funcional.

AutoCapture exige cópia segura do save e ambiente FC26/Live Editor adequado. Sem esse ambiente, concluir apenas o que foi efetivamente validado e manter AT-003 e a liberação P0 correspondente pendentes. O plano não autoriza automações mais agressivas antecipadamente.

Relatórios históricos completos só devem ser liberados depois de avaliação real da qualidade e isolamento. Aceites são específicos ao cenário, modelo, versão e amostra registrados.
