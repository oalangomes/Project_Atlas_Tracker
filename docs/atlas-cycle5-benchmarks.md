# Atlas · Evidências e decisão do Ciclo 5

Baseline `b1cf60e`, branch `feat/atlas-audit-evolution`. A verificação começou com a árvore rastreada limpa e `scouting-2026-27/` fora do Git. As bancadas usaram cópias privadas de pacotes nativos, a cópia consistente PERF-01 e fixtures identificadas como controles. Os arquivos brutos estão em `artifacts/atlas-cycle5-2026-12-09/`.

## ARM-02 · Escrita residual

Três rodadas em ordem alternada materializaram 128.381 observações nativas de duas temporadas. A preserva uma linha TEXT por observação. B usa a otimização do Ciclo 4. O experimento de busca em lote conserva a representação B, trabalha com até 512 identidades por consulta e compara as tuplas candidatas integralmente. O modo experimental tem metadados próprios e evita misturar uma projeção sem digest com o resolvedor anterior. Em cada rodada a bancada conferiu todas as linhas, integridade e chaves estrangeiras. O percurso incremental também validou a encarnação.

| Classe do corte | A, mediana da transação | B | B com busca em lote | Razão lote/A | Gate 1,25× |
| --- | ---: | ---: | ---: | ---: | --- |
| Primeiro, 21.358 versões novas | 0,871 s | 1,658 s | 1,457 s | 1,67 | Bloqueado |
| Poucas mudanças, 971 versões novas | 1,185 s | 0,498 s | 0,462 s | 0,39 | Passou |
| Incremental, 7.952 versões novas | 1,002 s | 1,042 s | 0,924 s | 0,92 | Passou |
| Muitas mudanças, 14.897 versões novas | 1,137 s | 1,611 s | 1,489 s | 1,31 | Bloqueado |
| Virada de temporada, 21.471 versões novas | 1,193 s | 2,262 s | 1,926 s | 1,61 | Bloqueado |
| Incremental seguinte, 5.949 versões novas | 1,302 s | 1,077 s | 1,039 s | 0,80 | Passou |
| Chegada histórica, reexecução do sufixo de 3 cortes | 4,10 s | 3,82 s | 2,31 s | 0,56 | Passou em uma rodada |

Na chegada histórica, o watcher real recebeu o pacote de 30/11 mais antigo depois de dois cortes posteriores. As projeções remontaram 64.080 observações. O WAL de A/B/lote na transação foi 137,20/72,10/71,03 MB. O caminho histórico de A usou a mesma substituição de sufixo como controle. Os dois B foram medidos sob `cProfile` e mantiveram um leitor antigo durante o commit. Comparações da escrita histórica medem a projeção, separada do tempo do importador, e têm apenas uma observação por variante.

Na primeira importação, a pesquisa em lote fez zero consultas a versões. O perfil mediu 1,008 s de leitura e identidade, incluindo 0,746 s de resolução da assinatura de identidade, 0,277 s de inserções em lote e 0,450 s de commit. Na transição, houve 42 consultas em lote, 1,139 s de leitura e identidade, 0,395 s de inserção e 0,641 s de commit. O componente de resolução de identidade envolve desserializar JSON e normalizar nomes. O caminho B com digest também serializa candidatos e calcula SHA-256. No lote, o custo de ler e comparar versões cresce com o histórico da identidade. O perfil agrupa manutenção de índices com inserção e commit. A alocação de IDs usa o maior identificador já alocado uma vez por corte. A publicação do manifesto fica fora desses tempos.

**Decisão:** preservar 1,25× A para primeiro corte, virada e cargas comuns. As diferenças medidas do lote para A somam 0,587 s no primeiro corte e 0,733 s na virada. São operações que tendem a ocorrer uma vez por carreira e por temporada, respectivamente. Esses valores de projeção isolada ainda deixam em aberto o tempo de espera percebido em importação concorrente e publicação. O incremental com muitas alterações também excedeu a margem. Um orçamento próprio para primeiro corte ou virada exigiria medir o fluxo completo e aprovar o impacto para o usuário antes de mudar o critério.

