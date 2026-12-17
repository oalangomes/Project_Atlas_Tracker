# Distribuição e conferência dos exportadores — OPS-03

O nome do arquivo é um caminho compatível com instalações existentes. A versão
efetiva está nas constantes do Lua e nos metadados/logs produzidos ao executar.
Não deduzir versão pelo sufixo do nome nem pela versão do Atlas.

## Versões no checkout atual

| Arquivo | Constante atual | Motores incorporados |
| --- | --- | --- |
| [AutoCapture](../exporter/FC26_AutoCapture_v1.1.1.lua) | 1.1.17 | Snapshot 1.1.1 e MatchStats 1.1.4 |
| [Snapshot independente](../exporter/FC26_Snapshot_v1.1.0.lua) | 1.1.1 | — |
| [MatchStats independente](../exporter/FC26_MatchStatsExport_v1.1.0.lua) | 1.1.2 | — |

As versões abaixo descrevem seus respectivos ensaios. O
[pipeline incremental](incremental-ingestion.md) descreve a ingestão atual.
O [acervo operacional](evidence-index.md#operação-no-workspace) contém a
validação posterior da captura completa no corte 168.

## Versões distribuídas em 03/12/2026

| Arquivo preservado | Cabeçalho / constante efetiva | Motores incorporados |
| --- | --- | --- |
| `exporter/FC26_AutoCapture_v1.1.1.lua` | AutoCapture 1.1.10 | Snapshot 1.1.1, MatchStats 1.1.2 |
| `exporter/FC26_Snapshot_v1.1.0.lua` | Snapshot 1.1.1 | Não se aplica |
| `exporter/FC26_MatchStatsExport_v1.1.0.lua` | MatchStats 1.1.1 | Não se aplica |

O contrato de snapshot continua 1.2.0. AutoCapture e Snapshot foram atualizados
para capturar os campos opcionais de [PlayStyles](player-attribute-reports.md#playstyles-e-playstyles).
O MatchStats independente tem versão diferente do incorporado; não são cópias
intercambiáveis. Nesta entrega, apenas seu comentário inicial foi corrigido de
1.1.0 para 1.1.1, alinhando a constante já existente. Nenhuma lógica Lua foi
alterada. As notas de releases antigas no README são históricas.

## Conferência reproduzível, somente leitura

Na raiz do repositório:

```powershell
python scripts/exporter_inventory.py --check
python scripts/exporter_inventory.py --installed-directory "CAMINHO_DO_LIVE_EDITOR\lua\scripts" --monitor-log "$env:USERPROFILE\Documents\FC26 Export\auto_capture_monitor.csv" --check
```

O primeiro comando verifica os metadados distribuídos, inclusive os dois blocos
incorporados. O segundo compara SHA-256 e versões das cópias instaladas, sem
executar Lua, copiar arquivos ou consultar memória do jogo. `--monitor-log` é
opcional; exige um arquivo existente. Sem `--installed-directory`, a instalação
fica não consultada (`null`), nunca aprovada por omissão.

Com `--check`, saída 0 significa metadados de origem consistentes e igualdade
dos arquivos instalados **se esse diretório foi informado**; 1 indica divergência
ou arquivo ausente. Erro de argumento/leitura retorna 2. SHA igual comprova bytes
iguais, não execução nem compatibilidade com uma atualização do FC26.

O último `monitor_started` é apresentado apenas como histórico. Sua data pode
preceder uma troca de arquivo, encerramento do jogo ou outra sessão. O inventário
sempre mantém `runtime.validation=not_validated`; não o usa como prova da versão
carregada agora. Logs antigos com bytes inválidos para UTF-8 são lidos com
substituições explicitamente contadas em `logReplacementCharacters`; o arquivo
original permanece intacto. Os dados completos ficam locais.

## Atualização de uma instalação existente

1. Conferir os três arquivos com o inventário e guardar o JSON local.
2. Encerrar a sessão do jogo/Live Editor antes da troca. Preservar uma cópia
   datada dos Lua instalados e a configuração de exportação; não substituir
   pastas inteiras, saves ou exports.
3. Copiar apenas os Lua desejados para a pasta `lua/scripts` da instalação
   identificada, conservando os nomes da tabela. Repetir o inventário com
   `--installed-directory`: exigir igualdade de bytes das cópias atualizadas.
4. Na próxima sessão compatível, carregar a carreira e executar AutoCapture
   uma vez no Hub **antes da partida**. Conferir novo `monitor_started` com
   AutoCapture 1.1.10, Snapshot incorporado 1.1.1 e MatchStats 1.1.2. Isso
   identifica o monitor iniciado; a captura completa ainda exige o ciclo abaixo.

Copiar o arquivo com o jogo aberto não substitui o código já carregado na VM Lua.
Não executar as variantes independente e incorporada em paralelo para “atualizar”
uma captura em andamento. Mesmo havendo rotina de substituição de monitor por
versão, esta orientação não instrui reinjeção durante uma partida.

## Snapshot completo, recibo e detalhe são artefatos diferentes

AutoCapture cria um snapshot completo ao iniciar um novo monitor e arma
MatchStats. Após uma partida normalmente jogada, publica o detalhe final e,
ao retornar ao Hub, o recibo do resultado confirmado; depois rearma para o
próximo jogo. Atlas importa, verifica e vincula os artefatos automaticamente.
Conferir `final_match_export_completed`, `hub_result_ready` e
`matchstats_armed` com `reason=post_match_hub_rearm`, além do vínculo no Atlas.

O recibo atualiza resultado/detalhe da partida; elenco, contratos, atributos e
demais fatos continuam no corte do último snapshot completo. Para refrescar
toda a carreira no Hub estável, usar o Snapshot independente atualizado.
Reexecutar a mesma versão ativa do AutoCapture sem nova partida pode apenas
reutilizar o monitor, sem criar outro snapshot. Uma reexecução após partida
nova pode gerar snapshot completo; conferir `snapshot_created` e sua importação.

Um snapshot posterior pode preservar placar, notas e minutos, mas não recria
MatchStats perdido por captura iniciada tarde. Em Dados → Importações,
**Diagnosticar capturas** separa cobertura no corte de situação operacional
atual; [contrato de EXT-02](plano-evolucao-2026-11-10/p03-contrato-evidencias.md#diagnóstico-de-capturas--ext-02).
Não promover pacote parcial/rejeitado a detalhe completo.

## Evidência local de 03/12 e pendências

Conferência real, sem alterar a instalação em
`C:\Users\alang\Documents\FC26-Preparacao\LiveEditor-v26.3.5\lua\scripts`:

| Arquivo | Versão no repositório | Instalada | Igualdade |
| --- | --- | --- | --- |
| AutoCapture | 1.1.10 | 1.1.9 | Diferente |
| Snapshot | 1.1.1 | 1.1.0 | Diferente |
| MatchStats independente | 1.1.1 | 1.1.1 | Difere somente no comentário inicial corrigido nesta entrega |

O último `monitor_started` do log é de 01/12 às 10:44:43: monitor 1.1.9,
Snapshot 1.1.0, MatchStats 1.1.2. Dois caracteres de substituição foram
registrados no log histórico; os identificadores de versão acima são ASCII
intactos. FC26 estava aberto na inspeção (PID 32484); nenhum Lua foi copiado,
executado ou recarregado. Hashes dos três arquivos instalados conferidos antes
e depois: iguais. Artefatos privados locais em
`artifacts/perf01-2026-12-03/exporter-inventory-{source,installed}.json`.

Cinco regressões verificam metadados/blocos incorporados, divergência com mesma
versão, arquivo/diretório ausente, preservação dos bytes, histórico distinto de
ativação e log com codificação mista. Não executam o Lua no jogo.
Suíte integrada: 383 testes aprovados no Windows; no Linux, 377 aprovados e
seis skips esperados. O comando `--check` retornou 0 para a origem e 1 para a
instalação divergente, como previsto.

OPS-03 permanece **Homologar**: aplicar a atualização numa sessão encerrada,
conferir hashes e observar o novo monitor carregado. EXT-01 mantém os ciclos
nativos de captura, importação, vínculo e rearmamento; esta entrega não atesta
compatibilidade ou estabilidade operacional no FC26.

## Instalação atualizada em sessão encerrada — 04/12/2026

O gate foi reconferido: nenhum processo de FC26/FIFA, Live Editor ou launcher
foi encontrado antes da preparação, antes de cada substituição e ao finalizar.
A instalação identificada acima recebeu somente os três Lua distribuídos.
A revisão das diferenças confirmou versões/PlayStyles em AutoCapture e Snapshot
e apenas o comentário inicial no MatchStats independente; caminhos de exportação
e personalizações locais não foram substituídos por uma pasta nova.

| Arquivo | Versão anterior | Instalada após a troca | SHA-256 igual ao repositório |
| --- | --- | --- | --- |
| AutoCapture | 1.1.9 | **1.1.10**, Snapshot incorporado 1.1.1 / MatchStats 1.1.2 | `98d5273dbfeba22c2a52f5afe236358ceca2d95b2c4d235577390b493f671a10` |
| Snapshot independente | 1.1.0 | **1.1.1** | `4c380726ec68e49d836557f10538379d749f5455ba6bf1e5158a49b1f08c19eb` |
| MatchStats independente | 1.1.1, cabeçalho antigo | **1.1.1**, cabeçalho alinhado | `6b76a33e1a8c8339566370d2588e3066b0145406bb3d56b6dd2b0410cf8a20e6` |

Backup dos três arquivos anteriores, fora da pasta de scripts executáveis:
`C:\Users\alang\Documents\FC26-Preparacao\LiveEditor-v26.3.5\AtlasExporterBackups\20261204T032121965869Z`.
O `manifest.json` guarda paths, hashes anteriores/novos e inventário dos arquivos
que devem permanecer intactos. Os três backups foram comparados por SHA-256 aos
arquivos anteriores antes e depois da atualização. A substituição ocorreu por
arquivo temporário e troca no mesmo diretório, com conferência de hashes e de
sessão antes de cada troca. Foram preservados os **182 demais arquivos** da
instalação, incluindo configurações, scripts personalizados e backups antigos;
o monitor CSV manteve o mesmo hash. Não houve execução de Lua ou do jogo,
alteração de saves, exports ou configurações do Atlas.

O comando de inventário documentado acima, com diretório instalado,
`--monitor-log` e `--check`, retornou **0** e igualdade de bytes nos três arquivos.
As cinco regressões existentes do inventário passaram no Windows. Evidências
locais privadas: `artifacts/ops03-install-2026-12-04/` contém o inventário anterior,
diferenças revisadas, plano, resultado da cópia e inventário posterior. Não foi
criado novo instalador de produto nem alterada a lógica dos exportadores.

Para reverter, encerrar novamente jogo/editor e copiar **somente os três Lua**
desse backup para `lua\scripts`, preservando os nomes. Conferir os hashes contra
`installedSha256` no manifesto do backup; o inventário contra o repositório atual
voltará a indicar divergência, como esperado numa reversão. A existência e os
bytes dos backups foram validados; não foi executada reversão da instalação.

Na conferência da instalação ainda faltava observar o novo monitor carregado.
Esse gate foi atendido pela evidência posterior abaixo; não repetir a cópia
enquanto os arquivos instalados conservarem os hashes acima.

## Ativação observada e snapshot importado — 04/12/2026

Consulta somente leitura do log encontrou `monitor_started` em **04/12 às
09:15:13**, posterior à instalação: AutoCapture **1.1.10**, Snapshot incorporado
**1.1.1** e MatchStats **1.1.2**. O evento `matchstats_armed` do mesmo horário
registrou Live Editor **v26.3.5**, `reason=auto_monitor_startup`, resolução de
core, notas e métricas especiais, sem erro informado. Isso comprova a ativação
registrada nessa sessão; não informa se o processo continua ativo no instante
de uma consulta futura nem valida todos os valores resolvidos.

O evento `snapshot_created` anterior apontou o pacote de inicialização
`20261204T121459Z-02b0fb83f28a81fb`, exportador 1.1.1 e contrato 1.2.0. O watcher
já o havia movido de `ready` para `imported/1`. O pacote completo, com marcador
READY, passou pelo validador atual: **21.471 jogadores, 23.420 vínculos de elenco,
52 contratos, 52 linhas de crescimento, 3.722 fixtures e 732 estatísticas de
temporada**. Carreira Plymouth, data **05/07/2026**, temporada de índice 2;
zero partidas concluídas do clube nessa temporada não significa falha de captura.

O Atlas ativo no workspace ARGILA confirmou a importação como **snapshot 128**,
sequência 127, às **12:15:11 UTC**. Conferência SQLite com `mode=ro`,
`query_only` e transação de leitura confirmou o hash integral do pacote
`af0dff58b53d36ecb368a9abbdf7da17bb0e7508dc66242b5351f28eb71c9e1a`,
a versão 1.1.1 e os mesmos avisos. Estado **degraded**: 78 valores brutos de
`Profitability` fora da faixa 1–10, todos retidos, sem correção presumida.
O evento associado é `snapshot_imported`; os 24 arquivos do pacote conservaram
seus hashes antes/depois da validação. Nenhum Lua foi executado ou recarregado
por esta conferência; jogo, instalação, configuração e dados foram preservados.

O inventário instalado `--check` retornou **0** novamente, três hashes iguais à
origem; suas cinco regressões passaram. `runtime.validation=not_validated`
continua correto: o inventário apresenta um log histórico, sem certificar a
sessão atual. Evidências privadas em `artifacts/ops03-runtime-2026-12-04/`:
inventário, resumo do pacote, hashes, validação e confirmação de importação.

**OPS-03 entregue no recorte de distribuição, instalação e ativação observada.**
O snapshot de inicialização não contém notas/detalhes da última partida e não
substitui MatchStats completo. EXT-01 mantém os ciclos nativos pós-jogo,
recibo, vínculo, atualização visual e rearmamento; DAD-02 conserva os cinco
pares reais faltantes. Não foi alegada homologação de estabilidade ou captura
completa a partir do evento de armação.

## Correção da captura integrada — 08/12/2026

O monitor 1.1.9 removeu o snapshot automático após a tela do Hub; a versão
1.1.10 herdou esse comportamento. MatchStats e recibo do Hub continuaram sendo
produzidos, mas o importador do save exigia conclusão/placar e histórico de
atuações no snapshot bruto. Assim, o jogo podia aparecer concluído na aplicação
sem posse e tipos adicionais de passes, mesmo quando o arquivo da carreira
continha esses dados. A revisão do importador também ignorava novas confirmações
do Hub se nem o save nem a quantidade de snapshots mudassem.

### Enriquecimento automático no Atlas

`SavePossessionImporter` preserva o caminho de snapshot confirmado e acrescenta
a prova combinada de Hub + MatchStats completo: mesma carreira, fixture, data,
clubes, placar, snapshot e capture ID; export ativo/vinculado, duas equipes e
participantes compatíveis com os IDs do save. Ambiguidade entre carreiras,
participantes incompatíveis, export parcial ou substituído e placar conflitante
não autorizam o vínculo. Não transforma o recibo em snapshot completo nem
reescreve a observação bruta como concluída.

A revisão de varredura inclui os snapshots, recibos e estados dos exports;
mudança de vínculo/confirmação reavalia o save inalterado. A prova e a revisão
são reconferidas dentro da transação/guarda de escrita existente. O watcher
processa MatchStats/Hub antes do save no mesmo ciclo; falha no enriquecimento
não impede as demais importações.

Posse e passes mantêm hash MXIF, fixture e corte de origem. A participação MFLP
também pode ser admitida com o conjunto completo dos participantes do clube no
export confirmado, sem declarar equivalentes seus minutos internos e o relógio
MatchStats. Contra o Wrexham (fixture 468194), o código MFLP 12 apareceu na
saída de um titular. O leitor aceita esse código quando há uma única entrada e
uma única saída na mesma posição conhecida e no mesmo minuto interno. Um par
ausente ou ambíguo impede a admissão do bloco de participação.

Na ficha da partida, a tabela usa a posição MFLP confirmada quando falta uma
posição observada no histórico do FC26. Quando ambas as fontes faltam, a tabela
identifica a posição exibida como cadastral. A posição MFLP e os minutos do
MatchStats são exibidos nos campos correspondentes.

O resumo da ficha mostra os participantes com minutos no MatchStats e indica
separadamente o clube cuja participação foi validada no arquivo da carreira.
Em QPR 1–2 Plymouth, fixture 468217 no corte 144, o MatchStats registrou 14
participantes de cada clube. O Atlas guardou posse e passes do save para essa
partida. A participação MFLP ficou sem validação. A versão disponível do save
já contém o bloco da partida posterior contra o Wycombe. O snapshot integral
e a participação MFLP têm comprovações próprias.

Tática e feed da carreira não são retrodatados para um snapshot
anterior à partida. Quando houver um snapshot genuíno posterior, esse contexto
pode ser observado nele, preservando a origem anterior dos fatos da partida.

### AutoCapture 1.1.11

O arquivo compatível continua `FC26_AutoCapture_v1.1.1.lua`; sua versão efetiva
agora é **1.1.11**, com Snapshot incorporado 1.1.1 e MatchStats 1.1.2. Apenas o
controle externo do monitor mudou; os dois motores incorporados foram preservados.

Depois de publicar um recibo verificado, o monitor enfileira o snapshot completo.
O callback imediato do Hub continua sem exportação pesada. A fila espera uma
tela carregada posterior, pelo menos cinco segundos desde o Hub e duas leituras
estáveis em segundos distintos. Confere carreira/clube, assinatura das partidas
e MatchStats rearmado sem nova partida iniciada. Não exporta durante eventos de
preparação de save/carregamento. Usa os eventos de carreira documentados pelo
[Live Editor](https://github.com/xAranaktu/FC-26-Live-Editor/wiki/LUA-API-v2-Events),
sem inventar timer nativo, bloquear em espera ou escrever na memória do jogo.

O snapshot usa o capture ID da partida terminada, nunca o que acabou de ser
armado. Mudança de assinatura reinicia a estabilidade; nova partida/saída da
carreira cancela uma fila antiga. Falha respeita o intervalo de retry existente.
Se não houver novos eventos de tela/carreira elegíveis, a fila aguarda: não é
um timer independente, nem garantia de atualização enquanto a tela fica ociosa.

Eventos operacionais: `snapshot_queued_after_hub`, `snapshot_created` com trigger
`auto_stable_screen_after_hub`, `snapshot_queue_cancelled` e
`snapshot_queue_failed`. `hub_result_ready` sozinho continua significando apenas
o recibo; confirmar `snapshot_created` e a importação para atestar o snapshot.

### Aplicação e evidência

O ensaio isolado de Cardiff copiou somente a prova de uma fixture/export, em
SQLite de **1.093.632 B**, e uma cópia do save. Primeira varredura enriqueceu uma
partida; segunda não duplicou dados. Integridade e FKs aprovadas, sem alteração
do snapshot bruto ou escrita nas fontes reais. Sete regressões novas cobrem
confirmação tardia, atualização sem snapshot novo, conflitos, corte, participação,
ordem do watcher e contexto de carreira posterior.

Oito cenários executaram o controlador real em Lua 5.4.6 isolado, com APIs de jogo
simuladas: espera/estabilidade, eventos proibidos, carreira/clube, nova partida,
assinatura alterada, retry, idempotência e capture ID correto. O Lua completo
passou na verificação de sintaxe. Esse ensaio não executa o Live Editor nem
certifica ausência de crash nativo.

Suítes da candidata: Windows **830 testes, oito skips de Lua indisponível**;
Linux **838 testes, oito skips esperados de proteção Windows**, com os oito
cenários Lua executados. O ajuste final de observação do contexto de carreira
passou novamente nos 30 testes dirigidos Windows e na suíte Linux completa.
**172 frontend**, compilação Python, tipos/bundle e matriz do catálogo aprovados.
Os dados reais recuperados também passaram por **87 conferências de apresentação
em DOM simulado**, cobrindo os 29 atletas nos três idiomas; não são visita nativa.

Com jogo/editor fechados, foi instalado somente o AutoCapture 1.1.11, com backup
da versão anterior, hashes e preservação dos **44 outros arquivos** da pasta de
scripts. SHA-256 instalado:
`de8f8b1227e2ed70fa7c7479a59073f7753f31c0b5e1b4360f6a2ab80edb8355`.
Backup e manifesto: `artifacts/capture-fix-2026-12-08/installation.json` e
`installed-autocapture-before.lua`. Não houve execução do Lua no jogo nesta etapa.

O Atlas estava encerrado e foi iniciado no workspace ARGILA existente, sem abrir
navegador. O watcher importou automaticamente o save já disponível de
**Plymouth–Cardiff, 15/08/2026**, fixture 468168, no contexto do snapshot 131.
API confirmou **33/36 passes filtrados, 4/7 por cima, nove quebras de linha e
posse 55–45** do Plymouth; **29 atletas** receberam passes adicionais e **16**
do Plymouth receberam participação do save. MatchStats permaneceu completo.
Saves, snapshots, observações brutas dos três jogos recentes, recibos, exports,
detalhes MatchStats, configurações e os **1.695 relatórios** conservaram hashes.

Artefatos privados: `artifacts/capture-regression-2026-12-08/` contém diagnóstico,
CSV/banco/API; `artifacts/capture-fix-2026-12-08/` contém candidata, logs, ensaio
isolado, instalação e `runtime-verification.json`. Passes dos jogos anteriores
dependem dos saves históricos preservados; o save atual não os recria.

**EXT-01 continua em homologação nativa:** validar a versão 1.1.11 carregada e um
ciclo pós-jogo real até o snapshot completo/importação/rearmamento, incluindo
erros e transições. A captura e o enriquecimento de Cardiff foram conferidos por
API; não se afirma visita visual nem execução real da nova fila no FC26.

### Ciclo real Derby–Plymouth — 08/12/2026

AutoCapture **1.1.11** foi observado carregado às 09:24:13. A partida
**Derby County 0–3 Plymouth**, de 22/08/2026 na carreira, publicou o recibo
`pmc_20261208_092410_aa492fa9` às 09:45:42, enfileirou o snapshot pós-jogo e
rearmou a captura seguinte às 09:45:44. MatchStats foi publicado completo,
com dois times, **29 participantes** e arquivo de erros sem registros.

O Atlas estava encerrado. Foi iniciado no workspace ARGILA existente, sem
navegador; o watcher importou o snapshot de início da sessão (ID **132**),
o MatchStats e os complementos do novo save. A API da fixture **468171**
confirmou posse **53–47**, e, para o Plymouth, enfiadas rasteiras **23/28**,
pelo alto **5/6**, **cinco** quebras de linha e **dez** passes abertos.
Os 29 participantes receberam passes adicionais; 16 jogadores do Plymouth
receberam participação do save. Onze verificações dirigidas de identidade,
placar, cobertura, hash MXIF e contadores dos dois times passaram na API.
Uma cópia íntegra do save foi preservada antes da importação.

**O arquivo do snapshot completo pós-jogo não foi publicado neste acompanhamento.**
O monitor continuou sem novo `snapshot_created` ou erro de exportação. O snapshot 132
é anterior ao jogo, com seis partidas concluídas, e não comprova atualização
dos acumulados da carreira após a sétima partida. O resultado e os detalhes
foram conferidos via Hub/MatchStats/save, separadamente. A causa da fila
pendente ainda não foi identificada. A ingestão do Atlas é baseada nos arquivos
de save, recibos e exports; não exige navegação manual no jogo. O pedido de
transições de tela durante o acompanhamento foi inadequado, e a resposta em
chat não comprova eventos nativos. A versão 1.1.11 do produtor Lua contém uma
espera por evento de tela carregada; essa condição interna não deve ser
transferida ao usuário como procedimento de ingestão. EXT-01 permanece aberto para diagnosticar
essa etapa e completar a homologação; este ciclo não certifica todas as partidas
nem a atualização visual. Não houve visita à interface nesta conferência.

Evidências privadas: `artifacts/postmatch-monitor-2026-12-08/`, incluindo
`save-proof-before-import.json`, `derby-api.json`, `import-verification.json`,
logs de inicialização e cópia do save.

### Ciclo real Plymouth–Oxford — 08/12/2026

Avaliação exclusivamente por arquivos e leituras locais do banco/API.
**Plymouth 4–0 Oxford United**, em 25/08/2026 na carreira: recibo e fila às
10:29:39, captura seguinte rearmada às 10:29:42. Capture ID
`pmc_20261208_094542_aece42c7`, export 77, fixture **482538**, snapshot 132.
O Atlas estava ativo e o watcher já havia importado o MatchStats completo e
os complementos do save, sem intervenção manual de importação.

A API confirmou **28 participantes** com MatchStats e passes adicionais,
e participação do save para **16 jogadores** do Plymouth. Posse **55–45**;
Plymouth com enfiadas rasteiras **21/24**, pelo alto **1/2**, **sete** quebras
de linha, **oito** passes abertos e uma tabela concluída em uma tentativa.
Dez verificações dirigidas passaram, incluindo **212 comparações** de
contadores/quantidades de linhas entre CSV e banco e **140 valores individuais**
de passe entre save e API, sem divergências. Identidade, placar, hash MXIF e
contadores adicionais dos dois times foram conferidos. Save preservado em cópia;
hashes dos arquivos do pacote permaneceram iguais durante a conferência.

O arquivo do snapshot completo pós-jogo **continua sem publicação**. O corte
132 ainda é o snapshot inicial com seis partidas concluídas, enquanto o novo
recibo confirma a oitava. O log registrou às **10:02:33** o cancelamento da fila
anterior de Derby por transição de carreira/partida, antes do recibo de Oxford;
essa fila não concluiu entre os jogos. O cancelamento é observado; a condição
que impediu sua conclusão ainda não está diagnosticada. A captura dos detalhes
das duas partidas funciona, mas não certifica atualização completa da carreira.

Evidências privadas:
`artifacts/postmatch-monitor-2026-12-08/pmc_20261208_094542_aece42c7/`, com
`verification.json`, `match-api.json`, `status.json` e cópia íntegra do save.

### Atualização do perfil e AutoCapture 1.1.12

No snapshot mais recente, o perfil usa o mesmo placar verificado pelo Hub que
a ficha da partida. Uma participação com minutos confirmados após o snapshot
entra uma vez no total de jogos exibido. A cobertura usa o acumulado oficial
mais essas participações como denominador, quando o acumulado está disponível.
O histórico identifica recuperações parciais, que ficam fora do numerador e
dos agregados detalhados. Gols, assistências e demais acumulados oficiais
seguem a fonte do snapshot. Com a promoção do vínculo pelo próximo snapshot,
a participação passa a vir do acumulado oficial. Cortes históricos seguem o
estado do respectivo snapshot.

O AutoCapture 1.1.12 usa o estado do recibo confirmado no Hub como primeira
observação. Uma leitura compatível após o carregamento da tela e o intervalo de
estabilidade pode liberar o snapshot. Se a assinatura mudar, a fila volta a
exigir duas leituras compatíveis. O monitor registra `snapshot_queue_waiting`
quando muda o motivo da espera e registra o evento, o motivo e a espera anterior
no cancelamento. A verificação em jogo deve seguir o mesmo capture ID do
`hub_result_ready` até `snapshot_created` ou até o cancelamento e conferir a
importação do novo corte no Atlas. A fila continua dependente de eventos de
carreira elegíveis e o teste do controlador em Lua é feito com APIs simuladas.

### Ciclo real Plymouth–Stoke — 08/12/2026

O monitor 1.1.12 estava carregado desde 15h55. Às 16h29 o Plymouth venceu o
Stoke por 3–0, na fixture 468193 de 29/08/2026 na carreira. O recibo
`pmc_20261208_155531_5ad40054` enfileirou o snapshot com
`wait_reason=screen_loading`, o próximo MatchStats foi rearmado e o Atlas
vinculou o export completo 78 com 28 participantes ao snapshot 136. Até a
conferência, a fila continuava sem publicação do snapshot com a nona partida.
O snapshot 136 tinha oito partidas concluídas.

Com o Atlas reaberto em segundo plano, o watcher estava ativo. No mesmo corte,
a API da ficha mostrou o 3–0 e a API do perfil trouxe Wiredu com 91 minutos,
nota 6,8 e cinco participações conhecidas na temporada, sendo quatro oficiais
no snapshot e uma confirmada após o corte. A cobertura detalhada foi de 4/5.
Uma leitura do perfil levou 35,5 s e a leitura seguinte levou 5,6 s.
Foi conferida a resposta da API, com a renderização da janela ainda pendente.
O ciclo comprova a importação e o vínculo do MatchStats sem snapshot novo.
A publicação automática do snapshot completo permanece pendente no EXT-01.

### AutoCapture 1.1.13 e acumulados no Hub

Na primeira abertura com a versão atualizada, o Atlas registra
`%LOCALAPPDATA%\ProjectAtlasTracker\atlas-hub-launch.cmd`. Ao abrir o Hub, o
AutoCapture solicita a execução em segundo plano e limita a frequência do
pedido. O bloqueio de instância do Atlas decide se há um serviço ativo. Se a
janela do Atlas for aberta com o serviço em execução, ela usa o endereço local
registrado pelo próprio Atlas.

Depois de publicar o recibo e rearmar o MatchStats, o Hub lê
`GetPlayersStats()` e publica somente as linhas do clube gerenciado em
`MatchStats/hub-results/<capture_id>.season.csv`. A publicação usa renomeação
após fechar o arquivo. O watcher aceita os dados no corte mais recente após
vincular o MatchStats completo ao mesmo recibo. Confere clube, competição e
participações confirmadas que o snapshot ainda não contém. Um pacote com
contadores pré-jogo fica fora da visão atual.

Perfil, elenco, gestão, competição e painel leem os acumulados oficiais
aceitos pelo watcher. O perfil identifica a origem `FC26 Hub` e evita contar
novamente uma atuação já incluída nesses acumulados. O snapshot seguinte
assume a leitura oficial quando for importado. Cortes históricos mantêm os
dados importados originalmente. A fila de exportação completa continua
responsável pelo restante da carreira.

Para verificar em jogo, conferir `atlas_launch_requested`,
`hub_result_ready` e `hub_season_stats_ready` no log, a revisão em
`/api/status` e os acumulados no perfil com o mesmo ID de snapshot. Repetir
com o Atlas fechado e aberto, e confirmar o reuso da instância. O teste em Lua
simula o jogo, e a leitura de `GetPlayersStats()` no retorno real ao Hub ainda
requer homologação.

### AutoCapture 1.1.14 e leitura por evento

#### Política de revisão de recibos no Ciclo 3

O último `monitor_started` observado na instalação foi da 1.1.13 em 08/12. O recibo de Stoke tem ID `pmc_20261208_155531_5ad40054`. O snapshot 137 foi criado na inicialização com o campo `capture_id` vazio. A restauração da assinatura Win32 tem cobertura de regressão em Windows. O aceite em uma nova partida com a versão 1.1.14 ou posterior carregada continua em homologação.

### Homologação do próximo ciclo nativo · 09/12/2026

O monitor registrou a versão 1.1.14 às 09:36:41, com Snapshot 1.1.1 e MatchStats 1.1.3. Dois segundos antes foi criado um snapshot de inicialização com `capture_id` vazio. A armação observada permite preparar a coleta do próximo jogo autorizado.

1. Registrar versão, horário, save/carreira, fixture e sessão do monitor antes da partida. Anotar o último snapshot e os relatórios existentes para estabelecer o ponto de partida.
2. Após o jogo, coletar o novo `capture_id` nos eventos do monitor e no pacote MatchStats final. Conferir esportistas, equipes e resultado nos arquivos finais e registrar a revisão e a vinculação aceitas pelo importador.
3. Localizar o recibo Hub e o lote de acumulados oficiais. Confirmar `capture_id`, fixture, temporada, contagens e promoção no snapshot pareado. Se faltar o lote, registrar a ausência e a leitura que efetivamente ficou disponível.
4. No arquivo de manifesto, no registro de importação e no banco, conferir identidade externa, hash, carreira, sequência e o mesmo `capture_id`. Conferir o corte visível e os dados da partida na instância já aberta do Atlas.
5. Conferir o relatório automático pelo estado da fila, proveniência e conteúdo publicado no mesmo corte. Depois, comprovar o rearmamento e a reutilização da instância pelo log ou pela identidade do processo observado.

O aceite depende de novos eventos da mesma partida e de um vínculo rastreável entre eles. O histórico de Stoke permanece referência de diagnóstico. [Evidências do Ciclo 5](atlas-cycle5-benchmarks.md#ext-01-e-seg-01).

| Entrada após o aceite | Tratamento |
|---|---|
| Duplicata de bytes ou do conteúdo esportivo com metadados voláteis | Reutiliza a evidência já registrada. Uma corrida de importação recebe estado `duplicate_semantic` quando a identidade e o conteúdo coincidem. |
| Conteúdo divergente sob o mesmo capture ID e candidato verificável | Conserva os dois pacotes para diagnóstico. Somente a evidência anteriormente aceita permanece vinculada. O candidato recebe `capture_conflict` e não volta para a fila automática. |
| Correção oficial observada ou revisão legítima | Exige prova explícita de origem, identidade e sucessão. Um novo pacote com identidade própria segue a verificação normal. A promoção pelo snapshot pareado reutiliza o registro original. Uma correção de acumulados sob o mesmo ID exige um contrato de supersessão com proveniência, motivo e retenção do predecessor. |
| Recibo incompleto | Aguarda os dados obrigatórios e as participações que provam avanço nos acumulados. A ausência de qualquer campo mantém a evidência anterior. |
| Conflito de identidade | A vinculação exige a mesma carreira, fixture, equipe e placar. Um capture ID já aceito não pode autorizar outro vínculo. |

A regressão exercita o mesmo placar e o mesmo capture ID com minutos alterados. A segunda tentativa é preservada para inspeção e a evidência aceita continua ativa. O caminho tradicional de nova partida e o caminho de duplicata semântica são exercitados no mesmo teste.

O Hub processa uma partida quando recebe a indicação de conclusão do jogo ou
quando o MatchStats finaliza a captura. A abertura do Hub sem uma dessas
indicações não lê o calendário. O launcher recebe um pedido por publicação
de resultado ou de snapshot. A fila do snapshot completo só reavalia o
jogo quando chega um evento de tela carregada e respeita a espera após
eventos de preparação do save. O capturador de partidas pula a amostragem nos
eventos de preparação de gravação ou carga.

O watcher continua descobrindo pacotes nas pastas do Atlas. A leitura do
save do FC26 ocorre após um vínculo novo, um snapshot novo, uma alteração
notificada pelo Windows ou uma varredura manual. O sinal do Windows aguarda
a estabilização do arquivo e o importador abre o save em modo somente leitura,
conferindo tamanho e data de modificação antes e depois. A fila de análise
coletiva dorme quando está vazia e aguarda o prazo apenas para trabalhos já
registrados. A ficha acompanha o andamento até um estado terminal.

### Sinal da fila depois da confirmação SQLite — EXT-01 · 08/12/2026

Uma promoção de vínculo do Hub para um snapshot já importado podia reabrir o
relatório coletivo sem acordar o worker. O export conservava o mesmo ID e a
varredura detectava apenas IDs recém-vinculados. Uma falha na leitura de
acumulados após a promoção também podia ocultar o commit da fila.

Os produtores marcam inserções e mudanças da fila na própria transação. O
banco acorda o worker após o commit. Na varredura, os sinais do mesmo lote são
agrupados até o término do enriquecimento do save e liberados mesmo se uma
etapa posterior falhar. Rollbacks e importações duplicadas ficam sem sinal.
O reset também sinaliza quando publica uma cópia validada com trabalho a
retomar na carreira. O worker continua aguardando sem prazo quando a fila
está vazia e recupera claims pendentes ao iniciar. A sinalização vale para os
produtores que compartilham a instância `Database` do Atlas.

O teste usa dois cortes reais do schema em SQLite descartável e uma resposta
de inferência de teste. Reproduz relatório limitado, espera sem prazo, promoção,
falha posterior e publicação completa sem intervenção. A regressão falhou em
`bfb9127` e passou com a mudança. [Testes da fila](../tests/test_automatic_match_reports.py).

Na conferência posterior de 08/12 às 17h04, o log registrou a troca em sessão
da 1.1.12 para a 1.1.13, o pedido de abertura do Atlas e o snapshot completo
de nove jogos. O manifesto `20261208T200431Z-3d1e143b89b67e74` foi importado
como snapshot 137, com o 3–0 de Stoke e o export 78 vinculado. O log atribui
a criação a `auto_monitor_startup`, com capture ID vazio. O banco não tinha
lote oficial do Hub e o disco não tinha o CSV de acumulados desse capture ID.
O arquivo na pasta de scripts do Live Editor ainda identifica 1.1.11. A
versão carregada em uma sessão pode diferir da versão instalada no disco.
Às 18h29 a 1.1.13 registrou `fixture_check_failed` em `memory.lua:40`, sem
evidência suficiente para atribuir a falha ao mesmo ciclo de jogo.

O aceite nativo da 1.1.14 requer seguir um novo `capture_id` do resultado ao
snapshot completo, verificar os acumulados oficiais, o refresh da janela e o
reuso da instância. Ao iniciar, o watcher agenda uma conferência do save
depois da janela de estabilidade, inclusive se a alteração aconteceu com o
Atlas fechado. Uma regressão comprova a recuperação de um vínculo já salvo e
o retorno à espera por eventos. A recuperação de falhas da thread de
notificações Win32 permanece em investigação.

### Validade do lote Hub e do relatório no corte — 08/12/2026

O lote oficial rejeita atletas com mais clean sheets ou prêmios de melhor em
campo que aparições na mesma competição. O ensaio cobre rejeição pré-jogo,
aceitação de lote válido, idempotência e promoção ao snapshot sem duplicar
participações. A revisão de `/api/status` inclui snapshot, capture ID e hash
do lote efetivo. Correções para capture IDs já aceitos, regressões legítimas de
contadores e sobreposição de recibos reais continuam em investigação.

Um relatório gerado com a visão provisória do Hub é servido enquanto o corte
confirma placar e pênaltis. Após a chegada de um corte novo, o antigo pode voltar
a exibir o jogo agendado. A consulta de relatório nesse corte retorna ausente,
inclusive para cliente que já conhece a revisão. O corte novo pode reutilizar
o relatório quando confirma o mesmo resultado, conforme a regressão de promoção.

A ficha de recuperação parcial usa a origem do arquivo da carreira em três
idiomas. O xG preserva a descrição MXIF fornecida pela API. Os agregados
completos usam partidas com MatchStats completo. Uma regressão renderiza uma
partida controlada com rival diferente do Cultural e cobre o aviso anterior
com quantidade fixa de registros. A confirmação na janela permanece em UX-02.

### Ciclo 7 · AutoCapture 1.1.15

O recibo Hub fixa o capture ID no trabalho do snapshot completo, antes de o
MatchStats armar a próxima partida. Abrir o menu pré-jogo suspende a extração e
conserva a pendência. Voltar ao Hub reinicia a espera pela tela carregada e pela
estabilização. Preparação de save também reinicia a espera. O início efetivo da
próxima partida e mudanças de carreira cancelam a associação anterior.

O monitor registra `snapshot_queue_waiting`, `snapshot_export_started`,
`snapshot_created` ou a falha com o capture ID correspondente. Uma falha de
extração aguarda um novo evento seguro e o intervalo de 60 s. Cada captura tem
até três tentativas automáticas. Se a tela permanecer ociosa sem novo evento
elegível, a pendência continua visível pelo último motivo no monitor. Para
recuperação excepcional, executar novamente o script no Hub estável enquanto a
mesma sessão mantém a pendência. O script revalida carreira, jogo e intervalo
antes de exportar. Um snapshot de inicialização posterior não recebe o ID de uma
partida anterior por aproximação.

Conferir no log a versão efetivamente carregada antes do teste. A candidata foi
exercitada com Lua e eventos simulados. O [Ciclo 7](atlas-cycle7-postmatch.md)
descreve o fluxo interrompido de 09/12 e o aceite nativo pendente.

### Ciclo 7 · Candidata AutoCapture 1.1.16

Na sequência observada em 10/12, o MatchStats terminou 56 s antes do retorno ao
Hub. A candidata usa o retorno natural ao Hub para dar vazão à fila da partida
sem esperar uma notificação de tela posterior. O MatchStats incorporado 1.1.4
registra internamente o instante em que o pacote completo ficou pronto no
evento final da partida.

O caminho direto é tentado uma vez, após o tratamento nativo de
`HUB_ENTERED`. Exige o recibo com o mesmo capture ID, sucesso no rearme e na
publicação dos acumulados, pelo menos cinco segundos desde a finalização do
MatchStats e a última preparação de save observada, e uma segunda leitura da
identidade e da assinatura do fixture após o rearme. Finalização ocorrida no
próprio Hub, preparação de save recente, evidência divergente ou falha no
disparo conservam a fila no caminho de tela estável. O disparo usa apenas os
eventos já disponíveis no Live Editor.

O exportador integral publica `READY`, o manifesto e
`career_metadata.csv` com `post_match_capture_id` da partida encerrada
e `export_trigger=auto_verified_post_match_hub`. O watcher existente valida
e importa o pacote. Se o MatchStats já estiver ligado pelo Hub, a reconciliação
promove o mesmo export ao corte pareado.

A bancada exercitou o caminho direto sem evento de tela, as proteções de
transição e a promoção de um pacote sintético pelo watcher e pelo importador
reais. A extração integral ainda roda no callback pós-Hub e pode atrasar o
retorno do controle da interface. O histórico de queda em callbacks de
transição exige conferir esse recorte no próximo ciclo nativo. Carregar a
candidata antes da partida e seguir o retorno normal ao Hub. Confirmar
`snapshot_created` com o gatilho novo, capture ID do MatchStats e importação
automática no Atlas. [Eventos do Live Editor](https://github.com/xAranaktu/FC-26-Live-Editor/wiki/LUA-API-v2-Events)

### Ciclo 7 · Candidata AutoCapture 1.1.17

A fila conserva a autorização de exportar no Hub quando o primeiro evento
chega durante a estabilização. Um novo evento `HUB_ENTERED` depois do prazo
pode iniciar a tentativa com o mesmo capture ID, mesmo sem evento
`SCREEN_HAS_DONE_LOADING` entre eles. Uma preparação de save reinicia os cinco
segundos. O primeiro início de exportação consome a autorização do Hub.
A entrada no pré-jogo invalida esse caminho e o início da partida ou a troca
de carreira cancela a pendência nos casos já previstos.

O log inclui `retry_not_before` e `last_save_prepare_at` em segundos Unix.
O primeiro callback inelegível registrado após o prazo aparece como
`snapshot_queue_callback_ignored`, com seu ID. Em repouso, a fila só pode
reavaliar o prazo se o host voltar a chamar Lua. A API consultada do Live
Editor v26.3.5 oferece callbacks de inicialização e de carreira. A
retentativa garantida com o Hub ocioso permanece condicionada a um mecanismo
de despertar seguro nessa sessão. [Eventos do Live Editor](https://github.com/xAranaktu/FC-26-Live-Editor/wiki/LUA-API-v2-Events)

Na próxima partida, usar o retorno normal ao Hub. Se `settling` ocorrer,
conferir se, após `retry_not_before`, chega um novo callback elegível e o log
registra `snapshot_created` com o mesmo capture ID. A importação no Atlas é
confirmada pelo pacote e pela promoção do vínculo ao novo corte.

### Ciclo 2 — recuperação de notificações e ensaio de recibos

Em uma pasta temporária do Windows, a falha injetada em
`FindNextChangeNotification` encerrou a assinatura e uma segunda escrita
deixou de despertar o watcher. O watcher agora usa a iteração existente para
reapontar a assinatura encerrada e fazer uma conferência do save após a
janela de estabilidade. Se a assinatura não abrir, tenta novamente após 15 s.
O teste nativo passou com a falha, a nova assinatura e outra escrita
notificada. O teste não usou o save do FC26.

Em SQLite descartável, dois recibos para o mesmo corte devem cobrir as
aparições dos dois jogos. O segundo foi rejeitado com quatro aparições e
aceito com cinco. Uma revisão com captura nova pôde corrigir gols de cinco
para quatro e mudou a revisão do status. A alteração posterior do CSV
associado ao mesmo capture ID aceito foi ignorada, com revisão estável.
Falta uma prova explícita de correção para distinguir um pacote legítimo de
uma substituição do arquivo. O contrato mantém a publicação imutável por
capture ID. O Sports MCP invalida a página se o hash Hub efetivo muda.

O último ciclo nativo observado continua em 1.1.12 no gol de Stoke e
1.1.13 na inicialização posterior. O snapshot 137 comprova importação e
promoção após a inicialização. A próxima partida deve registrar a linha de
versão carregada, resultado, export, recibo, acumulados e snapshot completo
com o mesmo capture ID. Depois, conferir vínculo, primeira atualização da
janela, publicação da Comissão, nova captura armada e a instância atendendo
ao pedido de abertura. Repetir com Atlas fechado e aberto para distinguir
partida real, criação do processo e reuso. As evidências deste ciclo estão
em `artifacts/atlas-cycle2-2026-12-08/`.
