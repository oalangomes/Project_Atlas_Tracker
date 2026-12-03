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