Reprodução em [bancada de escrita](../scripts/atlas_cycle5_write.py) e [ensaio nativo](../scripts/atlas_cycle5_rehearsal.py). Evidências em `write/summary.json`, `write/profile-*.txt` e `hybrid-native/evidence.json`.

## ARM-05 e ARM-01/02 · Publicação híbrida

O [coordenador descartável](../scripts/atlas_cycle5_publication.py) reutiliza o migrador B e o codec zlib. A cópia SQLite selada mantém as tabelas, caches, configurações de leitura da geração e comprovantes originais. A camada de leitura monta B estático e descomprime apenas as colunas JSON dinâmicas consumidas. Os serviços leem os valores TEXT originais. Os comprovantes usam os nomes, as chaves e a ordem da tabela principal para reconstruir os hashes mesmo quando as linhas vêm da visão temporária. Uma primeira validação foi recusada pela falta de chave primária declarada na visão. Ao corrigir a leitura do schema original, a mesma geração esportiva pôde ser validada sem recalcular seus modelos.

| Estado durável | Condição e próxima operação |
| --- | --- |
| `planned`, `preparing_source` | Origem A disponível. Copiar via SQLite backup sob a guarda do produtor. |
| `migrating`, `validating` | Materializar B e zlib em arquivos privados. Conferir linhas, escopos, integridade e comprovantes. A admite novos leitores e escritores. |
| `ready`, `publishing` | Pausar admissão de escritores cooperativos, adquirir o slot SQLite com `BEGIN IMMEDIATE` e verificar a revisão da guarda e `PRAGMA data_version`. A admissão muda quando o manifesto `published` é substituído. |
| `published` | Um leitor admite e fixa a geração selada. Novas conexões da mesma jornada usam o mesmo conjunto de arquivos. |
| `recoverable_failure` | A permanece disponível. Uma nova tentativa reconfirma a origem. Arquivos parciais e prova da fase de falha ficam retidos. |
| `reversal_pending`, `reverted` | Toda nova admissão volta para A. Se a próxima ação for uma escrita cooperativa, a retirada é registrada antes de conceder a guarda. Leitores da geração antiga podem concluir. |

O diário é gravado por substituição atômica no mesmo diretório. Uma reinicialização durante staging retorna a A em falha recuperável. Uma reinicialização depois de `published` retira a geração experimental por segurança, pois a exclusividade da execução anterior não atravessa processos. A origem A é a autoridade das importações confirmadas antes e depois da publicação, e nenhuma base com WAL aberto é renomeada. Escritores externos são detectados na checagem final durante o preparo. Operação contínua com escritores externos depois da publicação exige outro contrato de admissão e fica fora da abrangência desta bancada. Os arquivos selados ficam retidos enquanto houver leitor capaz de usá-los.

Na execução nativa, três snapshots produziram 64.080 estados dinâmicos, seis comprovantes e suas cadeias de dependência. A geração explícita levou 56,12 s e a escrita do sidecar zlib, 6,85 s. As verificações decodificaram todas as linhas e conferiram hashes de entrada e saída, modelos, contexto, dependências, integridade e chaves estrangeiras. Nove respostas coincidiram integralmente entre A e híbrido, incluindo Perfil e histórico, Elenco, Comparação com finanças, agregados, temporadas, competições, Scouting, fatos da Comissão e Sports MCP. O ensaio `hybrid-gate/evidence.json` gravou a paridade das nove jornadas como condição de admissão no próprio manifesto. A paginação MCP tem assinaturas locais e seu cursor opaco foi comparado pela presença. A integração da bancada usa o leitor de scouting com requisito explícito de derivados persistidos.

