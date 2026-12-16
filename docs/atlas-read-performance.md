# Performance das consultas do Atlas

Os resultados abaixo preservam os recortes medidos. A fila vigente de novas medições e otimizações está em PERF-01–PERF-04 do [backlog consolidado](backlog-consolidado.md); tempos históricos não são uma nova linha de base.

Medição de 26/11/2026 no workspace ativo, carreira 1, snapshot 111, banco SQLite de 19,5 GB. As medições diretas usaram `mode=ro`. Os tempos abaixo são locais e dependem do cache de páginas do Windows e da carga concorrente.

| Caminho medido | Antes | Depois | Verificação |
| --- | ---: | ---: | --- |
| SQL de estatísticas do elenco | 3,36–3,77 s | 0,078–0,087 s | Três execuções por versão, linhas e SHA-256 idênticos. O plano passou de `SCAN` para `SEARCH` por snapshot no índice existente. |
| Tela de dados da partida em Análise | 27,37 s e 1,96 MB na resposta agregada | 1,03 s e 396 kB na projeção | Mesmos campos de MatchStats, contexto defensivo e seleção de temporada. |
| Visão geral de Análise | 27,37 s e 1,96 MB na resposta agregada | 6,23 s e 353 kB na projeção | Mesmas métricas, histórico, atividade, qualidade e resumo de MatchStats. |
| Cache da Comissão para uma atuação | 0,286 s e 1.569 SQL | 0,071 s e 122 SQL | Mesmo JSON salvo, incluindo estado e hash de evidências. |
| Cache da Comissão para a partida | 0,337 s e 1.569 SQL | 0,233 s e 122 SQL | Mesmo JSON salvo, incluindo estado e hash de evidências. |

Os tempos do elenco abrangem a consulta principal. A rota também calcula finanças, dinâmica e mídia. O log de produção `%LOCALAPPDATA%/ProjectAtlasTracker/logs/atlas_performance.log` registra requisições a partir de 0,75 s e ajuda a localizar picos. A distribuição desse arquivo descreve somente requisições registradas.

Nas medições diretas de Análise, a resolução de mídia foi substituída pela mesma referência vazia nas duas versões. Os campos usados pelas seis telas coincidiram com a versão agregada anterior, considerando o filtro de clube nas listas de movimentações. As seis projeções também responderam HTTP 200 no servidor isolado. O Chromium confirmou a navegação entre abas, a leitura individual sob demanda e o reuso de GETs concorrentes. As respostas de jogador e de geração da Comissão nessa verificação de interface vieram de fixtures locais.

## Caminhos de leitura

- **Elenco.** A agregação de `season_stat_states` recebe o snapshot antes do agrupamento. A associação continua usando o clube representado pelo atleta, inclusive em elencos com empréstimos e múltiplas competições.
- **Análise.** `GET /api/careers/{career_id}/analysis` aceita `view=overview|performance|squad|seasons|records|season-report`. As telas pedem sua projeção. Desempenho usa MatchStats e contexto defensivo. Elenco usa composição, evolução e resumo de MatchStats. Comparação calcula a tabela por temporada. Visão geral, recordes e relatório limitam movimentações aos clubes geridos no período. O formato agregado continua disponível ao omitir `view`. `season_index=-1` seleciona todas as temporadas disponíveis.
- **Movimentações.** Uma comparação restrita ao clube parte dos jogadores vinculados a ele em cada lado do par de snapshots. Isso cobre entradas e saídas mesmo quando o atleta pertencia a outro clube no início do par. O perfil restringe a comparação pelo ID do atleta. A deduplicação de acordos e a exclusão de transferências explicadas por empréstimos continuam no caminho comum.
- **Comissão.** Os antecedentes coletivos reutilizam a seleção de export elegível e a normalização de métricas de equipe. As métricas individuais são hidratadas apenas quando consumidas, com uma junção para nome, posição registrada e clube no snapshot de origem. Quando habilitada, a fila gera somente a análise coletiva das novas partidas. A ficha consulta o estado da fila e recupera a análise publicada quando a revisão muda. Os relatórios individuais são solicitados sob demanda.

## Cache e próximos pontos de medição

O frontend compartilha a promessa de um GET idêntico em curso para Análise, Rotação, Elenco e status de relatório da Comissão. Ao concluir, o próximo GET consulta novamente a API. A invalidação já usada pelas importações e alterações da interface também limpa essas promessas.

### Fila de análise coletiva de partidas

Em 08/12/2026, seis bancos descartáveis com as mesmas fixtures sintéticas compararam a fila desativada com a fila ligada durante uma chamada ao provedor controlado. Cada condição teve três primeiras leituras após montar o estado do Atlas e 21 repetições aquecidas. O teste cronometrava o importador e os handlers em Python, sem navegador. O provedor ficou aguardando uma barreira do teste, o que mede a concorrência enquanto a chamada está pendente. Ainda faltam medir uso de CPU e memória durante a inferência real, tempo de publicação após o provedor responder e o fluxo por uma partida real do AutoCapture.

| Operação, em ms | Desativada, p50/p95 na primeira leitura | Em geração, p50/p95 na primeira leitura | Desativada, p50/p95 aquecido | Em geração, p50/p95 aquecido |
| --- | ---: | ---: | ---: | ---: |
| Importar snapshot | 71,49 / 72,59 | 61,31 / 106,91 | 65,77 / 73,99 | 65,11 / 83,72 |
| Rota de detalhe da partida | 68,43 / 82,39 | 62,59 / 63,41 | 58,99 / 84,11 | 60,32 / 77,70 |
| Rota de status do Atlas | 36,13 / 44,57 | 35,69 / 36,13 | 23,01 / 27,76 | 23,66 / 27,49 |

