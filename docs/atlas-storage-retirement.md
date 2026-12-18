# Encerramento das bancadas de armazenamento

> Decisões e execução de 11/12/2026. A implantação posterior de H e a
> disponibilidade dos backups têm registros no [índice de evidências](evidence-index.md).
> Os caminhos privados citados identificam artefatos da época.

**Estado em 11/12/2026.** O Atlas Storage v2 está congelado. Documentos experimentais continuam como registros históricos. O banco operacional e os arquivos de recuperação do ARGILA têm ciclo de retenção próprio.

## Dependências do Atlas ativo

| Componente | Origem confirmada |
| --- | --- |
| ARGILA | Workspace `ws_f5151a33099c`, banco em `%LOCALAPPDATA%/ProjectAtlasTracker/workspaces/ws_f5151a33099c/atlas_tracker.sqlite3`, corte 150 e 149 snapshots na inspeção. O processo ativo não usa `--authority-lab`. |
| Watcher e importador | A pasta configurada é `Documents/FC26 Export/Snapshots`. MatchStats usam a árvore `Documents/FC26 Export/MatchStats`. Os schemas e a referência padrão são versionados no projeto. |
| Comissão | Relatórios e fila acessados pelo banco da carreira. O teste do relatório automático da fixture 468240 recebeu HTTP 200 com resultado. Os backups registrados pelo replay não apontam para `artifacts/`. |
| Frontend | O servidor entrega `atlas/static/app.js`. O destino padrão da compilação é `frontend/.build/app.js`. |
| Proveniência de MatchStats | Os exports 61 e 72 ainda registram caminhos em `artifacts/`. Partida, métricas e Comissão consultam as linhas já importadas. As ferramentas de auditoria de pacotes também examinam a referência física. |

As configurações dos workspaces Main e ARGILA não apontam para `artifacts/`. A varredura de processos e tarefas agendadas Atlas/FC26 não encontrou um laboratório em uso. Foram consultadas as colunas de caminho em snapshots, MatchStats, referências, mídia, pulsos de transferência e replay da Comissão. Os dois arquivos de MatchStats listados no acervo são a exceção de proveniência. No export 72, o `content_hash` armazenado identifica o conjunto composto da recuperação, e o SHA-256 físico do JSON é registrado à parte. Acervo privado da auditoria (`backups/atlas-storage-retirement-2026-12-11/`).

## Acervo e reprodução

- `backups/atlas-storage-retirement-2026-12-11/evidence.zip` guarda os arquivos de evidência por SHA-256. `path-index.json` dentro do ZIP lista cada caminho original, o hash e, conforme o caso, o membro arquivado, o objeto Git idêntico ou a justificativa para descarte. Candidatos sem equivalente no Git foram preservados no acervo. O ZIP não incorpora cópias integrais dos bancos experimentais.
- `archive-report.json` registra o hash do ZIP, a alocação em C: e a prova de comparação dos pacotes. `retirement.json` registra os ponteiros retirados de descoberta e a representação que cada registro de autoridade selecionava. `retired-discovery/` contém os registros retirados, preservados byte a byte. Esses nomes de arquivo pertencem ao acervo histórico.
- `referencias-versionadas.txt` lista a documentação e os scripts com caminhos antigos. Referências históricas podem ser resolvidas no índice sem reescrever relatórios passados. Em novas execuções do reparo seletivo de identidade, indicar `--output-dir backups/player-identity-repair`. A configuração explícita de recuperação do ARGILA está em `backups/atlas-storage-retirement-2026-12-11/argila-settings.json`. Os comandos experimentais mantêm seu código e não fazem parte do fluxo de produção.

Para recuperar uma evidência no acervo local, a partir da raiz do projeto:

```powershell
python -B backups/atlas-storage-retirement-2026-12-11/read_evidence.py argila-retroactive-2026-12-11/preview.json .\preview-argila-148.json
```

Para duplicatas identificadas no Git, `git cat-file blob <gitBlob>` lê o objeto referenciado. Bancos e sidecars de ensaio ficam representados por inventário, SHA-256, versão, procedimento e resultados registrados. Isso permite reconstruir o procedimento com os insumos preservados e o código versionado, sujeito à disponibilidade da fonte original e do checkpoint daquela rodada.