O watcher confirmou um quarto corte depois da publicação. O leitor fixado continuou lendo os três cortes selados. A nova admissão voltou para A e a reversão preservou o quarto corte. A regressão de fila usa o executor real e resposta de provedor controlada. Ela publica uma geração com o relatório em andamento, publica métricas pela guarda e conserva ambos os caches gravados em A. Os controles com reset, configuração, commit SQLite concorrente e falhas de manifesto cobrem o mesmo coordenador em cópia reduzida. O encerramento forçado foi exercitado durante migração e depois do manifesto. O operador pode voltar para A antes da primeira escrita e depois da confirmação de novas observações sem copiar arquivos por cima do banco.

A bancada usa A mais os arquivos de leitura. A geração publicada ocupou 711,86 MB, incluindo 548,80 MB da cópia selada, 71,54 MB de B e 91,52 MB do sidecar dinâmico, com índices incluídos. Os 11,84 GB de economia física nas duas famílias do Ciclo 4 continuam restritos àquelas famílias. A migração física que retiraria as tabelas originais e permitiria gravar no híbrido ainda requer desenho e prova das operações de escrita, restauração, índices, caches e comprovantes. No gate de leitores, a mediana aquecida de Scouting foi 672 ms em A e 1.188 ms no híbrido. O maior valor dos dois GETs aquecidos foi 750 ms em A e 1.219 ms no híbrido, acima da tolerância de 1,20× A. O ensaio reduzido sustenta a publicação como geração de leitura, com retorno a A na próxima escrita.

## PERF-03 · Perfil persistido

O GET de Perfil aceita `?derived=stored`. Nesse modo, as conexões desta requisição usam SQLite `mode=ro` e `query_only`. O Perfil informa a versão requerida, a versão encontrada e o estado de dinâmicas e mundo. Se faltar derivado, houver incompatibilidade de versão ou o mundo precisar de atualização, a estimativa dinâmica fica indisponível e os fatos importados continuam acessíveis. Os totais de temporada sem fonte aparecem indisponíveis. As estatísticas simuladas são exibidas somente com contexto compatível de mundo. A avaliação de finanças usa o mesmo cálculo com o estado persistido admitido. A consulta histórica usa o corte pedido e não inicia regeneração. O modo convencional do Perfil permanece disponível para os consumidores que acionam a geração sob demanda.

| Consumidor | Responsabilidade atual |
| --- | --- |
| Perfil `derived=stored`, Comparação com finanças de corte, Sports MCP | Consulta. Comparação e MCP já possuíam contratos próprios. O novo modo disponibiliza status do modelo no Perfil. |
| Perfil convencional, finanças de elenco e clube, Scouting, tabelas e estatísticas de mundo | Consulta com preparação e, conforme o fluxo, geração sob demanda. A simulação também é preparação para o cálculo de dinâmicas. |
| Fatos da Comissão e auditoria dos derivados | Preparação de fatos em leitura e verificação de comprovantes. |
| `ensure_snapshot` de dinâmicas e mundo, worker de relatório | Geração, incluindo predecessores, e publicação transacional após reconferência das entradas. |
| Métricas da Comissão e gravação de cache da fila | Consulta ou cálculo fora da guarda, publicação com validação sob a guarda. |
| CLI de recuperação, importação histórica e reset | Recuperação ou manutenção explícita. A invalidação segue os vínculos temporais e a guarda. |

A consulta persistida enxerga apenas o estado commitado enquanto outro escritor está em geração. Sem um job durável associado àquele derivado, o servidor não deduz que há geração em andamento. Dados parciais continuam com sua cobertura observada. Validade de versões e contexto para exibição não substituem a auditoria integral de recibos. Os demais GETs que geram continuam como gate de adoção de um leitor estritamente passivo para toda a aplicação.

Na série nativa de três cortes, o primeiro Perfil por HTTP levou 281 ms em A e 234 ms no híbrido, aquecido 250 e 242 ms. A série é de laboratório com cache de SO possivelmente aquecido. O índice experimental do Ciclo 4 reduziu a mediana histórica em B de 5,05 s para 3,31 s.