A fila usa um índice para localizar o próximo trabalho, reserva a execução em uma transação curta e chama o provedor sem bloquear a escrita no SQLite. A publicação usa o mesmo cache da Comissão e confirma a versão das fontes antes de marcar o trabalho como concluído. Na ficha, a consulta indexada traz o estado e carrega o relatório apenas quando a revisão exibida muda. [Configuração e operação](comissao-tecnica-atlas.md#análise-automática-de-partidas)

### Agendamento anterior em lote

A entrega [Abrir pelo futebol](auditoria-ux-funcional-2026-11-27.md) retirou o agendamento anterior da abertura da ficha e da importação. A medição abaixo descreve esse processamento em lote.

`queue_auto_commission_reports` abre uma transação de leitura para checar a partida e os atletas. A carreira, a partida e o snapshot selecionado delimitam o contexto, incluindo a sequência de importação que define os exports elegíveis. Calendário, contexto do adversário, histórico coletivo e MatchStats da partida são carregados uma vez. Cada relatório conserva seus fatos individuais, a comparação por atleta e o hash de evidências.

O contexto compartilhado dura apenas durante a checagem do lote. A transação termina antes de os jobs entrarem na fila. Cada worker abre sua própria conexão e revalida as fontes esportivas e o cache persistente, incluindo importações confirmadas enquanto o job aguarda.

No SQLite ativo em modo somente leitura, a checagem da partida 1707 no snapshot 113 processou 17 relatórios, todos já no cache persistente. Em três execuções por revisão, a mediana passou de **0,586 s para 0,168 s**. O contador do SQLite passou de **2.062 para 159 instruções**, incluindo os comandos da transação. Os 17 hashes de evidências foram idênticos. A medição fixou o idioma, substituiu o agendador por um registrador local e excluiu o relatório de identidade da temporada. Ela cobre a decisão de agendamento e não mede a geração de texto.

Para guardar projeções completas entre requisições, a invalidação precisaria acompanhar vínculos e supersessões de MatchStats, edições manuais e configurações de apresentação.

### Finanças e dinâmica do Elenco

A rota de Elenco consulta a dinâmica e os dados financeiros em lote. Depois de verificar a simulação uma vez, lê os estados individuais do snapshot, os vínculos de elenco e os contratos em consultas agrupadas. O cálculo usa uma data efetiva por snapshot e um contexto de mercado por clube durante a requisição. Os salários observados, as avaliações e a ordem da resposta continuam vinculados a cada atleta. As chamadas de perfil individual reutilizam o cálculo com um único ID.

No snapshot 113, com 30 atletas no Elenco e 21.359 estados de jogador no banco, a mediana de quatro leituras passou de **3,852 s para 0,189 s**. As instruções SQL passaram de **545 para 19**, as conexões de **121 para 5** e a verificação da simulação de **30 para 1**. O JSON teve o mesmo SHA-256 nas oito execuções. A medição usou o SQLite ativo em modo somente leitura, com a mesma resposta vazia de mídia nas duas versões. Mede a montagem do Elenco com os estados já calculados.

### Página de Clube

Clube usa o mesmo lote de finanças e dinâmica. Para clubes com jogadores no elenco, a chamada em lote prepara os estados antes de o Clube ler as estatísticas simuladas. Uma consulta ao Clube sem jogadores só prepara a simulação mundial, usada na classificação e nas estatísticas coletivas.

No snapshot 113 do banco ativo, a resposta do Clube com 30 atletas teve o mesmo SHA-256 nas oito execuções. A mediana passou de **4,430 s para 0,546 s**, as instruções SQL de **501 para 60** e as conexões de **129 para 11**. A medição chamou a consulta do Clube sobre SQLite em modo somente leitura, com respostas de mídia vazias e sem decorar o JSON com os filtros da API.

### Primeira abertura do Elenco

`GET /api/snapshots/{id}/squad?view=roster` devolve os dados importados do elenco sem disparar o modelo financeiro ou a simulação. A interface começa pela consulta completa. Se ela ainda estiver pendente após 300 ms, pede a prévia e disponibiliza a lista e os filtros assim que ela chega. Os valores são preenchidos na mesma tabela quando a consulta completa termina. Se ela falhar após a prévia, a lista fica disponível e a interface permite tentar novamente. O GET sem `view` continua devolvendo a resposta completa.

Uma cópia seletiva do banco manteve os estados calculados do snapshot anterior (112) e iniciou o snapshot 113 com a simulação e a dinâmica pendentes. A prévia devolveu as 30 linhas **0,376 s após o início da abertura**, incluindo a espera de 300 ms e concorrendo com a consulta completa. A consulta completa levou **14,097 s**, dos quais **7,284 s** foram da simulação mundial do snapshot. A segunda consulta completa levou **0,193 s** e apresentou o mesmo JSON da primeira. A medição isola mídia e decoração da API. O cenário de vários snapshots anteriores pendentes fica fora desse recorte. O custo e as dependências da simulação estão na [auditoria de armazenamento](atlas-storage-optimization.md).

### Relógio da carreira

A inicialização e o polling usam `GET /api/careers/{id}/clock?view=summary`, que devolve a data efetiva, a fonte e os identificadores. A página de Importações continua usando o formato completo, com contagem e até 20 pulsos recentes. Quando o polling detecta um snapshot novo, o carregamento dos seletores reaproveita o status já recebido e faz uma leitura do relógio.

A versão anterior executava seis instruções SQL para atualizar o relógio. O resumo executou **duas** no mesmo banco, e o relógio completo passou a executar **quatro**, com o mesmo JSON. A carreira medida tinha zero pulsos gravados. O teste com pulsos confirma a seleção da data mais recente e a preservação da lista. O resumo também evita a resolução de nomes e o filtro de apresentação, pois devolve apenas metadados do relógio.

## Verificação

Execute `py -3 -m unittest discover -s tests -q` e `npm.cmd run build --prefix frontend`. Para reproduzir a medição SQL do elenco, use a consulta de `_squad` em `atlas/server_query_dashboard.py`, compare `EXPLAIN QUERY PLAN` com a revisão anterior e confira o resultado completo no mesmo snapshot. Para as projeções de análise, compare os campos consumidos pela tela com a resposta agregada no mesmo banco e período. As listas de movimentações da visão geral e do relatório usam o recorte do clube gerido.

Em Chrome headless com APIs locais simuladas, a inicialização e o polling buscaram o resumo do relógio. Importações buscou o histórico completo. O teste do Elenco confirmou a prévia, a preservação do foco e do filtro ao chegar o financeiro, além da recuperação após uma falha simulada.

## Início de PERF-01 03/12/2026

O bloqueio de DAD-02 não impede esta frente: a equivalência de xG depende de
novos pares reais, enquanto a medição usa as fontes e contratos já disponíveis.
Esta é uma **coleta inicial de APIs de leitura**, não a conclusão de PERF-01.

**Recorte.** Medidor no checkout `b92f671`, árvore inicialmente limpa, Python
3.12, Windows; aplicação já aberta em `http://127.0.0.1:8765/`, PID 8388 iniciado
em 03/12 às 07:41:26 (America/Sao_Paulo). A API confirmou workspace ARGILA
`ws_f5151a33099c`, carreira 1, snapshot 127, data da carreira 28/06/2026,
temporada 1, sequência de importação 126. O processo não foi reiniciado para a
coleta; o SHA indicado identifica o checkout do medidor, não uma versão exposta
pelo processo HTTP.

**Método.** Três ciclos sequenciais das cinco rotas abaixo, na ordem da tabela,
sem requisições paralelas do medidor. Cada GET usou `urllib.request.urlopen`,
com timeout de 90 s, e registrou primeiro byte, corpo completo, JSON pronto,
bytes e SHA-256 do JSON canônico. Todas as 15 respostas foram HTTP 200, JSON
válido e sem campo de erro; os três hashes de cada rota coincidiram. O relógio
usado foi `time.perf_counter`. A tabela mede até receber o corpo completo,
incluindo servidor e transporte local; não separa SQL de CPU ou serialização.

| Consulta | Ciclo 1 (s) | Ciclo 2 (s) | Ciclo 3 (s) | Mediana (s) | Corpo (bytes) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Catálogo | 0,015 | 0,006 | 0,004 | 0,006 | 266.953 |
| Prévia do Elenco | 0,817 | 4,644 | 3,504 | 3,504 | 23.941 |
| Comparação Oseni/Pepple | 1,455 | 2,272 | 0,994 | 1,455 | 195.829 |
| Relatórios, temporada completa | 17,664 | 13,038 | 7,800 | 13,038 | 3.824.134 |
| Conferência de cobertura | 70,918 | 23,512 | 18,907 | 23,512 | 7.065.986 |

Rotas exatas, com o mesmo host local:

- `/api/indicators/catalog`
- `/api/snapshots/127/squad?view=roster`
- `/api/snapshots/127/player-comparison?first=76223&second=271325`
- `/api/careers/1/sporting-reports?season_index=1&snapshot_id=127`
- `/api/careers/1/coverage-audit?snapshot_id=127`

A prévia usa `include_finance=False`; a Comparação reaproveita
`comparison_many`, que lê a avaliação no corte sem gerar simulação. Relatório
e cobertura usam conexões somente leitura nas rotas existentes. Não foi
acionada geração de estados, importação ou chamada de IA pelo medidor. Ao final,
snapshotCount permaneceu 126, a revisão de MatchStats não mudou e o watcher
continuou ativo. A consulta de cobertura confirmou 69 fixtures e zero
diferenças entre amostras comparáveis; o relatório confirmou 597 jogador/mês.

**Limites e próximo passo.** O primeiro ciclo não representa abertura fria:
cache de processo, cache do sistema e carga concorrente não foram controlados.
A variação da prévia e da cobertura exige investigação; não comprova regressão
frente aos tempos históricos de outra execução. O relatório medido inclui a
temporada inteira; a tela pode pedir mês, semestre ou intervalo. Não foram
medidos DOM, pintura, primeiro dado esportivo visível, imagens, SQL nem jornada
completa. Faltam Início, Elenco completo, Clube, Pré-jogo, Partida e Rotação,
além dos percursos reais de Comparação/Relatórios e da cobertura sob demanda.
O próximo corte de PERF-01 deve medir esses percursos e separar geração de
estados em cópia isolada antes de definir metas ou otimizar PERF-02/03.

Artefatos locais ignorados pelo Git:
`artifacts/perf01-2026-12-03/measure_read_api.py` e
`initial-read-baseline.json` no mesmo diretório. O JSON conserva as 15 amostras,
tempos sem arredondamento de apresentação, rotas, hashes e metadados do corte.

## Coletor opcional de navegação PERF-01

O frontend inclui um coletor local ativado exclusivamente pelo parâmetro
`?atlas_perf=1`. Ao abrir a aplicação com esse parâmetro, aparece o botão
**PERF-01 · Exportar medição JSON**. A abertura normal não cria o coletor nem
o botão. O coletor não envia dados, não grava preferências e não pede uma
segunda cópia das respostas. O download é uma ação explícita do operador.

Para medir uma jornada, abrir o frontend da instância a medir com o parâmetro,
navegar até a tela, aguardar sua conclusão e exportar. Repetir o percurso no
mesmo processo para registrar a consulta aquecida. Para abertura fria ou geração
de estados, usar uma cópia consistente isolada e registrar as condições do
processo, banco, cache e concorrência; o parâmetro sozinho não torna uma
consulta fria. Não utilizar o banco ativo como bancada de geração ou limpeza.

O módulo `frontend/src/performance.ts` mantém até 50 execuções e 200 leituras
por execução, em memória. Cada execução identifica workspace, carreira, corte,
rota, aba e entidade numérica quando aplicável. Os principais campos são:

| Campo / estado | Significado |
| --- | --- |
| `startedFromNavigationMs` | Relógio `performance.now()` no início do render ou da ação. Na primeira execução, somar ao delta de conteúdo permite incluir o bootstrap na medição desde a navegação do documento. |
| `firstDataDomMs` | Primeiro conteúdo montado pelo render, ou prévia do Elenco; o formulário de Comparação tem estado próprio, sem fingir que já há métricas. |
| `completeDomMs` | Render, ícones e vínculos concluídos; no Elenco com prévia, somente após terminar a atualização completa. |
| `firstDataFrameMs` / `completeFrameMs` | Delta após dois callbacks `requestAnimationFrame`; oportunidade de exibição, não pintura física nem carregamento completo de imagens. Ficam ausentes se a página estiver oculta em uma das observações ou outra navegação tiver começado. |
| `outcome` | `ready`, `controls_ready`, `partial_error`, `error`, `superseded` ou `running`. Falha, abandono e trabalho pendente não são sucesso. |
| `requests` | GETs iniciados durante a execução, com fonte `network`, `memory` ou `inflight`, duração até JSON consumido, status e tamanho de `Content-Length` quando disponíveis. Ausência de tamanho não vira zero. |

A Comparação registra separadamente o formulário e a ação de carregar métricas;
a conferência de cobertura registra a ação sob demanda. Cada requisição mantém
a execução em que começou, mesmo que termine após navegar. O Elenco conserva
o marco da prévia quando a consulta completa falha, com `partial_error`.
Falhas tratadas por Análise e Relatórios também permanecem identificadas.

São guardadas apenas rotas esportivas de leitura e parâmetros permitidos do
recorte/filtro. Configuração, corpos, cabeçalhos, texto de busca e valores de
parâmetros desconhecidos não entram no JSON. A coleta distingue acesso ao cache
de uma transferência de rede, sem alterar a deduplicação existente.

**Validação de implementação em 03/12:** 42 testes frontend aprovados, incluindo
cinco regressões do coletor: prévia/conclusão, falha/aba oculta, callbacks de
navegação antiga, cache real/inflight e exclusão de escrita/dados de busca.
TypeScript estrito e paridade do bundle aprovados. São testes controlados;
a homologação real do botão/download está registrada abaixo. Ainda falta a
matriz de jornadas. O coletor prepara essa evidência, não encerra PERF-01 nem
substitui perfil SQL, medição de mídia e os cenários de estados pendentes de
PERF-02.

### Homologação real do coletor em 03/12

No navegador integrado, uma aba nova abriu a aplicação em
`http://127.0.0.1:8765/?atlas_perf=1`. A interface mostrou workspace ARGILA,
corte 28/06/2026, 126 snapshots e os dados da página Início. O botão de medição
baixou `atlas-browser-performance.json`; o arquivo foi lido e seu schema,
contexto, estado e requisição foram conferidos:

| Execução | Primeiro conteúdo DOM | Conclusão DOM | Oportunidade de frame | GET de dados |
| --- | ---: | ---: | ---: | --- |
| Início, carreira 1 / snapshot 127 | 1.127,4 ms | 1.127,5 ms | 1.131,2 / 1.131,3 ms | dashboard HTTP 200, rede, 1.092,1 ms, 57.454 bytes |

`startedFromNavigationMs` foi 2.345,4 ms: o primeiro conteúdo foi montado
3.472,8 ms após o início do documento, incluindo o bootstrap desta abertura.
O estado final foi `ready`, com página visível e contexto
`ws_f5151a33099c` / carreira 1 / snapshot 127. Não houve erro no console. Uma
navegação para a URL sem parâmetro confirmou ausência do botão. A aba temporária
foi encerrada; o Atlas existente continuou aberto.

É uma amostra de abertura de documento em processo existente, sem controle do
cache do sistema, e não uma linha de base fria nem a matriz completa.
Evidência local: `artifacts/perf01-2026-12-03/browser-smoke.json`, cópia exata do
arquivo baixado pela interface. A coleta não precisou reiniciar o Atlas.

## Ambiente isolado para PERF-01 e PERF-02

`scripts/performance_workspace.py` prepara uma cópia consistente e inicia os
mesmos serviços de consulta/HTTP do Atlas em uma porta local separada. É uma
ferramenta temporária de medição, sem registro na instalação principal.

```powershell
python scripts/performance_workspace.py prepare --source "CAMINHO_DO_SQLITE_ATIVO" --directory artifacts/perf01-copy --settings-file "CAMINHO_DO_GLOBAL_SETTINGS_JSON"
python scripts/performance_workspace.py serve --directory artifacts/perf01-copy --port 8876
```

O diretório pai deve existir e o diretório de destino deve ser novo. A preparação
recusa sobrescrever dados existentes, verifica espaço livre e usa a API de
backup do SQLite com origem `mode=ro`, `query_only=ON` e transação de leitura.
O backup inclui WAL confirmado e conserva um único corte mesmo que outro writer
confirme dados enquanto copia. A lista de snapshots é conferida na origem e no
destino. O manifesto só é publicado depois de terminar a preparação; o servidor
recusa manifesto ou caminho incompatível, inclusive redirecionamento à origem.
Uma preparação interrompida fica sem manifesto válido; não reutilizar esse
diretório como uma instância pronta.

A execução altera `LOCALAPPDATA` e `USERPROFILE` somente no processo temporário.
Banco, registro, configurações globais, mídia, logs e entradas ficam abaixo do
diretório novo. Não inicia watcher, scan automático, importação ou configuração
canônica do exportador. Os GETs normais podem gerar estados derivados nessa
cópia, como fariam na aplicação. POST/PUT/PATCH/DELETE são recusados com 405,
exceto o POST de encerramento. O status informa `watcherActive=false` e o bloco
`benchmarkIsolation`. A instância principal continua usando seus caminhos.

A configuração de provedor é removida do banco copiado antes de iniciar os
serviços. Isso impede usar a configuração nessa instância; a cópia integral
continua sendo um artefato privado da carreira, sem alegação de anonimização.
Somente idioma e filtro de futebol feminino são copiados do arquivo de
configuração indicado. A mídia desta carreira não possui assets; essa condição
precisa acompanhar as medições e não valida uma instalação com imagens.

Para calibração separada, um GET com cabeçalho `X-Atlas-Profile: 1` gera um
arquivo `.prof` e resumo JSON em `profiles/` da cópia. O resumo registra rota sem
query, duração e chamadas/tempo próprio dos builtins SQLite `execute`/`fetch` no
thread da requisição. Não é contagem de instruções SQL nem todo o custo de
iteração/conversão. Os arquivos não guardam parâmetros SQL, cabeçalhos ou corpos.
O custo do profiler exclui essa requisição da linha de base comum do navegador.

Cinco testes novos validam WAL com writer concorrente, preservação da origem,
recusa de sobrescrita, espaço, manifesto, remoção da configuração de provedor e
servidor HTTP real: contexto isolado, importações bloqueadas, calibração e
shutdown. Passaram no Windows e no Linux/WSL. A suíte Windows completa passou
370 testes antes da extensão de calibração; os cinco testes direcionados foram
reexecutados e passaram depois dessa extensão. O módulo não altera o servidor
ou a instalação normais.

## Oito jornadas no navegador — 03/12/2026

Coleta real no navegador integrado, pelo botão do coletor, em duas passagens
na mesma instância isolada (`ws_706572663031`, PID 24156, backend `014151d`,
bundle `4d10de6`). O corte efetivamente exportado foi **120**, carreira 1,
29/03/2026, opção `#2`; o corte 119 mencionado na preparação não foi usado
nesta matriz. Os exemplos são Plymouth (1929), pré-jogo Bolton (398505),
Bradford 0–1 Plymouth (1723), Oseni/Pepple e relatório janeiro–junho com
corte em março. Não há dados futuros incluídos por escolher junho como fim.

Tempos em milissegundos, medidos dentro da página desde o início da renderização
ou da ação Comparar. Cada célula representa uma amostra, sem percentis.

| Jornada | Primeira passagem: primeiro DOM / completo | Repetição: primeiro DOM / completo | GET inicial: ms / bytes | Origem na repetição |
| --- | ---: | ---: | ---: | --- |
| Início | 3.572,0 / 3.572,1 | 1.137,0 / 1.137,0 | 3.561,2 / 77.232 | rede |
| Elenco | 1.210,1 / 5.135,0 | 1.506,5 / 1.506,5 | prévia 890,1 / 23.313; completo 5.122,2 / 250.665 | rede, duas consultas |
| Clube | 3.593,7 / 3.593,8 | 602,9 / 602,9 | 3.560,4 / 460.915 | memória do frontend |
| Pré-jogo | 3.507,9 / 3.507,9 | 8,1 / 8,1 | 3.477,1 / 21.563 | memória do frontend |
| Partida | 2.543,0 / 2.543,0 | 83,7 / 83,8 | 2.417,1 / 325.603 | memória do frontend |
| Comparação: resultado | 984,7 / 984,7 | 745,4 / 745,4 | 919,3 / 179.751 | rede |
| Relatório temporal | 6.994,6 / 6.994,6 | 4.936,4 / 4.936,5 | 6.875,6 / 1.222.180 | rede |
| Rotação | 10.585,2 / 10.585,2 | 6.595,2 / 6.595,3 | 10.557,4 / 60.930 | rede |

Os controles da Comparação ficaram prontos em 636,8 ms e 517,6 ms; isso não é
primeiro dado esportivo. Não se soma o tempo humano de seleção ao resultado.
Houve outra abertura de Elenco em 1.266,5 ms e de Rotação em 6.483,9 ms,
mantidas no arquivo bruto. O roteiro não foi uma sequência sem pausas: as
pausas do operador não entram nas durações internas de cada jornada.

Todas as jornadas terminaram `ready`, os controles `controls_ready`, os GETs
de rede retornaram 200 e nenhum erro apareceu no console. A página informou
`hidden=false`; oportunidades de frame completas ficaram entre 8 e 69 ms
depois do DOM na repetição. Isso não mede pintura física nem carregamento de
imagens. Não havia assets de mídia na cópia. Cache de memória é resultado
legítimo da navegação repetida, mas não pode ser apresentado como tempo da API.

A instância já estava iniciada e havia recebido consultas; os estados derivados
estavam persistidos. Portanto, esta é a linha de base das jornadas em processo
existente, **não abertura fria de processo, sistema ou geração de modelos**.
O início do documento no corte 127 também foi registrado separadamente:
855,2 ms de bootstrap + 1.141,6 ms até primeiro DOM. Não representa o corte
120 nem deve ser somado a suas navegações posteriores.

Arquivos locais baixados e conferidos:
`artifacts/perf01-2026-12-03/isolated/browser-eight-journeys-first.json` e
`browser-eight-journeys-repeated.json` (o segundo conserva as duas passagens).
Permanecem privados e ignorados pelo Git, junto da cópia do banco.

Calibração posterior, fora da matriz, com `X-Atlas-Profile: 1`:
Rotação levou 8,342 s, com 1.823 chamadas de builtins SQLite e 0,856 s de tempo
próprio nesses builtins; Relatórios, 6,885 s, 1.429 chamadas e 1,999 s.
São chamadas `execute`/`fetch`, não contagem de statements nem todo o tempo de
SQL. O profiler acrescenta custo. Em Rotação, `history_at` foi chamada 100
vezes e concentrou 3,113 s cumulativos; isso aponta uma hipótese de leitura e
decodificação repetida de `last_match_players.csv`, ainda sem alteração de
produção ou ganho alegado. Perfis completos e respostas estão em `isolated/`.

### Primeira passagem após reinício isolado

O PID 24156 foi encerrado pelo endpoint de shutdown e o mesmo servidor foi
iniciado como PID 31324, checkout `2ce7e84`, sem mudar banco ou configuração.
Uma aba nova, sem o cache de objetos da aba anterior, repetiu as oito jornadas.
O bootstrap abriu Início no corte 127 antes da seleção explícita de 120.
Portanto, “primeira passagem” significa primeira visita a cada jornada no
processo novo, na sequência abaixo; não reinício de processo por rota nem
cache frio do sistema operacional. A ordem difere da primeira matriz: Clube
precedeu Elenco. Não atribuir a diferença entre amostras somente ao reinício.

| Jornada no corte 120 | Primeiro DOM / completo (ms) | GET (ms) |
| --- | ---: | ---: |
| Início | 1.055,4 / 1.055,4 | 1.048,3 |
| Clube | 2.745,2 / 2.745,2 | 2.713,4 |
| Pré-jogo | 1.573,6 / 1.573,6 | 1.539,0 |
| Partida | 2.112,9 / 2.112,9 | 1.969,8 |
| Elenco | 1.345,0 / 1.923,8 | prévia 1.031,0; completo 1.907,2 |
| Comparação: resultado | 762,3 / 762,4 | 697,8 |
| Relatório temporal | 5.206,7 / 5.206,8 | 5.087,0 |
| Rotação | 6.237,5 / 6.237,5 | 6.206,8 |

Comparação: controles em 572,8 ms. Bootstrap do documento no corte 127:
889,2 + 1.198,8 = 2.088,0 ms até primeiro DOM. Novamente, GETs 200, jornadas
`ready`, página `hidden=false` e console sem erros. Payloads têm os mesmos
tamanhos da matriz anterior. Arquivo baixado:
`isolated/browser-eight-journeys-fresh-process.json`.

Antes do reinício foram registrados 21.359 estados de dinâmica v12 e simulação
mundial v6 (603 linhas de liga, 15.646 de jogador) no corte 120. Contagens,
versões e metadados do registro mundial permaneceram iguais depois; isso não
é hash de todo o banco. Evidência: `isolated/state-before-cold-process-120.json`.
O Atlas principal continuou com watcher ativo. A cópia passou anteriormente no
`PRAGMA quick_check`, em 615 s, e manteve os 126 snapshots do backup de 22,26 GB.

### Metas para os próximos ajustes

Metas locais, definidas após a base, para o mesmo corte, filtro, payload e
ambiente com derivados persistidos: Início até 1,5 s; Elenco até 1,5 s para
prévia e 3 s completo; Clube até 3 s na primeira consulta e 0,7 s com cache;
Pré-jogo até 2 s e Partida até 2,5 s na rede; Comparação até 0,7 s nos
controles e 1 s no resultado; Relatório temporal e Rotação até **4 s**.
São objetivos de engenharia para três execuções consecutivas após cada ajuste,
com payload canônico preservado, não SLA, percentis ou resultados já atingidos.
Conservar a medição da montagem DOM; cache e rede continuam discriminados.

PERF-01 entrega essa linha de base no recorte documentado. O custo dominante
observado está nas consultas de Relatórios/Rotação, não na montagem DOM.
PERF-05 acompanha a releitura de histórico de escalação identificada no perfil
de Rotação, com paridade integral de resultado como gate. PERF-02 mantém
separadamente os cenários de um/vários cortes de dinâmica pendentes; PERF-03
mantém Histórico/Transferências/Empréstimos. Outros tamanhos de carreira,
mídia populada e cache frio do sistema exigem novas medições quando pertinentes;
nenhum desses cenários foi presumido por esta base.

## PERF-05 — recorte de histórico de escalação

`match_lineup_phases` lia todos os times de `last_match_players.csv` no snapshot
do export e no anterior, embora só usasse os dois participantes. A consulta
agora filtra `team_id` no SQLite antes de devolver/decodificar JSON no Python.
O cast REAL → INTEGER conserva a normalização numérica de `as_int`, inclusive
IDs textuais decimais, espaços e notação exponencial. A validação Python
continua aplicada aos registros retornados. Não há índice novo, migração,
cache persistente ou reaproveitamento entre requisições.

As guardas de fixture recém-concluída, snapshot anterior, onze participantes,
posição conhecida e registro novo do rival continuam iguais. A regressão com
800 linhas de times alheios confirma que elas não são decodificadas e que
histórico rival inalterado continua sem formação atribuída. Os cinco testes
de escalação e cinco de Rotação passaram; a suíte integrada passou **378 testes
Windows**, **372 Linux e seis skips esperados**.

Medição HTTP sem profiler na mesma cópia, corte 120, três amostras por rota.
O servidor foi reiniciado antes do depois (PID 30916, checkout `54a9492` com
este patch). Cache do sistema não foi esvaziado; não é experimento isolado de
I/O nem demonstra o mesmo ganho para outras carreiras.

| Rota | Antes: segundos | Depois: segundos | Mediana antes → depois | Payload |
| --- | --- | --- | --- | --- |
| Rotação | 6,685; 7,123; 6,268 | 5,114; 5,432; 5,014 | 6,685 → 5,114 s (−23,5%) | 60.930 bytes; JSON canônico integral idêntico nas seis respostas |
| Partida 1723 | 1,816; 1,861; 1,887 | 1,818; 2,065; 1,841 | 1,861 → 1,841 s | 325.603 bytes; JSON canônico integral idêntico nas seis respostas |

SHA-256 canônico de Rotação:
`744abd72f37c2012e79a7ebd898d9a94d9dacd9c35394c4cb159377148354361`.
Partida:
`3c08d64383a0e778ec75e3d2dd5b2489a583efbe9de66c87f72a2998ca1034aa`.
Não se removeu campo volátil nem se comparou apenas um subconjunto esportivo.
Arquivos privados locais: `isolated/perf05-{before,after}-measurements.json`
e `isolated/perf05-before-{rotation,match}.json`.

Calibração posterior separada: `history_at` caiu de 3,113 s para 0,778 s
cumulativos; o filtro desloca parte do custo para SQLite, cujos builtins
passaram de 0,856 s para 1,803 s. Não somar tempos cumulativos de funções
aninhadas. A conclusão de ganho usa as amostras HTTP sem profiler acima.

A interface real conferiu Bradford 0–1 Plymouth, os indicadores e destaques,
e Rotação com 58 partidas concluídas, 53 XI conhecidos e posse em 4/58. Rotação
ficou pronta em 4.623,2 ms (GET 4.582,1 ms), Partida em 2.397,2 ms. JSON do
coletor baixado e conferido em `isolated/perf05-browser-after.json`; páginas
visíveis, respostas 200 e console sem erros. Validação na cópia, sem reiniciar
o Atlas principal para aplicar este patch.

O ganho foi entregue, mas a meta de **4 s** de Rotação continua não atingida.
PERF-05 permanece na fila para o custo restante de consulta/apresentação,
mantendo a mesma exigência de paridade. Não declarar o item encerrado nem
ampliar cache sem a invalidação de PERF-04.

## PERF-03 — movimentos e referências administrativas

A conferência real de UX-03 reproduziu as esperas em 03/12/2026 na cópia
isolada, corte 120, carreira 1, backend `6f6ce6e`, PID 27876. Não houve nova
requisição enquanto a anterior estava pendente. Resultados do coletor:

| Jornada | Primeiro DOM / completo | GET / payload |
| --- | ---: | --- |
| Transferências | 110.028,0 ms | 110.015,3 ms; HTTP 200; 632.907 bytes |
| Empréstimos | 57.146,2 ms | 56.825,0 ms; HTTP 200; 1.536.309 bytes |
| Dados históricos | 184.330,2 ms | Esta rota administrativa é excluída do registro de requests do coletor; não atribuir esse DOM a um GET medido |

Transferências mostrou 13 entradas e três saídas do clube; Empréstimos, três
entradas, cinco saídas e 1.775 observações importadas globais. Console sem erros,
`ready` e `hidden=false`. São amostras de primeira visita em processo já usado,
sem controle do cache do sistema; não são percentis ou prova de regressão entre
versões. Artefato: `isolated/ux03-browser-before-reference-fix.json`.

O painel histórico chamou `ManualDataService.references`. A consulta antiga
ranqueava nome, posição, clube e GER de todas as observações antes de escolher
a mais recente de cada ID. O plano real usava `idx_player_states_team` e
precisava ler a tabela histórica. A consulta ajustada ranqueia apenas
`snapshot_id` e ID EA pelo índice de cobertura existente e busca os campos de
exibição somente depois de `rn=1`. Permanecem carreira, ordem cronológica,
campos e limite de 250 nomes; inclui jogador que saiu do snapshot mais novo.
Não cria índice, cache ou migração e não refaz o lote de movimentos anterior.
Planos reais: `isolated/perf03-reference-query-plans.json`.

Uma regressão integrada compara com a consulta anterior, usando mais de 250
jogadores, nomes antigos que não devem ordenar a lista, jogador que saiu,
snapshot de ID maior porém mais antigo e o mesmo ID EA em outra carreira.
Passaram **389 testes Windows**, **383 Linux e seis skips esperados**.

Na cópia real, três leituras diretas da função ajustada levaram 4,091 / 2,845 /
2,632 s. JSON canônico idêntico: 73.183 bytes, 250 jogadores, 817 clubes,
30 competições e 48 ligas. Três GETs completos de `/api/careers/1/manual-data`
retornaram 200 em 3,540 / 3,251 / 3,345 s, 74.927 bytes e JSON canônico estável.
O banco foi aberto em modo somente leitura no ensaio direto. Não foi guardado
o corpo do GET antigo, portanto não se alega paridade integral antes/depois da
carreira real; a equivalência com a consulta anterior foi executada na regressão.

Após reinício gracioso apenas da cópia (PID 21476, `6f6ce6e` com este patch),
Dados históricos ficou pronto no navegador em **3.478,0 ms**, seguido por
reaberturas de 3.164,3 / 3.323,1 / 3.722,3 ms durante a troca de aba, abertura
e cancelamento do formulário. Mesmo corte 120 e console sem erros. A diferença
observada de 184,330 s para 3,478 s não isola efeito de cache, processo ou disco;
o plano SQL e a paridade funcional sustentam o ajuste de leitura.

Artefatos privados em `artifacts/perf01-2026-12-03/isolated/`:
`perf03-references-after.json`, `perf03-references-payload.json`,
`perf03-manual-api-after.json`, `perf03-manual-api-payload.json` e
`ux03-browser-after-reference-fix.json`.

O recorte administrativo não alterou as duas consultas de movimentos. A rodada
seguinte abaixo mede e reduz seu enriquecimento de identidades; o restante de
PERF-03 permanece descrito no backlog.

### Identidades dos movimentos em lote

A rodada seguinte, sobre `af4769a`, preservou o JSON completo de Transferências
e Empréstimos como referência na mesma cópia/corte. Calibração separada com o
profiler existente identificou 4.069 conexões SQLite em Transferências (813
eventos antes do filtro de apresentação) e 8.879 em Empréstimos (1.775 eventos).
Só `team_brief` foi chamado 1.626 e 3.550 vezes, respectivamente. Os perfis
registraram 21.304 e 46.192 chamadas de builtins SQLite `execute`/`fetch`.
Esses números são chamadas, não contagem de statements ou todo o custo de SQL;
os tempos cumulativos de funções aninhadas não devem ser somados. A calibração
com profiler não participa das medianas de requisições comuns.

O enriquecimento das duas rotas passa a usar `player_media_many` e
`team_brief_many`, apoiados no `resolve_many` já existente. Referências e logos
dos clubes são consultados por lotes de até 800 IDs, e retratos também usam o
resolvedor em lote. O mapa pertence apenas à chamada: alterações de referência,
ativação ou imagem voltam a ser lidas na próxima requisição. Isso não amplia
cache entre requisições e não depende de uma nova invalidação de PERF-04.

As consultas que detectam os movimentos continuam iguais, incluindo corte,
identidade, empréstimo/retorno, acordos observados e registros manuais.
Permanecem o universo global, o subconjunto do clube, os totais e a origem de
cada evento. A seleção não sazonal de imagens conserva preferência por
`season_start` nulo/zero, fallback para a imagem válida mais recente, desempate
por ID e URLs versionadas. Não se cria índice, migração ou nova dependência.

Três regressões usam SQLite e assets cadastrados para comparar os resolvedores
escalares e em lote, incluindo imagem ausente, clube sem referência, inativo,
ignorado e fallback sazonal. Conferem 2.000 IDs, atualização entre requisições,
IDs nulos e não vinculados nos movimentos, valor zero/ausente e payloads iguais.
Mil eventos mantêm quatro conexões de leitura na consulta testada, incluindo a
consulta principal, em vez de uma quantidade proporcional aos eventos.

Após as três regressões direcionadas, passaram **392 testes Windows** e
**386 Linux, com seis skips esperados**. As suítes completas terminaram antes
da coleta HTTP posterior. A implementação anterior ficou carregada no PID
31656 durante as amostras anteriores; depois a cópia foi encerrada
graciosamente e reiniciada no PID 4744, checkout `af4769a` com este patch.

Mesma carreira 1, corte 120, temporada 1, URLs e configuração de apresentação.
Três amostras sequenciais sem profiler por rota antes/depois:

| Rota | Antes (s) | Depois (s) | Mediana antes → depois | Redução observada |
| --- | --- | --- | --- | ---: |
| Transferências | 95,166; 96,038; 77,478 | 21,286; 10,100; 10,194 | 95,166 → 10,194 s | 89,3% |
| Empréstimos | 39,382; 33,720; 36,614 | 5,138; 4,750; 4,784 | 36,614 → 4,784 s | 86,9% |

As **12 respostas** retornaram 200 e passaram na comparação canônica integral,
sem excluir campos ou reduzir o universo consultado. Transferências manteve
632.907 bytes e SHA-256
`c7180fe92356914f5dc6eace61b156dd7bef48261799643462c67c00fc9ec6fe`;
Empréstimos, 1.536.309 bytes e
`fa95ccd35744dbf155ee8814833d0200f09647b4310e6e87cf4fb42bd344ca2d`.
Medianas de três amostras locais não são percentis nem SLA. Cache do sistema,
atividade do PC e custo da primeira consulta no processo novo não foram
isolados; a primeira amostra de Transferências permanece na tabela.

A calibração posterior, fora das medianas, confirmou **sete conexões por rota**,
incluindo apresentação. Builtins SQLite `execute`/`fetch`: Transferências
21.304 → 179 chamadas; Empréstimos 46.192 → 57. Perfis posteriores
`ddaf3b91dcb148c1a23af4484c0dadc2` e `fa86dca1f2a84c509f7754ce3a224168`
em `isolated/profiles/`. Isso sustenta a redução do trabalho repetido, sem
atribuir toda a diferença de tempo a uma única causa de I/O.

Navegador real no mesmo corte: Transferências montou o DOM em 10.339,3 ms
(GET 10.326,1 ms), com 13 entradas e três saídas. Empréstimos montou em
7.742,8 ms (GET 7.545,2 ms), com três entradas e cinco saídas do clube.
A opção All loans continuou acessível e mostrou 1.709 registros mais o
cabeçalho, 1.710 linhas DOM; essa renderização levou 5.717,7 ms. Console sem
erros, `ready`, `hidden=false`; JSON do coletor baixado e conferido.

A cópia real não tem assets de mídia; a seleção de imagens foi conferida com
assets cadastrados na regressão SQLite, não por carregamento de arquivos de
imagem nessa carreira. A flag de ocultar futebol feminino estava ativa. A
diferença entre o resumo de origem (1.775 importados) e a lista apresentada
(1.709), presente antes e depois, fica em UX-02 para explicitar/reconciliar
os universos. Não se alteraram contagens esportivas nesta otimização.

Artefatos privados em `isolated/`: `perf03-{transfers,loans}-{before,after}.json`,
`perf03-{transfers,loans}-baseline-payload.json`, perfis separados com sufixo
`-profile.json` e `perf03-movement-browser-after.json`. O script de medição
local `measure_movement_routes.py` compara cada resposta inteira com a
referência. Dados e arquivos de medição continuam ignorados pelo Git.

Para reproduzir sem o arquivo local de coleta, iniciar uma cópia pela ferramenta
de [ambiente isolado](#ambiente-isolado-para-perf-01-e-perf-02), consultar
`/api/snapshots/120/transfers?season_index=1` e
`/api/snapshots/120/loans?season_index=1` três vezes sequencialmente por rota,
medindo até terminar o corpo e conservando todos os campos. A forma canônica
usada é `json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')`.
Comparar esses bytes integralmente entre a versão anterior e a candidata;
não remover campos para obter igualdade. O cabeçalho de calibração
`X-Atlas-Profile: 1` deve ficar fora das amostras comuns.

PERF-03 continua aberto para a consulta global residual de Transferências,
demais percursos do Histórico legado e abrangência em outros cortes. Este
recorte entrega o lote de identidades com paridade real; não encerra a frente
inteira nem muda o schema.


## PERF-05 — candidatos do clube antes da ordenação temporal · 03/12/2026

A medição do custo residual identificou `_completed_fixtures`: a janela de
última observação ordenava **437.170 observações de 4.338 fixtures** do calendário
global até o corte 120. Apenas **80 fixtures**, com **6.967 observações**, haviam
sido relacionados ao clube. A calibração direta isolou a consulta SQL, sem
confundir tempos cumulativos do profiler HTTP com duração da resposta.

A consulta agora recorta os snapshots de carreira/temporada/sequência, encontra
os IDs dos fixtures com alguma observação `managed_team_involved=1` nesse
universo e ordena **todas** as observações desses candidatos. Somente depois de
escolher a última observação aplica `is_completed=1` e
`managed_team_involved=1`. Uma correção posterior que retire conclusão ou vínculo
continua prevalecendo; não se recupera um estado antigo por filtrar as flags
antes da janela. Permanecem o desempate por ID do snapshot, a ordenação por
temporada/data/sequência e o mesmo universo de referência do XI anterior.

Não houve índice novo, migração, cache entre requisições ou alteração de
fórmula/limiar. O conteúdo retornado é o mesmo; reduz-se a janela ordenada.
Três regressões novas protegem correção de conclusão, remoção/restauração de
vínculo, desempate de sequência e exclusão de outra carreira, temporada ou
observação futura. A bateria passou **443 testes Windows** e **437 Linux com
seis skips esperados**. O frontend não foi alterado.

### Medição e paridade real

Mesma cópia consistente existente de 22,26 GB, carreira 1/corte 120, sequência
119. O servidor isolado foi reiniciado entre versões (PID 20796 → 30028); sem
watcher, importação automática ou configuração de provedor. O cache do sistema
não foi esvaziado, e outras atividades da máquina não foram controladas. Os
testes já haviam terminado antes das amostras HTTP posteriores.

| Medida | Antes | Depois | Resultado |
| --- | --- | --- | --- |
| Consulta de fixtures, três execuções por versão | Mediana 3,259 s | Mediana 0,392 s | Linhas completas e ordem idênticas nos cortes 7, 11 e 120; comparação com a função extraída do HEAD anterior, na mesma transação somente leitura. |
| Rotação HTTP, três amostras | 27,228; 5,279; 5,274 s | 2,218; 2,119; 1,967 s | Mediana 5,279 → 2,119 s, redução observada de 59,9%. Primeira leitura anterior de 27,228 s preservada no resultado; não é medição controlada de cache frio. |
| Partida 1723 HTTP, controle | 2,711; 2,132; 2,240 s | 1,811; 1,784; 1,794 s | JSON integral igual; a variação dessa rota não é atribuída à mudança de Rotação. |

Vinte respostas HTTP completas, dez antes e dez depois, mantiveram paridade
JSON canônica sem remover campos: Rotação e Partida com três repetições, mais
Rotação nos cortes 7/11, mando casa e todas as temporadas no corte 120. Esses
quatro últimos casos são checagens de paridade, não distribuições de latência.
O SHA canônico de Rotação continua
`744abd72f37c2012e79a7ebd898d9a94d9dacd9c35394c4cb159377148354361`,
e o de Partida continua
`3c08d64383a0e778ec75e3d2dd5b2489a583efbe9de66c87f72a2998ca1034aa`.

Na interface real, a aba manteve **58 partidas concluídas, 53 XI conhecidos,
48 partidas comparáveis e posse em 4/58**, com console sem erros. O coletor
existente, ativado por `?atlas_perf=1`, registrou `ready`, `hidden=false`, uma
requisição de rede 200, **2.389,4 ms no GET, 2.414,4 ms até o DOM completo e
2.452,5 ms até a oportunidade de frame**. O método de dois
`requestAnimationFrame` não mede pintura física nem carregamento de imagens.
A Visão geral de Análise na mesma visita levou 5.555,1 ms até o DOM; permanece
uma jornada separada, abrangida pelo custo residual de PERF-03.

O JSON do coletor foi baixado pelo botão e conferido. Aba temporária fechada e
instância isolada encerrada; configuração e banco de produção preservados.
Artefatos privados em `artifacts/perf05-residual-2026-12-03/`:
`{before,after}-measurements.json`, `{before,after}-{rotation,match,early,mid,home,all}.json`,
`query-parity-and-measurements.json`, `rotation-direct-before.prof`,
`browser-after.json`, `http-summary.json` e `validation-summary.json`.

PERF-05 sai da fila ativa **nesse recorte**: a meta local de 4 s de Rotação foi
atingida na API e na abertura medida da interface, com paridade integral. Não
é SLA nem evidência de abertura fria, outra carreira ou geração de derivados
pendentes. PERF-02/03 conservam seus próprios fluxos, e PERF-04 conserva a
invalidação antes de eventual ampliação de cache.


## PERF-02 — dependência temporal antes do ensaio pendente · 03/12/2026

A preparação do cenário de vários snapshots pendentes encontrou uma consulta
sem corte nos MatchStats usados pelo score dinâmico. A [correção e a conferência
real do produtor v13](atlas-storage-optimization.md#7-corte-de-matchstats-no-recálculo-dinâmico--03122026)
passam a ser a base do ensaio: mesmas sementes e dependências anteriores, com
fontes efetivamente disponíveis em cada snapshot. Uma comparação que preservasse
os números de v12 ao incorporar partidas futuras não validaria a correção.

Cinco regressões novas comprovam a cadeia pendente e igualdade de estado ao
abrir primeiro o corte antigo ou o novo. São fixtures integradas de três
jogadores e dois snapshots, sem alegar tempo ou abrangência de uma carreira
real. A consulta somente leitura da cópia real conferiu quatro cortes antes
do ensaio abaixo. O resultado histórico de 14,097 s não representa v13 nem
vários cortes pendentes.

## PERF-02 — geração pendente e recuperação na interface · 03/12/2026

Uma nova cópia consistente de **22,26 GB**, com 126 snapshots, foi preparada
pelo `scripts/performance_workspace.py` em 300,0 s. A origem foi aberta somente
leitura; a instância separada na porta 8877 não iniciou watcher, importação
automática ou provedor. Não houve recálculo no banco ativo. O preparo da cópia
não faz parte da latência das consultas.

O recorte usa a carreira 1, cortes **1–4** (01–18/07/2025), com 21.344 jogadores
por corte e 27 no elenco consultado. A dinâmica armazenada era v12 e a simulação
mundial não existia nesses quatro cortes: a primeira referência foi gerada pela
dinâmica **v13**, com o mundo **v6** anterior à otimização. Para repetir o ensaio,
somente os marcadores de versão dos derivados da cópia foram invalidados,
mantendo os fatos importados. No caso de um corte, apenas o 4 ficou pendente;
no caso de vários, ficaram pendentes 1–4. Os predecessores continuam sendo
calculados na ordem exigida pelo modelo.

A calibração identificou repetições de `_expected_usage` na seleção ponderada
do mesmo elenco e da busca de competição doméstica para clubes da mesma liga.
Agora o peso é reutilizado **dentro de uma única simulação de elenco** e a
competição dentro de uma geração de snapshot, inclusive quando não encontrada.
As sementes, a ordem dos sorteios, fórmulas, parâmetros e suavização anterior
permanecem iguais. Não há cache entre requisições, migração ou mudança de versão
do mundo. O status passa a informar a constante atual da dinâmica, eliminando
o rótulo v12 fixo que estava desatualizado.

### Medição HTTP e paridade dos resultados

Consulta completa: `/api/snapshots/4/squad`; prévia concorrente:
`/api/snapshots/4/squad?view=roster`, iniciada 300 ms depois. Cada célula é uma
execução real, **não uma mediana**, sem profiler HTTP, sem esvaziar cache do
sistema e sem controle das demais atividades da máquina. Os testes automatizados
foram executados depois dessas amostras.

| Cenário | Antes | Depois | Evidência |
| --- | --- | --- | --- |
| Um corte pendente, resposta completa | 19,022 s | 14,302 s | Redução observada de 24,8%; predecessores 1–3 já prontos. |
| Um corte pendente, resposta da prévia | 1,228 s | 1,142 s | Disponível em 1,529 / 1,443 s desde o início do ensaio. |
| Quatro cortes pendentes, resposta completa | 76,814 s | 58,920 s | Redução observada de 23,3%; cadeia 1–4 regenerada. |
| Quatro cortes pendentes, resposta da prévia | 2,273 s | 1,643 s | Disponível em 2,575 / 1,945 s desde o início do ensaio. |
| Consulta completa aquecida, após um corte | 0,797 s | 0,782 s | Mesma resposta integral. |

Depois dos quatro cortes, a consulta aquecida levou 0,816 s. Todas as respostas
completas mantiveram igualdade JSON integral com a referência v13 anterior à
otimização; prévia e completo mantiveram IDs e ordem dos 27 jogadores. Os corpos
tinham 19.775 bytes na prévia e 198.759 no completo.

Também foram comparados **151.082 registros** dos quatro cortes: 85.376 de
dinâmica, 63.290 de estatísticas simuladas, 2.412 de classificação e quatro de
controle mundial. Todos os valores, versões e campos JSON permaneceram iguais.
Somente IDs substitutos SQLite e timestamps operacionais de geração foram
excluídos dessa comparação de tabelas; nenhum campo foi removido da comparação
das respostas HTTP. A paridade foi repetida após o ensaio de um corte, o de
quatro cortes na API e o de quatro cortes na interface.

### Prévia, filtros, falha e nova tentativa

No navegador real, com quatro cortes pendentes, Elenco mostrou os 27 jogadores
enquanto calculava valores e salários. A busca `Hazard` reduziu a lista a 1/27
e permaneceu após a resposta completa, com valor estimado de €1,1m. Nessa visita,
o trace do produtor levou 51,254 s e o log HTTP registrou 52,007 s para o
completo; são outra execução, separada da tabela acima. O console estava sem
erros. A coleta de download da ferramenta de navegador falhou: não se atribuem
tempos de DOM, frame ou pintura a esse cenário sem o JSON correspondente.

Para verificar recuperação, somente o corte 4 da cópia foi invalidado novamente.
Uma conexão externa manteve `BEGIN IMMEDIATE`, sem alterar linhas, até provocar
o timeout de escrita do serviço: `OperationalError` após 32,640 s no trace.
A lista permaneceu disponível com `Hazard`, posição `GK`, ordenação `By name`
e 1/27, exibindo falha de valores/salários e o botão `Try again`. O bloqueio
foi liberado por rollback antes de clicar no botão. A nova tentativa concluiu,
recuperou €1,1m e €1k, manteve os três filtros e o contrato 2028, e retirou o
aviso de erro. O JSON completo e os 151.082 valores persistidos também foram
conferidos após a recuperação. Trata-se de falha injetada na cópia, não de
incidente observado em produção. Aba temporária fechada e servidor isolado
encerrado ao final da validação.

Quatro regressões novas protegem o reuso local e a instrumentação: fingerprints
integrais do mundo v6 em simulação completa/híbrida/zero jogos, orçamento de
gols e limite de participantes, alteração de lesão entre chamadas, recursão,
argumentos, retorno e propagação de exceções sem registrar mensagens privadas.
Passaram **452 testes Windows**, **446 Linux com seis skips esperados**, os
**57 testes frontend**, compilação Python, build TypeScript estrito e paridade
do bundle implantado.

### Reprodução e rastreabilidade

Usar o [ambiente isolado](#ambiente-isolado-para-perf-01-e-perf-02), conservando
manifesto e cópia. O `serve --trace-derived` acrescenta eventos em
`derived-events.jsonl`, com fase `world`/`dynamics`, snapshot, ID da chamada,
início/fim UTC, duração e tipo do resultado. É opcional e desligado por padrão;
não registra argumentos nem texto de exceções. As durações recursivas são
inclusivas: **não somar chamadas pai e filhas** como tempo total.

Em uma cópia dedicada e com o servidor parado, invalidar apenas as versões de
`player_dynamic_states` e `atlas_world_simulation_runs` nos cortes escolhidos;
não editar os fatos importados. Reiniciar a instância, iniciar as duas consultas
com intervalo de 300 ms, guardar corpos completos e comparar o JSON canônico.
Conferir os quatro conjuntos de tabelas antes/depois, explicitando as únicas
colunas operacionais excluídas. O perfil direto de calibração não substitui a
latência HTTP. A falha pode ser reproduzida mantendo uma transação de escrita
sem alterações na cópia até o timeout; liberar por rollback antes do retry.

Artefatos privados em `artifacts/perf02-2026-12-03/`: `initial-pending-state.json`,
`model-values-baseline.json`, `model-parity-*.json`, `multiple-api-measurement.json`,
`{single-before,single-after,multiple-after}-api-measurement.json`, corpos
`*-full.json`/`*-preview.json`, perfil de calibração e logs de teste. Dados e
cópias continuam ignorados no Git. Esse recorte mede a atualização de quatro
cortes; não é estimativa da atualização dos 126 snapshots, SLA ou evidência
de outra carreira.

## PERF-03 — vínculos compactos antes dos detalhes globais · 03/12/2026

A consulta global de movimentos foi medida novamente sobre `43ee48e`, usando
a cópia dedicada de PERF-02 na porta 8877. O recorte continua carreira 1,
corte 120/sequência 119, temporada 1, sem importação, provedor ou alteração da
origem. O lote de identidades já entregue permanece em uso.

O caminho global passa a ler apenas ID EA e clube de cada snapshot, em ordem
de ID pelo índice primário existente. O mapa do corte anterior é conservado
somente durante essa chamada; cada corte é lido uma vez. Apenas os IDs presentes
nos dois lados, com clubes conhecidos e diferentes, seguem para a consulta
original de detalhes. `json_each` transmite os candidatos sem ultrapassar o
limite de parâmetros. O plano confirma buscas pontuais pelas chaves de ambos
os snapshots. A exclusão de empréstimos nos dois cortes e a verificação de
identidade continuam depois desse filtro. IDs ausentes não atravessam lacunas;
clube zero continua sendo valor conhecido. Os percursos filtrados por jogador
ou clube mantêm a consulta indexada anterior.

Não há índice novo, persistência adicional ou cache entre requisições. O ensaio
direto conferiu **119 mapas compactos, 942 candidatos e 813 movimentos finais**.
O tempo perfilado de calibração foi separado das amostras HTTP comuns.

| Transferências, corte 120 | Três amostras HTTP | Mediana |
| --- | --- | --- |
| Antes | 10,392; 9,363; 9,889 s | 9,889 s |
| Depois, testes já encerrados | 6,770; 6,782; 6,852 s | 6,782 s |

A redução observada foi de **31,4%** nesse recorte. A primeira rodada posterior
coincidiu parcialmente com a bateria de testes: seus tempos não entram na tabela.
Cache do sistema, disco e outras atividades não foram controlados; não são
percentis ou abertura fria. As respostas das duas rodadas posteriores foram
comparadas integralmente com a nova referência anterior, sem remover campos.

Foram conferidas **28 respostas completas**: Transferências nos cortes 7, 120 e
127, Empréstimos, Comparação de snapshots 1→120 e Linha do tempo. Transferências
120 manteve 633.109 bytes, 13 entradas, três saídas e SHA canônico
`bd51063053a9fac6773ed32b49db923e9120ad11d72c666e435ade5a06c8d504`.
Esses corpos atuais incluem rótulos/resumos entregues desde o ensaio anterior;
não se compara seu hash com o artefato de outra versão. Nos controles sem
alteração de código, a paridade comprova conteúdo, não ganho de latência.

Duas regressões novas comparam a consulta global com o caminho indexado por
jogador em três cortes, com 1.403 IDs, mais de mil movimentos simultâneos,
IDs de snapshot fora da ordem cronológica, virada de temporada, outra carreira,
empréstimos nos dois sentidos, identidade reciclada, observações ausentes e
clube zero/nulo. Alterar o clube entre chamadas renova o resultado; voltar ao
corte anterior conserva o resultado histórico. Passaram **454 testes Windows**
e **448 Linux com seis skips esperados**.

Artefatos privados: `artifacts/perf03-residual-2026-12-03/`, incluindo
`before-http.json`, `after-http.json`, `after-verified-http.json`, corpos
`*-baseline.json`, `candidate-query-plan.json`, calibração direta e logs de
testes. O script local `measure_routes.py` compara JSON canônico integral em
cada resposta. A coleta também identificou 40,302 s na primeira consulta de
Linha do tempo e 8,654 / 8,860 s nas seguintes, calculando comparações completas
onde somente as mudanças de elenco são consumidas. A etapa abaixo trata essa
consulta; PERF-03 conserva os percursos restantes de Análise.

## PERF-03 — comparação de elenco compartilhada com Linha do tempo · 03/12/2026

Linha do tempo passa a usar `_compare_squads`, extraído da comparação completa.
O mesmo leitor de elenco e os mesmos deltas continuam em
`/api/careers/{id}/compare`; a rota pública conserva resultados, estatísticas,
classificação, empréstimos e seus resumos. A cronologia usa apenas entradas,
saídas e mudanças de atributos/contrato e deixa de calcular os demais blocos
para cada par de snapshots. Ela reutiliza sua conexão de leitura. Não houve
alteração de fórmula, fonte, ordenação dos eventos, identidade ou persistência.

Mesma cópia e corte 120, resposta inteira de `/api/careers/1/chronology?snapshot_id=120`,
três amostras por versão, sem profiler HTTP e com testes encerrados:

| Medida | Antes | Depois |
| --- | --- | --- |
| Tempos HTTP | 40,302; 8,654; 8,860 s | 0,881; 0,546; 0,534 s |
| Mediana | 8,860 s | 0,546 s |
| Conteúdo | 257 eventos, 99.864 bytes | JSON integral idêntico |

A redução mediana observada foi de **93,8%**. O primeiro tempo anterior foi
mantido; não houve controle de cache do sistema, disco ou atividade externa,
portanto não se atribui a diferença entre as primeiras amostras só ao patch.
O SHA canônico permaneceu
`22f1bc1da5472ef865e875f7c11d02058e8570569a41511391ce7cc78b34e056`.
Três respostas da Comparação completa também conservaram o JSON integral,
com 12 entradas, sete saídas, 19 jogadores alterados, 58 resultados novos e
124 empréstimos novos/cinco encerrados. São um controle funcional, não ganho
de performance atribuído a essa rota.

Os cortes **7 e 127**, com 55 e 279 eventos, foram comparados somente leitura
com o método de cronologia extraído do commit anterior `919df6e`. Todas as
propriedades e a ordem dos eventos coincidiram. Esses controles não usam
fixtures simuladas nem são distribuições de latência.

No navegador real, Temporada → Histórico exibiu 257 eventos, 143 classificados
como detectados entre snapshots e o feed da carreira. A busca `Hazard` mostrou
um contrato; abrir Comparação e voltar manteve a busca e o corte 120. Comparação
continuou mostrando os jogadores adicionados/removidos e deltas. Dados históricos
continuou acessível. Transferências conservou 13 entradas e três saídas;
Empréstimos conservou três entradas/cinco saídas do clube e 1.709 observações
globais, com 1.710 linhas incluindo o cabeçalho na opção `All loans`. Console
sem erros. Não foi coletado tempo DOM/frame nessas visitas funcionais.

Uma regressão nova usa o schema real para proteger a troca do clube gerido,
IDs de snapshot fora da ordem de importação, chegada/saída, GER ausente versus
zero, salário zero, limite temporal e manutenção do evento de empréstimo.
Confere também que a cronologia não consulta totais de temporada, classificação
ou todos os empréstimos de cada par; a comparação completa continua calculando
seus blocos. Passaram **455 testes Windows**, **449 Linux com seis skips
esperados**, **57 frontend**, compilação Python, build TypeScript estrito,
paridade do bundle e sintaxe JavaScript.

Artefatos adicionais na mesma pasta privada: `chronology-after-http.json`,
`timeline-extra-cutoffs-parity.json`, `tests-timeline-{windows,linux,frontend}.log`.
O ensaio seguinte abaixo mede o custo residual da Visão geral de Análise,
o contrato agregado sem `view` e a abrangência desses percursos.
A visita anterior de Visão geral (5,555 s até DOM) não é nova medição deste
patch. Outras carreiras/temporadas não foram presumidas homologadas. Instância
isolada encerrada e aba temporária fechada após a conferência; origem preservada.

## PERF-03 — candidatos de partidas em Análise e comparação de temporadas · 03/12/2026

A leitura das partidas em Análise repetia o custo já identificado em Rotação:
ordenava o calendário global antes de escolher os jogos do clube. O mesmo SQL
era executado novamente pela comparação de temporadas na resposta agregada.
A leitura foi centralizada em `_analysis_fixture_rows`, usando o padrão de
candidatos de PERF-05 e os índices existentes. Visão geral, recordes, relatório
legado, resposta agregada e comparação de temporadas reutilizam esse leitor.
As projeções `performance` e `squad` mantêm seus caminhos específicos.

Primeiro são definidos carreira, temporadas e sequência máxima. Os candidatos
são fixtures com alguma observação vinculada ao clube nesse universo. A janela
continua considerando **todas** as observações desses candidatos: conclusão e
vínculo são filtrados somente depois de selecionar a última observação. Uma
correção que retire conclusão ou vínculo não recupera o estado antigo; uma
restauração posterior volta a valer. Foram mantidos ordenação e critério de
desempate originais desse contrato. Não se acrescentou índice, migração,
persistência ou cache entre requisições, nem se mudou fórmula esportiva.

Na cópia consistente de 22,26 GB já existente, carreira 1/corte 120/sequência
119, a janela passou de **437.170 observações** para **6.967**, de **80 fixtures
candidatos**, retornando as mesmas **58 partidas**. SQL anterior e candidato
foram extraídos dos fontes e executados alternadamente, três vezes por versão,
na mesma transação somente leitura. Mediana direta: **2,519 → 0,362 s**.
Todas as colunas, valores e a ordem das linhas coincidiram, incluindo os campos
JSON e a posição dos campos; não foi apenas comparação dos totais. A paridade
das linhas também foi conferida nos cortes 7 e 127.

Para reproduzir, iniciar o [ambiente isolado](#ambiente-isolado-para-perf-01-e-perf-02)
e comparar `/api/careers/1/analysis?snapshot_id=120&season_index=1&view=overview`
com a versão anterior. Omitir `view` para conferir o contrato agregado;
`view=seasons|records|performance`, `season_index=-1` e os cortes 7/127 são
controles adicionais. Guardar e comparar o JSON canônico **integral** de cada
resposta, sem excluir campos. Tempos com `X-Atlas-Profile: 1` são calibração
separada; não entram nas medianas nem devem ter cumulativos somados.

Artefatos privados em `artifacts/perf03-analysis-2026-12-03/`:
`before-http.json`, `after-http.json`, `final-http.json`, corpos
`*-baseline.json`, `window-parity-and-times.json`, `compare_window.py` e
`measure_routes.py`. A etapa intermediária estreitava a consulta principal;
a final compartilha o leitor também com a comparação de temporadas. Não
misturar os tempos das duas etapas como se fossem repetições da mesma versão.

### HTTP completo, interface e custo ainda aberto

Três execuções sequenciais por caso, antes e depois, na mesma cópia/porta 8877,
com reinício entre versões e sem profiler. As baterias completas rodaram após
as amostras finais. Cache do sistema, disco e demais atividades da máquina não
foram controlados; regressões pontuais acompanharam o desenvolvimento. Os
resultados são medianas locais, não percentis, SLA ou abertura fria.

| Resposta HTTP | Antes, três amostras (s) | Final, três amostras (s) | Mediana antes → final |
| --- | --- | --- | --- |
| `view=overview`, corte 120/temporada 1 | 6,932; 4,592; 4,750 | 1,927; 1,818; 1,783 | **4,750 → 1,818 s**, −61,7% observado |
| Sem `view`, mesmo corte/temporada | 40,384; 62,300; 44,568 | 34,293; 36,751; 36,376 | **44,568 → 36,376 s**, −18,4% observado |

Foram verificadas **35 respostas completas em nove casos**, entre referência,
etapa intermediária e final: Visão geral, agregado, Visão geral nos cortes 7 e
127, todas as temporadas nas duas formas, recordes, comparação de temporadas
e desempenho. Cada resposta preservou integralmente seu JSON de referência.
Na forma `season_index=-1`, a cópia real tem uma temporada; duas temporadas e
outra carreira foram exercitadas nas regressões integradas, sem confundir os
dois tipos de evidência.

Visão geral conservou 359.768 bytes e SHA canônico
`3064c9198051471672e6b98efde66e1779a7dbcc583b8546a8da728bd272aa08`;
o agregado conservou 1.903.824 bytes e
`bce4333e15a40316d9e0658cbc420c85c8994b7d0789658bae01a59b53c12863`.
Nenhum campo foi removido para obter paridade. A comparação de temporadas final
também preservou a resposta inteira após passar a usar o leitor compartilhado.

No navegador real, Desempenho → Resumo, carreira 1/corte 120, mostrou **58 jogos,
51 vitórias, sete empates, zero derrotas e 172:38 gols**, um título, 36 jogadores
com atuação e 16/8 transferências/empréstimos. Selecionar `All seasons` manteve
os totais e a distinção entre posição atual e nível mais alto alcançado.
A aba Temporada manteve a mesma linha esportiva e os indicadores detalhados,
com 53 partidas na amostra própria. Console sem erros. Foi validação funcional;
não se atribui tempo DOM/frame a essa visita. Aba fechada e instância isolada
encerrada; configuração e banco de produção preservados.

Duas regressões novas, com schema real, cobrem correção/remoção/restauração de
conclusão e vínculo, entrada tardia de evidência, IDs fora da ordem temporal,
outra carreira, outra temporada, importação futura com a mesma data da carreira,
recorte vazio, visão geral, recordes e comparação entre temporadas. Passaram
**457 testes Windows**, **451 Linux com seis skips esperados**, **57 frontend**,
compilação Python, build TypeScript estrito, paridade do bundle e sintaxe JS.
Os logs e `http-summary.json` ficam na pasta privada indicada acima.

**PERF-03 continua aberto para o agregado legado sem `view`**, cuja mediana
ainda é 36,376 s. Sua resposta ampla e os movimentos globais foram preservados;
as projeções usadas pela interface não justificam retirar campos desse contrato.
A próxima redução precisa isolar o custo restante e preservar a mesma paridade,
sem ampliar cache antes de PERF-04. Este avanço conclui o recorte de partidas
da Visão geral/comparação de temporadas; não declara toda a frente concluída.

## PERF-03 — primeira observação dos empréstimos antes dos metadados · 03/12/2026

O custo residual do agregado foi separado por componente na mesma cópia
consistente de 22,26 GB. Essa calibração, com temporizadores ao redor dos
métodos e paridade do JSON integral, levou 37,832 s: transferências globais
16,797 s, empréstimos 16,146 s e comparação de temporadas 1,348 s. São tempos
de uma execução instrumentada, não medianas HTTP nem tempos cumulativos que
devam ser somados com seus filhos.

No corte 120/sequência 119, empréstimos continham **204.907 observações**, mas
somente **1.775 grupos** jogador/clube de origem/clube de destino. O leitor
anterior buscava jogador, seu JSON e nomes dos clubes em todas as observações,
embora a consolidação conservasse esses metadados somente na primeira.

`_season_loan_events` agora percorre somente os campos usados na consolidação
temporal. Depois consulta em lote os metadados nos snapshots das primeiras
observações, via `json_each`, reutilizando as chaves e índices existentes.
Não há consulta individual por grupo nem limite de parâmetros proporcional ao
número de grupos. O cursor histórico é consumido sem materializar todas as
linhas com JSON. Não foram criados índices, tabelas, migrações ou caches.

O contrato continua usando a ordem de importação: primeira data/snapshot,
nome, posição, overall, clubes e opção de compra vêm da primeira observação;
a última data acompanha a última observação; o prazo conserva a última
informação não vazia. Prazo anterior maior não prevalece sobre correção
posterior menor. Metadados ausentes na primeira observação não são preenchidos
pelo estado atual. Filtros de carreira, temporada, corte, clube e jogador,
adição opcional do legado manual e ordenação final foram preservados.

Na comparação direta somente leitura, alternando as versões na mesma
transação, os **1.775 eventos completos** coincidiram. Três repetições por
versão: anterior 4,478; 3,785; 3,910 s, nova 0,624; 0,611; 0,600 s.
Medianas **3,910 → 0,611 s**, redução observada de 84,4% no leitor.
Também coincidiram os eventos dos cortes inicial/final, filtros pelo clube
Plymouth e pelo jogador 228225, outra carreira e outra temporada vazias.
Os dois últimos casos não comprovam dados populados em outra carreira/temporada.

Três regressões novas cobrem cronologia distinta da data e do ID, correção de
prazo, vazio/ausência, metadados históricos ou ausentes, nomes posteriores,
filtros, opção de compra, legado manual, ordenação e 1.100 grupos no lote.
Passaram **464 testes Windows**, **458 Linux com seis skips esperados**,
**66 frontend**, compilação Python, build TypeScript estrito/paridade e
sintaxe JavaScript. A fonte e os arquivos de configuração de produção
permanecem fora da bancada.

Artefatos privados em `artifacts/perf03-aggregate-2026-12-03/`:
`profile_analysis.py`, `method-calibration-before.json`,
`compare_loan_reader.py`, `loan-reader-parity.json` e logs de testes.
Tempos diretos, calibração instrumentada e HTTP completo têm métodos
distintos; o ganho do leitor não substitui a medição da resposta agregada.

### HTTP completo e conferência na interface

Antes de reiniciar a instância com o leitor novo, repetiu-se a referência
HTTP com o leitor anterior. Depois do reinício, as mesmas rotas foram
consultadas sequencialmente, sem profiler. Banco, corte e configuração
isolados são os mesmos; cache do sistema e carga externa não são controlados.
Não misturar estas amostras com as medianas de etapas anteriores.

| Resposta, carreira 1/corte 120/temporada 1 | Anterior, três amostras (s) | Nova, três amostras (s) | Mediana e redução observada |
| --- | --- | --- | --- |
| Empréstimos, `/api/snapshots/120/loans?season_index=1` | 4,408; 4,309; 4,232 | 1,171; 1,102; 1,138 | **4,309 → 1,138 s**, −73,6% |
| Análise agregada, sem `view` | 34,857; 37,048; 29,578 | 21,652; 23,240; 23,729 | **34,857 → 23,240 s**, −33,3% |

Foram conferidas **30 respostas HTTP completas**, 20 de Análise em seis
formas e dez de Empréstimos nos cortes 7/120/127. Agregado, todas as temporadas,
Visão geral, recordes, comparação de temporadas e desempenho mantiveram seus
JSON canônicos integrais. Empréstimos conservou também mídia, identidades,
resumos de origem/apresentação e ordenação. No corte 120, 1.536.440 bytes,
SHA canônico `b89ece5d9d9676b3b8b57a32d9a90091783c951fe993f10aad23497b7a0f7a9e`.
O agregado conservou 1.903.824 bytes e o SHA da etapa anterior. Os 1.709 eventos
visíveis após os filtros existentes não são as 204.907 observações nem os
1.775 grupos brutos do leitor; nenhum desses universos foi trocado pelo outro.

No Chrome real, a cópia identificada como `PERF01 isolado`, carreira Plymouth,
**29/03/2026 · #2** (corte 120), exibiu três entradas, cinco saídas e 1.709
registros importados. Os cartões conservaram os jogadores e prazos, incluindo
Wes Harding/Owen Dale/Alex Mitchell até 30/06/2026 e Tegan Finn/Seb Campbell
até 01/07/2026. `All loans` abriu a tabela com os registros globais, datas e
fontes. Foi conferência funcional via interface nativa; não se mediu DOM/frame
nem se coletou console nessa visita. Nenhuma geração assistida, importação
ou edição foi solicitada. A aba dedicada foi fechada e o servidor isolado
encerrado com resposta 200 e processo concluído.

Artefatos adicionais: `before-final-http.json`, `after-http.json`,
`loans-{before,after}-http.json`, `loans-*-baseline.json`, `measure_loans.py`
e `http-summary.json`, na pasta privada acima. **PERF-03 permanece aberto:**
o agregado ainda leva 23,240 s de mediana neste ensaio. A calibração identifica
transferências globais como próximo custo material; não justifica retirar
movimentos do contrato nem criar cache antes do contrato de PERF-04.

## PERF-03 — vínculos globais pelos índices existentes · 03/12/2026

Após reduzir os empréstimos, a calibração localizou o custo residual material
do agregado nas transferências globais. A seleção compacta de candidatos já
existia; ela continua sendo usada, com os mesmos guardas de identidade,
empréstimos e sequência. O problema restante era ler, em cada snapshot, ID e
clube juntos na tabela `player_states`, cujas linhas contêm JSON volumoso.

O schema atual é uma tabela SQLite com `rowid`, chave `(snapshot_id,
ea_player_id)` e índice `(snapshot_id, team_ea_id)`. As duas consultas
`SELECT rowid,ea_player_id` e `SELECT rowid,team_ea_id`, restritas ao mesmo
snapshot, são atendidas integralmente por esses índices. O leitor associa
explicitamente pelo `rowid`; a ordem dos dois cursores pode ser diferente.
Esse identificador físico é usado apenas durante a leitura do snapshot,
nunca como identidade de jogador, chave de cache, resultado externo ou dado
persistido. O mapa final continua sendo ID EA → clube. Uma eventual mudança
de `player_states` para `WITHOUT ROWID` exigirá revisar este leitor junto do
schema; não foi realizada migração nesta etapa.

Não há novo índice, índice forçado por nome, tabela, cache entre requisições
ou varredura de JSON para montar o mapa. A lista de candidatos continua vindo
da diferença entre snapshots consecutivos; somente depois são consultados os
metadados grandes e aplicados os guardas anteriores. Os caminhos por clube e
por jogador conservam suas consultas específicas. A ordenação pública dos
eventos permanece explícita na consulta dos candidatos, independente da
ordem dos índices usados para obter o mapa.

O protótipo somente leitura verificou mapas completos iguais nos cortes
7/120/127, três execuções por forma e corte, e confirmou `COVERING INDEX`
nas duas consultas pelo plano real. Uma regressão adicional com schema
completo usa ordens de jogador/clube/rowid diferentes, IDs de snapshots fora
da cronologia, clube nulo e zero, lacunas e nova importação. Ela compara os
eventos com o caminho individual, verifica os planos e confirma que consultar
um corte anterior após nova importação conserva o resultado. As regressões
anteriores mantêm empréstimos, identidade incompatível, correções e muitos
candidatos; nenhum gatilho de imutabilidade é desativado.

### Paridade e medições do leitor e do HTTP

Na mesma cópia consistente, carreira 1/temporada 1/sequência 119, as versões
foram alternadas dentro de uma transação somente leitura. Os **813 eventos
completos** coincidiram, com datas, nomes, IDs, fontes e ordenação. Anterior:
21,017; 10,626; 6,365 s; nova: 3,801; 4,047; 3,990 s.
Mediana direta **10,626 → 3,990 s**, −62,4% observado. A dispersão anterior
mostra por que essa comparação não deve ser tratada como SLA ou cache frio.
Também coincidiram 159 eventos no corte inicial, 819 no final e 16 no caminho
do clube. O jogador usado nesse controle não tinha transferência; outra
carreira e temporada ficaram vazias. Casos populados de identidade, empréstimo,
lacuna e várias temporadas continuam cobertos pelas regressões existentes.

HTTP sem profiler foi medido antes e depois, com reinício entre versões,
na mesma cópia e porta 8877. Todas as amostras foram mantidas; o cache do
sistema e outras atividades da máquina não são controlados. As baterias
completas ficaram entre as duas séries, sem execução simultânea às amostras.

| Resposta, carreira 1/corte 120/temporada 1 | Anterior, três amostras (s) | Nova, três amostras (s) | Mediana e redução observada |
| --- | --- | --- | --- |
| Análise completa, sem `view` | 21,450; 22,176; 22,921 | 7,622; 7,334; 6,816 | **22,176 → 7,334 s**, −66,9% |
| Transferências completas | 17,550; 6,599; 6,751 | 4,406; 4,173; 4,381 | **6,751 → 4,381 s**, −35,1% |

Foram **24 respostas HTTP integrais em seis casos**, sem remover campos
da comparação: agregado, agregado com todas as temporadas, Visão geral e
Transferências nos cortes 7/120/127. O agregado conservou 1.903.824 bytes e
SHA canônico `bce4333e15a40316d9e0658cbc420c85c8994b7d0789658bae01a59b53c12863`.
Transferências conservou 633.109 bytes e
`bd51063053a9fac6773ed32b49db923e9120ad11d72c666e435ade5a06c8d504` no corte
120, incluindo mídia, valores ausentes, filtros de apresentação e resumos.
Treze entradas, três saídas, 764 registros globais visíveis e 16 taxas
desconhecidas permanecem iguais. Os 813 eventos brutos do leitor são outro
universo, anterior aos filtros de apresentação.

Passaram **465 testes Windows**, **459 Linux com seis skips esperados**,
**66 frontend**, compilação Python, build TypeScript estrito/paridade,
sintaxe JavaScript e whitespace. A conferência de interface de Transferências
nas etapas anteriores é histórica; nesta etapa a validação nova foi HTTP e
SQL reais e regressões, sem nova medição DOM/frame ou visita de interface.
Produção e configurações preservadas; instância isolada encerrada ao final.

Artefatos privados em `artifacts/perf03-transfer-index-2026-12-03/`:
`covering-prototype.json`, `compare_events.py`, `event-reader-parity.json`,
`analysis-{before,after}-http.json`, `transfers-{before,after}-http.json`,
`http-summary.json` e logs de testes. Os coletores HTTP das etapas anteriores
foram reutilizados. **PERF-03 permanece aberto para o custo residual do
agregado e abrangência das jornadas:** a leitura ampla agora mede 7,334 s
nesse cenário, não desempenho universal. Não usar a melhoria para antecipar
cache de PERF-04 nem retirar os movimentos globais do contrato.


## UX-03 — busca administrativa por referências compactas · 03/12/2026

A validação da manutenção histórica em Dados encontrou a busca de jogadores sem resposta HTTP dentro de 30 s. `ManualDataService.search_players` aplicava `ROW_NUMBER` com nome, posição, clube e GER de todas as observações históricas. A consulta agora reutiliza o padrão de `references`: ordena somente snapshot/ID pelo `import_sequence`, escolhe a última observação de cada jogador e lê os campos de apresentação nesse subconjunto. O filtro de nome/ID permanece depois da escolha, para não recuperar nomes antigos só porque correspondem à pesquisa. A consulta continua abrangendo toda a carreira, incluindo atletas que saíram do clube; não foi criado índice nem cache.

A regressão integrada compara a consulta anterior com a nova em seis pesquisas, incluindo nomes antigos, outra carreira, limite e ID. Os quatro cenários abaixo foram executados sequencialmente na cópia real isolada de 22,26 GB, carreira Plymouth, limite 40, usando conexões SQLite somente leitura. Resultados completos idênticos em todos eles:

| Pesquisa | Anterior (s) | Referências compactas (s) | Registros |
| --- | --- | --- | --- |
| `Stepan` | 119,607 | 2,236 | 2 |
| `460006` | 15,515 | 2,216 | 1 |
| `Tolaj` | 15,721 | 2,252 | 1 |
| `not-a-player-atlas` | 15,843 | 2,199 | 0 |

É uma amostra por versão/cenário, não mediana nem ensaio frio controlado. A primeira leitura foi muito mais lenta que as seguintes; cache do sistema e atividade da máquina não foram controlados. A comparação preserva nomes, posição, clube, GER, fonte e ordenação. Esse ensaio possui zero pontos manuais de evolução; a preservação e seleção dessas entradas pertence às regressões e à mudança de administração documentada em UX-03.

Artefatos locais privados: `artifacts/ux03-profile-2026-12-03/benchmark_search.py` e `search-benchmark.json`. A ferramenta carrega a implementação anterior de `5a6d9e9` sem trocar o checkout, compara cada resultado integralmente e registra todos os tempos. Esta correção é uma dependência encontrada em UX-03 e não encerra o custo residual do agregado em PERF-03.


## PERF-03 — cursor compacto dos vínculos globais · 04/12/2026

A calibração direta da Análise completa, carreira 1/corte 120/temporada 1,
localizou 4,763 s dos 8,026 s instrumentados em `_snapshot_transfer_events`.
Esse tempo identifica o componente; não é a linha de base HTTP. As duas
consultas cobertas pelos índices já existentes continuam associadas pelo
`rowid` local, mas agora usam um cursor próprio com `row_factory=None`.
São pares posicionais; construir uma `sqlite3.Row` para cada par não acrescenta
informação. O cursor é fechado em `finally`, e a conexão conserva sua fábrica
de linhas para os demais leitores. Não há novo índice, cache, escrita ou
mudança dos guardas de identidade, empréstimos, lacunas e sequência.

O protótipo, até a sequência de importação 120, percorreu 120 snapshots,
2.563.124 observações e os mesmos 943
candidatos, sem ler JSON para os vínculos. Em três repetições por forma, a
mediana dos mapas passou de 3,869 para 2,898 s. Candidatos não são eventos
públicos: os guardas e os filtros de apresentação continuam aplicados depois.

### Leitor alternado e resposta HTTP integral

Na cópia consistente já existente, as versões de `4c891b5` e da candidata
foram alternadas na mesma transação somente leitura, carreira 1/temporada 1,
sequência 119 (corte 120). Os 813 eventos completos
coincidiram, incluindo ordenação, datas, identidade e fontes:

| Medição do leitor global | Anterior, três amostras (s) | Candidata, três amostras (s) |
| --- | --- | --- |
| Tempo decorrido | 4,845; 4,929; 5,095 | 3,917; 3,569; 3,521 |
| CPU do processo | 4,672; 4,844; 4,891 | 3,797; 3,484; 3,406 |

Medianas: **4,929 → 3,569 s** de tempo decorrido (−27,6%) e **4,844 →
3,484 s** de CPU (−28,1%). Os controles também preservaram 159 eventos no
corte inicial, 819 no final e 16 do clube. O controle individual e os de
carreira/temporada sem observações permaneceram vazios; as regressões
populadas cobrem esses limites sem afirmar outra carreira real homologada.

Foram **22 respostas HTTP completas em sete cenários**: agregado no corte
120, todas as temporadas, cortes 7/127, Visão geral, Transferências e
Empréstimos. Reinício entre versões, mesma cópia/porta 8877, sem profiler ou
baterias de testes simultâneas às amostras. Toda resposta coincidiu com seu
JSON canônico anterior. O agregado conserva **1.929.832 bytes HTTP**, com SHA
canônico `f72e362a8e7fb2c82524bf01df6c06b3601435d487524e2858fbaaf7675ae7f2`.

| HTTP, corte 120/temporada 1 | Anterior, três amostras (s) | Candidata, três amostras (s) |
| --- | --- | --- |
| Análise completa | 19,832; 22,714; 48,057 | 27,027; 21,010; 9,614 |
| Transferências | 20,236; 14,226; 14,653 | 4,445; 4,844; 4,168 |

O cache do sistema e a atividade da máquina não foram controlados. A dispersão
é material, inclusive entre rotas não alteradas: Empréstimos passou de 5,207
para 1,383 s em amostras únicas. **Essas diferenças HTTP não isolam o ganho
causal da alteração** e não substituem a calibração alternada do leitor nem
uma futura medição estável de ponta a ponta. As três amostras de uma sessão
interrompida anterior foram preservadas separadamente e não entram na tabela.

A candidata isolada passou **487 testes Windows** e **481 Linux com seis
skips esperados**. A regressão com schema completo também confere que a
fábrica de linhas da conexão permanece intacta e que consultas nomeadas
continuam funcionando após os mapas. Planos cobertos, identidade, empréstimos,
nova importação e consulta de corte anterior continuam verificados. Sem
alteração de frontend, nova visita de interface ou tempo DOM/frame alegado.
A instância de medição foi encerrada; a base ativa não foi usada na bateria.
Os 126 snapshots e as 1.695 entradas do cache da Comissão na cópia foram
preservados, com o mesmo hash integral do cache; 564 arquivos fora do escopo
também conservaram seus hashes durante a execução.

Artefatos privados: `artifacts/perf03-remaining-2026-12-04/`, com protótipo,
calibração por método, `event-reader-parity.json`, respostas/referências HTTP,
`measurement-summary.json` e logs das duas baterias. **PERF-03 continua aberto**
para latência total e abrangência além desse recorte. O próximo trabalho
independente pode seguir em EXT-04, sem aguardar novos pares de DAD-02.

## PERF-04 — invalidação da dinâmica após vínculo de MatchStats · 04/12/2026

### Falha reproduzida e comportamento esperado

Em banco temporário com o schema real e a fixture temporal existente, o corte 2
já tinha dinâmica v13 calculada com nota 6,0. Uma revisão vinculada da mesma
partida passou a ter nota 9,0, mas `analyze` continuava devolvendo 6,0; a nota só
mudava para 9,0 após excluir o derivado manualmente. Modelo e quantidade de linhas
continuavam corretos e, portanto, não detectavam a mudança da fonte. Essa falha é
distinta do risco ainda não reproduzido de mudança de visibilidade.

O vínculo/revínculo de um export ou sua promoção de hub para snapshot confirmado
precisa tornar pendentes os derivados afetados, preservando fatos importados e
cortes cuja evidência permanece válida. A regeneração continua sob demanda pelos
serviços existentes, sem execução de IA, novo cache ou alteração de fórmula/seed.

### Dependências e implementação deste corte

| Derivado/consumidor | Entradas relevantes para elegibilidade/reuso | Situação |
| --- | --- | --- |
| Mundo v6 | Snapshot/carreira, temporada e data, equipes/jogadores/elencos, tabelas e estatísticas importadas, catálogo de competições, nomes, visibilidade e seed/modelo. | Legado aceito por `model_version`; o recorte abaixo acrescenta visibilidade após transição conhecida. Continua sem fingerprint completo das entradas. |
| Dinâmica v13 | Fatos do snapshot, mundo, escalação/lesões, capacidades neutras de desenvolvimento (50, sem produtor editável atual), evidência MatchStats elegível por carreira/temporada/corte, identidade e estado anterior da temporada canônica; seed v3. | A invalidação de MatchStats deste recorte complementa a verificação de contagem/modelo e identidade já existente. Não autoriza reusar outra observação só porque seus atributos coincidem. |
| Finanças do perfil/Elenco | Dinâmica, contrato, contexto do clube/liga, configuração de referência e overrides. | Continuam usando os serviços existentes; o perfil/Elenco garante os derivados necessários. |
| Finanças da Comparação | Dinâmica já persistida no corte selecionado, contrato e contexto desse corte. | Leitura continua sem geração: se a dinâmica foi invalidada, a estimativa dependente fica ausente até a geração normal, em vez de usar o valor antigo. Salário observado continua separado. |
| Comissão | Fatos e regras próprios, versão/idioma/modo e elegibilidade do cache. | IA-01 e seu contrato continuam válidos; este corte não apaga nem gera relatórios. |

[derived_state.py](../atlas/derived_state.py) reutiliza `linked_match_export`, o
mesmo seletor de elegibilidade do consumidor, para comparar a evidência antes e
depois do vínculo em todos os cortes das carreiras envolvidas. A assinatura inclui
export, carreira, partida, corte de origem e mapeamento dos times; mudança apenas
de confiança/método não muda essa assinatura. Isso preserva o export antigo em
um corte anterior ao sucessor, como exige o contrato temporal v13. Um vínculo
idêntico também não invalida estados.

Os cortes cuja assinatura mudou são pontos de invalidação. O helper inclui os
cortes posteriores da mesma carreira que compartilham o `season_index` de
evidência **ou** a temporada canônica usada pela cadeia de predecessores. Essa
união acompanha as duas dependências existentes mesmo quando esses campos não
coincidem. Cortes anteriores e outra carreira não são atingidos; uma temporada
seguinte independente também não é atingida. Revínculo considera as partidas e
carreiras antiga/nova. A promoção do hub considera os cortes antigo/confirmado.

Somente linhas derivadas de `player_dynamic_states` desses cortes são excluídas.
`MatchStatsImporter` executa vínculo, supersessão e invalidação na **mesma
transação**: se falhar, os três são revertidos. Não há tabela, migração, flag ou
cache novo; os estados pendentes seguem a geração determinística já existente.
O mundo não é invalidado por esse evento, pois essa mudança de MatchStats não
altera suas entradas. A poda de JSONs em uma correção histórica extensa pode ter
custo de escrita e exigir regeneração de vários cortes; esse custo completo não
foi medido nem aplicado à base real neste ensaio.

### Verificação e limites

Oito regressões reutilizam as fixtures de dinâmica e finanças, com schema real:
revisão 6,0 → 9,0; propagação ao corte seguinte e igualdade com recálculo limpo;
preservação de corte anterior, outra temporada e carreira; idempotência e mudança
apenas de proveniência; rollback; revisão anexada a corte anterior; dependência
canônica com índice de temporada diferente; promoção do hub; vínculo manual
público; e finanças sem reuso do derivado invalidado. O teste de vínculo automático
com gol contra também passou com o novo contrato de invalidação.

Na cópia consistente real de 22,27 GB, somente a **leitura de elegibilidade** foi
executada, para as partidas 820/836/1259 da carreira 1 nos 126 cortes. As medianas
de três amostras após aquecimento foram **2,122 / 2,035 / 2,781 ms** por passagem;
83/68/116 cortes tinham export elegível, respectivamente. São medições dessa
leitura, não do vínculo, exclusão, regeneração, HTTP ou interface. Tamanho/mtime
da origem e o hash integral dos **1.695 relatórios da Comissão** permaneceram
iguais. Artefato privado: `artifacts/perf04-2026-12-04/eligibility-readonly-results.json`.

```powershell
python -m unittest tests.test_dynamics_invalidation tests.test_match_stats_own_goal_linkage -v
```

**PERF-04 continua aberto:** a importação fora de ordem é complementada pelo
recorte abaixo; ainda faltam configuração e
visibilidade entre workspaces, mudanças de outras fontes e a chave completa antes
de eventual cache ampliado/deduplicação. Esta correção atua em novos eventos de
vínculo/promoção; não classifica nem repara retroativamente possíveis derivados
antigos sem assinatura de suas entradas. O risco documentado de refazer mundo
com dinâmica antiga ainda exige reprodução própria. Não foi executada uma nova
partida, importação real, regeneração em massa ou homologação visual.

Na candidata isolada passaram **520 testes Windows** e **514 Linux com seis skips
esperados**. O frontend não mudou; sua bateria não foi repetida. Os logs das
suítes e a conferência de preservação ficam em `artifacts/perf04-2026-12-04/`.

## PERF-04 — dinâmica após importação histórica · 04/12/2026

O importador já reordenava snapshots e corrigia os limites das entidades, mas não
invalidava a dinâmica persistida contra a ordem anterior. Em reprodução com
pacotes CSV sintéticos e o importador real, uma observação de lesão foi inserida
entre dois cortes: o seguinte continuava **apto** pelo cache antigo, enquanto o
recálculo o colocava em **recuperação, 21 dias restantes**. Essa é uma alteração
observável da dependência de predecessor, sem mudança de fórmula ou seed.

`SnapshotImporter._resequence` agora compara a sequência salva com a ordenação
canônica que já usava: temporada, data, jogos concluídos, exportação e ID externo.
Identifica o primeiro ponto alterado, atualiza as sequências e reutiliza
`invalidate_player_dynamics` para remover somente os derivados daquele ponto em
diante **na carreira importada**. A nova observação também entra nessa lista,
normalmente sem linhas derivadas a excluir. Uma importação ao fim da cronologia
não invalida estados anteriores, e repetir a reordenação estável não apaga cache.
Duplicatas continuam saindo antes dessa etapa.

Nesse evento, o trecho posterior inclui temporadas seguintes: uma observação
juvenil antiga pode mudar a identidade histórica consultada por elas, mesmo sem
alterar o predecessor da temporada atual. Uma regressão reproduz isso: o corte
posterior passa a exibir a identidade que antes não estava no derivado. Por isso,
a regra difere do vínculo de MatchStats, cujo alcance por evidência/temporada é
mais restrito. Os cortes anteriores ao ponto alterado e outras carreiras ficam
preservados. Não se deduz elegibilidade apenas de atributos atuais iguais.

Importação, reordenação, invalidação e limites de entidades pertencem à mesma
transação existente; falha após a invalidação reverte o conjunto. Só se exclui
dinâmica calculada, mantendo os estados importados dos cortes anteriores e os
pacotes originais. O mundo continua salvo: a reordenação isolada não muda os fatos
do snapshot usados por esse produtor, e seu código não usa `import_sequence`
como entrada. Este recorte não trata uma eventual alteração de fatos globais
compartilhados por outra operação. Modelo v13 e seed v3 permanecem iguais;
regeneração segue sob demanda, sem tabela, migração ou cache novo.

Cinco regressões reutilizam os pacotes e o schema completos de OPS-02. Conferem
o estado de recuperação, igualdade integral da trajetória com geração limpa,
sequência no mesmo dia e limites da entidade; fatos importados, arquivos, mundo,
corte anterior e outra carreira preservados; identidade entre temporadas;
append cronológico; duplicata/idempotência; e rollback após a reordenação.

```powershell
python -m unittest tests.test_dynamics_import_order tests.test_operational_recovery -v
```

Na cópia consistente real de 22,27 GB foi feita **somente leitura da cronologia**:
126 snapshots da carreira 1, todos na sequência canônica, e 123 cortes com algum
estado dinâmico salvo, sem presumir versão vigente. Tamanho/mtime do arquivo e o
hash integral dos 1.695 relatórios da Comissão ficaram iguais. Não houve nova
cópia completa, importação ou regeneração real. Os cenários de importação são os
pacotes sintéticos citados; não são um benchmark de importação no acervo grande.
Uma inserção histórica antiga pode invalidar muitos estados posteriores e exigir
mais geração; esse custo continua sem medição nesta escala. Artefatos privados:
`artifacts/perf04-order-2026-12-04/baseline-reproduction.json`,
`chronology-readonly-results.json` e logs da candidata.

O gate de ordem foi coberto para **novas importações**. Configuração/visibilidade
é complementada pelo recorte abaixo; outras fontes, elegibilidade completa e auditoria de possíveis derivados legados
sem assinatura continuam abertos antes de ampliar cache ou deduplicação. Não foi
executada partida ou validação de navegador neste recorte.

A candidata isolada passou **525 testes Windows** e **519 Linux com seis skips
esperados**. O frontend não mudou e sua bateria não foi repetida. A alteração
foi validada sem incluir as mudanças paralelas do launcher, ferramentas ou CI.

## PERF-04 — visibilidade global e contexto dos derivados · 04/12/2026

A preferência `hideWomensFootball` é global. Antes, salvá-la excluía somente os
marcadores mundiais do banco aberto. Uma regressão em duas bases temporárias com
serviços reais reproduziu a consequência: ambas tinham mundo calculado ocultando
futebol feminino; ao reexibi-lo na base A, a base B já aberta continuava sem a liga
feminina 53, enquanto a masculina 13 aparecia. Não era ausência de fatos no save.

### Contrato de contexto e adoção

Uma **nova mudança efetiva de visibilidade pelo serviço de configurações** grava
`worldVisibilityCacheVersion: 1` no JSON global. A chave é interna; GET/save das
preferências continuam devolvendo apenas as opções públicas. O marcador é mantido
ao salvar idioma ou a mesma visibilidade. O salvamento agora escreve somente a
preferência: cada banco permanece intacto até o consumo do respectivo corte.

Com esse marcador, `atlas_world_simulation_runs.model_version` registra a chave
de cache `atlas-world-simulation-v6|visibility-v1:0` ou `...:1`. O sufixo representa
`hideWomensFootball`. **O `modelId` público, o modelo nas linhas de resultados e
o seed permanecem v6**, e a dinâmica permanece v13/seed v3. A chave é verificada
na leitura rápida e dentro da transação, em qualquer workspace, inclusive um
serviço que já estava aberto quando outra base mudou a preferência.

O contexto é capturado uma vez no início da geração, incluindo o booleano usado
para resolver os IDs ocultos. A chave salva corresponde a esse contexto mesmo
que a preferência seja alterada durante a execução; a leitura seguinte reconhece
a divergência. Voltar à mesma opção permite reutilizar uma execução que ainda
represente aquelas entradas, se não houve geração intermediária para outra opção.

Antes de uma transição conhecida, mantém-se o formato legado v6. Esse é um limite
explícito de compatibilidade: o código **não comprova qual configuração gerou um
cache antigo**, nem dispara uma conversão geral na instalação. A auditoria desses
estados continua no backlog. Após a ativação, a opção atual entra na conferência
também se for lida por uma instância já aberta. Outras entradas do mundo ainda
precisam de sua própria política de invalidação antes de um cache mais amplo.

### Mundo, dinâmica e Comparação

Toda regeneração mundial remove a dinâmica do corte e dos sucessores dependentes,
reutilizando `invalidate_player_dynamics`. A nova simulação e essa invalidação
usam a mesma transação; uma falha restaura tanto o mundo quanto a dinâmica antiga.
Depois, a geração dinâmica existente reconstrói a cadeia de predecessores. Isso
resolve o caminho de refazer mundo e conservar dinâmica antiga, sem recalcular
outras bases durante o salvamento da configuração.

A Comparação continua sendo uma consulta sem geração. Com rastreamento ativo,
`comparison_many` exige que a execução mundial do corte corresponda à visibilidade
atual; enquanto isso não ocorrer, a estimativa dependente fica ausente. O serviço
volta a fornecê-la após geração normal. Salários observados continuam separados.
Idioma não participa dessa chave e não invalida os derivados.

O [catálogo](indicator-catalog-matrix.md#fontes) registra as regras de mundo,
dinâmica e finanças. O contrato e as 483 definições permanecem os mesmos; apenas
a descrição de elegibilidade acompanha os consumidores implementados.

### Evidência e limites

Oito regressões usam duas bases independentes com schema real, duas ligas,
clubes/jogadores masculinos e femininos e dois cortes. Cobrem reexibição da liga
na segunda base, ausência de escrita antecipada em ambas, dinâmica e proxy
atualizados, Comparação sem geração, idioma/idempotência/retorno à mesma opção,
rollback, preferência alterada durante a geração e compatibilidade legada.

Na cópia consistente real de 22,27 GB foi feita **somente leitura** da configuração
e dos registros: 24 execuções mundiais v6, contexto legado ocultando futebol
feminino e 1.695 relatórios da Comissão. Arquivo principal, JSON de configuração e
hash integral dos relatórios permaneceram iguais. Esse acervo segue com entradas
legadas sem comprovação, não foi reclassificado como validado pelo novo sufixo.
Não se mudou a preferência real, importou partida ou gerou modelo no acervo grande.
As regressões acima são sintéticas; não há homologação de navegador ou benchmark
de regeneração de toda a carreira. Artefato privado:
`artifacts/perf04-visibility-2026-12-04/context-readonly-results.json`.

Na mesma cópia, Perfil, Comparação com finanças e Elenco foram servidos por HTTP
em porta temporária de loopback, usando os handlers/serviços reais e conexões
somente leitura. As três respostas deram **200** e conservaram o JSON integral
do baseline legado registrado em ARM-01 (SHA-256 canônico, sem eliminar campos).
O servidor foi encerrado; origem conservou tamanho/mtime e não houve geração.
Isso confere compatibilidade desse contexto, não comprova a proveniência antiga
de todos os caches. Artefato privado: `legacy-http-parity.json` na mesma pasta.

```powershell
python -m unittest tests.test_visibility_derivatives tests.test_settings tests.test_squad_finance -v
python scripts/generate_indicator_catalog.py --check
```

**PERF-04 continua em pesquisa condicionada**: novas mudanças de visibilidade,
vínculo de MatchStats e importação histórica têm contratos conferidos; ainda faltam
outras fontes/configurações, fingerprint completo e auditoria do legado antes de
ampliar cache ou deduplicação. A geração sob demanda pode invalidar vários cortes;
seu custo no acervo completo ainda não foi medido.

Na candidata isolada passaram **533 testes Windows** e **527 Linux com seis skips
esperados**. A matriz gerada está consistente com o catálogo. O frontend não
mudou e sua bateria não foi repetida; arquivos de CI/launcher de outros trabalhos
permanecem fora desta entrega.

## PERF-04 — nomes de clubes como entrada do mundo · 04/12/2026

O mapa de outras entradas confirmou que `tracker_context.development_capabilities`
atualmente devolve **50** para as oito capacidades, sem consulta ou caminho de
gravação. Não há configuração de staff a invalidar nesse helper e ele não foi
alterado. Essa constatação evita tratar um contexto neutro como sistema de gestão
existente ou inventar uma falha de invalidação.

Já `team_name_overrides` é uma entrada mutável real do mundo: o desempate atual
ordena por pontos, saldo, gols e nome personalizado. Numa reprodução com banco
temporário e serviços reais, dois clubes estavam empatados em pontos/saldo/gols.
Renomear o primeiro para `ZZZ renamed` deixava a posição antiga no cache, enquanto
regenerar a tabela invertia a ordem. O overlay de nomes podia mostrar o nome novo
junto da classificação antiga. A regra de desempate existente foi preservada;
não se alterou fórmula, seed, gols ou pontos para corrigir o cache.

`ClubNameService.save/delete` agora invalida dentro da mesma transação da edição.
O seletor somente leitura `club_world_cuts` identifica os cortes da carreira em
que aquele clube aparece em `atlas_league_simulations`. `invalidate_club_world`
remove os marcadores de execução desses cortes e reutiliza a invalidação temporal
da dinâmica para seus dependentes. O mundo é refeito sob demanda pelo caminho
existente, e a Comparação não usa a dinâmica removida nem dispara geração.

O alcance por presença da equipe é necessário: clubes de competições cobertas
pela simulação mais profunda, ou excluídos pela visibilidade atual, podem não ter
linhas no mundo Atlas. Renomeá-los conserva os derivados existentes desses cortes.
Quando uma nova geração os inclui, ela já lê o nome vigente. Notas, salvamento do
mesmo nome normalizado e remoção de override inexistente também conservam o cache.
Mudar ou remover um nome efetivo invalida inclusive cortes históricos que o usam,
pois o override é definido por carreira, não por data. Outra carreira com o mesmo
ID EA e outra base permanecem isoladas.

Sete regressões reutilizam as fixtures de mundo/visibilidade e administração de
clubes: tabela atualizada com os mesmos resultados numéricos, remoção e retorno
ao nome original, nota/idempotência, rollback após remoção parcial de marcadores,
finanças sem geração, clube ausente do mundo e posterior inclusão, e isolamento
de carreira/workspace. Os estados importados ficam iguais. Não há esquema novo,
flag ou mudança no contrato de resposta; catálogo e matriz registram o evento.

Na cópia consistente de 22,27 GB não havia overrides reais de nome. Foram feitas
**sondagens somente leitura do seletor**, sem criar um override: carreira 1/clube
1929 retornou zero cortes com linha mundial; clube 3 retornou 124. Isso descreve
presença de linhas, não validade do modelo ou dos marcadores desses cortes.
Medianas de três leituras após aquecimento: **3,577 ms / 0,378 ms**, respectivamente;
não medem edição, invalidação, geração ou HTTP. Arquivo principal e hash integral
dos 1.695 relatórios da Comissão permaneceram iguais. Artefatos privados:
`artifacts/perf04-alias-2026-12-04/baseline-reproduction.json` e
`scope-readonly-results.json`. Nenhum clube real foi renomeado ou modelo gerado.

```powershell
python -m unittest tests.test_club_name_derivatives tests.test_club_name_administration -v
python scripts/generate_indicator_catalog.py --check
```

PERF-04 continua aberto para outras entradas, metadados compartilhados de fixtures
e auditoria de derivados legados sem assinatura. Este recorte cobre **novas
edições de nomes**; não certifica nem repara retroativamente caches antigos.
Uma alteração com muitos cortes dependentes pode exigir bastante geração; esse
custo em escala não foi medido. O frontend não foi alterado; este recorte não
teve nova validação de navegador.

Na candidata isolada passaram **540 testes Windows** e **534 Linux com seis skips
esperados**. A matriz gerada está consistente com o catálogo; os logs e a
conferência de preservação ficam em `artifacts/perf04-alias-2026-12-04/`.

## PERF-04 — auditoria da identidade de fixtures · 04/12/2026

O exportador já inclui competição, data bruta, mandante, visitante, grupo e ID
na `fixture_key` (`make_fixture_key`). O importador mantém IDs compartilhados em
`fixtures` e o CSV observado, imutável, em `fixture_observations.raw_json`. Antes
de ampliar invalidação ou reescrever o consumo desses metadados, o novo
[auditor de identidade](../scripts/audit_fixture_identity.py) confere essa relação
de forma reproduzível. Ele referencia a fonte `fixtures` do catálogo existente.

### Operação e significado do resultado

```powershell
python scripts/audit_fixture_identity.py --database CAMINHO_DA_COPIA --career-id 1 --output artifacts/fixture-identity.json --markdown artifacts/fixture-identity.md
python -m unittest tests.test_fixture_identity_audit -v
```

A CLI usa URI `mode=ro`, `query_only=ON` e transação de leitura, com lotes de 500.
`--career-id` é opcional; uma carreira solicitada precisa existir. JSON e Markdown
trazem contagens, conflitos, campos ausentes, motivos de falta de comprovação,
variação de competição estática/estádio, até dez exemplos de conflito e dez de
identidade sem comprovação. Saídas
que coincidam com o banco, seus journals ou entre si são recusadas. A execução não
chama modelos, importadores, reparos ou provedores e não modifica as fontes.

| Estado | Significado |
| --- | --- |
| `consistent` | Componentes da chave reconhecida e campos lidos são coerentes no escopo. Não certifica placares, eventos, completude do snapshot ou validade de caches. |
| `partial` | Há chaves sem identidade completa ou de formato desconhecido, ou um escopo com fixtures e nenhuma observação. Não as promove a partidas identificadas. |
| `review` | Foi encontrado conflito de identidade/ligação de carreira, payload inválido ou pai ausente. Exemplos apontam fixture/corte/campo sem imprimir o CSV inteiro. |
| `empty` | Não há fixtures/observações no escopo. Não é aprovação de cobertura. |

Sair com código zero significa **relatório produzido**, não necessariamente
`consistent`; erros de argumento/leitura/saída usam a falha da CLI. Os campos de
ID devem ser inteiros. Para identidade completa, competição, data bruta e ambos
os times precisam ser positivos; a data não ganha validação de calendário neste
ensaio. Grupo/ID terminal podem ser vazios ou zero conforme o formato exportado.
Uma chave estruturada com times zero ainda tem seus componentes comparados, mas
permanece sem participantes identificados. Chaves legadas desconhecidas ficam
explicitamente sem comprovação. Campos ausentes são separados: uma chave completa
pode conter informação que a coluna omitiu, sem que o auditor preencha o banco.
Variação de estádio/competição estática é observação, não conflito automático.

### Conferência real

O ensaio final na cópia consistente de **22.270.554.112 B**, carreira 1, percorreu
**4.511 fixtures e 463.096 observações**. Resultado **`partial`**, com:

- 3.985 chaves de identidade completa e 428.672 observações correspondentes.
- 526 chaves estruturadas com ambos os times zero, em 34.424 observações; todas
  essas observações tinham `is_completed=0` e `managed_team_involved=0`. A ausência
  de times nessas entradas de calendário não foi classificada como conflito nem
  como partida jogada sem cobertura.
- Zero conflitos detectados, formatos desconhecidos, campos de identidade ausentes ou fixtures
  com variação observada de competição estática/estádio neste recorte.

A conferência adicional de disponibilidade mostrou `competition_id` estático e
`stadium_id` vazios nas **463.096 observações**. Portanto, zero variação desses
metadados não comprova que foram capturados. `missingFields` do auditor cobre os
componentes de identidade; o diagnóstico de disponibilidade foi registrado à
parte em `metadata-availability-readonly.json`, sem preencher valores ausentes.

Não foi reproduzida uma mudança legítima desses IDs no acervo. A leitura e a
conferência levaram **8,032 s**, uma execução, sem alegar tempo HTTP ou geração.
Tamanho/mtime da origem e o hash integral dos **1.695 relatórios da Comissão**
permaneceram iguais. O resultado não comprova as entradas nem a atualidade dos
derivados legados. Não houve nova cópia completa ou alteração de dados esportivos.
Artefatos privados: `artifacts/perf04-fixtures-2026-12-04/audit-real.json`,
`audit-real.md`, `audit-preservation.json` e execução reproduzível `run-real.py`.

Onze regressões cobrem chave completa/ID zero, fontes preservadas sem geração,
inconsistência histórica de metadados e observação posterior, campos ausentes,
formato legado, times não identificados e contradição em chave parcial, variações
legítimas, payloads ruins, carreira errada, escopo vazio e CLI com proteções de
saída. As inconsistências legadas são inseridas diretamente na fixture, para que
o teste de leitura não obrigue um importador futuro a aceitar pacotes ruins.

### Continuidade da auditoria

Este checkpoint foi somente leitura. A proteção semântica na ingestão foi
implementada depois, conforme a seção seguinte. Leitura histórica de metadados
não codificados na chave e fingerprint/auditoria de caches continuam no backlog.
Modelo, frontend e navegador não foram alterados/validados nesta auditoria.

Na candidata isolada passaram **551 testes Windows** e **545 Linux com seis skips
esperados**. O frontend não mudou e sua bateria não foi repetida. Logs e hashes
de preservação estão na mesma pasta privada da auditoria.

## PERF-04 — proteção da identidade na ingestão · 04/12/2026

Um pacote sintético READY, conforme o schema existente, reproduziu a lacuna:
o validador aceitava `fixture_key` com mandante 10 e coluna `home_team_id=99`.
O upsert poderia então alterar o ID compartilhado usado por cortes anteriores.
A ingestão agora reutiliza a comparação semântica do auditor antes dessa escrita.

Para chaves reconhecidas de seis componentes, cada coluna de identidade fornecida
deve concordar com o componente correspondente. Contradições, frações, valores
não finitos e inteiros fora do intervalo SQLite produzem
`fixture_identity_mismatch`, com arquivo, linha e campos conflitantes. A verificação
ocorre tanto no validador dos CSVs declarados no manifesto quanto dentro da
transação do importador. Assim, também protege `fixtures.csv` presente mas não
listado no manifesto e um arquivo alterado entre validação e importação. A falha
desfaz a importação e conserva o pacote arquivado com seu diagnóstico, conforme
o fluxo operacional existente.

Entradas de calendário com times zero, grupo/ID terminal vazio ou zero e colunas
ausentes continuam compatíveis. Não se preenchem campos usando a chave. Formatos
legados opacos permanecem aceitos e sem comprovação de identidade. O payload
observado permanece original; não há mudança de schema, sementes ou modelos.

A comparação e a gravação de IDs reconhecidos usam inteiros exatos. Uma regressão
reproduziu que a conversão anterior por `float` gravava `9007199254740992` para
`9007199254740993`; agora o valor coerente com a chave chega intacto ao SQLite.
Representações integralmente equivalentes, como `132.0` e `20e0`, são aceitas.

### Evidências e reprodução

```powershell
python -m unittest tests.test_fixture_identity_ingestion tests.test_fixture_identity_audit -v
python scripts/generate_indicator_catalog.py --check
```

As seis regressões novas usam pacotes sintéticos completos do contrato 1.2.0,
com marcadores READY e importação pelo fluxo público. Cobrem os seis componentes,
compatibilidade e preservação do CSV, inteiros exatos, rollback após modificação
do arquivo validado, arquivamento intacto com manifesto listado/não listado e
arquivo de fixtures vazio. Não simulam uma partida jogada nem certificam arquivos
reais de exportação ausentes.

A regra também foi reaplicada, somente leitura, aos payloads reais já persistidos
da cópia de **22.270.554.112 B**: **463.096 observações reconhecidas**, zero rejeições,
**34.424 com times ainda zero** e **1.389.288 comparações** entre IDs normalizados
e IDs compartilhados, sem divergências. Foram **10,808 s** em uma execução.
Isso é replay da regra sobre observações existentes, não reimportação dos pacotes
originais, tempo HTTP ou geração de modelos. Tamanho/mtime da origem e hash integral
dos **1.695 relatórios da Comissão** permaneceram iguais. Artefatos privados e
script reproduzível em `artifacts/perf04-ingestion-2026-12-04/`, especialmente
`rule-replay-results.json` e `replay-real.py`.

O catálogo documenta esse limite da fonte `fixtures`; as 483 definições e a versão
v4 permanecem. Este checkpoint não valida calendário/data ISO contra data bruta,
metadados históricos não codificados na chave ou atualidade de caches. Não repara
inconsistências antigas nem certifica chaves opacas. Competição estática e estádio
continuam ausentes no acervo auditado. Essas lacunas permanecem em PERF-04.
Frontend e navegador não foram alterados neste recorte.

Na candidata isolada passaram **557 testes Windows** e **551 Linux com seis skips
esperados**. A matriz gerada confere com o catálogo. Logs das duas plataformas,
manifesto da candidata e hashes de preservação estão na pasta privada desse
checkpoint. Apenas os oito arquivos do recorte entram no commit local; os demais
trabalhos permanecem no workspace.

## PERF-04 — metadados da partida no corte observado · 04/12/2026

A competição estática e o estádio não fazem parte da chave de fixture. O estágio
de importação continua mantendo os últimos valores não vazios desses campos em
`fixtures`; essa linha compartilhada não certifica o valor de um corte anterior.
Uma regressão com schema completo reproduziu que gravar estádio 60/competição 19
na observação posterior fazia a lista e o detalhe anteriores exibirem esses IDs,
apesar de seu payload imutável registrar estádio 50/competição 13. Uma coluna
vazia também herdava o valor compartilhado de outro corte.

`QueryBaseMixin._fixture_rows` e `MatchQueryMixin._match_detail` agora usam o helper
`observed_fixture_metadata` para obter `competition_id` e `stadium_id` apenas do
`raw_json` selecionado. As mesmas chaves públicas `static_competition_id` e
`stadium_ea_id` são mantidas. A leitura não consulta o valor compartilhado nem
outro snapshot para preencher ausências. A conversão integral exata reutiliza a
regra de identidade, preservando IDs grandes e deixando frações, não finitos e
valores fora do intervalo SQLite indisponíveis. Payload legado ausente, inválido
ou sem objeto também não certifica metadados; o original permanece intacto.

O cartão de estádio mantém a alternativa existente do clube mandante, com
`stadiumSource=home_team_fallback`, quando não encontra um estádio observado.
Essa alternativa não preenche `match.stadium_ea_id`. Placar do Hub, seletores de
carreira/corte/competição/time, filtros e ordenação existentes são preservados.
Não há migração, reparo retroativo, nova política de cache ou geração de modelos.

```powershell
python -m unittest tests.test_fixture_metadata_history tests.test_fixture_identity_ingestion tests.test_fixture_identity_audit tests.test_match_position_provenance tests.test_pre_match_history -v
python scripts/generate_indicator_catalog.py --check
```

As cinco regressões novas cobrem observações posteriores e outra carreira com a
mesma chave, ausências sem empréstimo de valores, payloads legados ruins, IDs
exatos/indisponíveis, alternativa de estádio explicitada e placar do Hub. Conferem
preservação de fonte/pacotes e ausência de geração. Os casos legados são inseridos
diretamente em novas linhas sintéticas; não desativam as proteções de imutabilidade
nem obrigam o importador atual a aceitar pacotes ruins.

Na cópia real de **22.270.554.112 B**, foram comparadas **seis respostas HTTP 200
integrais**: lista de Partidas e detalhe da fixture 10988, carreira 1, cortes
**7/120/127**. Os payloads anteriores e posteriores são iguais. Essa fixture não
tem export MatchStats; a conferência não certifica todos os detalhes capturados,
estádios ou competições. Como o acervo auditado não fornece esses dois IDs,
a mudança real de metadados foi reproduzida em dados sintéticos, não alegada no
save real. Servidor temporário fechado; tamanho/mtime da origem e hash integral
dos **1.695 relatórios da Comissão** preservados. Artefatos privados, respostas e
script reproduzível em `artifacts/perf04-metadata-2026-12-04/`.

Catálogo/matriz mantêm 483 definições, contrato v4. A correção cobre esses dois
metadados nas listas que reutilizam `_fixture_rows` e no detalhe de Partida. Outros
fallbacks de identidade/mídia, entradas dos modelos e caches legados continuam
sujeitos à auditoria; não se conclui a atualidade dos derivados por coerência dos
IDs. Frontend e navegador não foram alterados ou revalidados neste checkpoint.

Na candidata isolada passaram **562 testes Windows** e **556 Linux com seis skips
esperados**; matriz gerada consistente com o catálogo. Os hashes do código foram
conferidos contra a candidata testada antes do commit seletivo. Logs, manifesto
e conferência de preservação estão na mesma pasta privada do checkpoint.

## PERF-04 — identidade das competições no contexto selecionado · 04/12/2026

`MediaIdentityMixin._competition_row` buscava a observação solicitada e, se ela
faltasse, retornava a última linha global do mesmo ID de objeto. Esse ID pode
ser reutilizado entre carreiras. Uma regressão reproduziu a atribuição de nome/ID
estático de outro corte ou carreira a uma competição ausente no contexto pedido.
A seleção com `snapshot_id` agora retorna somente a observação desse snapshot.
Sem ela, o resolvedor ainda pode usar o nome fornecido pelo consumidor, o crosswalk
de referência existente ou a preferência manual; não inventa uma observação.
Uma atribuição/remoção manual também exige que a competição exista no corte.

Os mapas automáticos de `competition_media_links` não têm assinatura de carreira
ou corte. Antes, um mapa salvo podia ser exibido mesmo quando a derivação atual
não encontrava evidência, e navegar podia regravá-lo com o contexto de outra tela.
O resolvedor agora usa a derivação atual diretamente, sem escrita nem confiança
no mapa automático antigo. Não foi criado novo cache ou migrada a tabela. Os
mapas manuais continuam configurações globais por objeto/nome; a escolha exata
tem precedência sobre a opção manual de nome vazio, e ambas prevalecem sobre
inferências automáticas. O crosswalk por nome continua precedendo IDs estáticos
contraditórios. JSON legado sem objeto não fornece um ID estático.

As ações explícitas de atribuir/remover e reconstruir mapas permanecem disponíveis.
A reconstrução remove os mapas automáticos daquele conjunto e persiste os novos
resultados derivados, reaproveitando a proteção de mapas manuais existente.
Apenas exibir identidades/listas não altera esses registros. Logo, percorrer cortes
em ordem diferente não muda o mapa usado por uma consulta anterior. A assinatura
pública, as chaves do payload e os tipos de fonte permanecem.

```powershell
python -m unittest tests.test_competition_identity_context tests.test_movement_media tests.test_fixture_metadata_history -v
python scripts/generate_indicator_catalog.py --check
```

Dez regressões novas, com schema completo, cobrem ausência no corte, futuro/outra
carreira, ordem de leitura e preservação integral, mapa automático não comprovado,
preferências manuais exata/genérica, crosswalk versus ID incorreto, banco somente
leitura, recusa de remoção fora do contexto, reconstrução explícita, atribuição e
remoção válidas e payload legado sem objeto. As mutações usam dados descartáveis;
não alteram o banco esportivo ou as escolhas reais do usuário.

### Conferência dos consumidores reais

Na cópia de **22.270.554.112 B**, carreira 1 e cortes **7/120/127**, foram consultadas
lista de Partidas, detalhe da fixture 10988, competição 827 e listagem de mapas:
**12 respostas HTTP 200** após a correção. **Nove payloads completos** já disponíveis
no baseline permaneceram iguais. As três listagens de mapas antes falhavam no
ensaio porque a proteção `mode=ro`/`query_only` recusava a tentativa de escrita
automática; agora respondem sem essa escrita. Isso não é uma alegação de falha 500
na instalação normal gravável nem de uma nova medição de latência.

Tamanho/mtime da origem, os quatro mapas de mídia existentes e o hash integral
dos **1.695 relatórios da Comissão** permaneceram iguais. Servidores temporários
foram encerrados. Respostas, logs, hashes e script reproduzível ficam em
`artifacts/perf04-competition-2026-12-04/`. A fixture 10988 não tem export MatchStats;
o ensaio não certifica todas as partidas, competições ou imagens instaladas.

A garantia de observação isolada exige `snapshot_id`. A consulta legada sem esse
argumento mantém sua compatibilidade e não identifica uma carreira histórica.
Não se altera a política de referências/mídias globais nem se repara caches dos
modelos esportivos. Outros fallbacks e os derivados legados continuam em PERF-04.
Não houve alteração ou nova validação de frontend/navegador; catálogo v4 e suas
483 definições permanecem.

Na candidata isolada passaram **572 testes Windows** e **566 Linux com seis skips
esperados**. A matriz de indicadores confere com o catálogo; frontend não mudou
e sua bateria não foi repetida. Os cinco arquivos do recorte foram conferidos
contra a candidata testada, com hashes dos demais arquivos preservados antes do
commit seletivo. Logs, manifesto e conferência de preservação ficam na pasta
privada deste checkpoint.

## PERF-04 — conferência somente leitura dos derivados · 04/12/2026

O [auditor de derivados](../scripts/audit_derived_states.py) compara evidências
persistidas com os IDs de modelo e os gates existentes. Não chama `ensure_snapshot`,
importação, reparo ou migração de configurações. Usa as fontes `dynamics` e `world`
do catálogo; uma assinatura completa de entradas não existe nesses estados, por
isso nenhum resultado certifica a atualidade dos cálculos.

```powershell
python scripts/audit_derived_states.py --database CAMINHO_DA_COPIA --career-id 1 --output artifacts/derived-audit.json --markdown artifacts/derived-audit.md
python scripts/audit_derived_states.py --database CAMINHO_DA_COPIA --career-id 1 --snapshot-id 4 --settings COPIA_EXPLICITA_GLOBAL_SETTINGS.json --output artifacts/derived-cut.json
python -m unittest tests.test_derived_state_audit tests.test_visibility_derivatives -v
```

`--career-id` e `--snapshot-id` são opcionais; quando ambos são informados, o corte
precisa pertencer à carreira. Sem filtros, examina os snapshots existentes. A CLI
abre URI `mode=ro`, aplica `query_only=ON` e usa leitura consistente por savepoint;
o helper também preserva a fábrica de linhas e a transação externa de quem o chama.
JSON e Markdown não podem sobrescrever o banco, journals, configuração fornecida
ou um ao outro. Código zero significa **relatório produzido**, não cache válido.

A conferência inclui, por corte:

- Dinâmica: contagens por versão, interseção dos IDs atuais com `player_states`,
  jogadores ausentes/indevidos e carreira incorreta. Contagens iguais com IDs
  diferentes não passam por alinhamento estrutural.
- Identidade: reutilização dos helpers de academia e estimativas pendentes do
  modelo atual, incluindo os limites de EA IDs reciclados. Não compara todo JSON
  do cache nem repara os atletas encontrados.
- Mundo: presença e versão do marcador, contagens declaradas versus linhas reais,
  coerência de versão entre marcador e linhas de clubes/jogadores e contexto de
  visibilidade, quando fornecido. Linhas sem marcador ficam `unmarked`, pois uma
  invalidação legítima pode conservar as linhas até a próxima geração.

As regras de visibilidade foram extraídas para
`SettingsService.world_context_from_payload`, usada pelo serviço atual e pelo
auditor. A CLI só lê um arquivo explicitamente passado em `--settings`, com hash
registrado; não procura preferências ativas nem executa sua migração. Sem arquivo,
o contexto fica `not_provided`. Preferências sem o marcador de transição ficam
`legacy_untracked`; a compatibilidade de versão não prova qual opção foi usada.

| Estado do relatório | Significado |
| --- | --- |
| `empty` | Nenhum snapshot no escopo; não comprova cobertura. |
| `review` | Há IDs indevidos/carreira incorreta ou incoerência entre marcador e linhas. |
| `pending` | Sem incoerências estruturais detectadas, mas há versões antigas, estados ausentes, identidade pendente ou mundo sem marcador. |
| `unverified` | Estrutura e versões alinhadas no escopo; entradas completas e sua atualidade continuam sem comprovação. |

JSON traz exemplos limitados a dez IDs por tipo/corte, além de contagens totais.
Os mesmos exemplos aparecem em Markdown. Contagens temporais somam linhas de
observações, não pessoas únicas; `worldLeagueRows` conta clubes por liga, não o
número de ligas. Registros sem snapshot pai ficam fora do escopo atribuído a uma
carreira. Nenhuma fonte original ou derivado é modificado.

### Acervo real e interpretação

A CLI percorreu os **126 cortes** da carreira 1 na cópia consistente de
**22.270.554.112 B**, com a cópia explícita das preferências. Resultado `pending`,
sem cortes em `review`, em **476,392 s** numa execução. É custo da auditoria
offline; não é medição HTTP nem abertura de tela e não autoriza execução automática
em cada navegação.

| Evidência | Resultado |
| --- | ---: |
| Linhas observadas de jogadores | 2.691.279 |
| Estados dinâmicos v13 | 85.376 em quatro cortes alinhados |
| Estados dinâmicos v12 | 2.541.820 em 119 cortes desatualizados |
| Cortes sem dinâmica | 3: 75, 76 e 114 |
| Linhas de jogadores sem estado v13 correspondente | 2.605.903 |
| IDs indevidos, carreira incorreta ou identidade pendente detectados | 0 |
| Mundo com marcador/versão/contagens alinhados | 24 cortes |
| Mundo com linhas, sem marcador | 100 cortes |
| Mundo sem linhas nem marcador | 2 cortes: 75 e 76 |
| Linhas mundiais de clubes / jogadores | 84.072 / 2.149.385 |

Os cortes 75/76 são de 21/12/2025; o 114 é de 18/03/2026. A ausência de estado
v13 é principalmente versão anterior do derivado, não desaparecimento de dados
observados. Linhas mundiais em 124 cortes não significam 124 gerações reconhecidas:
somente 24 marcadores foram encontrados. Configuração `legacy_untracked`, sem
assinatura completa, impede promover até os alinhamentos estruturais a prova de
atualidade. Predecessores, aliases e elegibilidade de exports ainda precisam de
rastreabilidade completa para essa conclusão.

Tamanho/mtime da origem, hash dos 24 marcadores, configuração fornecida e hash
integral dos **1.695 relatórios da Comissão** permaneceram iguais. Não houve nova
cópia completa ou geração em lote. JSON, Markdown, logs, resumo de triagem e script
reproduzível ficam em `artifacts/perf04-derived-2026-12-04/`, especialmente
`audit-real.json`, `audit-real.md`, `audit-preservation.json` e `run-real.py`.

Doze regressões novas conferem as classificações, IDs trocados com contagem igual,
marcadores/linhas, visibilidade conhecida/legada, reutilização da identidade real
das fixtures, payload de identidade ilegível, ordem ausente em projeção legada,
transação/fábrica de linhas e CLI UTF-8 com proteção das entradas e saídas.
Os vinte testes direcionados, incluindo as oito regressões de visibilidade
existentes, passaram. A matriz foi atualizada mantendo as 483 definições e versão
v4; frontend e navegador não foram alterados neste recorte. PERF-04 continua
aberto para a assinatura completa de entradas e a política de revisão/recuperação
dos derivados legados; este diagnóstico não é essa recuperação.

Na candidata isolada passaram **584 testes Windows** e **578 Linux com seis skips
esperados**. A matriz gerada está consistente. Os hashes de código foram
conferidos contra a candidata testada antes do commit seletivo dos oito arquivos;
os demais trabalhos permanecem no workspace. Logs, manifesto e conferência de
preservação estão na mesma pasta privada da auditoria.

## PERF-03 — denominadores de MatchStats em uma leitura · 04/12/2026

A calibração atual do agregado ainda localizou o maior custo no histórico global
de transferências. Um perfil separado de `detailed_analysis` encontrou **0,732 s
em duas chamadas** de `_completed_managed_matches`, dos 1,153 s instrumentados.
O contador percorria as observações uma vez para o total e novamente para cada
temporada com MatchStats. As demais leituras por export/jogador não explicavam
esse custo SQL; não foram reescritas neste recorte.

O novo `_completed_managed_match_counts` lê uma única vez os pares distintos
temporada/fixture elegíveis. Calcula a união dos IDs para o total e os conjuntos
por temporada, reutilizados no mesmo relatório. **O total não é a soma das
temporadas**: o calendário pode observar a mesma fixture dos dois lados da
transição. Carreira, sequência canônica, flags e regra existente de qualquer
observação elegível são mantidas. Não se troca essa população pela última
observação, por partidas com export completo ou por acumulados de temporada.
Ausências, zeros, regras de taxas, nomes, posições e seleção de exports não mudam.

Não há índice, migração, versão nova de modelo, escrita ou cache persistente.
A vida dos conjuntos termina com a chamada; o recorte não depende de uma
assinatura de entradas de PERF-04.

### Evidências no leitor e HTTP

Na cópia consistente existente de **22.270.554.112 B**, o leitor de `fdc773c` foi
reaplicado por extração das duas funções anteriores em memória de um processo
isolado. As demais funções e o servidor HTTP foram os atuais. As versões foram
alternadas, com três amostras por forma no corte 120; a chamada direta usou a
mesma transação somente leitura. Não havia profiler ou bateria de testes
concorrente nessas amostras.

| Mediana no corte 120/temporada 1 | Anterior (s) | Candidata (s) | Redução |
| --- | ---: | ---: | ---: |
| `detailed_analysis`, chamada direta | 0,874 | 0,463 | 47,0% |
| CPU do leitor direto | 0,859 | 0,469 | 45,5% |
| HTTP Análise, `view=performance` | 1,484 | 1,206 | 18,7% |
| HTTP Análise, agregado sem `view` | 7,082 | 6,665 | 5,9% |

No caso direto, 198 consultas passaram a 197; as duas varreduras de denominador
passaram a uma. O protótipo específico da contagem já havia confirmado 58/58
partidas e mediana 0,666 → 0,318 s, sem atribuir esse tempo ao relatório inteiro.
Foram **dez chamadas diretas** nos cortes 7/120/127 e **28 respostas HTTP 200
completas iguais** em dez cenários: agregado, todas as temporadas, cortes 7/127,
Desempenho, Visão geral, Relatório da temporada, Elenco, Temporadas e Recordes.
O agregado conserva **1.929.832 bytes HTTP** e SHA canônico
`f72e362a8e7fb2c82524bf01df6c06b3601435d487524e2858fbaaf7675ae7f2`.
Na carreira real, há uma temporada observada; a transição com fixture repetida
entre temporadas foi coberta por fixture sintética, não alegada como save real.

O cache do sistema e a atividade da máquina não foram controlados. A alternância
reduz viés de ordem, mas a rodada não comprova abertura fria, causalidade de cada
diferença HTTP ou outras carreiras. PERF-03 continua aberto: o agregado permanece
acima de 4 s, e o histórico global de transferências continua dominante. Não
extrapolar o ganho de 47% do leitor para a página inteira.

Tamanho/mtime da origem, configuração fornecida e hash integral dos **1.695
relatórios da Comissão** foram preservados. O servidor temporário foi encerrado.
Artefatos privados em `artifacts/perf03-readers-2026-12-04/`: profiler separado,
baseline atual, protótipo da contagem, `reader-comparison.json` e receita
`prepare-comparison.py`/`compare-real.py`. O rótulo herdado da primeira calibração
foi corrigido para `baselineCaptured`: aquela execução capturou o baseline atual;
a prova de igualdade vem das comparações posteriores com payload integral.

```powershell
python -m unittest tests.test_analysis_match_denominators tests.test_metric_evidence tests.test_analysis_fixture_scope -v
python scripts/generate_indicator_catalog.py --check
```

Quatro regressões novas conferem união versus soma de temporadas, duplicações,
flags históricas, carreira/corte, escopo vazio, export futuro, percentuais e zeros,
com uma única consulta de denominador e fonte preservada. Treze testes
direcionados passaram. As definições de indicadores permanecem as mesmas;
frontend e navegador não foram alterados ou revalidados neste recorte.

Na candidata isolada passaram **588 testes Windows** e **582 Linux com seis skips
esperados**. A matriz de indicadores permanece consistente; sua versão e as 483
definições não mudaram. Código e testes foram conferidos por hash contra a
candidata antes do commit seletivo dos quatro arquivos, preservando os demais
trabalhos. Logs, manifesto e conferência de preservação estão na mesma pasta
privada das medições.

## PERF-04 — assinaturas das entradas atuais, sem regeneração · 04/12/2026

O auditor estrutural agora aceita uma conferência adicional **offline e por um
único corte**, usando o novo leitor [derived_inputs.py](../atlas/derived_inputs.py).
É uma etapa para o contrato completo de dependências; não acrescenta cache,
gatilho de navegação, migração ou geração automática.

```powershell
python scripts/audit_derived_states.py --database CAMINHO_DA_COPIA --career-id 1 --snapshot-id 4 --settings COPIA_EXPLICITA_GLOBAL_SETTINGS.json --input-fingerprints --output artifacts/derived-inputs.json --markdown artifacts/derived-inputs.md
python -m unittest tests.test_derived_inputs tests.test_derived_state_audit tests.test_dynamics_invalidation -v
```

`--input-fingerprints` exige `--snapshot-id` e `--settings`; não varre todas as
carreiras por omissão nem descobre preferências do usuário. Continua abrindo o
banco em `mode=ro`/`query_only`, com savepoint de leitura consistente. A função
também conserva transação e fábrica de linhas do chamador. As proteções existentes
de saídas versus banco/journals/configuração continuam aplicáveis.

### Contrato e mapa de entradas

**Atualização:** o contrato vigente é `atlas-derived-inputs-v2`; ver [desempate estável e reversão v1](#perf-04--desempate-estável-e-contrato-de-entradas-v2--04122026). O registro a seguir descreve a entrega inicial v1.

O JSON acrescenta `inputFingerprints`, contrato `atlas-derived-inputs-v1`, com
SHA-256 total de mundo/dinâmica e hashes por componente, contagens, colunas,
predecessor e IDs dos exports selecionados. O Markdown apresenta os hashes e
contagens, sem publicar os valores brutos de jogadores. Hashes são determinísticos
com ordem por chave primária, JSON canônico e distinção entre nulo/zero. Valores
não finitos ou tipos sem leitura suportada geram erro, sem certificado parcial.

| Família | Entradas conferidas | Reuso do contrato atual |
| --- | --- | --- |
| Mundo | Snapshot e tabelas de clubes, ligas, jogadores, elenco, competições, estatísticas da temporada e tabelas de liga; identidades compartilhadas das fixtures observadas no corte; aliases da carreira e visibilidade explícita/modelo | Mesmas tabelas de `WorldSimulationService.ensure_snapshot` e dos leitores de catálogo/visibilidade; idioma e notas dos aliases não são entradas |
| Dinâmica atual | Jogadores, elenco, clubes, tabelas e estatísticas atuais; parâmetros de modelo/seed/identidade/delta; capacidades neutras e papéis existentes | `development_capabilities` e `_tactical_role_assignments`, sem recriar sistemas manuais |
| História da temporada | Ordem canônica dos snapshots da mesma temporada de futebol até o corte; observações de fixtures, identidades compartilhadas, estatísticas cumulativas e atuações | `_season_snapshots`, usado pela reconstrução de deltas; não presume que índice da temporada e temporada de futebol sejam intercambiáveis |
| Mundo armazenado | Linhas de clubes/jogadores, marcador e assinatura das fontes atuais do mundo | Valores efetivamente disponíveis à dinâmica, sem atestar se esse mundo foi gerado a partir dessas fontes |
| Suavização | Predecessor estrito da carreira na mesma temporada de futebol, elenco anterior e deltas/breakdowns v13 com evidência cadastral do atleta | `previous_dynamic_snapshot` extraído sem mudar a regra da geração; não inclui a saída dinâmica atual como sua própria entrada |
| Identidade da academia | Fronteira da encarnação resolvida, primeiro corte/data/sequência e conjunto de cortes da identidade | `_academy_identities`/`player_identities`; não considera um EA ID a mesma pessoa por omissão |
| MatchStats | Um export completo elegível por fixture na carreira/índice de temporada/corte; identidade/hash/mapeamento do export, detalhes individuais e contexto da observação de origem | `linked_match_exports`, incluindo a regra de supersessão futura; pendentes, parciais e revisões futuras não viram entradas antigas |

Tabelas-fonte são lidas conservadoramente com todas as suas colunas. Isso permite
detectar mudanças sem depender apenas do hash declarado do pacote, mas pode
produzir diferenças em campos que não alterariam o resultado esportivo. Colunas
de criação/atualização dos derivados e metadados de confiança/método de vínculo
não entram na assinatura dos valores consumidos. `contract_states` e mídia
puramente visual não são entradas desses dois geradores; os campos do cadastro
de jogadores continuam no componente `player_states`. Não se trata de assinatura
mínima ou autorização para deduplicar linhas diferentes.

### Atualidade, legado e próximo passo

`generationReceipt=not_available` e o campo legado `inputFingerprint=not_available`
continuam explícitos: foi calculada a assinatura das entradas **disponíveis agora**,
não recuperada a assinatura das entradas usadas no passado. O estado estrutural
continua `pending`/`unverified` conforme os gates anteriores; nenhum hash novo
promove um cache antigo a atual. A presença de um predecessor também não atesta
sua atualidade; valores v12 não são convertidos em predecessor v13 por esta leitura.

Antes de usar essas assinaturas para reuso automático, falta definir/persistir o
comprovante na mesma transação da geração, vinculando o predecessor e o mundo
verificados, além de uma política explícita para legado sem comprovante. A
comparação automática precisa de custo compatível com os leitores; esta varredura
offline não deve ser inserida no caminho de cada navegação. Nenhum estado antigo
foi carimbado, apagado ou regenerado para obter uma assinatura.
Os IDs de modelo/seed representam a implementação versionada; esta leitura não
certifica código alterado mantendo o mesmo ID nem equivalência entre runtimes.

Doze regressões novas verificam preservação, determinismo e privacidade; atributos,
aliases/visibilidade e exclusão de idioma/notas; valores do mundo e predecessor;
MatchStats corrigido/futuro; origem compartilhada de fixtures; identidade reciclada;
ordem estável, leitura concorrente com transação externa e CLI. Uma conferência das
tabelas lidas pelos geradores na fixture existente ajuda a detectar dependências
sem componente declarado; não substitui a revisão de campos/fluxos condicionais.

Na candidata isolada passaram **612 testes Windows** e **606 Linux com seis skips**;
catálogo/matriz mantêm v4 e 483 definições. Frontend não mudou neste recorte.
O cálculo normal foi comparado com a versão anterior em duas bases temporárias,
dois cortes cada: **32 estados dinâmicos, 16 estatísticas mundiais de jogadores,
oito linhas de clubes e quatro marcadores** iguais, excluindo somente timestamps
de geração. É fixture sintética existente, sem regeneração da carreira real.

### Evidência na cópia consistente

O comando foi executado nos cortes **4 e 127** da carreira 1, usando a cópia já
existente de **22.270.554.112 B** e seu arquivo explícito de preferências. Não foi
feita nova cópia completa nem consultado o banco ativo para esta conferência.

| Corte | Jogadores atuais | Observações históricas de fixtures | Exports elegíveis | Predecessor / linhas v13 disponíveis | Estado estrutural |
| ---: | ---: | ---: | ---: | --- | --- |
| 4 | 21.344 | 14.660 | 0 | 3 / 21.344 | `unverified` |
| 127 | 21.359 | 463.096 | 63 | 126 / 0 | `pending` |

O predecessor 126 possui dinâmica legada; zero linhas v13 consumíveis não
significa ausência de jogadores ou perda dos dados originais. O leitor registra
essa disponibilidade real, sem gerar a cadeia anterior. Os recortes estruturais
dos dois resultados são integralmente iguais aos do auditor anterior. Isso
preserva seu diagnóstico; não promove os derivados a atuais.

O corte 4 foi repetido e retornou os mesmos hashes de mundo/dinâmica, incluindo
todos os componentes. Tempos offline observados: **14,262 s**, **53,452 s** no
corte 127 e **2,693 s** na repetição do corte 4. Incluem auditoria estrutural e
assinaturas, com cache do sistema sem controle e possível concorrência com as
suítes. Não são benchmark de ganho ou tempo HTTP; o custo confirma que essa
varredura não deve ser adicionada a cada navegação.

Tamanho/mtime da origem, hash da configuração explícita, dos **24 marcadores**,
dos quatro mapas de mídia e dos **1.695 relatórios da Comissão** permaneceram
iguais. Não houve carimbo retroativo, reparo ou geração do acervo. Evidências
privadas em `artifacts/perf04-inputs-2026-12-04/`: JSON/Markdown dos dois cortes e
repetição, preservação, comparação da geração sintética, candidata e logs das
suítes. O backlog mantém PERF-04 aberto para comprovante transacional, revisão do
legado e política de comparação automática com custo apropriado.

## PERF-04 — geração diante de mudanças concorrentes · 04/12/2026

Antes de registrar um comprovante de geração, foi corrigida uma janela real na
seleção das entradas da dinâmica. A consulta inicial resolvia identidade e
predecessor, gerava suas dependências e só depois abria a transação de escrita.
Uma importação/invalidação nesse intervalo podia deixar o cálculo misturando o
prefixo antigo com fatos atuais. O `BEGIN IMMEDIATE` já existente protege a escrita,
mas não tornava válidas as escolhas realizadas antes dele.

Quatro cenários foram reproduzidos com operações reais no schema das fixtures,
injetadas imediatamente antes da transação, sem depender de temporização de threads:

| Mudança após a consulta inicial | Falha reproduzida antes da correção | Resultado corrigido |
| --- | --- | --- |
| Importação histórica com lesão, inserida antes do corte atual | Predecessor antigo; atleta considerado apto | Novo predecessor gerado; recuperação de 21 dias preservada |
| Observação histórica da academia em outra temporada de futebol | Mesmo ID de predecessor, mas estados invalidados e identidade antiga | Identidade recalculada sob o bloqueio; predecessor recomposto e primeiro corte/data da identidade corretos |
| Invalidação durante reparo implícito de identidade | Apenas o atleta antes marcado para reparo era gerado, deixando outro ausente | População reconferida; geração completa quando todo o cache ficou ausente |
| Mudança de visibilidade entre mundo pronto e escrita da dinâmica | Mundo ainda com o contexto anterior | Nova tentativa prepara mundo/predecessor com o contexto conferido antes da escrita |

`ensure_snapshot` mantém a interface e materializa os IDs solicitados uma vez.
Cada tentativa reutiliza a preparação existente de mundo e predecessor. Dentro
da transação, antes de gravar dinâmica, reconfere o predecessor canônico, a
identidade atual e a população existente. No fluxo normal, também exige marcador
de mundo correspondente ao contexto consultado e predecessor com a população v13
completa, sem identidade pendente. Quando a conferência falha, a transação é
abandonada e a preparação é repetida fora dela, sem abrir outro escritor aninhado.

São no máximo **três tentativas**. Mudança persistente retorna erro com orientação
de tentar novamente, sem publicar parte da dinâmica alvo. Mundo e predecessores
que tenham sido gerados integralmente em transações anteriores podem permanecer;
isso não é um rollback global dessas dependências. Erros de cálculo/escrita não
são confundidos com a mudança de entradas nem repetidos silenciosamente.

Reparo explícito com `recalculate_ids` conserva sua fronteira: não dispara mundo
ou regeneração completa de atletas sem relação. O caminho de cache já pronto
continua retornando pela consulta inicial; este avanço não adiciona varredura de
assinaturas a cada navegação, não carimba legado e não muda fórmulas/modelos/seeds.
A configuração externa continua sendo consultada por contexto; mudança posterior
à conferência será vista pela próxima operação, sem alegar transação atômica entre
arquivo de preferências e SQLite.

### Verificação e custo observado

Cinco regressões novas cobrem os quatro cenários e a interrupção após três
conferências reprovadas, com rollback. As quatro primeiras falharam na versão
anterior e passaram na corrigida. Foram reutilizados os importadores, invalidação,
identidade e fixtures de recuperação existentes. Passaram **29 testes direcionados**,
**617 Windows** e **611 Linux com seis skips** na candidata isolada. Catálogo/matriz
v4 com 483 definições aprovados; frontend e interação nativa não foram alterados.

Os fatos consumidos pelos quatro primeiros cortes reais foram copiados para um
recorte isolado de **231.596.032 B**, sem outro clone integral de 22,27 GB. Ele
contém os fatos dos cortes 1–4, 85.376 observações de jogadores e 14.660 observações
de fixtures. Metadados leves dos 126 snapshots e entidades foram mantidos para as
referências; somente os quatro cortes foram gerados. A ausência de MatchStats
elegível nesses cortes foi conferida no acervo original. Nenhum fato posterior foi
incluído como entrada dos geradores.

Versão anterior e candidata geraram, em cópias separadas desse recorte, **151.082
linhas iguais**: 85.376 estados dinâmicos, 63.290 estatísticas mundiais de jogadores,
2.412 linhas de clubes e quatro marcadores. Os hashes integrais das saídas são
iguais, excluindo apenas ID interno e timestamps de geração. Fonte/metadata do
corte, fórmulas e trajetórias sem concorrência permanecem compatíveis.

Uma geração por versão levou **46,401 s / 47,662 s**; uma consulta já pronta,
**0,1199 s / 0,1422 s**. Não houve controle do cache do sistema e as suítes podem
ter concorrido durante parte da validação. Esses tempos não sustentam ganho,
regressão causal, SLA ou extrapolação para todos os 126 cortes.

A assinatura das entradas atuais do corte 4 foi medida separadamente sobre o
recorte regenerado: **2,019404 s**, sendo **0,656300 s** até compor o mundo e
**1,362136 s** para a parte restante da dinâmica. É uma execução aquecida offline,
sem escrita de comprovante ou verificação recursiva de linhagem. Os dois hashes
coincidiram com os do relatório anterior do corte 4 na cópia consistente. Isso
conserva o contrato de entradas; não prova a geração passada dos caches antigos.

Tamanho/mtime da origem de **22.270.554.112 B**, seus **24 marcadores** e os
**1.695 relatórios** conservaram os hashes. Não houve migração ou geração no banco
ativo, operação do FC26/Live Editor nem reinício da aplicação. Artefatos privados
em `artifacts/perf04-generation-races-2026-12-04/`: falhas reproduzidas, logs,
candidata, recorte reutilizável, hashes de saídas/preservação e perfil por componente.

**Continuidade:** o comprovante transacional de entradas/saídas e sua linhagem
ainda precisam ser persistidos e conferidos. Deve registrar o contexto efetivamente
consumido, com política explícita para legado e reparo parcial, sem tratar uma
assinatura calculada depois como prova retroativa. A barreira corrigida é requisito
para essa gravação fiel, e o custo medido não autoriza repetir a varredura em cada
consulta de cache pronto.

## PERF-04 — comprovantes novos e conferência da linhagem · 04/12/2026

Gerações **completas novas** de mundo e dinâmica agora gravam um comprovante na
mesma transação dos valores. A consulta de cache pronto continua sem hashing ou
gravação; versões antigas sem comprovante não recebem assinatura retroativa e
não são regeneradas por essa mudança.

`derived_generation_receipts` é uma tabela auxiliar aditiva criada pela inicialização
normal, sem backfill dos derivados existentes. Sua chave é corte/modelo
(`world`/`dynamics`), com carreira, versões de contrato/entradas/modelo, JSON do
comprovante e SHA-256. O JSON guarda hashes/contagens/colunas das entradas e saídas,
contexto efetivamente capturado e referências aos comprovantes do mundo e do
predecessor. Nomes, atributos e JSON bruto de jogadores não são duplicados nele.
Os IDs internos e timestamps das saídas ficam fora do hash lógico; os demais
valores dos modelos continuam cobertos.

Foi escolhido um registro por corte/modelo para evitar repetir o mesmo conjunto
de entradas em milhares de linhas de jogadores. Acrescentar apenas campos ao
marcador do mundo não representaria a dinâmica e seu predecessor. A tabela
separada permite versionar a evidência e tratar ausência legada sem alterar os
fatos importados. O custo aceito é hashing na geração completa; a conferência
recursiva permanece explícita e offline para preservar o caminho de cache pronto.

As entradas são capturadas **antes dos cálculos**, sob o escritor já adquirido;
as saídas e o comprovante são gravados antes do commit. Preferências não são
reconsultadas ao final para atribuir ao cálculo uma configuração que ele não usou.
Falha no hash ou na gravação reverte a transação alvo, inclusive a invalidação da
dinâmica feita pelo mundo. Não há promessa de rollback de predecessores/mundo que
já tenham sido gerados integralmente em transações anteriores.

Invalidação de MatchStats, histórico e mundo também remove os comprovantes da
dinâmica no mesmo sufixo temporal. Alias remove os comprovantes de mundo afetados.
Reparo limitado, explícito ou implícito, descarta o comprovante completo do corte
e dos descendentes pertinentes, sem regenerar atletas não solicitados. Ele não
atesta a parte do cache que não recalculou.

### Conferência somente leitura

A API Python `verify_generation_receipts`, em
[derived_receipt_verification.py](../atlas/derived_receipt_verification.py), aceita
conexão, corte e preferências explícitas. Usa uma única leitura consistente e
conserva transação/fábrica de linhas do chamador. Confere hashes e versões do
comprovante, entradas atuais, saídas atuais e toda a linhagem registrada de mundo
e predecessores. Cada corte é calculado uma vez por conferência; nenhum digest
fornecido de uma leitura anterior é aceito como se fosse atual.

| Estado | Significado |
| --- | --- |
| `verified` | Entradas, saídas e dependências registradas concordam no corte/versões conferidos. Não calibra o modelo nem converte estimativa em fato do FC26. |
| `missing` | Não há comprovante, inclusive em schema antigo sem a tabela. Não há criação de tabela ou backfill pela leitura. |
| `dependencies_unverified` | O próprio registro concorda, mas faltam evidências de dependências; uma dependência sem comprovante na geração não é presumida válida. |
| `stale` | Entradas, saídas, escopo ou token de dependência divergem. Componentes alterados são identificados, sem apagar/reparar o cache. |
| `incompatible` | Contrato de comprovante/entradas ou modelo não suportado. |
| `review` | Evidência ilegível/inconsistente ou saída estruturalmente inadequada. |

O resultado agregado usa `pending` para ausências/dependências sem confirmação.
Uma conferência negativa pode interromper aquela linhagem sem varrer ancestrais
desnecessários; `checkedNodes` declara quantos registros foram examinados.
Sem assinatura histórica não há conclusão retroativa de validade. Os IDs de
modelo continuam representando a implementação versionada, sem atestado de
código alterado mantendo o mesmo ID ou de calibração esportiva.

A integração dessa API à opção explícita do auditor/CLI é o próximo incremento;
o auditor estrutural existente conserva seu contrato e não executa essa varredura
por omissão. O custo recursivo permanece uma operação offline, não parte de cada
consulta da interface.

### Consumidores preservados

O reparador de EA IDs reciclados mantém sua autorização restrita. Seu undo JSON
agora inclui os comprovantes dinâmicos do sufixo planejado e seu escopo. Antes da
escrita, reconfere ambos. Só permite **DELETE** desses comprovantes, com gatilho
temporário que bloqueia mundo, cortes fora do plano e INSERT/UPDATE de comprovantes.
Não foi liberada escrita geral na tabela nem removida a proteção dos atletas.
Mudança concorrente nos comprovantes após o backup aborta sem sobrescrever o
outro escritor.

O adaptador BLOB de ARM-01 continua apenas experimental. Seus cálculos invalidam
metadados pertinentes sem emitir comprovantes do contrato TEXT de produção. O
gerador normal continua registrando comprovantes; o formato de produção não foi
alterado nem recebeu decodificação BLOB silenciosa. As duas incompatibilidades
foram encontradas pela suíte completa e corrigidas nos respectivos consumidores.

### Evidência real do recorte

Foi reutilizado o recorte isolado de 231.596.032 B dos cortes 1–4; o acervo completo
de 22.270.554.112 B continuou somente leitura. A geração produziu **oito comprovantes**,
com **43.716 caracteres** de payloads, e a conferência verificou os oito nós da
cadeia. As **151.082 linhas** dos modelos coincidiram integralmente com a versão
anterior, excluindo apenas ID interno/timestamps. As assinaturas das entradas do
corte 4 também coincidiram com a conferência anterior na cópia consistente.

Uma geração levou **62,608 s**, uma consulta pronta **0,1241 s** e a conferência
recursiva **10,692 s**. A medição anterior, sem gravação de comprovantes, havia
observado 47,662 s na geração. São execuções únicas em momentos diferentes,
sem controle do cache do sistema e com possível concorrência de testes; não há
estimativa causal precisa do acréscimo. O trabalho adicional de hashing existe
na geração e na conferência explícita. A consulta pronta foi validada com os
hashers bloqueados por teste e não regravou comprovantes.

Origem, configuração explícita, 24 marcadores e 1.695 relatórios permaneceram com
os mesmos hashes/tamanho/mtime pertinentes. Nenhum comprovante foi criado no
banco ativo ou no acervo completo. Artefatos privados em
`artifacts/perf04-receipts-2026-12-04/`: candidata, primeira rodada de falhas,
correções dos consumidores, prefixo com comprovantes, conferência e preservação.
O legado continua dependente de política explícita de revisão/recuperação, sem
ampliar o cache ou dispensar as demais homologações de PERF-04.

Na candidata final do núcleo passaram **645 testes Windows** e **639 Linux com
seis skips**, incluindo 28 regressões novas de gravação, verificação, reparo
guardado e isolamento do codec experimental. A última rodada inclui a substituição
de metadados inconsistentes quando o digest lógico permanece igual: somente uma
geração real pode regravar esse comprovante; consulta pronta não faz backfill.
Na cópia do prefixo, a corrupção controlada do comprovante do corte 4 foi mantida
pela leitura pronta e substituída após geração completa daquele corte, em 11,830 s.
O digest do registro voltou ao mesmo valor e os oito nós foram novamente verificados.
Essa recuperação foi somente na cópia isolada, não um reparo do acervo ativo.

As falhas iniciais e as três rodadas do núcleo foram preservadas em logs separados.
O cálculo dos modelos permaneceu idêntico; as correções posteriores atingiram os
consumidores guardados e a substituição de metadados do registro. Catálogo/matriz
v4 com 483 definições conferidos, sem alteração de frontend ou nova inspeção nativa.

## PERF-04 — comprovantes no auditor e CLI · 04/12/2026

A conferência de comprovantes está integrada ao auditor existente, com a opção
explícita `--verify-receipts`, JSON e Markdown. Ela exige **um corte** e **uma cópia
explícita das preferências**, assim como a opção de assinaturas atuais:

```powershell
python scripts/audit_derived_states.py --database CAMINHO_DA_COPIA --career-id 1 --snapshot-id 4 --settings COPIA_GLOBAL_SETTINGS.json --verify-receipts --output artifacts/receipts.json --markdown artifacts/receipts.md
python scripts/audit_derived_states.py --database CAMINHO_DA_COPIA --career-id 1 --snapshot-id 4 --settings COPIA_GLOBAL_SETTINGS.json --input-fingerprints --verify-receipts --output artifacts/inputs-and-receipts.json
```

Os modos podem ser combinados. A assinatura de cada corte é calculada uma vez
na leitura consistente e reutilizada internamente pelo verificador. Não se aceita
digest de uma leitura anterior como prova do estado atual. Sem os flags, o auditor
conserva sua conferência estrutural; não descobre preferências, gera modelos,
cria tabela de comprovantes em schema antigo ou altera fontes.

### Leitura dos resultados

| Campo | Escopo |
| --- | --- |
| `status`, `meaning`, `counts`, `cuts` | Conferência estrutural existente: versões, cobertura e identidade no corte selecionado. |
| `inputFingerprint` | Campo legado da conferência estrutural, mantido como `not_available`; não contém o resultado da conferência dos comprovantes. |
| `inputFingerprints` | Assinaturas das entradas atuais, somente quando solicitadas. |
| `generationReceipts.status` | Resultado próprio da verificação das gerações registradas e de sua linhagem. |
| `generationReceipts.nodes` | Estados/motivos dos nós efetivamente examinados; JSON também informa componentes divergentes e dependências. |
| `receiptStatus` no resumo stdout | Mesmo estado de `generationReceipts.status`, para consulta por ferramentas. |

O prefixo novo, por exemplo, mantém `status=unverified` na parte estrutural e
retorna `receiptStatus=verified`. Os estados têm significados separados: uma
estrutura alinhada não era e não passou a ser um comprovante. O Markdown possui
uma seção **Comprovantes da geração**, com corte, modelo, estado e motivos.

Saída zero continua significando **relatório produzido**. Não significa que os
comprovantes foram verificados com sucesso: uma automação precisa examinar
`receiptStatus`. Argumentos/leitura inválidos continuam retornando erro. As
proteções de banco, journals, preferências e colisão JSON/Markdown permanecem.
O catálogo agora inclui `derived_generation_receipts` nas persistências das
fontes de mundo/dinâmica, mantendo **v4, 483 definições e 14 consumidores**.

### Validação real e limites

Na cópia consistente de 22.270.554.112 B, cortes **4 e 127** da carreira 1,
`--verify-receipts` retornou `pending`: a tabela ainda não existe nesse acervo e
os dois nós solicitados ficaram `missing`. Não houve criação, backfill ou busca
de uma geração presumida. Os resultados estruturais dos dois cortes coincidiram
integralmente com os do auditor anterior.

No prefixo isolado com os oito comprovantes, a CLI combinada retornou `verified`
para os oito nós e preservou a assinatura conhecida do corte 4. JSON/Markdown
dos três casos foram produzidos, com stdout coerente. Tempos observados da CLI:
**7,127 s / 10,393 s** nos dois recortes legados e **13,170 s** no prefixo novo,
incluindo conferência estrutural. São execuções únicas com cache sem controle e
possível concorrência das suítes; não são tempos HTTP nem metas de navegação.

Bancos, oito registros do prefixo, configuração explícita, 24 marcadores e
1.695 relatórios da origem conservaram as evidências de preservação. Não houve
reinício da aplicação, interação nativa, geração ou migração no banco ativo.
Artefatos privados em `artifacts/perf04-receipts-cli-2026-12-04/`: candidata,
JSON/Markdown, logs, resumo de preservação e receita da verificação.

A candidata final integrada passou **646 testes Windows** e **640 Linux com seis
skips**, catálogo/matriz consistentes. O teste de integração também verifica a
reutilização por corte, os flags obrigatórios e a preservação do arquivo-fonte.
PERF-04 mantém a revisão/recuperação controlada do legado, abrangência das demais
entradas/fallbacks e custo adequado à comparação automática. Não há regeneração
em lote ou carimbo retroativo autorizado pela presença da nova opção.

## PERF-04 — prévia do impacto da recuperação legada — 04/12/2026

O auditor agora oferece `--recovery-plan`, **somente leitura**, com carreira,
corte e cópia explícita das preferências. A prévia responde quais gerações
precisariam ser substituídas e quais caches posteriores seriam invalidados antes
de implementar uma aplicação recuperável. Não executa geração, backup, migração
ou restauração e não acrescenta trabalho aos leitores normais da aplicação.

A aplicação e a reversão explícitas foram acrescentadas depois desta prévia,
no [recorte operacional abaixo](#perf-04--recuperação-transacional-e-reversão-dos-derivados--04122026).
A opção do auditor continua somente leitura.

```powershell
python -B scripts/audit_derived_states.py `
  --database C:/copia-isolada/atlas_tracker.sqlite3 `
  --career-id 1 --snapshot-id 4 `
  --settings C:/copia-isolada/global_settings.json `
  --recovery-plan --output artifacts/recovery-plan.json `
  --markdown artifacts/recovery-plan.md
```

### Contrato e reuso

`atlas.derived_recovery.plan_derived_recovery` mantém um único corte de leitura
SQLite e preserva a transação/fábrica de linhas do chamador. Usa
`previous_dynamic_snapshot` para a cadeia de pré-requisitos na temporada
canônica, sem reconstruir a regra por `season_index`. A nova conferência
`verify_generation_receipt_scope` reutiliza o verificador existente com a mesma
memoização de entradas/dependências para todos os pré-requisitos. Assim, um
comprovante ausente no destino não esconde os antecedentes que precisam de
conferência; os nós compartilhados são lidos/calculados uma vez nessa operação.
O contrato anterior de `verify_generation_receipts` permanece.

A prévia v1 apresenta:

- `prerequisites`: cortes em ordem de geração, identidade/hash do snapshot,
  quantidades observadas de jogadores/times e motivos por família;
- `generation`: mundos sem evidência verificada e dinâmicas sem evidência
  verificada ou dependentes de um mundo/predecessor a recuperar;
- `replacementScope`: os mundos escolhidos e **todo o sufixo de dinâmica**
  produzido por `dependent_dynamic_cuts`, a mesma função usada na invalidação;
- `storedRowsToBackUp` e `storedReceiptsToBackUp`: linhas já armazenadas no
  escopo de substituição, separadas das linhas que ainda seriam geradas;
- `outsidePrerequisites` e `outsideStoredCuts`: cortes fora da cadeia pedida,
  distinguindo dependência potencial de cache/comprovante realmente armazenado;
- `cutsWithoutObservedPlayers`: ausência de observações explicitada, sem tratá-la
  como corrupção ou conclusão de uma geração;
- `generationReceipts`: resultado da conferência por corte/nó; ausência da tabela
  legada continua `missing`, sem assinaturas atuais presumidas como comprovantes.

Um mundo já verificado é preservado quando só a dinâmica precisa de recuperação.
Dinâmicas posteriores à primeira recuperação na cadeia são incluídas mesmo que
seus próprios comprovantes ainda coincidam com os valores antigos. Fora da
cadeia, apenas o escopo da dinâmica é afetado: mundos posteriores não são
incluídos na substituição por conveniência. A regra de invalidação também cobre
a dependência por `season_index`; uma temporada canônica diferente com esse
índice compartilhado não pode desaparecer da prévia. Outras carreiras são
preservadas pela regra existente.

Os estados são `recovery_required` ou `no_recovery_needed`, sempre com
`execution=preview_only`. Saída zero significa prévia produzida. A opção exige
`--career-id`, `--snapshot-id` e `--settings`; não aceita `--apply`, nem combinação
com os outros modos de conferência, que causaria trabalho duplicado. Reutiliza as
proteções de banco/journals/preferências e colisão JSON/Markdown do CLI.

`planSha256` identifica o conteúdo lógico da prévia antes da inclusão da
proveniência do arquivo de preferências pelo CLI. `settingsPayloadSha256`
identifica o objeto de configuração; `settingsSha256`, acrescentado pelo CLI,
identifica os bytes do arquivo. **Nenhuma assinatura autoriza aplicar uma prévia
antiga**. Uma futura aplicação precisa recalcular o escopo sob a trava de
escrita, verificar capacidade, preservar os derivados substituídos, reutilizar
os geradores existentes e validar comprovantes e reversão antes de concluir.
Não há execução em lote entregue neste corte.

### Evidência real e limites

Foram reutilizados a cópia consistente de **22.270.554.112 B** e o prefixo
existente com oito comprovantes, sem novo clone completo e sem banco ativo.
Na carreira 1:

| Caso | Pré-requisitos | Nós conferidos | Mundo/dinâmica a recuperar | Cortes posteriores fora da cadeia | Com caches/comprovantes armazenados |
| --- | ---: | ---: | --- | ---: | ---: |
| Acervo legado, corte 4 | 4 | 8 | 4 / 4 | 122 | 119 |
| Acervo legado, corte 127 | 126 | 252 | 126 / 126 | 0 | 0 |
| Prefixo novo, corte 4 | 4 | 8 | 0 / 0 | 0 | 0 |

No primeiro caso, a substituição de dinâmica atingiria **2.627.196 linhas**,
apesar de a geração pedida terminar no corte 4. O mundo fica restrito aos quatro
cortes: 2.412 linhas de liga, 63.290 de jogadores simulados e quatro marcadores.
No corte 127, o escopo de mundo tem 84.072 linhas de liga, 2.149.385 de jogadores
e 24 marcadores. Esses números descrevem dados existentes para preservar; não
estimam o tamanho de um arquivo de backup, espaço livre necessário ou duração
de recuperação. No prefixo verificado, todas as contagens a preservar são zero
porque nenhuma substituição é necessária, não porque o cache esteja vazio.

JSON/Markdown e stdout dos três casos foram conferidos. Tamanho/mtime dos
bancos, configuração explícita, oito comprovantes do prefixo, 24 marcadores e
1.695 relatórios da origem foram preservados. Artefatos privados, candidata e
receita: `artifacts/perf04-recovery-plan-2026-12-04/`.

Na candidata final: **657 testes Windows aprovados** e **651 Linux aprovados,
com seis skips**. O catálogo/matriz permanecem consistentes em v4, 483 definições
e 14 consumidores; não houve mudança de esquema, fórmula ou frontend. Tempos
únicos da CLI final: **0,967 s / 4,255 s / 12,285 s**, respectivamente nos casos
da tabela. Cache do sistema e concorrência das suítes não foram controlados;
esses tempos não medem geração, restauração ou navegação HTTP.

Onze regressões cobrem legado sem tabela, cadeia verificada, prova ausente em
uma família/ancestral, reuso dos hashes, temporadas/índices, outra carreira,
coincidência com a invalidação real, ausência de jogadores, configuração
explícita, transação e CLI. Este ensaio da prévia não recuperou os derivados.
A aplicação e seu ensaio estão registrados a seguir; OPS-02 continua com seu
gate próprio de restauração completa em escala.

## PERF-04 — recuperação transacional e reversão dos derivados — 04/12/2026

`scripts/recover_derived_states.py` implementa a aplicação **offline e explícita**
da prévia existente. Sem `--apply`, apenas confere o plano ou a possibilidade de
reversão. O operador deve parar o Atlas antes de aplicar qualquer operação ao
banco da instalação; o comando não encerra processos nem descobre preferências.
Os ensaios deste recorte usam exclusivamente o prefixo isolado.

### Uso e fronteiras

Primeiro, produzir/revisar `--recovery-plan` no auditor. A aplicação exige a
assinatura `planSha256` dessa prévia, a mesma carreira/corte/configuração e um
**novo** arquivo SQLite de reversão. O executor reconfere o plano depois de
adquirir `BEGIN IMMEDIATE`; se o escopo mudar, aborta antes do backup. Se a cadeia
já estiver verificada, não gera nem cria arquivo.

```powershell
python -B scripts/recover_derived_states.py `
  --database C:/copia-isolada/atlas_tracker.sqlite3 `
  --career-id 1 --snapshot-id 4 `
  --settings C:/copia-isolada/global_settings.json `
  --archive C:/copia-isolada/undo.sqlite3 `
  --expected-plan-sha256 HASH_DA_PREVIA --apply
```

Para conferir a reversão, usar o mesmo comando base com `--restore --archive`,
sem `--expected-plan-sha256` e sem `--apply`. A resposta `restore_ready` significa
que as pré-condições atuais coincidem. Acrescentar `--apply` efetua a reversão;
uma conferência anterior não dispensa a nova checagem dentro da transação.

O arquivo de reversão não pode existir previamente, nem ocupar o nome do banco
ou de seus journals, mesmo quando ainda ausentes. A aplicação/reversão usam um
gate conservador de capacidade baseado no tamanho lógico SQLite e na margem do
reset existente: três tamanhos de banco mais `max(1 GiB, tamanho/10)` quando
ambos estão no mesmo volume. Em volumes diferentes, reserva dois tamanhos mais
margem no volume de trabalho e um mais margem no de arquivo. É uma estimativa
operacional; não mede expansão dos modelos nem comprova restauração em escala.

### Transação, arquivo de reversão e preservação

Para importações históricas do Ciclo 10, o arquivo inclui as marcas de
recuperação afetadas, além dos comprovantes e valores originais. A geração
explícita limpa essas marcas na própria transação. Uma reversão as repõe.
No laboratório com registro de autoridade, usar `--authority-lab` em vez de
`--database` para resolver a geração A publicada e manter a admissão durante
a aplicação ou reversão. [Integridade histórica e reprodução](atlas-cycle10-operations.md#dad--arm-05--evidência-histórica).

O adaptador `atlas.repair_database.RepairDatabase`, extraído do reparo de
identidades, mantém as leituras/gerações recursivas na mesma conexão. O executor
reutiliza `PlayerDynamicsService`, seu mundo e as regras de invalidação, com
preferências explícitas em memória. Não há gerador alternativo, mudança de
fórmula ou leitura/migração das preferências globais.

Dentro de uma única transação:

1. Reconferir a prévia/capacidade. Em banco legado, executar apenas o DDL
   compartilhado de `derived_generation_receipts`, sem inicializar/migrar o
   restante do banco. Uma falha posterior desfaz também essa criação.
2. Gravar o arquivo de reversão com todas as colunas/linhas do escopo das quatro
   tabelas dos modelos e dos comprovantes. O envelope SQLite não executa DDL do
   banco de origem nem converte afinidades; lê e grava em lotes. Reabrir, conferir
   integridade e comparar contagens/hashes antes de remover qualquer derivado.
3. Instalar guardas por tabela/corte/família/carreira e um authorizer que recusa
   escrita nas fontes, DDL, pragmas de alteração e commit/rollback dos geradores.
   Somente a transação externa pode publicar o conjunto. Escopo vazio também
   recusa gravação; `UPDATE` verifica a linha antiga e a nova.
4. Invalidar o sufixo planejado e gerar somente os pré-requisitos necessários,
   do mais antigo ao destino. Conferir os comprovantes de toda essa cadeia;
   qualquer falha faz rollback de todos os cortes.
5. Gravar no arquivo as condições posteriores: hashes exatos das linhas
   derivadas, metadados da carreira/snapshots e assinaturas atuais dos inputs.
   Estas últimas cobrem também cada corte posterior com dados removidos,
   impedindo restaurar um cache antigo sobre uma fonte posteriormente alterada.
6. Confirmar o banco e marcar o arquivo como `committed`. As condições
   `ready_to_commit` já são duráveis antes do commit: se só a marca final falhar,
   a reversão ainda exige coincidência integral do estado posterior. Um arquivo
   apenas `prepared` não serve para uma reversão automática.

A restauração exige o mesmo caminho de banco, carreira, corte, preferências,
schema, estado posterior e dependências. Arquivo inconsistente, derivado/fonte
alterado, novo snapshot da carreira ou repetição de uma reversão são recusados.
O arquivo é aberto somente leitura e mantido no mesmo snapshot durante a
checagem/restauração. Somente os derivados planejados são substituídos. O
executor compara todas as linhas restauradas ao arquivo e confere referências
antes de confirmar; falha intermediária desfaz também as tabelas já inseridas.

Os IDs e os timestamps originais das linhas voltam exatamente. O contador
global `sqlite_sequence` permanece monotônico; não é reduzido para um valor
antigo que poderia interferir em trabalho posterior. Se o banco original não
tinha a tabela auxiliar de comprovantes, ela permanece após a reversão; seus
registros próprios são removidos, preservando eventuais registros de outros
cortes. Logo, o aceite é igualdade lógica das linhas, não igualdade física do
arquivo/rowids implícitos ou restauração integral do schema anterior.

O arquivo contém dados privados do modelo e deve ser preservado como artefato
local confiável. Ele não substitui o backup completo da instalação. A CLI não
oferece execução em segundo plano, atualização de toda a instalação ou adoção de
BLOB. Outras carreiras e tabelas editoriais não são regravadas. Conferir inputs
de cortes posteriores pode ser caro; esse trabalho continua restrito à operação
offline, sem entrar na navegação normal.

### Ensaio de recuperação e reversão real

Foi preparado um único prefixo de **690.339.840 B**, reaproveitando a cópia de
fatos de 231,6 MB e os derivados reais dos cortes 1–4 da cópia anterior de
22.259.601.408 B. IDs externos e hashes dos quatro snapshots coincidiram antes
da cópia. Não se alterou um rótulo de versão para simular legado: os **85.376
registros v12** vieram efetivamente daquele banco, acompanhados de 2.784 linhas
mundiais de liga e 71.434 de jogadores; não havia marcadores nesses cortes.

A aplicação preservou **159.594 linhas** no arquivo de reversão SQLite de
**451.153.920 B**. Regerou os quatro cortes com **oito comprovantes/nós
verificados**. As **151.082 linhas** dos modelos novos coincidiram integralmente
com o prefixo v13/v6 já validado, comparando campos lógicos sem ID interno e
timestamps de geração. Todos os demais registros do prefixo foram preservados.

Depois da conferência `restore_ready`, a reversão foi **efetivamente aplicada**:
todos os campos/IDs/timestamps originais das linhas voltaram aos hashes
anteriores, a dinâmica voltou a v12 e a tabela auxiliar ficou vazia. Integridade
SQLite e referências passaram. O arquivo ficou com 690.507.776 B devido à
persistência da tabela auxiliar/alocação, sem tentativa de compactação ou reset
do contador global; isso não foi apresentado como igualdade física do banco.

Tempos únicos observados: aplicação **146,180 s**, conferência da reversão
**16,545 s**, reversão **70,934 s**. Incluem arquivo, hashing e guardas, com cache
e concorrência das suítes sem controle. Não são estimativas para os 126 cortes
nem comparação causal com a geração normal. As duas cópias de origem, suas
configurações, marcadores e **1.695 relatórios** conservaram tamanho/mtime e
hashes dos registros conferidos. Nenhuma instância do Atlas foi reiniciada.

No acervo completo de 22,27 GB, foi executado apenas o preflight **somente
leitura**: **69.038.717.747 B necessários versus 20.561.645.568 B livres**. Nenhum
writer, novo backup ou geração foi iniciado nesse banco. Recuperação em escala
continua condicionada à capacidade e ao ensaio correspondente; não confundir
o arquivo parcial validado com o aceite de restauração completa de OPS-02.

Dezesseis regressões novas exercitam recuperação/reversão real na fixture,
legado sem tabela, no-op, falha de arquivo/geração/restauração, capacidade,
colisões de caminhos, fonte alterada em descendente invalidado, outra carreira,
arquivo corrompido, commit indevido, DDL/pragmas, escopo vazio e perda da marca
final após commit. A CLI foi executada em prévia, aplicação, conferência da
reversão, reversão aplicada e recusa da repetição. A candidata final passou
**673 testes Windows** e **667 Linux com seis skips**; catálogo/matriz continuam
consistentes. O refactor prévio (`232147a`) passou 657 Windows e 651 Linux com
seis skips; seu teste de catálogo agora confere o schema realmente executado
em SQLite temporário, em vez de presumir um único arquivo de DDL.

Artefatos privados em `artifacts/perf04-recovery-execution-2026-12-04/`: receita de
preparo do prefixo real, candidata, plano, arquivo de reversão, hashes antes,
resultado de recuperação/reversão, preservação e logs Windows/Linux. O ensaio
terminou com o prefixo restaurado, preservando o arquivo de reversão e sem
publicar dados. PERF-04 mantém abrangência das demais entradas/fallbacks e custo
da conferência automática; a prioridade independente volta ao agregado legado
de Análise de PERF-03, sem criar cache antes de comprovar suas dependências.

## PERF-03 — IDs dos vínculos agrupados nos índices — 04/12/2026

O novo perfil do agregado sem `view` confirmou o histórico global de
transferências como maior componente isolado: 5,691 s instrumentados em
`_snapshot_transfer_events`, dos quais 4,098 s nas 119 leituras de vínculos.
O payload canônico continuou com o SHA conhecido `f72e362a...5ae7f2`. O perfil
não foi usado como tempo HTTP nem comparado diretamente às rodadas anteriores.

A leitura já usava dois índices de cobertura e um cursor de tuplas. Este corte
preserva esses índices, o universo de jogadores e o pareamento por rowid, mas
reduz as linhas que atravessam a fronteira SQLite/Python:

- No índice jogador/corte, `json_group_array(rowid)` e
  `json_group_array(ea_player_id)` são acumulados **na mesma consulta**. As duas
  listas representam os mesmos passos do agregador e recompõem o mapa local.
- No índice clube/corte, agrupar os rowids por `team_ea_id`. O clube mantém seu
  valor nativo; apenas IDs inteiros locais passam pelo JSON. Cada grupo consulta
  o mapa por rowid, sem presumir a mesma ordem de dois cursores independentes.
- Somente os IDs que mudaram de clube seguem para a consulta de identidade,
  empréstimo e metadados já existente. Ela mantém a ordenação dos eventos e
  todos os campos observados/derivados.

Não se usa o JSON importado dos jogadores nessa etapa; os arrays são resultados
transitórios da consulta, liberados no mesmo corte. Não há cache entre chamadas,
indexação/migração, alteração de schema, modelo ou gravação. O cursor continua
próprio, sem mudar a fábrica de linhas da conexão. Filtros por clube/jogador
mantêm seus caminhos anteriores. Ausência de observação não vira transferência,
clube zero é distinto de nulo e nenhuma observação posterior atravessa o corte.

### Comparação com a versão anterior

A cópia consistente existente de **22.270.554.112 B** foi reutilizada somente
leitura. Apenas `_snapshot_transfer_events` de `63e8d37` foi reaplicado em memória
como baseline; todas as outras funções/rotas foram as da candidata. As versões
alternaram ordem em três ciclos no corte 120, que tem **import_sequence=119**.
Não havia profiler ou suíte de regressão concorrente durante essas medições.

| Mediana | Anterior (s) | Candidata (s) | Redução observada |
| --- | ---: | ---: | ---: |
| Histórico global direto | 3,231 | 2,532 | 21,7% |
| HTTP Transferências | 3,968 | 3,121 | 21,3% |
| HTTP Análise, agregado sem `view` | 6,343 | 5,942 | 6,3% |

Foram **dez chamadas diretas** com eventos completos iguais nos cortes
7/120/127: 159/813/819 eventos, respectivamente. Foram **32 respostas HTTP 200
integrais iguais em 12 cenários**: agregado, Transferências, todas as temporadas,
cortes 7/127, Visão geral, Desempenho, Relatório da temporada, Elenco, Temporadas,
Recordes e Empréstimos. O agregado conserva **1.929.832 bytes HTTP** e SHA
canônico `f72e362a8e7fb2c82524bf01df6c06b3601435d487524e2858fbaaf7675ae7f2`.

Os protótipos compararam agrupamento por JSON/CSV, objeto JSON e pares/listas de
IDs antes da escolha. O protótipo usou sequência 120, enquanto a comparação
final usou o corte 120/seq.119; seus números de candidatos não foram apresentados
como eventos do corte. A prova de preservação é a comparação integral final.
O cache do sistema e outras atividades da máquina continuam sem controle;
três ciclos não comprovam abertura fria, outras carreiras ou causalidade de
cada diferença HTTP. O ganho de 21,7% do leitor não é o ganho do agregado.

O agregado ainda supera a meta local de 4 s: **PERF-03 permanece aberto** para
o custo residual, sem retirar movimentos globais ou campos. As demais consultas
e o filtro/apresentação também custam tempo; uma próxima rodada deve medir o
estado atual e reutilizar os leitores já entregues.

Tamanho/mtime do banco, configuração explícita, 24 marcadores, mapas de mídia e
hash integral dos **1.695 relatórios** foram preservados. O servidor HTTP
temporário foi encerrado e a thread confirmada como terminada. Não houve
reinício da aplicação do usuário nem retomada da homologação visual interrompida.
Artefatos privados em `artifacts/perf03-global-residual-2026-12-04/`: perfil,
protótipos, baseline, candidata, receita/comparação HTTP e provas de preservação.

As regressões existentes confirmam os dois índices de cobertura, agora também
sem B-tree temporária para o agrupamento, fábrica de linhas preservada, identidade,
empréstimos, carreira, sequência e consulta renovada após importação. Duas novas
regressões cobrem rowids negativos/64 bits, IDs de jogador acima de 2^53, clube
zero/nulo e corte sem observações entre dois elencos. Quinze testes direcionados
passaram antes da bateria completa. Nenhum frontend foi alterado.

A candidata isolada final passou **675 testes Windows** e **669 Linux com seis
skips**, com catálogo/matriz consistentes. Código e testes foram conferidos por
hash contra a candidata, e o commit seletivo mantém os demais trabalhos e o
índice previamente vazio preservados. Manifestos, logs e conferência de
preservação estão na pasta privada deste recorte.

## PERF-03 — consolidação de empréstimos sem dicionário por observação — 04/12/2026

Depois da leitura agrupada dos vínculos, uma nova calibração confirmou trabalho
evitável no histórico de empréstimos: cada observação escalar gerava um
`sqlite3.Row` e um dicionário antes de atualizar o grupo já existente. No perfil
instrumentado, `_season_loan_events` consumiu 1,969 s, com 1,123 s de tempo
próprio. O agregado conservou o SHA canônico conhecido. Esses tempos de profiler
não foram usados como tempos HTTP nem comparados diretamente a outro perfil.

O método agora usa cursor próprio de tuplas somente para o fluxo das sete
colunas escalares. A consulta, seus filtros e a ordem por `import_sequence`
permanecem. Cada tupla atualiza o mesmo dicionário por grupo
`jogador/clube de origem/clube de empréstimo`; não se cria um dicionário por
observação repetida. O cursor é fechado explicitamente, e a fábrica de linhas
da conexão continua disponível para a consulta de metadados e para o chamador.

A consulta dos metadados da **primeira observação**, já otimizada em outro
recorte, é reutilizada. Não se busca nome/clube/posição em cortes posteriores.
A última data observada segue a ordem de importação, mesmo quando o calendário
retrocede. A data de término mantém a última observação com valor verdadeiro,
sem substituir por vazio/nulo; `is_loan_to_buy` continua vindo da primeira.
Sobreposição manual legada, filtros e ordenação final são preservados. Não há
nova consulta, índice, cache, schema ou regra de negócio.

### Evidência da leitura e HTTP

Foi reaplicado em memória apenas `_season_loan_events` de `d34d29f`, mantendo os
outros leitores/servidor da candidata. A mesma cópia consistente de
**22.270.554.112 B** foi aberta somente leitura. As versões alternaram ordem em
três ciclos no corte 120/seq.119, sem profiler ou suíte concorrente. Houve **dez
chamadas diretas completas iguais**, nos cortes 7/120/127, com 1.656/1.775/1.775
grupos globais antes do filtro de apresentação. Isso não é o número de
empréstimos do clube ou de linhas mostradas pela interface filtrada.

| Mediana da primeira rodada | Anterior (s) | Candidata (s) | Redução observada |
| --- | ---: | ---: | ---: |
| Leitor direto de empréstimos | 1,071 | 0,719 | 32,8% |
| HTTP Empréstimos | 1,791 | 1,439 | 19,7% |
| HTTP Análise, agregado | 9,624 | 9,412 | 2,2% |

As **32 respostas HTTP 200** coincidiram integralmente em 12 cenários: agregado,
Transferências, todas as temporadas, cortes 7/127, Visão geral, Desempenho,
Relatório da temporada, Elenco, Temporadas, Recordes e Empréstimos. O agregado
mantém os 1.929.832 bytes HTTP e SHA
`f72e362a8e7fb2c82524bf01df6c06b3601435d487524e2858fbaaf7675ae7f2`.

A rodada teve maior dispersão HTTP e tempos superiores à rodada anterior,
inclusive em rotas que não usam a mudança. Isso impede apresentar o resultado
como uma nova linha de base comparável ao ensaio de 5,942 s ou extrapolar os
32,8% do leitor para a página. Cache/atividade da máquina não foram controlados;
o objetivo de quatro segundos para o agregado permanece aberto.

Uma segunda calibração restrita alternou mais três ciclos das duas rotas e
acrescentou CPU do processo, com **12 respostas integrais iguais**. Medianas:

| Segunda rodada | Parede anterior/candidata (s) | CPU anterior/candidata (s) |
| --- | --- | --- |
| HTTP Empréstimos | 1,629 / 1,332 | 1,531 / 1,281 |
| HTTP Análise, agregado | 8,080 / 7,976 | 7,188 / 7,188 |

O ganho de Empréstimos se repetiu: **18,2% de parede e 16,3% de CPU**. No
agregado, a CPU mediana ficou igual e a diferença de parede foi pequena; não se
alega redução reproduzível de ponta a ponta nessa rota. As duas rodadas somam
**44 respostas HTTP completas iguais**, e ambas encerraram seus servidores.

Os testes existentes verificam data retroativa em importação posterior,
metadados ausentes na primeira observação, datas de término vazias/nulas,
mudança posterior de nome/clube/posição, outra carreira/temporada, escopo vazio,
1.100 grupos, ordenação e sobreposição manual legada. A regressão agora também
confere a fábrica de linhas e uma consulta subsequente pela conexão. Doze testes
direcionados passaram antes da bateria completa; o comportamento esportivo não
mudou.

Tamanho/mtime da origem, configuração efetiva da cópia, 24 marcadores, mapas de
mídia e hash integral dos **1.695 relatórios** foram preservados. O servidor
temporário foi encerrado e sua thread confirmada como terminada. Não houve
interação nativa ou reinício da aplicação do usuário. Artefatos privados em
`artifacts/perf03-loan-stream-2026-12-04/`: perfil, candidata, baseline,
comparação integral, calibração e logs/provas de preservação.

A candidata final passou **675 testes Windows** e **669 Linux com seis skips**;
catálogo/matriz e destinos documentais conferidos. Código/teste são os mesmos
da candidata medida, verificados por hash antes do commit seletivo. Os quatro
arquivos deste recorte são separados dos demais trabalhos preservados.

## PERF-03 — pareamento materializado de vínculos descartado — 04/12/2026

Foi avaliado substituir o pareamento local em Python por junções de relações
temporárias dos mesmos índices de cobertura, sem novo índice permanente. Não
houve alteração no leitor de produção, schema ou configuração da instalação.

No SQLite 3.43.1 do Windows, materializar os dois lados produziu `SCAN p` e
`SCAN t`, sem busca por índice no pareamento. O protótipo somente leitura foi
encerrado depois de identificado esse plano de custo quadrático; **não existe
medição completa nem prova de paridade dessa variante**. O ensaio seguinte
recebeu limite por consulta pelo progress handler, além da inspeção do plano.

Materializar apenas os clubes e manter o índice de jogadores como lado externo
obteve busca em índice automático transitório, mas ficou pior que o leitor
atual. Foram dois ciclos em ordem alternada, nos **119 cortes até a sequência
119**, correspondente ao snapshot 120. Os mapas completos de jogador/clube
coincidiram por hash em todos os cortes; os 942 candidatos anteriores às guardas
de identidade/empréstimo também coincidiram. Não são os 813 eventos finais.

| Mediana de dois ciclos | Leitor atual (s) | Uma relação materializada (s) |
| --- | ---: | ---: |
| Tempo das leituras | 3,609 | 4,487 |
| CPU das leituras | 3,203 | 4,078 |

Isso representa **24,3% mais tempo e 27,3% mais CPU** nesta amostra. O tempo de
hash/paridade foi separado do tempo acumulado das leituras. Não houve HTTP,
navegador, geração de modelos ou suíte concorrente nessa comparação. Dois
ciclos e atividade/cache da máquina sem controle não certificam outros motores
ou ambientes; são suficientes para **não adotar** esta alternativa agora.

A cópia de 22.270.554.112 B manteve tamanho/mtime, 24 marcadores e os hashes das
1.695 linhas da Comissão conferidos contra a última prova de preservação. Os
dois protótipos terminaram; o primeiro foi explicitamente encerrado. Artefatos
privados em `artifacts/perf03-index-pairing-2026-12-04/`: planos, código de ensaio,
registro do descarte, resultados filtrados e preservação. Não repetir essa
junção como otimização sem uma mudança demonstrada no plano/custo; PERF-03
mantém o restante do agregado aberto.

## PERF-03 — índice parcial das observações do clube · 04/12/2026

O calendário persistido tem **463.096 observações**, das quais **7.449** têm
`managed_team_involved=1`. A conferência de partidas concluídas e a seleção de
candidatos ainda buscavam os registros largos pela chave de snapshot, lendo
centenas de milhares de observações para retornar 58 partidas. O plano anterior
usava a chave `(snapshot_id, fixture_id)` e precisava acessar a tabela para
conferir as flags.

`idx_fixture_obs_managed`, adicionado ao `SCHEMA_SQL`, indexa
`snapshot_id, managed_team_involved, is_completed, fixture_id` somente quando
`managed_team_involved=1`. A flag redundante na chave permite leitura de
cobertura nos motores medidos. **Conclusão fica na chave, não no predicado do
índice**: observações pendentes/nulas também são necessárias aos candidatos e
ao resultado posterior do Hub. Não se troca a elegibilidade histórica por
estado mais recente, clubes dos fixtures ou presença de MatchStats.

A inicialização normal cria o índice de forma idempotente; o SQLite o mantém
nas importações seguintes. A mudança não requer consulta com `INDEXED BY`,
nova versão do modelo ou regeneração de estados. Bancos antigos em modo
somente leitura continuam consultáveis sem esse índice. As regressões cobrem
inicialização aditiva, fatos e trabalho alheio preservados e assinaturas das
entradas idênticas antes/depois.

### Calibração com subconjunto completo do calendário

O acervo de **22.270.554.112 B** foi mantido somente leitura. Foram copiados
apenas carreira/snapshots/fixtures e **todas** as observações para um banco de
**394.571.776 B**: 1 carreira, 126 snapshots, 4.511 fixtures e 463.096
observações. Todas as colunas e rowids das observações coincidiram por hash com
a origem, com referências válidas. Esse arquivo é um subconjunto de calibração,
não um backup completo da instalação.

A primeira criação medida custou **0,639 s** e acrescentou **118.784 B de
páginas lógicas usadas (116 KiB)**. São medidas desse subconjunto, não tempos de
inicialização já comprovados no banco ativo. O plano passou a
`COVERING INDEX idx_fixture_obs_managed` com snapshot/flags na busca.

Para medir o fluxo completo sem copiar novamente o acervo inteiro, a conexão
de ensaio anexou esse calendário como somente leitura e expôs duas vistas TEMP:
`fixture_observations` e `current_fixture_observations`. A segunda usa a mesma
definição da origem; Hub, snapshots e as demais tabelas continuam vindo do
acervo original. `query_only=ON` protege a execução das rotas. O índice foi
alternado exclusivamente no subconjunto, entre chamadas encerradas.

Antes da alternância, **15 respostas HTTP da fonte original**, sem vistas TEMP,
fixaram o resultado esperado. Depois, **38 respostas HTTP 200 com o calendário
anexado** coincidiram integralmente com essas referências em 15 cenários:
Análise agregada, Transferências, todas as temporadas, cortes 7/127, Visão geral,
Desempenho, Relatório da temporada, Elenco, Temporadas, Recordes, Empréstimos e
Partidas nos cortes 7/120/127. São **53 respostas conferidas**. O agregado
conserva 1.929.832 bytes HTTP e o SHA canônico
`f72e362a8e7fb2c82524bf01df6c06b3601435d487524e2858fbaaf7675ae7f2`.

Também coincidiram **20 chamadas diretas** de denominador/relatório detalhado
nos cortes 7/120/127. Na alternância de três ciclos do corte 120/seq.119:

| Mediana no ensaio com calendário anexado | Sem índice (s) | Com índice (s) | Redução observada |
| --- | ---: | ---: | ---: |
| Denominador de partidas | 0,771 | 0,00184 | 99,8% |
| Relatório detalhado, leitura direta | 1,492 | 0,410 | 72,5% |
| HTTP Desempenho | 1,384 | 0,984 | 28,9% |
| HTTP Análise, agregado | 9,477 | 8,559 | 9,7% |

A CPU mediana passou de 0,766 para 0,281 s no relatório detalhado, de 1,281 para
0,938 s em Desempenho e de 8,203 para 7,047 s no agregado (**14,1%**). A
granularidade de CPU do Windows não resolve o denominador indexado tão curto;
zero na coleta desse caso não significa custo computacional zero.

Dois ciclos de inserção SQL de todas as 463.096 linhas em tabela de prova com
chaves/referências e os mesmos índices básicos terminaram com e sem o índice,
com rollback dos dados de prova. Tempos sem índice: 5,873/2,113 s; com índice:
2,537/2,026 s. O primeiro acesso teve efeito forte de cache. Essa rodada não
isola ganho/penalidade de escrita e **não mede a importação completa de CSVs**;
não apresentar a aparente melhora como aceleração do importador.

Não havia profiler ou suíte concorrente nas medições. Ainda assim, cache e
atividade da máquina não foram controlados. As vistas/anexo fazem parte do
ensaio: seus tempos absolutos não substituem uma nova linha de base nativa nem
são comparáveis diretamente aos 5,942 s de outra rodada. O ganho do denominador
não é o ganho da página inteira. A meta de quatro segundos continua aberta.

O banco ativo não recebeu DDL nem foi reiniciado neste recorte. A cópia original
conservou tamanho/mtime, 24 marcadores, mapas de mídia, configuração e o hash
integral dos **1.695 relatórios**; o subconjunto conservou todos os fatos/rowids.
O servidor temporário foi encerrado e a thread confirmada como terminada. O
índice de prova foi removido do subconjunto ao final; o código da inicialização
permanece como entrega para a próxima abertura normal da aplicação.

Três regressões novas verificam leitura de cobertura com corte/carreira,
elegibilidade de qualquer observação histórica, observação pendente com placar
do Hub e inicialização de banco anterior sem mudança dos inputs. Nove testes
direcionados passaram; a candidata completa passou **678 testes Windows** e
**672 Linux com seis skips**, catálogo/matriz consistentes. Não há mudança de
campo, denominador, fórmula ou frontend.

Artefatos privados em `artifacts/perf03-calendar-index-2026-12-04/`: preparo do
subconjunto, hashes/planos, comparação da inserção, baseline nativo, comparação
HTTP/direta, candidata e logs/preservação. A investigação de visibilidade ficou
em `artifacts/perf03-visibility-2026-12-04/`: conjuntos idênticos em quatro cortes,
mas sem vantagem incremental consistente da projeção SQL sobre apenas evitar
parsing redundante. Nenhuma dessas variantes de visibilidade foi adotada.


### PERF-03 · Construção direta do mapa de vínculos descartada · 04/12/2026

Foi comparada a construção atual (`dict.fromkeys` por clube e `update`) com
uma única compreensão de dicionário por snapshot. As duas variantes usaram
exatamente as mesmas consultas de IDs agrupados, o pareamento por rowid e os
valores nativos de clube. A alternativa existiu somente em memória no ensaio;
`atlas/server_query_analysis.py` não foi alterado.

Dez chamadas diretas alternadas, cortes 7/120/127, retornaram JSON completo
idêntico: 159/813/819 eventos. O corte 120 usa sequência 119. A primeira leitura
da referência consumiu 6,244 s e a alternativa seguinte 2,675 s; comparar esses
dois números confundiria ordem/cache com ganho. Nos dois ciclos posteriores,
a mediana foi **2,249 → 2,294 s**, com CPU **2,258 → 2,289 s**. Assim, reduzir
dicionários temporários não demonstrou redução de custo neste leitor.

Decisão: manter a implementação atual. Não há alegação de ganho HTTP nem de
fechamento do agregado; nenhuma chamada HTTP foi executada neste ensaio.
Reavaliar apenas com evidência nova de custo/alocação relevante, preservando
os mapas, a ordem, clubes nulos/zero e IDs inteiros grandes. Os testes existentes
dos vínculos permanecem o ponto de partida para qualquer implementação futura.

Fonte aberta em `mode=ro` e `query_only`, sem inicialização ou migração.
Tamanho/mtime, 1.695 relatórios, 24 marcadores, mídia e preferências iguais
antes/depois. Evidência local em
`artifacts/perf03-transfer-allocations-2026-12-04/direct-experiment.json` e
`direct-experiment.log`; não há novo clone de banco, índice, cache ou dependência.


### PERF-03 · Índice de vínculos por jogador e clube · 04/12/2026

O mapa global de vínculos precisava cruzar dois índices e agrupar rowids para
evitar as linhas grandes de `player_states`. O índice aditivo
`idx_player_states_assignment(snapshot_id, ea_player_id, team_ea_id)` permite
uma única leitura coberta. O cursor local de tuplas monta `dict(cursor)` com os
valores nativos de jogador/clube, sem converter clubes por JSON, concatenar
chaves ou depender de duas ordens de cursor.

`_snapshot_transfer_events` confere uma vez por chamada global se o índice
nomeado tem as três colunas esperadas e não é parcial. Banco legado sem índice,
colunas diferentes ou índice parcial mantém o leitor de IDs agrupados por
rowid, sem DDL na leitura, hint obrigatório ou cache. Caminhos por clube/jogador
mantêm suas consultas anteriores. A conexão conserva seu `row_factory`, e o
cursor próprio é encerrado em ambos os caminhos.

A geração de candidatos preserva a regra de comparar cortes consecutivos,
sem atravessar um corte vazio, e continua excluindo identidade reutilizada e
empréstimos nas mesmas consultas de detalhes. A ordem final de movimentos
continua definida pelo SQL, não pela ordem do mapa. Não há campo removido,
agregação reduzida ou alteração de fórmulas esportivas.

Método e limites do ensaio:

- Origem lacrada de 22.270.554.112 B aberta em `mode=ro`/`query_only`; nenhuma
  inicialização, migração ou escrita no banco original/ativo.
- Subconjunto de vínculos com **2.691.279 linhas dos 126 cortes**, somente
  snapshot/jogador/clube e rowid original. Três índices anteriores reproduzidos;
  sem JSON bruto e sem novo clone completo. Todos os mapas são iguais aos da
  origem. Hash das tuplas e rowids conferido antes/depois da integração.
- O índice novo ocupou **46.985.216 B (44,8 MiB)** em páginas utilizadas,
  cerca de 0,21% do tamanho da origem, e levou **1,431 s** para ser criado no
  subconjunto. Esse tempo não mede o custo de construir sobre a tabela grande
  com JSONs; a primeira inicialização real continua sem tempo homologado.
- Comparação alternada de três ciclos dos 119 cortes até o snapshot 120
  (sequência 119): mapas e 942 candidatos iguais. Leitor atual na origem:
  **2,180 s**; atual no espelho: **2,183 s**; leitura coberta no espelho:
  **1,445 s**. CPU: **2,172 / 2,188 / 1,453 s**. Sem prometer equivalência
  de abertura fria, hardware, outra carreira ou layout físico.
- Na integração HTTP, somente as duas consultas de metadados do índice e a
  consulta escalar nova são roteadas ao subconjunto de vínculos. Os detalhes
  permanecem na origem. O índice de calendário anterior fica ligado nos dois
  lados, via anexo somente leitura e vistas TEMP já usadas na rodada anterior.
  Esse adaptador não integra produção e não representa migração do banco ativo.

Custo de escrita medido separadamente: quatro inserções em tabela escalar de
prova, duas com/duas sem o índice, todas revertidas e tabela de prova encerrada.
As 2.691.279 linhas levaram **4,228 / 3,922 s** sem índice e **4,991 / 5,229 s**
com índice (CPU **4,203 / 3,922** e **4,969 / 5,156 s**). O estágio adicional
é real; não é o tempo de uma importação completa do Atlas nem prova de que
importar ficou mais rápido. Nenhuma linha de fatos foi importada no acervo.

As regressões incluem caminho novo e fallback no mesmo esquema completo,
refresh após importação, corte histórico, grandes IDs/rowids inteiros, zero/nulo,
conexão preservada e inicialização aditiva/idempotente com canário de outro
trabalho e fingerprints derivados iguais. Índice com nome igual mas colunas
incompletas ou predicado parcial não habilita a leitura nova.

Artefatos locais: `artifacts/perf03-covering-transfers-2026-12-04/`, com
`preparation.json`, `prototype.json`, `insert-probe.json`, `comparison.json`,
logs e recibos de preservação. Bancos/relatórios privados do ensaio não integram
o commit. PERF-03 mantém a meta do agregado e a abrangência das jornadas abertas;
a criação no banco ativo depende da próxima inicialização normal, sem reinício
ou DDL executado neste trabalho.


Integração HTTP completa nesta rodada (medianas de três ciclos alternados,
sem suíte/profiler concorrente):

| Recorte | Anterior · parede | Coberto · parede | Anterior · CPU | Coberto · CPU |
| --- | ---: | ---: | ---: | ---: |
| Leitor de eventos · corte 120 | 2,376 s | 1,477 s | 2,375 s | 1,484 s |
| HTTP Transferências | 2,799 s | 1,867 s | 2,797 s | 1,875 s |
| HTTP Análise agregada | 4,485 s | 3,273 s | 4,500 s | 3,312 s |

Dez chamadas diretas e **32 respostas HTTP integrais iguais em 12 cenários**:
cortes 7/120/127, todas as temporadas, seis visões de Análise, Transferências e
Empréstimos. 159/813/819 eventos nos três cortes; o agregado mantém todos os
campos. A candidata sem índice também foi comparada diretamente com o leitor
anterior na origem completa, sem migração, com todos os eventos iguais.

Origem/1.695 relatórios/24 marcadores/mídia/preferências preservados por hashes;
as tuplas/rowids do subconjunto continuam com o hash de preparação e o servidor
temporário foi encerrado. O índice de calendário temporário voltou ao estado
anterior. O resultado de **3,273 s** é do adaptador de leitura sobre subconjuntos,
com consultas aquecidas; não é homologação da abertura nativa nem prova de que
a meta das oito jornadas esteja satisfeita. PERF-03 permanece aberto para essa
referência e para os demais percursos.


Validação da árvore candidata: **687 testes backend Windows aprovados; Linux:
681 aprovados e seis skips**. Oito testes direcionados do leitor passaram;
duas regressões novas cobrem inicialização aditiva/idempotente com fatos e
fingerprints preservados e fallback para índice inadequado/parcial. As
regressões anteriores agora conferem também a leitura coberta, o fallback,
IDs grandes e refresh do índice após nova importação. Matriz de indicadores
consistente com o catálogo. O frontend não foi alterado neste recorte.


## PERF-04 — desempate estável e contrato de entradas v2 — 04/12/2026

A conferência das fontes encontrou uma dependência implícita de execução: os
modelos classificavam o elenco por overall e nome, deixando empates exatos na
ordem recebida do SQLite. A assinatura ordenava as fontes por chave primária,
portanto não distinguia duas execuções com dados iguais e rankings diferentes.
A reprodução anterior à correção, com `reverse_unordered_selects`, gerou a
mesma assinatura de entradas e duas assinaturas de saídas diferentes; os dois
jogadores trocaram `squadRank`. Isso é uma falha de reprodutibilidade, sem
necessidade de atribuí-la à fórmula ou a um dado novo do jogo.

A inspeção somente leitura do acervo encontrou um grupo empatado no corte 7,
com posições 9/10, e nenhum nos cortes 120/127. O grupo real não atravessa as
faixas 11/16/22 de uso esperado; não se afirma que tenha alterado minutagem ou
OVR esportivo. A regressão controlada com dois clubes/24 jogadores inclui
empates que atravessam faixas e exercita os produtores completos do mundo e
da dinâmica, mantendo entradas/saídas iguais nas duas direções de leitura.

### Decisão e contrato

[team_strength.py](../atlas/team_strength.py) fornece `squad_rank_key` aos dois
produtores: overall decrescente, nome na ordem já usada e **EA ID inteiro como
último desempate**. Só o empate exato muda de regra; não se alteram prioridades
de rating/nome, fórmulas, limites, modelos v13/v6 ou sementes existentes. A
política recebe `overall-name-ea-id-v1` e entra como componente
`squad-rank-policy` nas duas assinaturas.

O contrato de entradas passa a **`atlas-derived-inputs-v2`**. Modelos e sementes
continuam representando as fórmulas/trajetórias existentes; o contrato de
entradas identifica a nova garantia de desempate. Comprovante v1 continua
armazenado e é identificado como **incompatible** pelo auditor, sem certificar
retroativamente a execução antiga. Isso não significa que seus valores estejam
errados. Cache pronto v13/v6 continua compatível para leitura; não há invalidação,
retrocarimbo ou regeneração automática na navegação.

Novos planos de recuperação incluem `inputVersion` e `squadRankPolicy` no JSON,
Markdown e SHA de revisão, mesmo quando faltam comprovantes. Assim, o hash de
um plano anterior não autoriza a geração com a regra nova. A recuperação segue
explícita, offline, com backup/revisão de escopo e o gate de capacidade existente.
Não se altera a versão do envelope de arquivo apenas por acrescentar esses
campos ao plano.

### Reversão de arquivos anteriores

Rejeitar comprovantes v1 para certificação não pode inutilizar arquivos de undo.
`_recovery_input_fingerprints` reproduz **somente para a guarda da reversão** a
assinatura v1: remove o componente novo e recompõe o vínculo world→dynamics
com o hash anterior. Planos antigos, sem `inputVersion`, usam esse contrato;
planos novos usam v2. Versão desconhecida é recusada. Essa leitura não gera
comprovantes v1 nem altera a política do verificador normal.

A projeção histórica foi comparada com hashes capturados pelo código c1e3381,
em fixture independente. Além das regressões, o código c1e3381 produziu um
arquivo de reversão real em seed controlado; a candidata final leu esse arquivo,
recusou a restauração diante de um alias posterior e, após retirar somente essa
alteração do seed, restaurou **todas as linhas anteriores**. A sequência global
SQLite conserva o contrato monotônico já existente. Não foi necessário editar
arquivo, manifesto ou comprovante para fazê-lo passar.

### Validação com o prefixo real

Reutilizou-se o prefixo anterior de 678.625.280 B como origem somente leitura;
uma cópia isolada, via backup SQLite, foi a bancada. Não houve outro clone
completo do acervo de 22 GB.

- Os oito comprovantes v1 foram classificados como incompatíveis, sem writes.
- O executor de recuperação existente foi aplicado aos cortes 1–4 nessa bancada,
  com plano explícito, capacidade, arquivo de reversão e guardas. Não se criou
  outro executor ou lote sobre os 126 cortes do acervo completo.
- **Oito comprovantes v2 verificados**. Todas as saídas normalizadas de mundo e
  dinâmica nos quatro cortes são iguais às anteriores, incluindo os 85.376
  estados dinâmicos. Os comprovantes e suas referências são novos, não cópias
  retroativas das evidências antigas.
- A candidata final reconferiu os oito nós; seu plano inclui contrato/política
  e resulta em `no_recovery_needed`. A aplicação desse no-op não chama os
  geradores nem cria arquivo.
- Integridade/FK e tamanho/mtime da origem do prefixo preservados. Banco ativo,
  cópia lacrada completa, preferências globais e cache de Comissão não foram
  usados como bancada nem regenerados.

Evidências locais: `artifacts/perf04-input-order-2026-12-04/` conserva a reprodução,
a inspeção dos empates e a geração do prefixo; `artifacts/perf04-rank-policy-2026-12-04/`
contém a candidata final e a conferência de compatibilidade. A geração do prefixo
ocorreu na candidata inicial; os produtores e o contrato de entradas são iguais
na final, que acrescenta metadados ao plano e preservação da guarda v1. O arquivo
desse ensaio inicial permanece ligado à sua candidata de origem; o suporte ao
protocolo publicado v1 foi conferido separadamente com o arquivo de c1e3381.

Esse recorte não encerra toda a auditoria de ordem/entradas/fallbacks, calibração
dos modelos ou recuperação/restauração em escala de OPS-02. O custo de uma
conferência completa continua fora da navegação normal. A próxima bancada para
comprovantes atuais é o prefixo v2 isolado, preservando a origem v1 histórica.


Na candidata final, **692 testes Windows aprovados; Linux: 686 aprovados e seis
skips**, incluindo consumidores de geração, auditoria, arquivo, plano, aplicação
e undo. Cinco regressões novas cobrem prioridade/tie inteiro, os dois produtores
sob leituras invertidas, comprovante v1 sem migração automática, hash histórico
independente e rejeição de plano velho/reversão com guarda v1. Matriz de
indicadores consistente. Os vetores congelados de sementes da simulação
continuam aprovados; não há teste de frontend ou homologação visual alegado
por este recorte de backend.

## PERF-03 — observações de partidas estreitas e reaproveitadas · 04/12/2026

O perfil nativo do agregado no corte 120, com os índices existentes na cópia
consistente, atribuiu 0,823 s a duas chamadas de `_analysis_fixture_rows` na
execução instrumentada. A janela já estava limitada aos candidatos do clube,
mas ainda carregava todas as colunas, incluindo `raw_json`, para ordenar as
observações históricas. A comparação de temporadas repetia a leitura do recorte
que o agregado acabara de obter. Tempos de profiler servem à localização do
custo; não são uma mediana HTTP nem medição de abertura fria.

A consulta agora ordena somente o `rowid` da observação e seu número na janela.
Depois de escolher a observação mais recente, recupera a linha completa por
chave inteira. Conclusão e vínculo do clube continuam aplicados **após** o
ranking: uma correção posterior para pendente/fora do clube não ressuscita o
resultado antigo. A projeção mantém todos os campos anteriores, incluindo os
nomes de colunas duplicadas da CTE; o identificador interno não é exposto.

O plano observado usa o índice composto existente de observações como cobertura
do ranking e busca as linhas escolhidas pela chave inteira. Candidatos, período,
clubes, fontes e regras de métricas permanecem iguais. Não há índice, migração,
cache persistente ou redução da resposta. O protótipo conferiu `EXPLAIN QUERY
PLAN` antes da execução e usou limite de progresso para interromper uma consulta
que ultrapassasse o orçamento do ensaio.

A comparação de temporadas aceita opcionalmente as observações já obtidas no
mesmo pedido, identificadas por **carreira, temporada e sequência do corte**.
Escopo vazio é um resultado válido e não dispara outra leitura. Chave diferente
usa a consulta existente. O agregado só oferece essa reutilização para uma única
temporada: uma união de temporadas escolhe a última observação de cada fixture
entre elas e não substitui a amostra independente de cada temporada. A tela
específica de comparação conserva suas consultas independentes.

Quatro regressões novas em `tests/test_analysis_fixture_scope.py` cobrem:
agregado com uma leitura e contagens iguais na comparação; correção da mesma
fixture na mudança de temporada (união com cinco jogos versus amostras 5/1);
escopo vazio e isolamento de carreira/corte; leitura completa da observação
vencedora com `rowid > 2^62`, incluindo JSON e metadados originais. O teste de
reutilização falhou antes da implementação com duas consultas em vez de uma.

O experimento usa a origem nativa somente leitura de 22.270.554.112 B, sem os
adaptadores de calendário/vínculos das rodadas anteriores. O protótipo isolou a
consulta e preservou integralmente as linhas nos cortes 7/120/127 e escopo vazio.
O efeito total foi conferido em servidor HTTP temporário, alternando a versão
anterior (`68c9d15`) e a candidata no mesmo processo. Ciclo inicial separado das
medianas; cache de sistema sem controle. Não se usa primeira leitura como prova
de ganho aquecido, nem se compara diretamente ao adaptador de 3,273 s anterior.

| Recorte aquecido | Antes: parede / CPU | Depois: parede / CPU |
| --- | --- | --- |
| Leitor de fixtures, corte 120 | 0,3775 / 0,3750 s | 0,3346 / 0,3281 s |
| HTTP agregado, corte 120 | 4,9704 / 4,9688 s | 4,4665 / 4,4844 s |

No agregado, parede caiu **10,1%** e CPU **9,7%** nesta amostra. São três ciclos
medianos após o primeiro ciclo, com ordem alternada; não se atribui o tempo da
página inteira apenas ao ganho do leitor. Foram conferidas **12 chamadas diretas**
nos cortes 7/120/127 (2/58/69 jogos) e **30 respostas HTTP completas iguais em 12
cenários**: agregado, todas as temporadas, cortes inicial/final, overview,
performance, season-report, squad, seasons, records, Transferências e Empréstimos.
O JSON integral do agregado conserva **1.929.832 bytes**, sem retirar movimentos,
relatórios, referências ou somas para atingir a medição.

Tamanho/mtime da origem, preferências e hashes integrais dos **1.695 relatórios**,
24 marcadores de mundo e mapas de mídia foram preservados. Servidor temporário
encerrado. Não houve DDL no banco ativo, migração, regeneração, criação de cópia
integral do acervo nem medição concorrente com as suítes de testes. Artefatos
privados em `artifacts/perf03-residual-profile-2026-12-04/`: perfil nativo,
protótipo, planos SQL, comparação, respostas integrais e candidata isolada.

PERF-03 permanece aberto: a mediana nativa desse cenário ainda excede a meta
local de 4 s, o banco da medição não recebeu os índices novos e falta validar
inicialização/escrita e demais jornadas com sua configuração efetiva. A bancada
com adaptadores já documentada é outro cenário. Frontend e contratos de saída
permanecem iguais; não foi retomada a interação nativa após o Esc.

Na candidata final passaram **718 testes Windows** e **718 Linux com seis
skips**, incluindo as quatro regressões novas e os consumidores de Análise,
relatórios, comparação, identidade e recuperação. Catálogo/matriz consistentes.
As suítes foram iniciadas depois de encerrar o servidor da medição. Não houve
mudança de frontend ou teste visual novo alegado para esse recorte.

## PERF-04 — nome de liga determinístico e entradas v3 · 04/12/2026

Uma nova reprodução de `reverse_unordered_selects` encontrou a mesma assinatura
de entradas do mundo com duas saídas diferentes. Sem uma linha de liga, o
gerador usava o nome da primeira equipe retornada pelo SQLite. Equipes da mesma
liga com rótulos diferentes, ou uma primeira equipe sem rótulo, podiam mudar o
nome da liga e das estatísticas simuladas pela ordem de leitura. O cenário
controlado usa os mesmos dois clubes e 24 jogadores da regressão de ranks;
nenhum dado real foi alterado para reproduzir o caso.

A política `captured-name-consensus-v1` conserva a prioridade de `league_states`.
No fallback, usa um nome capturado pelos clubes quando há um único valor não
vazio distinto; ausências não anulam esse consenso. Se todos faltam ou há
conflito, usa o rótulo genérico existente `Liga <ID>`. Nenhum clube é escolhido
como autoridade do nome. O fallback considera somente os clubes que já passaram
pelo filtro de visibilidade da geração e não consulta nova referência externa.
O nome também participa da seleção de competição; essa política pode mudar o
fallback por nome em cadastros ambíguos. Identificação explícita e campos
capturados continuam com sua prioridade, e a nova decisão é assinada antes de
registrar a saída gerada.

Essa decisão faz parte das entradas assinadas. O contrato passa de
`atlas-derived-inputs-v2` para **`atlas-derived-inputs-v3`**, com o componente
`league-name-policy` do mundo; a dinâmica herda sua assinatura em `world-inputs`.
Modelos, fórmulas, sementes e política de rank permanecem v6/v13 e
`overall-name-ea-id-v1`. Planos novos incluem `leagueNamePolicy` no conteúdo
revisável, SHA e Markdown. Não houve mudança de schema, recarimbo, invalidação
global ou geração automática de todo o acervo.

Comprovantes v1/v2 continuam armazenados e ficam incompatíveis na verificação
atual, mesmo se as saídas parecerem iguais. Cache pronto mantém o comportamento
de leitura existente, sem hashing/migração ao navegar. Recuperação explícita
reavalia o plano atual antes do writer; o SHA antigo não autoriza nova recuperação.
A rotina privada de reversão reproduz os componentes históricos v1/v2, removendo
somente as políticas que ainda não existiam e recalculando a dependência do
mundo. Contrato desconhecido é recusado. Isso preserva a guarda dos arquivos
antigos sem certificar suas gerações como v3.

Validação na candidata isolada:

- **722 testes Windows**, **722 Linux com seis skips** e catálogo/matriz
  consistentes. Quatro novas regressões cobrem consenso/ambiguidade/ausência,
  geradores completos com leitura invertida (incluindo nome explícito e cadastro
  vazio), política assinada/herdada e plano/arquivo v2. O teste de incompatibilidade
  agora cobre v1 e v2 sem migração automática. A versão original da reprodução
  produziu hashes de saída diferentes para a mesma entrada; após a correção,
  mundo e dinâmica inteiros coincidem nas duas ordens.
- Hashes v1 e v2 congelados antes da alteração continuam iguais no adaptador de
  undo, sem serem produzidos pelo próprio adaptador como resultado esperado.
  Arquivos reais do protocolo, produzidos pelo código **c1e3381/v1** e
  **95dfda4/v2** em fixtures controladas, foram restaurados pelo leitor v3 com
  igualdade de todas as linhas, integridade e FKs. Alteração posterior de alias
  foi recusada nos dois arquivos antes de restaurar.
- Auditoria somente leitura dos cortes reais 7/120/127 encontrou **138 grupos
  capturados de liga**, sem grupo com dois ou mais clubes que precisasse desse
  fallback. O inventário é anterior ao filtro de elegibilidade do gerador;
  não se apresenta o defeito sintético como divergência encontrada no save real.
  Tamanho/mtime da origem de 22.270.554.112 B e hash dos 1.695 relatórios
  permaneceram iguais.
- Uma cópia apenas do prefixo isolado 1–4, preservando sua origem v2, foi
  recuperada com os geradores/guardas existentes: **oito comprovantes v3/nós
  verificados** e todas as saídas normalizadas do mundo/dinâmica iguais às
  anteriores, incluindo 85.376 dinâmicas. Os dados desse prefixo não exercitavam
  o fallback conflitante. Integridade/FKs aprovadas; o arquivo de undo foi
  produzido sem alterar o prefixo v2 original. Plano pronto passou como no-op
  sem chamar geração nem criar outro arquivo. A cópia não é um clone do acervo
  de 22 GB nem autorização para regenerá-lo.

As políticas e o contrato v3 passam a ser a referência dos novos ensaios. O
prefixo v2 histórico permanece preservado. Isso não encerra a auditoria de
outras dependências/ordens/fallbacks, custo de hashing, população/fases reais ou
recuperação em escala. IA-03, OPS-02 e a homologação visual mantêm seus gates.
Evidências privadas em `artifacts/perf04-league-name-order-2026-12-04/`: reprodução
anterior, hashes v2 congelados, planos/arquivos v1/v2 e verificações, inventário
de nomes, testes e candidata isolada. Nenhum provedor, jogo ou navegador foi
acionado por esse recorte.


## PERF-04 — clube representado e competição inequívoca · 04/12/2026

No mundo com cobertura parcial, a mesma entrada v3 produzia saídas diferentes ao
inverter a leitura SQLite: um jogador transferido tinha nove gols no clube 100
e um no clube 200, mas os nove gols podiam consumir o orçamento do clube atual.
O gerador selecionava a primeira linha por jogador/competição, sem conferir o
clube representado. A reprodução usa quatro clubes e os geradores completos;
ela não é uma transferência incorreta comprovada no save real.

A seleção agora exige o clube representado e prioriza o ID exato da competição.
Sem ID resolvido, o nome só pode identificar uma linha inequívoca. Fatos do
antigo clube continuam consumindo o orçamento daquele clube, mesmo após a saída
do atleta do elenco. Identidades inválidas não autorizam empréstimo de valores.
O catálogo não desempata arbitrariamente competições igualmente elegíveis.
Aliases exigem palavras inteiras e fases compatíveis; participantes disjuntos
não identificam a liga doméstica. Isso também evita confundir A-League com
Europa League ou usar playoffs como a fase regular após normalização do nome.

Quando a competição continua ambígua, somente a camada individual é suspensa:
`playerStatisticsStatus=unavailable_competition_ambiguity`, aviso no `notice` e
listas de líderes vazias. A tabela da liga e os fatos brutos são preservados.
O leitor limita observações aos clubes da tabela e usa o ID resolvido antes de
qualquer alias. Naquela entrega, o leitor da artilharia ainda conservava a
primeira parcela por atleta; a fixture confirmou mudança de presença no top 5
pela ordem de leitura. A [agregação compartilhada de líderes em 07/12](plano-evolucao-2026-11-10/p11-comissao-semestre.md#fut-04--líderes-por-jogador-e-clubes-representados--07122026)
resolve esse recorte no leitor, sem nova geração nem alteração das entradas v4.

O contrato atual é **`atlas-derived-inputs-v4`**, com o componente
`observed-league-policy=represented-team-unambiguous-competition-v1` no mundo,
herdado por `world-inputs` na dinâmica. Plano, SHA e Markdown incluem
`observedLeaguePolicy`. Fórmulas, modelos v6/v13, sementes e schema permanecem.
Comprovantes v1/v2/v3 continuam armazenados e incompatíveis na verificação atual;
leitura de cache pronto não reprocessa, migra ou recarimba dados. A correção de
saídas antigas exige recuperação explícita revisada pelo plano atual. O undo
privado recompõe cada contrato histórico, sem certificar gerações antigas como
v4 ou aceitar um SHA antigo como autorização para novo processamento.

Validação e evidência:

- Geradores completos com leitura normal/invertida mantêm todas as entradas e
  saídas iguais; os orçamentos observados ficam 9/1/0/0 nos quatro clubes.
  Ambiguidade preserva quatro linhas da tabela e suspende os jogadores/líderes;
  ruído de outra competição homônima ou clube externo não muda a leitura.
- Hashes históricos v1/v2/v3 congelados continuam iguais no adaptador de undo.
  Arquivo realmente produzido por **0b21e89/v3** restaurou todas as linhas,
  integridade e FKs, recusando antes uma mudança posterior de alias.
- Auditoria somente leitura dos cortes reais 7/120/127: 125/11.119/12.115 fatos
  de temporada; 771 linhas do corte 127 pertencem a clube anterior ou ausente
  do cadastro atual, o que não constitui erro por si só. Não foi encontrado
  empréstimo de clube nas ligas parciais examinadas. O nome A-League produzia
  candidatos indevidos Europa League/Mata-mata Lg One nos três cortes; a seleção
  nova os rejeita. Inventário anterior ao filtro de visibilidade, sem geração.
  Fonte de 22.270.554.112 B com tamanho/mtime e hash dos 1.695 relatórios iguais.

- Candidata isolada: **734 testes Windows**, **734 Linux com seis skips**,
  catálogo/matriz consistentes. Doze regressões novas cobrem clube, competição,
  ambiguidade, fronteiras do nome/fase, participantes, leitor e contrato/undo v3.
- O prefixo real 1–4 existente foi recuperado em seu próprio arquivo isolado,
  arquivando antes o estado v3: **oito nós v4 verificados**, integridade/FKs e
  entradas capturadas preservadas. Das 151.082 linhas normalizadas dos modelos,
  somente **7.760** mudaram, exclusivamente em `competition_object_id`: vínculos
  sem comprovação foram retirados em Bundesliga 2, Ö. Bundesliga, A-League e
  LALIGA HYPERMOTION. Todas as 2.412 linhas da tabela, os valores numéricos das
  63.290 estatísticas e as 85.376 dinâmicas ficaram iguais. Os prefixos v1/v2
  históricos foram preservados; v3 está no arquivo de undo novo. Não se trata
  de aplicar DDL/recuperação ao acervo ativo ou criar outro clone completo.
  Plano pronto passou como no-op com SHA revisado, sem chamar o gerador nem
  criar outro arquivo. O no-op exige os argumentos de aplicação e o SHA do plano
  revisado, como a recuperação explícita.

Evidências privadas em `artifacts/perf04-represented-team-2026-12-04/`: reprodução
v3 fixada na candidata anterior, auditoria antes/depois, arquivo v3 e conferência,
regressões/candidata e lacuna da artilharia. PERF-04 mantém custo de conferência,
outras dependências/fallbacks e recuperação em escala; UX conserva a validação
visual após o Esc. Nenhum provedor, jogo ou navegador foi acionado.


## PERF-03 — reavaliação nativa das alternativas de vínculos · 07/12/2026

Reconferência sobre `8949bc1`, na origem isolada existente, somente leitura e
sem novos índices/adaptadores. O agregado legado de Análise ainda concentra
custo no histórico global de transferências. Perfil aquecido com instrumentação:
5,475 s, 3,342 s em `_snapshot_transfer_events`, 2,212 s em `team_assignments`,
100.560 decodificações JSON no pedido inteiro. O primeiro acesso observado foi
12,701 s; não é abertura fria controlada nem tempo de geração de derivados.

Foram ensaiadas três alternativas ao caminho legado sem índice de vínculos:

| Alternativa | Evidência | Decisão |
| --- | --- | --- |
| Duas projeções planas de rowid/valor em JSON | Planos usam os dois índices de cobertura existentes. Leitor no corte 120: mediana 2,360 → 2,264 s e CPU 2,313 → 2,234 s em três pares aquecidos. | Não incorporada: ganho pequeno no subleitor e mais valores repetidos na transferência/decodificação; a alternativa agrupada recebeu a comparação completa. |
| Um envelope JSON contendo os grupos de clubes | Subleitor inicialmente 2,503 → 2,155 s; essa redução não se sustentou na rodada completa abaixo. O vínculo continua sendo feito por rowid, com valores nulos/zero preservados. | Não incorporada: contagem de decodificações menor não demonstrou redução consistente no custo da página. |
| Diferença entre conjuntos de pares jogador/clube | Leitor no corte 120: mediana 2,318 → 2,371 s e CPU 2,266 → 2,328 s; mesmas saídas nos cortes 7/120/127. | Não incorporada: criar/comparar os pares ficou mais caro que a seleção atual. |

A alternativa agrupada foi comparada ao HEAD com chamadas alternadas, sem
outras baterias simultâneas, excluindo o primeiro ciclo das medianas:

| Fluxo nativo, corte 120 | Referência | Alternativa |
| --- | --- | --- |
| Eventos globais, parede / CPU | 2,3722 / 2,2813 s | 2,3107 / 2,2813 s |
| HTTP agregado, parede / CPU | 4,5128 / 4,3906 s | 4,4365 / 4,3906 s |

Foram **12 chamadas diretas e 30 respostas HTTP**, em 12 cenários: agregado,
todas as temporadas, cortes 7/120/127, seis projeções e Transferências/Empréstimos.
JSON integral igual por cenário; agregado com 1.929.832 bytes. O leitor manteve
125/813/819 eventos derivados nos cortes 7/120/127; esses números não são o total
de movimentos após consolidar acordos/manutenção. A variação de 1,7% na parede,
com CPU mediana igual, **não sustenta alegar otimização entregue**. Nem os
protótipos nem o número do subleitor substituem a medição do fluxo inteiro.

Origem de 22.270.554.112 B, tamanho/mtime, configurações, 24 marcadores World,
mapas de mídia e hash das 1.695 entradas da Comissão permaneceram iguais.
Servidor HTTP temporário encerrado. Nenhuma geração, DDL, novo cache, provedor,
jogo, navegador ou reinício do Atlas ativo. O código e os testes de produção
permanecem iguais ao HEAD; esta entrega preserva somente o diagnóstico e a fila.

**PERF-03 permanece aberto**: a referência atual ainda supera 4 s. Não repetir
essas três variantes sem nova hipótese/evidência; antes de ampliar microajustes,
conferir o caminho efetivo de índices/inicialização no ambiente em uso e voltar
aos custos dominantes do perfil. O índice de vínculos existente já tem leitor
próprio e gate operacional; este ensaio não o instala no banco ativo nem mede
seu custo completo de criação/importação. Cache/recuperação seguem os contratos
v4 de PERF-04. Demais frentes independentes e os gates de UX/DAD-02 permanecem.
Evidências privadas em `artifacts/perf03-assignment-json-2026-12-07/`: perfil,
planos, funções experimentais, resultados dos três ensaios e comparação integral.

## PERF-03 — arrays pareados no índice de vínculos existente · 07/12/2026

O caminho com `idx_player_states_assignment` já existia e preservava valores
nativos, mas transferia uma linha SQLite/Python por jogador em cada snapshot.
Agora lê dois `json_group_array` no mesmo SELECT coberto: IDs de jogadores e
clubes têm a mesma ordem de entrada e formam o dicionário por `zip`. Não são
usadas chaves de objeto JSON, que converteriam IDs em texto. Inteiros de 64 bits,
zero e null mantêm seus valores; a fábrica de linhas da conexão permanece igual.
Se SQLite recusar BLOBs legados em JSON, o leitor conserva a consulta nativa
anterior como fallback. O controle sintético com clube BLOB confirma essa
compatibilidade, sem normalizar ou corrigir os fatos armazenados. Outras falhas
SQLite, incluindo interrupção, são propagadas sem repetir a leitura.

O caminho sem índice, com índice de definição diferente ou parcial continua
usando as duas leituras de cobertura pareadas por rowid. Não mudou a política
de instalação do índice, nem se adicionou índice, cache ou migração. Candidatos
a movimentos ainda passam pelas mesmas guardas de identidade e empréstimo;
importação posterior e snapshot vazio não reutilizam o mapa anterior.

### Medição e alcance

A bancada de vínculos de 04/12 foi reutilizada **somente leitura**:
2.691.279 linhas, 126 snapshots, mesmos IDs/clubes/rowids e índice existente.
Doze passagens alternadas pelos mapas completos, excluindo o primeiro ciclo,
deram mediana **1,520 → 1,008 s**, CPU **1,422 → 0,953 s**, com todos os mapas
iguais. Esse ensaio é do leitor, não o tempo da página.

A conferência completa usa a origem de 22.270.554.112 B em `mode=ro/query_only`,
roteando somente as consultas escalares e os PRAGMAs do índice de vínculos para
essa bancada. Calendário, identidades completas e demais consultas continuam
na origem. Não houve DDL nem instalação do índice na origem ou no banco ativo.
As duas variantes usam exatamente o mesmo adaptador; essa medição não equivale
à abertura nativa após inicialização/importação completa.

| Fluxo, corte 120 | Referência: parede / CPU | Arrays: parede / CPU |
| --- | --- | --- |
| Eventos globais | 2,318 / 2,063 s | 1,814 / 1,609 s |
| HTTP agregado | 4,848 / 4,516 s | 4,147 / 3,938 s |
| HTTP Transferências | 3,130 / 2,766 s | 2,559 / 2,281 s |

Chamadas alternadas sem baterias concorrentes; quatro ciclos nos fluxos
comparados, primeiro excluído das medianas. **12 chamadas diretas e 36 respostas
HTTP integrais iguais em 12 cenários**: agregado, todas as temporadas, cortes
7/120/127, seis projeções, Transferências e Empréstimos. Agregado com
1.929.832 bytes; eventos derivados 125/813/819 nos três cortes. A rota sem índice
da origem também foi comparada diretamente antes/depois nos mesmos três cortes,
sem migração ou mudança de resultado.

Origem, configuração, mapas de mídia, 24 marcadores World e hash das 1.695
entradas da Comissão preservados. Os fatos da bancada foram reconferidos pelo
hash do preparo original, além de tamanho/mtime; servidor temporário encerrado.
Não houve geração, provedor, jogo, navegador, reinício do Atlas ou novo clone.

Dez regressões focadas aprovadas: plano coberto sem varredura dos JSONs grandes,
fábrica de linhas, IDs/rowids de 64 bits, zero/null, corte, identidade, empréstimo,
importação posterior, snapshot vazio e fallback legado. As regressões de BLOB
e interrupção são novas; os casos anteriores de precisão e lacuna também
exercitam o novo caminho.
Os testes não certificam o estado de índices da instalação em uso.

Na candidata final passaram **754 testes Windows** e **754 Linux com oito
skips**, além dos dez testes focados; matriz de indicadores consistente. O
trajeto normal medido foi reconferido sem alteração após restringir a guarda
de erro ao BLOB. A guarda final tem regressão para propagação da interrupção,
sem nova tentativa nativa. Não houve homologação visual nesta etapa.

### Hipótese dos denominadores descartada

Antes desse incremento, 28 chamadas somente leitura compararam a contagem de
fixtures no Python com uma CTE que faz união e contagens por temporada no SQL.
Resultados iguais, mas **0,4089 → 0,4101 s**, CPU **0,3750 → 0,3828 s**; o plano
mantém as leituras do calendário e acrescenta materialização/agrupamentos.
A alternativa não foi incorporada. Reutilizar os denominadores atuais e não
repetir a proposta sem novo plano/custo comprovado.

**PERF-03 permanece aberto**: o agregado ainda supera 4 s mesmo no ensaio com
leitura escalar roteada. A adoção operacional do índice, seu custo completo de
criação/importação, latência nativa e as demais jornadas mantêm os gates
anteriores. Este ganho não deve ser atribuído ao caminho legado sem índice.
Evidências privadas em `artifacts/perf03-indexed-arrays-2026-12-07/`:
candidata, comparação integral e preservação; protótipos e alternativa descartada
em `artifacts/perf03-denominator-counts-2026-12-07/`.


## PERF-03 — candidatos de calendário compartilhados · 07/12/2026

O agregado fazia duas leituras sobre as observações de partidas gerenciadas:
uma para a cobertura do MatchStats e outra para os candidatos da lista de
resultados. O perfil nativo atual ainda concentra a maior parcela nos vínculos
globais, mas essas leituras independentes do calendário também têm custo. Não
se reaplicou a alternativa de contagem SQL já descartada: este incremento
reutiliza a população candidata entre dois consumidores do mesmo pedido.

`managed_fixture_scope` lê candidatos e a presença de conclusão por temporada.
O objeto imutável `ManagedFixtureScope` identifica carreira, conjunto canônico
de temporadas e sequência de importação; não é persistido nem compartilhado
entre pedidos. Há duas regras deliberadamente distintas:

| Consumidor | Regra preservada |
| --- | --- |
| Cobertura de `detailed_analysis` | Qualquer observação gerenciada concluída elegível conta a fixture uma vez na união e uma vez em cada temporada onde for elegível. A união não soma os denominadores das temporadas. |
| Partidas de Análise e comparação de temporadas | Reutiliza apenas IDs candidatos. Continua ranqueando todas as observações elegíveis desses IDs e aplica conclusão/vínculo ao clube depois de selecionar a mais recente. Correção posterior não ressuscita resultado antigo. |

A consulta compartilhada inclui partidas pendentes como candidatas, sem
incluí-las no denominador de concluídas. IDs inteiros de 64 bits são mantidos,
sem passar por objetos JSON com chaves textuais; o conjunto entra no SQL por
`json_each`. Ausência de partidas conserva zero/coleção vazia já confirmados,
sem tratar o escopo vazio como falha de cache.

O compartilhamento ocorre no agregado, Resumo e relatório de temporada quando
o corte da fonte coincide com o corte global do pedido. Ao consultar uma
temporada anterior cujo último snapshot precede esse corte, as leituras
existentes continuam independentes. Escopo de outra carreira, temporadas ou
sequência é recusado pelos consumidores, que fazem a leitura habitual. As
projeções Desempenho, Elenco, Temporadas e Recordes não ganham essa pré-leitura;
a chamada interna de Desempenho conserva os argumentos anteriores quando não
há escopo. Não há novo índice, cache persistente, modelo, fórmula ou migração.

### Medição nativa e alcance

O protótipo em memória comparou 12 chamadas completas nos cortes 7/120/127,
com resposta integral igual. Mediana aquecida do agregado no corte 120:
**4,791 → 4,323 s**, CPU **4,781 → 4,234 s**. O primeiro acesso observado no
perfil separado foi 11,379 s; não é abertura fria controlada nem geração de
derivados. O perfil instrumentado não é o benchmark HTTP abaixo.

Na candidata, **42 respostas HTTP integrais iguais em 12 cenários**: agregado,
todas as temporadas, cortes 7/120/127, seis projeções, Transferências e
Empréstimos. Quatro ciclos alternados por variante nos três fluxos da tabela;
primeiro excluído das medianas. Sem baterias de testes concorrentes durante
essa medição; payload amplo do agregado preservado em 1.929.832 bytes.

| HTTP, corte 120 | Referência: parede / CPU | Compartilhado: parede / CPU |
| --- | --- | --- |
| Agregado | 5,191 / 5,094 s | 4,911 / 4,891 s |
| Resumo (`overview`) | 1,602 / 1,594 s | 1,244 / 1,234 s |
| Relatório de temporada | 1,891 / 1,859 s | 1,607 / 1,609 s |

Esta rodada usa a origem existente em `mode=ro/query_only`, sem redirecionar
consultas à bancada de vínculos. Não comparar os 4,911 s com os 4,147 s do
ensaio anterior como regressão: aquele usava leitura escalar roteada ao índice
da bancada. A candidata não instala esse índice na origem ou no banco ativo.
O plano compartilhado continua usando índices existentes e agrupamento
temporário. A melhora é de leitura aquecida, sem certificação de primeira
abertura ou latência visual.

Após a bateria inicial identificar o argumento opcional ausente em uma chamada
interna de Desempenho, o envio desse argumento ficou restrito ao escopo presente.
O percurso compartilhado medido permaneceu igual. **24 respostas HTTP finais**,
novamente nos 12 cenários, confirmaram igualdade integral após esse ajuste;
essa reconferência com baterias em execução não produz novas medianas.

Na candidata final passaram **795 testes Windows**, **795 Linux com oito
skips**, **166 frontend**, compilação Python, tipos/bundle e matriz do catálogo.
São oito regressões novas; 24 testes focados incluem união versus temporada,
correções de resultado/vínculo ao clube, fronteira de temporada, pendentes,
IDs grandes, escopo vazio, imutabilidade e incompatibilidade de contexto.
Seis escopos reais adicionais conservaram contagens e linhas completas entre
os dois leitores, incluindo ordem/campos das observações selecionadas.

Origem de 22.270.554.112 B, tamanho/mtime, configuração, mapas de mídia,
24 marcadores World e hash das **1.695 entradas da Comissão** preservados;
servidores temporários encerrados. Sem DDL, geração, provedor, jogo, navegador,
novo clone de dados ou reinício do Atlas ativo. Artefatos privados em
`artifacts/perf03-current-profile-2026-12-07/` e
`artifacts/perf03-shared-calendar-2026-12-07/`: perfil, protótipo, candidata,
comparações integrais, planos e verificações.

**PERF-03 permanece aberto:** agregado nativo ainda acima de 4 s, com custo
dominante nos vínculos globais. Reutilizar este compartilhamento e as hipóteses
descartadas; não refazer essas entregas sem nova evidência. Adoção operacional
do índice de vínculos, custo de inicialização/escrita, abertura nativa da
instalação em uso e demais jornadas mantêm os gates registrados anteriormente.

## PERF-03 — índice instalado no workspace em execução · 07/12/2026

Uma nova consulta a `127.0.0.1:8765/api/status` encontrou o Atlas já aberto,
workspace **ARGILA / ws_f5151a33099c**, watcher ativo e **129 snapshots**.
O banco confirmado pela aplicação tem **22.848.045.056 B**; seu último corte é
**130**, sequência **129**, **26/07/2026**, temporada de índice **2**. Este acervo
difere da origem isolada de 126 cortes das medições anteriores. Não houve
reinício, instalação de índice, migração ou novo clone nesta conferência.

### Presença, plano e caminho de leitura

Conexão explícita `mode=ro`, `query_only=ON` e transação de leitura conferiu:

- `idx_player_states_assignment` existe, completo e com colunas
  `(snapshot_id, ea_player_id, team_ea_id)`.
- `EXPLAIN QUERY PLAN` do SELECT de arrays retorna
  `SEARCH player_states USING COVERING INDEX idx_player_states_assignment (snapshot_id=?)`.
- Na inicialização normal, `Database.initialize()` executa o `CREATE INDEX IF
  NOT EXISTS` já existente no schema; o leitor reconhece a definição completa.
  Esta observação não mede quando ou com qual custo o índice foi criado.

Foi reutilizado o código de `060d1eb` em servidor HTTP temporário, sem watcher,
com **todas** as consultas dirigidas ao banco ativo em modo somente leitura.
Não houve roteamento ao subconjunto de vínculos ou ao calendário anexado.
As opções públicas de visibilidade/idioma foram lidas do status e mantidas em
memória, inclusive `hideWomensFootball=true`; nenhum arquivo de configuração
foi regravado.

A referência força somente a seleção do fallback legado, ocultando o índice
da consulta de metadados da guarda. O índice físico permanece instalado para
ambas as variantes. Assim, o ensaio compara os dois leitores existentes sobre
os mesmos dados/índices; não simula o custo de remover ou instalar o índice.
O trace confirmou **729 leituras de arrays** e **729 leituras legadas por rowid**
nos percursos correspondentes.

### HTTP aquecido no banco atual

Quatro ciclos alternados por leitor no agregado do corte 120, primeiro excluído
das medianas, sem baterias de testes concorrentes:

| Fluxo | Fallback: parede / CPU | Leitor indexado: parede / CPU |
| --- | --- | --- |
| Agregado HTTP, carreira 1 / corte 120 / temporada 1 | 4,139 / 4,141 s | 2,710 / 2,641 s |

A redução de parede foi **34,5%** neste ensaio. O JSON amplo permaneceu igual,
com **1.929.832 bytes**. Foram **16 respostas** no servidor somente leitura,
conferindo também agregado do corte 130/temporada 2, todas as temporadas nesse
corte, Transferências e Empréstimos. Cada variante conservou o JSON integral
da outra no mesmo cenário.

Cinco GETs na aplicação já em execução devolveram os mesmos JSONs do servidor
somente leitura:

| Percurso na aplicação aberta | Parede observada |
| --- | --- |
| Agregado, corte 120 / temporada 1 | 2,759 s |
| Agregado, corte 130 / temporada 2 | 1,268 s |
| Agregado, corte 130 / todas as temporadas | 2,954 s |
| Transferências, corte 120 | 1,606 s |
| Empréstimos, corte 120 | 0,909 s |

Em seguida, quatro GETs adicionais do agregado do corte 120 no Atlas aberto
produziram **3,346 / 3,178 / 3,003 / 2,890 s**. Excluído o primeiro, a mediana
aquecida foi **3,003 s**, abaixo da meta local de 4 s para esse recorte HTTP.
Esses tempos são parede no cliente; não incluem uma medição de CPU do processo
Atlas nem oportunidade de frame/DOM no navegador. São **25 respostas completas**
na rodada principal: 16 no servidor temporário e nove na aplicação existente.

Uma tentativa anterior do servidor descartável excedeu 90 s sem resposta.
Não integra as medianas nem prova abertura fria, causa ou regressão do Atlas.
O diagnóstico posterior completou os leitores e a apresentação, e confirmou
novamente igualdade HTTP. Cache do sistema e atividades alheias não são
controlados; não se declara resolvida a causa daquela observação inconclusiva.

### Preservação e pendências

As rodadas concluídas conferiram tamanho/mtime do banco, contexto dos 129
snapshots, configurações ativa e isolada, registro de workspaces, mapas de
mídia, marcadores World, **1.695 relatórios** e **171 métricas** do banco atual:
mesmos hashes antes/depois. O watcher permaneceu ativo; as observações de
filesystem não certificam ausência de outros escritores em geral.
O servidor temporário foi encerrado. Sem DDL, geração, provedor, escrita de
dados, reinício da aplicação ou alteração do código de produção.

**PERF-03 passa a Homologar**: presença operacional do índice e agregado HTTP
aquecido foram conferidos no recorte acima. Restam primeira abertura/latência
visual, outras instalações/carreiras, custo completo de criação/importação e
tratamento da observação inicial inconclusiva se voltar a ocorrer. A meta das
oito jornadas e o fallback legado não são certificados por este resultado.
Reutilizar as implementações existentes; não reabrir os protótipos descartados.
Evidências privadas em `artifacts/perf03-operational-index-2026-12-07/`:
`live-inspection.json`, `operational-comparison.json`, `live-measurement.json`
e perfis/diagnósticos. As regressões anteriores permanecem suas evidências de
código; esta rodada acrescenta validação operacional e documental.

## PERF-03 — agregado na cópia sem o índice · 08/12/2026

Servidor HTTP temporário com SQLite imutável na cópia PERF-01 de 126 cortes.
Carreira 1, corte 120, temporada 1. A cópia usa o fallback legado porque
`idx_player_states_assignment` inexiste nela. Dez respostas HTTP 200 de
1.929.832 bytes tiveram JSON canônico idêntico, inclusive ao hash registrado
na medição anterior. O arquivo da cópia preservou tamanho e mtime.

| Medida | Primeiro GET do processo | p50 dos nove GETs seguintes | p95 dos nove GETs seguintes |
| --- | ---: | ---: | ---: |
| Backend até a serialização | 8,362 s | 4,154 s | 5,112 s |
| HTTP até receber o corpo | 9,369 s | 4,626 s | 5,603 s |

O cache de disco do sistema não foi limpo e o cliente não foi um navegador.
O p95 usa a posição observada mais próxima acima do percentil. A medição
histórica do índice instalado usa outra condição. O ensaio atual fornece uma
linha de base do fallback. A abertura fria da instalação com índice, latência
visual, criação de índice e concorrência com ingestão seguem em homologação.
`artifacts/atlas-audit-2026-12-08/perf03-http.json` contém as amostras e
`measure-read-api.py` reproduz o processo no mesmo diretório local.

## PERF-03 — agregado com o índice instalado, Ciclo 2

O mesmo harness HTTP consultou a instalação indexada em modo imutável e
sem WAL pendente, com o índice de atribuição presente. O teste usou somente
o agregado da carreira 1, temporada 1 e corte 120. Dez respostas tiveram
1.929.832 B, com o mesmo JSON canônico da cópia sem índice. O arquivo de
origem preservou tamanho e horário de modificação.

| Origem | Backend no primeiro GET | HTTP no primeiro GET | Backend p50 / p95 | HTTP p50 / p95 |
| --- | ---: | ---: | ---: | ---: |
| Cópia sem índice, Ciclo 1 | 8,362 s | 9,369 s | 4,154 / 5,112 s | 4,626 / 5,603 s |
| Instalação indexada, Ciclo 2 | 6,715 s | 7,189 s | 2,212 / 2,311 s | 2,675 / 2,749 s |

O backend mede até iniciar a serialização. HTTP inclui receber o corpo.
Cada p50/p95 usa os nove GETs após o primeiro. Os ensaios usam origens e
condições de cache do sistema distintas. A paridade permite comparar os
tempos observados sem atribuir toda a diferença ao índice. O primeiro GET
mede um processo novo. Abertura fria da interface, latência visual,
concorrência de ingestão e custo de criação do índice seguem pendentes.
Evidência em `artifacts/atlas-cycle2-2026-12-08/perf03-indexed-http.json`.

O [Ciclo 4](atlas-cycle4-benchmarks.md#perf-03--perfil-individual) mediu o Perfil
com o histórico de elenco indexado, documentou o efeito sobre duas inscrições
no mesmo corte e comparou o JSON completo e o tempo de renderização.

O [Ciclo 5](atlas-cycle5-benchmarks.md#perf-03--perfil-persistido) introduziu
o GET de Perfil com `derived=stored` e mediu no navegador o primeiro acesso
ao Perfil em cada processo e os acessos seguintes. A construção e atualização
do índice foram medidas em uma cópia descartável.