Em 11/12, três publicações híbridas foram retiradas. Os registros de `cutover` e `cycle10-native` apontavam para A reconciliado na época 3. Os cinco diários de publicação, sete marcadores de sidecar e dois registros de autoridade foram arquivados fora da área lida pelos launchers. A tentativa de resolver uma autoridade aposentada recusou os dois caminhos. Os bancos das bancadas ficaram intactos. Depois da retirada, o ARGILA manteve o corte 150, o watcher avançou, o bundle manteve o hash e a Comissão respondeu HTTP 200 com o relatório publicado.

Os 30 diretórios de snapshot e os quatro de MatchStats encontrados nas bancadas tinham cópias externas idênticas para os arquivos comparados. Três cópias históricas de save, embora preservadas no ZIP, ficam também nos seus caminhos porque os arquivos correspondentes já não estão na pasta de saves do jogo. As duas fontes MatchStats continuam nos caminhos registrados no banco.

## Alternativas medidas

| Alternativa | C: | D: | F: | Consequência |
| --- | ---: | ---: | ---: | --- |
| A. Exclusão completa | 19.532.192.112 bytes | 0 | 0 | Exige resolução externa da proveniência dos dois exports e preservação dos três saves históricos fora da pasta. Os caminhos gravados no banco deixariam de resolver diretamente. |
| B. Limpeza máxima, recomendada | 19.486.128.496 bytes | 0 | 0 | Mantém cinco arquivos, com 46.063.616 bytes alocados, e os diretórios necessários para acessá-los. |
| C. Adiamento até a recuperação | 0 agora. Até 19.486.128.496 bytes depois, conforme nova medição | 0 | 0 | Adia a limpeza experimental. A possível aposentadoria da bancada em D: e dos arquivos experimentais em F: exige uma decisão posterior à janela de reversão. |

Os valores são alocações de arquivos na origem, com o acervo de 125.419.520 bytes já gravado fora de `artifacts/`. As projeções excluem o espaço ocupado pelo diretório mestre do NTFS e outras variações de volume. O manifesto B contém 61.345 arquivos e 3.284 diretórios que só podem ser removidos após ficarem vazios. Seu SHA-256 é `3851e30fab6e6ee220b55d4134af1665036db0f6b0a3f227ae776dc111185d45`. Manifesto com caminhos absolutos (`backups/atlas-storage-retirement-2026-12-11/lote-maximo.txt`) · Resumo por categoria (`backups/atlas-storage-retirement-2026-12-11/lote-maximo-resumo.json`).

## Condições da limpeza e próximos controles

O lote de exclusão exige autorização específica do manifesto. Antes de executar, verificar o hash do lote, a identidade e os handles dos arquivos, a ausência de redirecionamentos e alterações no inventário. Remover somente os arquivos listados. Remover diretórios listados apenas se estiverem vazios. Preservar a bancada de ARGILA em `D:/Atlas-ARGILA-Cycle11-Recovery`, o backup independente em `D:/Atlas-Cycle3-2026-12-09-Backup-02` e os arquivos em `F:/Atlas-ARGILA-Cycle11-Undo` até a aceitação e revisão da janela de reversão. Preservar o banco ativo, saves, exports originais e `scouting-2026-27/`.

Após a limpeza autorizada, medir espaço livre de C:, D: e F:, recalcular a reserva com o tamanho atual do banco e confirmar workspace, corte, watcher, bundle e relatório da Comissão. O cálculo de capacidade do corte 150 já aponta uma margem em C: na auditoria. A prévia assinada do corte 149 precisa ser atualizada para o corte vigente em uma preparação operacional separada.

## Resultado da limpeza autorizada

Em 11/12/2026, foram excluídos os **61.345 arquivos e 3.284 diretórios vazios** do manifesto B. A alocação dos arquivos removidos era de 19.486.128.496 bytes. O ganho medido em C: foi de **19.504.705.536 bytes**, com espaço livre de 52.427.395.072 para 71.932.100.608 bytes. D: e F: tiveram variação zero durante a exclusão. A comparação de inventário confirmou somente os cinco arquivos retidos em `artifacts/`. Os cinco e o acervo privado conservaram seus SHA-256. A bancada antiga, os arquivos de reversão, o novo backup auditado e `scouting-2026-27/` foram conferidos antes e depois da exclusão. Execução e hashes (`backups/atlas-storage-retirement-2026-12-11/clean-executed.json`).