No Edge em modo headless, o navegador abriu o Perfil da aplicação usando `derived=stored` sobre duas cópias do mesmo recorte. A primeira renderização útil levou 849/844 ms sem/com índice. A mediana de três aberturas seguintes foi 850/842 ms. O primeiro byte aquecido teve mediana de 438/373 ms. O índice acrescentou 287 páginas de 4 KiB (1.175.552 B) e levou 0,12 s para ser construído. Uma importação nativa idêntica acrescentou 59.289.600 B sem índice e 59.740.160 B com índice. Os tempos de 4,14 s e 3,94 s descrevem apenas uma execução por configuração. A adoção do índice segue em bancada. O recorte agrega poucas inscrições históricas e a amostra visual e de escrita não sustenta uma decisão em escala. Evidências em `profile-visual.json` e `profile-index-import.json`.

## OPS-02 · Backup e recuperação dos comprovantes atuais

A leitura da carreira Plymouth em 09/12 encontrou 137 cortes, 1.711 relatórios no cache e 18 comprovantes, nove de cada família. O SHA-256 da sequência ordenada de comprovantes coincide com o inventário do Ciclo 4. O tamanho lógico chegou a 24.131.760.128 B e o preflight do reset pede 74.808.456.396 B livres **depois** de alocar a cópia alvo. A: tinha 63,02 GB livres, C: 35,31 GB e D: 86,93 GB. Mesmo colocando a cópia nova em D:, restariam 62,80 GB para o reset, e D: já contém o backup independente histórico. E: permanece fora do ensaio devido ao erro de dispositivo observado no Ciclo 3. Nenhuma etapa de cópia integral ou reset atual foi iniciada.

Quando houver capacidade, usar o [ensaio de recuperação](../scripts/atlas_recovery_rehearsal.py) sobre uma origem consistente recente em destino validado e backup independente. Registrar as identidades dos cortes, inventário e hash ordenado de comprovantes, integridade e relatórios antes de abrir a cópia. Conferir cadeias, versões e hashes de geração com `verify_generation_receipt_scope`. Executar reset, reimportação com pacote privado verificado e retorno ao backup, e conferir novamente recibos e relatórios. A prova reduzida de seis comprovantes do coordenador não cobre essa recuperação integral. Evidência de capacidade em `recovery-current.json`.

## IA-02 · Fundamentação e hipótese anterior

