# Distribuição e conferência dos exportadores — OPS-03

O nome do arquivo é um caminho compatível com instalações existentes. A versão
efetiva está nas constantes do Lua e nos metadados/logs produzidos ao executar.
Não deduzir versão pelo sufixo do nome nem pela versão do Atlas.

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