Após a limpeza, o ARGILA respondeu no corte 151 e o watcher avançou com fila de snapshots `ready` vazia. O último pacote foi importado pelo fluxo natural. O status `degraded` registra o aviso sobre 78 valores de `Profitability` fora da faixa, preservados no formato original. O diagnóstico confirmou o export 85 completo e vinculado ao corte 151. O bundle servido manteve seu SHA-256 e a Comissão entregou o relatório publicado testado. [Procedimento de recuperação seletiva](atlas-cycle11-operations.md#recuperação-seletiva-de-derivados). A prévia e o ensaio do corte 151 estão no acervo privado.


## Aposentadoria do Layout A nos workspaces locais

Em 18/12/2026, o inventário de `workspaces.json` encontrou dois workspaces. ARGILA (`ws_f5151a33099c`) já era H, época 2, e permaneceu ativo. Sheffield Utd (`main`) estava arquivado em A, com uma carreira e 14 snapshots. A conversão offline produziu H, época 1, em `%LOCALAPPDATA%/ProjectAtlasTracker/storage-v2/atlas_storage_v2.sqlite3`. A operação atualizou o vínculo de Sheffield. Seu estado arquivado e a seleção do ARGILA foram preservados.

A conversão criou um único arquivo candidato permanente. A normalização de esquema ocorreu na candidata. A verificação comparou todas as tabelas lógicas antes e depois da mudança de representação, preservou as identidades dos 14 cortes e aprovou `quick_check` e `foreign_key_check`. A origem A de Sheffield e seus arquivos auxiliares foram retirados mediante autorização após o aceite. O registro local é `storage-v2/layout-a-retirement.json`, com os caminhos e 2.243.727.360 bytes removidos. O H resultante ocupa 1.035.780.096 bytes. O checkpoint H/179 do ARGILA conserva sua retenção própria.

| Superfície | Classificação da dependência de A |
| --- | --- |
| Launcher, seleção e criação | O launcher exige autoridade H na abertura normal, impede selecionar A antes da migração e cria perfis novos diretamente em H. |
| Clonagem explícita | A clonagem ramifica H diretamente e mantém o vínculo próprio do novo workspace. |
| Inventário de workspaces | A leitura de metadados nativos relaciona arquivos ainda por migrar. |
| `Database`, `FencedA` e alternância do registro | Formato de entrada para migração e infraestrutura de laboratório. As guardas da geração H continuam compartilhadas. |
| `catch-up`, `sync-frozen-a` e reversão física | Entrada de migração para autoridades A remanescentes e evidência histórica de publicação ou reversão. A recuperação do ARGILA usa H. |
| Reset e reparos de derivados | O reset saiu da interface operacional e sua rota retorna HTTP 410 antes de parar o watcher ou abrir o banco. `CareerResetService` e os reparos que só operam em A ficam no acervo de engenharia e nos testes históricos. A recuperação operacional usa o checkpoint de H. |

[Backlog LA-01 a LA-08](backlog-consolidado.md#aposentadoria-do-layout-a) · [Storage V2](storage-v2.md)

## Aceite operacional do LA-08

Em 18/12/2026, o ARGILA encerrou normalmente e reiniciou a revisão `463a585` a partir de um worktree limpo. O runtime abriu o mesmo SQLite H, época 2, sem troca de autoridade. Duas varreduras foram observadas, a seleção ficou `confirmed` e a fila de snapshots estava vazia.

O corte 179, os 10 recibos conciliados com o diário e a testemunha SQL e as 34 âncoras foram preservados. A consulta da fixture 573819 no corte 179 confirmou MatchStats disponível. O arquivo H e o manifesto do checkpoint H/179 conservaram suas identidades. Nenhuma cópia SQLite foi criada na janela. O registro local do ensaio é `la08-20261218T205220Z`, com estados anterior e posterior, logs de startup e prova do consumidor. [Recuperação do ARGILA](unified-ingestion/save-ingestion-operations.md#aceite-do-base-03-em-argila)