O localizador do script deste ensaio está no
[índice PR15](evidence-index.md#pilotos-arquivados-na-pr-15).

O piloto arquivado `scripts/atlas_cycle5_grounding.py` fixou qwen3.5:9b, seed 1723, temperatura zero, orçamento de 900 tokens por geração e no máximo uma revisão. Registrou separadamente saída inicial, provas recusadas, revisão, provas aceitas e cobertura. As ferramentas Sports MCP materializaram os fatos da cópia. O gerador participou pela API local, com as provas já coletadas. O validador conferiu a evidência por corte e revisão, valor tipado, origem, natureza e denominador. A publicação do diagnóstico se restringe às afirmações verificadas.

| Caso | Resultado após a revisão, quando aplicada |
| --- | --- |
| Pós-jogo | O placar apareceu no conteúdo, mas a decisão e a referência não passaram. |
| Evolução individual | Dois pontos com referência e cobertura completas, 71→72 de overall e potencial 74 nos dois cortes. |
| Cobertura e denominador | Reconheceu a limitação, mas inventou chaves de evidência e não entregou os fundamentos requeridos. |
| Contradição longitudinal | Classificou a contradição, mas colocou a prova inteira no campo de valor em vez da projeção validável. |
| Informação posterior | O catálogo recusou o corte futuro. O modelo corrigiu a decisão para limitada, mas a afirmação de suporte foi recusada. |

Ao comparar a cópia histórica com a fonte atual nos cortes 118, 119 e 126, as respostas mantiveram os valores enquanto a revisão mudou. No sexto caso, o catálogo recusou a revisão antiga do corte 119 com `stale_revision`. A verificação rematerializou o mesmo placar na revisão atual e a saída do modelo informou o placar e a revisão corrente, recusando o reaproveitamento direto. Dois de seis casos atingiram os critérios integrais do diagnóstico. A matriz A/B/C completa fica bloqueada pelos critérios históricos de zero afirmação crítica sem evidência e pelo piso de 95% de afirmações e referências verificadas.

O controle A usou o fluxo nativo da Comissão, com o mesmo modelo e teto de 900 tokens, em SQLite de leitura. O relatório pós-jogo do corte 118 foi recusado por partida sem conclusão. No corte 119, a geração de forma individual atingiu 900 tokens, produziu JSON incompleto e caiu no resumo determinístico. Esse controle adaptou somente o transporte para o Ollama privado e usou o formato nativo da Comissão. Não houve gravação de relatórios. As instalações OpenCode localizadas em WSL e Windows eram 1.19.5. O piloto ACP anterior tinha fixado 2.0.31, e as duas vias OpenCode ficaram sem nova execução pareada com essa versão. Evidência em `native-commission-control.json`.

No [par longitudinal](../scripts/atlas_cycle5_memory.py), uma geração anterior produziu a hipótese no corte 118. O ai-memory 3.4.7 em instância privada recuperou 900 B de hipótese e referência antes da geração do corte 119, sem Dreaming ou captura automática. Ambos os braços confirmaram o placar 0–1 com fonte snapshot e recomendaram usar apenas o placar. Com memória, o modelo deixou de afirmar sem prova que a ação anterior não fora executada. Ainda classificou a recomendação anterior como desconhecida mesmo após recebê-la. O ganho observado é pontual. A revisão da recomendação e o benefício esportivo longitudinal ainda não atingiram o critério de adoção. Evidências em `grounding.json`, `same-cut-revision.json`, `same-cut-inference.json` e `memory-effect.json`.

## EXT-01 e SEG-01

O arquivo `auto_capture_monitor.csv` registrou `monitor_started` às 09:36:41 de 09/12 com AutoCapture 1.1.14, Snapshot 1.1.1 e MatchStats 1.1.3. O snapshot de inicialização foi registrado às 09:36:39 com `capture_id` vazio, seguido da armação. A cadeia de uma partida nova permanece pendente. O [roteiro do exportador](exporter-operations.md) define a coleta ponta a ponta.

A evidência sanitizada do Ciclo 4 permanece válida para o conjunto auditado. Os 2.149 blobs e o backup de D: não foram varridos novamente. A decisão sobre trocar a credencial é do operador. O [procedimento de proteção e rotação](plano-evolucao-2026-11-10/entrega-0-estabilizacao-seguranca-contratos.md) mantém a segunda conta Windows pendente.

## Artefatos e decisão

Manter os resultados brutos, manifestos e saídas de teste como evidência do ciclo. Os SQLite de benchmark e as gerações seladas são reproduzíveis a partir dos pacotes arquivados e ficam retidos até autorização de descarte. O arquivo de 1.004.777.472 B do teste visual do Ciclo 4 é reproduzível e permanece retido. O backup histórico de D: com 22.259.601.408 B conserva a política de backup protegido. Diretórios de ensaios interrompidos são temporários com evidência de falha no diário e devem permanecer junto à execução até análise ou descarte autorizado. O `artifact-inventory.json` relaciona caminhos, tamanhos, finalidade e retenção.

O backend executou 882 testes no Windows com 11 skips e 893 no WSL2 com 21 skips. Os 176 testes de frontend e a verificação do bundle TypeScript passaram. Depois do ajuste de campos indisponíveis, o Perfil em modo persistido voltou a entregar JSON idêntico em A e híbrido. Os resultados estão em `windows-final-v2.log`, `wsl-final.log`, `frontend.log`, `frontend-check.log` e `profile-final-http.json`.

**Classificação da candidata de armazenamento: apta a novos experimentos.** A bancada demonstrou leitura híbrida sobre cortes nativos, cadeia íntegra de recibos e reversão sem perda da importação seguinte. Primeiro corte, muitas mudanças, virada e Scouting ainda excedem os limites observados. Faltam escrita na própria representação híbrida, manutenção controlada com escritores entre processos, confirmação do ganho integral e recuperação da cópia atual. A classificação se refere à bancada isolada.
